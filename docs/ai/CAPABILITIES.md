# Capabilities and authority

Cerulean has no ambient filesystem, network, process, environment, clock,
randomness, spawn, argument, stdin, or accelerator/device authority. Those
resources are unforgeable capability values created by the runtime and passed
explicitly. Safe code can only perform an effect if it has a reachable value of
the corresponding capability type.

The documented ambient exceptions are stdout/stderr (`print`/`eprint`), heap
allocation (aborts on failure; `try_alloc` is the fallible path), and
`panic`/`abort`. Everything else is capability-gated.

## 1. `Caps` and entry points

`main` receives a `Caps` bundle with these fields:

| Field | Type | Purpose |
|---|---|---|
| `fs` | `Fs` | Filesystem read/write, opening files, scoping a subtree |
| `net` | `Net` | TCP connect/listen and endpoint scoping |
| `clock` | `Clock` | `now()`, `sleep(Duration)` |
| `rng` | `Rng` | Random `next_u64()`, byte fill |
| `env` | `Env` | Environment variable lookup and key scoping |
| `proc` | `Proc` | Running programs with output capture (host runtime) |
| `spawn` | `Spawn` | Structured task scopes and concurrency limits |
| `args` | `Args` | Command-line arguments as `[Text]` |
| `stdin` | `Stdin` | Reading lines/all bytes from stdin |
| `gpu` | `Gpu` | Optional accelerator capability with CPU fallback |

Pass only the handle a function needs:

```cerulean
module capability_demo;

fn read_len(fs: Fs, path: Text) -> Result[usize, IoError] {
    let text = try fs.read_text(path);
    return Ok(text.byte_len());
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let fs = try caps.fs.scope("build");
    try fs.write_text("example.txt", "hello\n");
    let n = try read_len(fs, "example.txt");
    print(f"{n}");
    return Ok(());
}
```

`read_len` cannot open a socket, read environment variables, spawn a process,
or read the clock—it never receives those handles. A function accepting `Caps`
has broad authority and is flagged by capability audits (`broad_authority`).

## 2. Capability handles and methods

- `Fs`: `read_text(path) -> Result[Text, IoError]`,
  `write_text(path, data) -> Result[(), IoError]`,
  `append_text(path, data) -> Result[(), IoError]`,
  `open(path, mode) -> Result[File, IoError]`,
  `scope(root) -> Result[Fs, IoError]`.
  `File`: `size() -> Result[u64, IoError]`,
  `map_readonly() -> Result[Mapping, IoError]` (owned mapping with `Drop`;
  `.view() -> ByteView`, call-scoped).
- `Net`: `connect(address) -> Result[Conn, NetError]`,
  `listen(address) -> Result[Listener, NetError]`,
  `scope(host, port) -> Result[Net, NetError]`.
  `Conn`: `read_text() -> Result[Text, NetError]`,
  `read(limit) -> Result[Bytes, NetError]`,
  `write_text(text) -> Result[usize, NetError]`,
  `write(bytes) -> Result[usize, NetError]`, `close()`, `shutdown()`.
  `Listener`: `accept() -> Result[Conn, NetError]`, `port() -> u16`, `close()`.
- `Proc`: `run(program, args) -> Result[Output, ProcError]`,
  `scope(allowed_programs) -> Proc`. `Output` has `status: i32`, `stdout: Text`,
  `stderr: Text`. **B0 note:** the C-free machine runtime does not implement
  process pipes; use `--link-c` (MCP `link_c: true`) or `--runtime-profile host`
  for `Proc.run` with capture.
- `Env`: `get(key) -> Option[Text]`, `scope(keys) -> Env`.
- `Clock`: `now() -> Instant`, `sleep(Duration)`. `Instant` has `nanos: u64`;
  `Duration` has `nanos: u64`.
- `Rng`: `next_u64() -> u64`, `fill(bytes: inout [u8])`.
- `Args`: `values() -> [Text]` (program arguments, excluding argv[0]).
- `Stdin`: `read_line() -> Result[Text, IoError]`,
  `read_all() -> Result[Bytes, IoError]`.
- `Spawn`: `scope(|s| ...)`, `task(|| ...)`, `limited(n) -> Spawn`;
  `Scope.task(|| ...) -> Task[T]`; `Task[T].join() -> Result[T, TaskError]`,
  `Task[T].cancel()`.
- `Gpu`: `available() -> bool`, `scope(memory_bytes) -> Result[Gpu, GpuError]`.
  `std.gpu` wrappers fall back to deterministic CPU behavior when the runtime
  provides an unavailable handle.

Use `std.*` wrappers when convenient: `std.fs`, `std.net`, `std.http`,
`std.proc`, `std.env`, `std.args`, `std.time`, `std.random`, `std.sys`,
`std.log`, `std.gpu` (see [`STDLIB.md`](STDLIB.md)).

