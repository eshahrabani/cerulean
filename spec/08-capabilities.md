# 08 — Authority and capabilities

## 8.1 Authority is a value

Cerulean has no ambient filesystem, network, process, environment, clock, randomness, spawn, argument, stdin, or accelerator/device authority. Those resources and inputs are unforgeable capability values, created by the runtime and passed explicitly.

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
  gpu: Gpu,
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

interface File {
  fn size(self) -> Result[u64, IoError];
  fn map_readonly(self) -> Result[Mapping, IoError];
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

interface Gpu {
  fn available(self) -> bool;
  fn scope(self, memory_bytes: u64) -> Result[Gpu, GpuError];
}
```

`Fs` is the only safe source of file handles and `Mapping` values. `File.map_readonly` returns an owned read-only `Mapping` with `Drop`; safe code obtains call-scoped `ByteView` values from it without raw address arithmetic. `Gpu` is the only source of accelerator/device authority: device discovery, driver loading, device-memory allocation, and kernel submission in `std.gpu` require a reachable `Gpu` value. `Gpu.scope(memory_bytes)` attenuates the maximum device-memory budget; it cannot widen authority or change the device/driver available to the parent handle. A runtime may provide a `Gpu` handle whose `available()` is false when no usable device or driver exists; safe code falls back to CPU rather than accessing the device.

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
- `gpu.scope(memory_bytes)` restricts device-memory usage; it cannot widen the parent device authority.
- Attenuated capabilities compose; the original capability remains unchanged.
- Revocation is not in v0.1. Use short-lived scoped capabilities for untrusted code.

Dynamic native library loading is not ambient authority. A foreign module that requires runtime loading MUST declare `trust = "native"` and its dynamic library/ABI/symbol requirements in the manifest (`09-modules-and-builds.md` and `appendix-d-abi-and-runtime.md`). Such a module remains a trust boundary, is reported by `ceru audit`, and can be denied by policy. A safe wrapper around it takes the narrow capability needed by the operation (for example `Gpu` for accelerator driver access or `Fs` for file mapping); there is no safe ambient `dlopen`, `mmap`, or driver-initialization primitive.

Capabilities are shareable handles: passing one by shared borrow conveys authority without transferring ownership. There is no global constructor for a real capability. The fields of `Caps` are readable handles; user code cannot forge an `Fs` or `Net` value.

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
- `FakeGpu` provides a deterministic unavailable handle or a scripted device with a fixed memory budget; tests never probe real hardware implicitly.
- A test that needs a temporary directory or memory mapping receives a scoped real or fake `Fs` from the harness. It never gets the developer’s home directory or network by accident.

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
deny = ["net", "proc", "gpu"]
require_least_authority = true
```

- If a module requires a denied capability, verification fails before execution. Policy may also deny `foreign` to reject native or dynamic foreign modules.
- `ceru run --sandbox` grants only the capabilities allowed by policy. The runtime can implement this with OS sandboxing, a WASM host, or a test harness.
  - Reference-profile status (B0): the current self-hosted compiler implements `run --sandbox` as a static capability deny list only; sandboxed foreign compilation and the WASM foreign-import allowlist are not implemented. See [`10-foreign-and-asm.md`](10-foreign-and-asm.md) §10.10 and [`../bootstrap/README.md`](../bootstrap/README.md). Conforming implementations MUST enforce the normative runtime policy; this note records a profile gap and does not weaken the requirement.
- Native foreign modules are outside static capability analysis. They have the process’s authority. The manifest must mark them `trust = "native"` and `ceru audit` reports them, or compile them to WASM with `trust = "sandbox"` and explicit imports.
- Dynamic native library loading requires `trust = "native"` and explicit manifest declarations; it cannot be performed by safe code or introduced implicitly by an intrinsic.
- Agent-generated C/C++ should default to sandboxed foreign modules.
- Safe wrappers around native foreign code cannot claim “no I/O”; the foreign module has whatever authority the process has. This is why the trust boundary is explicit.

## 8.5 Authority theorem

For safe Cerulean with no `unsafe`, no foreign or intrinsic calls:

- A function can invoke a filesystem, file-mapping, network, process, environment, clock, randomness, spawn, argument, stdin, or accelerator/device operation only if a value of the corresponding capability type is reachable from its parameters, its receiver, or a local constructed from them.
- There is no global constructor for a real capability. `Caps` is created by the runtime or test harness, not by user code.
- Attenuated capabilities cannot be widened.
- Dynamic native library loading, raw `mmap`, raw syscalls, and driver initialization are reachable only through unsafe/foreign boundaries recorded in the manifest and audit; they are not safe primitives.
- Therefore, a function whose signature contains no capability and whose body contains no `unsafe`/foreign/intrinsic call cannot perform those effects. It may still print to stdout/stderr, allocate, and panic; those are the documented ambient exceptions.

The theorem is enforced by the type checker and the absence of ambient I/O primitives. It is not a theorem about native foreign code.

**Lean formalization.** Authority confinement is proved in `spec/lean/Cerulean/Capabilities.lean`: `capTyped_uses_mem` and `no_authority_without_caps` (all free capability uses are in context; empty context permits none), `attenuate_le_parent`/`attenuate_chain_no_widen`/`authLe_trans` (attenuation and composition never widen), `capsBundle_complete` (the sole runtime source is the `Caps` bundle), policy/sandbox grants (`denied_cap_not_granted`, `runtimeGrant_not_denied`, `sandbox_allows_iff`, `deny_foreign_blocks`), and no user capability constructor. `CapTyped` and `UsesCap` formalize the capability judgment \(\Gamma; K \vdash e : T\).

## 8.6 Ambient exceptions

The following are intentionally ambient and documented:

- `print` and `eprint` write to inherited stdout/stderr.
- Heap allocation through the global allocator succeeds or aborts; `try_alloc` provides an explicit fallible path.
- `panic` and `abort` terminate or unwind the process.
- `ceru test` may capture stdout/stderr for assertions.

Raw memory intrinsics, file descriptors, `mmap`, process exit, dynamic loader calls, and device initialization are not ambient exceptions. They require an `unsafe` wrapper and, where exposed safely, the appropriate capability.

These are not authority over external resources in the same sense as filesystem or network. `@pure` excludes all of them. A future edition may make stdout a capability; v0.1 keeps it ambient to avoid hello-world and CLI token overhead.

## 8.7 Implementation notes

- Model capabilities as unforgeable `CapId`s with a type tag and an attenuation scope. User code can share a handle; it cannot construct a real one.
- Enforce constructors at the module/runtime boundary. `Caps` has no public literal constructor in user code. The test harness constructs `TestCaps` with fakes, including `FakeGpu` and mapped-file fakes.
- Track `Gpu` as an ordinary capability through attenuation and policy graphs. A safe function that launches kernels or allocates device memory must have a reachable `Gpu`; a function that maps files must have a reachable `Fs` (or `File` handle derived from one).
- Record `trust = "native"`, dynamic library declarations, and accelerator use in the capability/audit graph and build certificate.
- Compute a capability graph per function from parameters, calls, and captured values. Treat `dyn` calls conservatively.
- Check policy on the public API graph and on `main`. A denied capability anywhere in the reachable graph is an error before code generation.
- Lower capabilities to opaque handles in IR. Do not let a backend erase the capability checks.
- For sandboxed foreign modules, generate a WASM import list from the declared capability grants; do not grant ambient WASI filesystem/network by default.
- For native foreign modules, record the trust decision in the build certificate and audit output.
