# Quickstart: from zero to a verified Cerulean program

Cerulean is compiled by the self-hosted `ceru` binary in this repository.
After `bootstrap/bootstrap.sh`, `./ceru` is the product compiler. It implements
bootstrap profile **B0**: a large, practical subset of the v0.1 specification.
Write code against the behavior documented here (and verify with the compiler),
not against assumptions from C, Rust, or TypeScript.

## 1. Check the toolchain

```bash
./ceru --version        # ceru-self 0.1.0
./ceru doctor           # toolchain, backends, host compilers, intrinsics
./ceru check examples/hello.ceru --json
./ceru run examples/hello.ceru --out /tmp/hello
```

If `./ceru` is missing, build it once with `bootstrap/bootstrap.sh`. The
default backend on x86-64 Linux is the C-free machine backend; programs that
use unsupported forms fall back to the portable C backend (`cc` required). The
LLVM backend needs `llc`/`opt`; WASM execution needs Node.js.

**Working directory matters for `std.*` imports.** The compiler resolves
`stdlib/src/...` relative to its current directory. Run commands from the
Cerulean repository root, or invoke the compiler from elsewhere with
`--stdlib /path/to/cerulean/stdlib` (supported by `check`, `build`, `run`,
`test`, `verify`, and `emit`). The MCP server always runs the compiler with the
repository root as cwd.

## 2. Layout and module names

A single-file program can live anywhere, but its `module` declaration must
match the file name:

```cerulean
module main;

fn main(_caps: Caps) {
    print("hello, cerulean");
}
```

Save it as `main.ceru` (or under a project as `src/main.ceru`) and run:

```bash
./ceru fmt main.ceru
./ceru check main.ceru --json
./ceru run main.ceru --out /tmp/hello
```

A project directory uses `src/`:

```text
my_app/
├── cerulean.toml          # optional declarative manifest
└── src/
    ├── main.ceru          # module main;
    └── util/
        └── text.ceru      # module util.text;
```

Rules enforced by the compiler:

- One file = one module; no `mod` items, no multiple modules per file.
- `src/util/text.ceru` must contain `module util.text;` (`E0106` otherwise).
- `module` is a declaration, not a wrapper; it is the first item in the file
  (attributes may precede it).
- There are no top-level statements; everything lives in declarations.
- Imports bind modules, not symbols: `import std.text;` makes `text` available.
  `import util.text;` makes `text` available; if two imports share the last
  segment, use the full path at the use site (`util.text.join(...)`).
  No `use`, aliases, wildcard imports, symbol imports, or re-exports.
- Unused imports are errors (`E0107`). Imports must be acyclic (`E0104`).
- `pub` exposes functions, types, constants, and fields across modules. Private
  cross-module functions are rejected (`E0111`).

## 3. A multi-file program

<!-- project: quickstart-greeting -->
```cerulean
// file: src/greeting.ceru
module greeting;

pub fn format(name: Text) -> Text {
    return f"hello, {name}";
}
```

<!-- project: quickstart-greeting -->
```cerulean
// file: src/main.ceru
module main;

import greeting;

fn main(_caps: Caps) {
    print(greeting.format("cerulean"));
}
```

Check and run the entry file:

```bash
./ceru check my_app/src/main.ceru --json
./ceru run my_app/src/main.ceru --out /tmp/greeting
```

Imports resolve relative to the entry file's `src/` root first, then the
entry directory, then `stdlib/src/` for `std.*`. You can also pass a directory
to `ceru check my_app/src` (the compiler scans every `.ceru` file under it).

### Optional package manifest

A project may include a declarative `cerulean.toml` at its root:

```toml
[package]
name = "my_app"
version = "0.1.0"
edition = "2026"

[dependencies]
util = { path = "../util", version = "0.1.0", hash = "sha256:..." }

[policy]
deny = ["net", "proc"]
require_least_authority = true
```

- Dependencies are local path/vendor packages with content hashes; there is no
  network fetch or build script execution.
- `ceru lock <path>` resolves and writes `cerulean.lock`; `ceru update` refreshes
  it; `ceru add`/`ceru remove` mutate the manifest and lockfile; `ceru vendor`
  copies local dependencies into an offline `vendor/` tree.
- `[policy]` `deny` and `require_least_authority` participate in
  `check`/`verify`/`audit`. `[foreign.*]` sections declare FFI/ABI/runtime
  metadata (logical library names/SONAMEs only, never paths).