## 3. Attenuation

Attenuation narrows authority; it never widens it. The original handle remains
unchanged.

| Capability | Attenuation | Restriction |
|---|---|---|
| `Fs` | `fs.scope("config/") -> Result[Fs, IoError]` | Subtree only |
| `Net` | `net.scope("api.example.com", 443) -> Result[Net, NetError]` | Destination host/port |
| `Env` | `env.scope(["APP_", "LOG_"]) -> Env` | Visible keys/prefixes |
| `Proc` | `proc.scope(["git", "rg"]) -> Proc` | Allowed executables |
| `Spawn` | `spawn.limited(4) -> Spawn` | Maximum concurrency |
| `Gpu` | `gpu.scope(memory_bytes) -> Result[Gpu, GpuError]` | Device-memory budget |

Compose scopes from narrow to narrower. Revocation is not in v0.1; use
short-lived scoped handles. Do not store a broad `Caps` in a library type.

## 4. Testing with fakes

Tests do not receive ambient authority; they construct explicit fake handles.
Fakes may only be constructed inside `test` blocks (`E0507`):

```cerulean
module testable_caps;

fn read(fs: Fs, path: Text) -> Result[Text, IoError] {
    return fs.read_text(path);
}

test "missing file is an error" {
    let fs = FakeFs.new();
    assert(read(fs, "missing.toml").is_err());
}

test "write then read uses the fake filesystem" {
    var fs = FakeFs.new();
    let written = fs.write_text("config.txt", "port=8080");
    assert(written.is_ok());
    assert(fs.exists("config.txt"));
    let content = match (read(fs, "config.txt")) {
        Ok(text) => text,
        Err(_) => "",
    };
    assert(content == "port=8080");
}

fn main(_caps: Caps) {}
```

Available fakes: `FakeFs`, `FakeClock`, `FakeRng` (also `FakeRng._seeded(seed)`),
`FakeEnv`, `FakeArgs`, `FakeNet`, `FakeProc`, `FakeStdin`, `FakeGpu`.
`FakeFs` supports `read_text`, `write_text`, `append_text`, `open`, `scope`,
and `exists`. **B0 runtime note:** `FakeFs.new().with_file(path, data)` is
type-checked but currently raises runtime error `R0007` in the test harness;
seed the fake with `var fs = FakeFs.new(); fs.write_text(...)` instead.
`FakeClock` supports `now`/`sleep`/`advance`; `FakeRng` supports
`next_u64`/`fill`. The other fakes provide basic/empty or error-returning
behavior (`FakeNet.connect` returns a typed error, `FakeProc.run` returns a
typed error, `FakeArgs.values()` is empty, `FakeStdin` reads empty,
`FakeGpu.available()` is false). If you need richer scripted behavior, wrap
the fake or write test helpers around pure functions.

Tests are deterministic by default when using fakes; property tests record a
seed and can be reproduced with `ceru test --seed N`.

## 5. Policy, audit, and sandboxing

- `ceru check path --deny net,env` fails with `E0502` if a denied capability is
  reachable from checked code. `ceru verify ... --deny ...` and
  `ceru caps path --deny ...` accept the same list.
- `ceru caps path --json` prints per-public-function capability rows:
  `{"symbol": "mod.fn", "capabilities": ["Fs"], "broad_authority": false}`.
  `main(caps: Caps)` typically has `broad_authority: true`.
- `ceru audit path --json` returns `unsafe`, `foreign`, `asm`, `capabilities`,
  and `policy` inventories; `--least-authority` checks public functions for
  narrower authority.
- `ceru run path --sandbox` applies a static check-time deny list:
  `fs,net,proc,env,clock,rng,spawn,args,stdin,gpu,foreign,unsafe`. This is a
  static policy gate in B0, not an OS-level sandbox or WASM import allowlist;
  do not treat it as isolation for native foreign code.
- A manifest `[policy]` section (`deny = ["net", "proc"]`,
  `require_least_authority = true`) is enforced by `check`/`verify`/`audit`.
- Native foreign modules and `unsafe` are trust boundaries outside static
  capability analysis; they must be declared, audited, and wrapped carefully.

## 6. Authority rules for reviewers

1. Does the function signature take only the capabilities it uses? Avoid
   passing `Caps` when `Fs`/`Net`/`Args` suffices.
2. Are scopes as narrow as possible and applied at the boundary?
3. Are tests faking capabilities instead of touching the real world?
4. Did an edit add a capability, `unsafe`, or `foreign` without justification?
   `ceru impact` and `ceru audit` expose these changes.
5. Does policy deny the capability on every build path (`--deny`, manifest
   policy, CI)?
6. Is any safe wrapper returning raw error codes/sentinels instead of a typed
   `Result`? Convert at the boundary.

The normative capability model and authority theorem are in
[`spec/08-capabilities.md`](../../spec/08-capabilities.md).
