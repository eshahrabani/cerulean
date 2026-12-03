# 08 — Authority and capabilities

## 8.1 Authority is a value

Cerulean has no ambient filesystem, network, process, environment, clock, randomness, spawn, argument, or stdin authority. Those resources and inputs are unforgeable capability values, created by the runtime and passed explicitly.

```cerulean
struct Caps {
  fs: Fs,
  net: Net,
  clock: Clock,
  rng: Rng,
  env: Env,
  proc: Proc,
  spawn: Spawn,
  args: Args,
  stdin: Stdin,
}
```

`main` receives the capability bundle:

```cerulean
fn main(caps: Caps) -> Result[(), dyn Error] {
  let _config = try load_config(caps.fs, "app.toml");
  print("loaded");
  return Ok(());
}
```

A function receives only the authority it needs:

```cerulean
fn load_config(fs: Fs, path: Text) -> Result[Config, ConfigError] {
  let text = try fs.read_text(path).map_err(ConfigError.Io);
  let config = try parse_config(text).map_err(ConfigError.Parse);
  return Ok(config);
}
```

`load_config` cannot open a socket, spawn a process, read the environment, or access the clock. It does not have those values. This is enforced by data flow, not by a naming convention.

## 8.2 Capability interfaces and attenuation

Most capabilities are object-safe interface handles with narrow methods and shared receivers. Authority is possession, not mutability; the handle manages its own internal state safely. `Spawn` is a built-in opaque capability handle because its task methods are generic and therefore not object-safe.

```cerulean
interface Fs {
  fn read_text(self, path: Text) -> Result[Text, IoError];
  fn write_text(self, path: Text, data: Text) -> Result[(), IoError];
  fn open(self, path: Text, mode: OpenMode) -> Result[File, IoError];
  fn scope(self, root: Text) -> Result[Fs, IoError];
}

interface Net {
  fn connect(self, addr: Text) -> Result[Conn, NetError];
  fn listen(self, addr: Text) -> Result[Listener, NetError];
  fn scope(self, host: Text, port: u16) -> Result[Net, NetError];
}

interface Clock {
  fn now(self) -> Instant;
  fn sleep(self, d: Duration);
}

interface Rng {
  fn next_u64(self) -> u64;
  fn fill(self, bytes: inout [u8]);
}

interface Env {
  fn get(self, key: Text) -> Option[Text];
  fn scope(self, keys: [Text]) -> Env;
}

interface Proc {
  fn run(self, program: Text, args: [Text]) -> Result[Output, ProcError];
  fn scope(self, programs: [Text]) -> Proc;
}

interface Args {
  fn values(self) -> [Text];
}

interface Stdin {
  fn read_line(self) -> Result[Text, IoError];
  fn read_all(self) -> Result[Bytes, IoError];
}
```

`Spawn` is built into the runtime and is not a user-implementable interface. Its methods are:

| Method | Signature |
|---|---|
| `scope` | `fn scope[T](self, f: fn(Scope) -> T) -> T` |
| `task` | `fn task[T](self, f: take fn() -> T) -> Task[T]` |
| `limited` | `fn limited(self, n: usize) -> Spawn` |

`Scope` and `Task[T]` are built-in types. The test harness constructs a fake `Spawn` with a deterministic task runner; user code cannot construct a real `Spawn`.

Attenuation examples:

- `fs.scope("config/")` returns an `Fs` restricted to that subtree. It cannot be widened.
- `net.scope("api.example.com", 443)` restricts destinations.
- `env.scope(["APP_", "LOG_"])` restricts visible variables.
- `proc.scope(["git"])` restricts executable names.
- `spawn.limited(4)` restricts concurrency.
- Attenuated capabilities compose; the original capability remains unchanged.
- Revocation is not in v0.1. Use short-lived scoped capabilities for untrusted code.

Capabilities are shareable handles: passing one by shared borrow conveys authority without transferring ownership. There is no global constructor for a real capability. `Caps` is created by the runtime or the test harness, not by user code. The fields are readable handles; user code cannot forge an `Fs` or `Net` value.