- Pass `--manifest FILE` to build/check/verify commands when the manifest is not
  discovered automatically. See [`spec/09-modules-and-builds.md`](../../spec/09-modules-and-builds.md).

## 4. A fallible, capability-using program

```cerulean
module read_file;

import std.args;

fn load(fs: Fs, path: Text) -> Result[Text, IoError] {
    return fs.read_text(path);
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let fs = try caps.fs.scope(".");
    let path = args.get(caps.args, 0) ?? "README.md";
    let content = try load(fs, path);
    print(f"read {content.byte_len()} bytes");
    return Ok(());
}
```

- `try expr` returns early with `Err(...)` if `expr` is `Err`; the enclosing
  function must return `Result[_, E]` with the same error type (or `dyn Error`
  at an entry boundary). Use `.map_err(MyError.Variant)` to convert errors.
- `caps.fs` is the file capability; `caps.fs.scope(".")` attenuates it to a
  subtree. `caps.args` holds command-line arguments (without argv[0]).
- `?` as a postfix is **not** error propagation; `T?` is `Option[T]` and
  `try` is prefix.

Run it with arguments:

```bash
./ceru build read_file.ceru --out /tmp/read_file
/tmp/read_file README.md
```

`ceru run` executes a compiled program without extra argv; use `build` plus
direct execution when you need to pass arguments. (The MCP `cerulean_run` tool
does this for you and accepts `args`.)

## 5. Command reference

| Command | Purpose | Paths |
|---|---|---|
| `ceru check <path> [--json]` | Parse, names, types, ownership, capabilities, contracts | One file or directory |
| `ceru fmt <paths...>` | Canonical format in place | Multiple allowed |
| `ceru fmt --check --json <paths...>` | Verify canonical formatting, `cerulean.fmt.v1` JSON | Multiple allowed |
| `ceru build <entry> --out FILE` | Check + codegen (default machine backend, with fallback) | One entry |
| `ceru run <entry> [--json] [--out FILE]` | Check + build + execute | One entry |
| `ceru test <path> [--json] [--seed N]` | Build and run `test`/`property` items; `cerulean.verify.v1` JSON with `tests` | One file or directory |
| `ceru verify <paths...> [--json]` | `fmt`, parse, names, types, ownership, capabilities, contracts, tests, policy | Multiple allowed; accepts many |
| `ceru fix [--dry-run] [--json] <path>` | Apply/list checker fixes | One path |
| `ceru explain [CODE] [--json]` | Explain one diagnostic code or list the catalog | — |
| `ceru doc <path> --agent --json` | Signatures, contracts, capabilities, doc comments | File/dir |
| `ceru context <path> --for mod.fn --format json [--budget N]` | Minimal context packet for a symbol (or `--task "text"`) | Entry |
| `ceru caps <path> --json` | Per-function capability graph | Entry |
| `ceru audit <path> --json` | Unsafe/foreign/asm/capability/policy inventory | Entry |
| `ceru impact --since REV --json <path>` | Changed symbols, callers, affected tests from git | Entry |
| `ceru prove <path> --json` | Prove straight-line linear contracts (`proved`/`counterexample`/`unknown`) | Entry |
| `ceru intrinsics --json [--target T]` | Declared intrinsic registry | — |
| `ceru doctor` | Toolchain/backend report | — |
| `ceru agent` | JSON-RPC 2.0 server over stdio (12 methods) | — |
| `ceru checkpoint` / `ceru restore` | Content-addressed verified snapshot and restore | Paths / id |
| `ceru identity` / `slice` / `patch` / `attest` | Proof-carrying change protocol (see `spec/18-agent-trust.md`) | Entry/paths |

Useful flags:

- `--backend machine|c|llvm|wasm` (default `machine`; unsupported foreign forms
  fall back to the C backend with host linking when possible).
- `--link-c` opts into the host C runtime (needed for `Proc` pipes, host
  threads/TLS, some foreign forms). `--runtime-profile host` does the same.
- `--sandbox` applies a static capability deny list
  (`fs,net,proc,env,clock,rng,spawn,args,stdin,gpu,foreign,unsafe`) plus any
  manifest policy. `--deny CAP[,CAP...]` denies explicit capabilities.