## 8.3 Tests and determinism

Tests receive fakes, not the real world:

```cerulean
test "config rejects missing file" {
  let fs = FakeFs.new();
  let result = load_config(fs, "missing.toml");
  assert(result.is_err());
}
```

- `FakeClock` advances manually.
- `FakeRng` is seeded and reproducible.
- `FakeNet` records connections and returns scripted responses.
- `FakeProc` records commands and returns scripted outputs.
- `FakeEnv` provides a fixed map.
- `FakeArgs` provides fixed command-line arguments.
- `FakeStdin` provides scripted input lines/bytes.
- A test that needs a temporary directory receives a scoped real or fake `Fs` from the harness. It never gets the developer’s home directory or network by accident.

This removes the most common source of flaky agent-generated tests: ambient clock, randomness, filesystem, and network.

## 8.4 Policy, manifests, and sandboxing

`ceru caps` emits the capability graph for every public function:

```json
{
  "symbol": "app.config.load_config",
  "capabilities": ["Fs"],
  "broad_authority": false
}
```

A function that accepts `Caps` has broad authority; the audit flags it. `ceru verify` checks the manifest against policy:

```toml
[policy]
deny = ["net", "proc"]
require_least_authority = true
```

- If a module requires a denied capability, verification fails before execution.
- `ceru run --sandbox` grants only the capabilities allowed by policy. The runtime can implement this with OS sandboxing, a WASM host, or a test harness.
- Native foreign modules are outside static capability analysis. They have the process’s authority. The manifest must mark them `trust = "native"` and `ceru audit` reports them, or compile them to WASM with `trust = "sandbox"` and explicit imports.
- Agent-generated C/C++ should default to sandboxed foreign modules.
- Safe wrappers around native foreign code cannot claim “no I/O”; the foreign module has whatever authority the process has. This is why the trust boundary is explicit.

## 8.5 Authority theorem

For safe Cerulean with no `unsafe` and no foreign calls:

- A function can invoke a filesystem, network, process, environment, clock, randomness, spawn, argument, or stdin operation only if a value of the corresponding capability type is reachable from its parameters, its receiver, or a local constructed from them.
- There is no global constructor for a real capability. `Caps` is created by the runtime or test harness, not by user code.
- Attenuated capabilities cannot be widened.
- Therefore, a function whose signature contains no capability and whose body contains no `unsafe`/foreign call cannot perform those effects. It may still print to stdout/stderr, allocate, and panic; those are the documented ambient exceptions.

The theorem is enforced by the type checker and the absence of ambient I/O primitives. It is not a theorem about native foreign code.

## 8.6 Ambient exceptions

The following are intentionally ambient and documented:

- `print` and `eprint` write to inherited stdout/stderr.
- Heap allocation through the global allocator succeeds or aborts; `try_alloc` provides an explicit fallible path.
- `panic` and `abort` terminate or unwind the process.
- `ceru test` may capture stdout/stderr for assertions.

These are not authority over external resources in the same sense as filesystem or network. `@pure` excludes all of them. A future edition may make stdout a capability; v0.1 keeps it ambient to avoid hello-world and CLI token overhead.

## 8.7 Implementation notes

- Model capabilities as unforgeable `CapId`s with a type tag and an attenuation scope. User code can share a handle; it cannot construct a real one.
- Enforce constructors at the module/runtime boundary. `Caps` has no public literal constructor in user code. The test harness constructs `TestCaps` with fakes.
- Compute a capability graph per function from parameters, calls, and captured values. Treat `dyn` calls conservatively.
- Check policy on the public API graph and on `main`. A denied capability anywhere in the reachable graph is an error before code generation.
- Lower capabilities to opaque handles in IR. Do not let a backend erase the capability checks.
- For sandboxed foreign modules, generate a WASM import list from the declared capability grants; do not grant ambient WASI filesystem/network by default.
- For native foreign modules, record the trust decision in the build certificate and audit output.