- `--seed N` fixes property-test sampling; `--max-errors N` caps diagnostics.
- `--manifest FILE`, `--target TRIPLE`, `--feature NAME`,
  `--least-authority`, `--fast-math`, `--release`, `--repro`.
- `--json` makes command output machine-readable; diagnostics use the
  `cerulean.diagnostics.v1` schema, verification uses `cerulean.verify.v1`.

**Path arity quirk (B0):** `check`, `run`, `test`, `fix`, `context`, `caps`,
`audit`, `doc`, and `impact` accept one entry path (directory entries scan
recursively). `verify` and `fmt` accept multiple paths. To check several files
in one batch, call `ceru verify` or use MCP `cerulean_check` with `paths`.

## 6. The repair loop (memorize this)

1. **Format first** (or after edits): `ceru fmt file.ceru`. Canonical formatting
   is required by `ceru verify`.
2. **Check** and read the **first root cause**:
   `ceru check file.ceru --json`. Each diagnostic has a stable code, severity,
   message, `primary` span (UTF-8 byte offsets plus line/column), optional
   `labels` with related spans, `fixes` (structured edits), and a `docs` URI.
   `--max-errors 1` gives just the first error; avoid chasing cascades.
3. **Explain unfamiliar codes**: `ceru explain E0301 --json`.
4. **Fix the root cause** in source, or inspect machine-applicable fixes with
   `ceru fix --dry-run --json file.ceru` and apply with `ceru fix file.ceru`
   (MCP `cerulean_fix` additionally handles structured parser fixes from
   `check --json`, including source strings).
5. **Re-check** until `"ok": true`.
6. **Test**: `ceru test file.ceru --json`.
7. **Verify**: `ceru verify file.ceru --json`. Verification is the only gate;
   `run` and `test` also run the checks first and refuse ill-typed safe code.

Example diagnostic (trimmed):

```json
{
  "schema": "cerulean.diagnostics.v1",
  "ok": false,
  "diagnostics": [
    {
      "code": "E0112",
      "severity": "error",
      "message": "unused local `x`",
      "primary": {
        "file": "src/main.ceru",
        "start": 45,
        "end": 46,
        "line": 4,
        "column": 9
      },
      "fixes": [
        {
          "title": "prefix with `_`",
          "confidence": 0.9,
          "semantics_preserving": true,
          "edits": [
            {
              "file": "src/main.ceru",
              "start": 45,
              "end": 45,
              "replacement": "_"
            }
          ]
        }
      ],
      "docs": "ceru://diagnostics/E0112"
    }
  ],
  "summary": { "errors": 1, "warnings": 0, "notes": 0 }
}
```

The fix's `start`/`end` are byte offsets into the UTF-8 file; the edit inserts
`_` before `x`, producing `let _x = 1;`.

## 7. Use the MCP server (recommended for agents)

```bash
python3 mcp/server.py            # stdio MCP server; configure your client per docs/ai/MCP.md
```

Typical loop from a client/model:

1. `cerulean_guide` topic `cheatsheet` (and a focused topic as needed).
2. `cerulean_stdlib` / `cerulean_search` to discover exact APIs.
3. `cerulean_check` on source or paths; `cerulean_explain` for codes;
   `cerulean_fix` to apply structured fixes.
4. `cerulean_format` (or `write: true` on paths).
5. `cerulean_test` and `cerulean_run` for behavior.
6. `cerulean_verify` for the final gate.

The MCP tools resolve relative paths against the workspace you configured
(default: server cwd), accept inline `source` snippets (the server adds
`module main;` if you omit it), and run the compiler with the repository root as
cwd so `std.*` imports always resolve.

## 8. Next

- Full syntax and B0 quirks: [`LANGUAGE.md`](LANGUAGE.md)
- Ownership and borrows: [`OWNERSHIP.md`](OWNERSHIP.md)
- Capabilities and fakes: [`CAPABILITIES.md`](CAPABILITIES.md)
- Contracts and tests: [`CONTRACTS.md`](CONTRACTS.md)
- Standard library: [`STDLIB.md`](STDLIB.md), [`STDLIB_API.md`](STDLIB_API.md)
- Complete programs: [`COOKBOOK.md`](COOKBOOK.md)
- Expert workflow and review checklist: [`WORKFLOW.md`](WORKFLOW.md)
- Diagnostics: [`DIAGNOSTICS.md`](DIAGNOSTICS.md)
- MCP setup and tool reference: [`MCP.md`](MCP.md)
