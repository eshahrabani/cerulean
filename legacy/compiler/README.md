# Cerulean first-generation (Python) compiler

> This is the retained **first-generation Python compiler**. It is not the
> product compiler: `./ceru` executes the self-hosted compiler under
> `bootstrap/`. The Python implementation is kept as the historical reference,
> optional stage-0 seed, and differential parity oracle.

This directory contains the original v0.1 reference implementation of Cerulean:
a lexer, parser, canonical formatter, name resolver, type checker,
ownership/borrow checker, capability checker, contract checker, test/property
runner, linear contract prover, manifest/lockfile resolver, typed-AST
interpreter, and LLVM IR/C/WASM backends with C/C++ foreign-block execution. It
also implements the proof-carrying `identity`/`slice`/`patch`/`attest` commands
and its original JSON-RPC `agent` subset. The self-hosted compiler owns the
product implementations of WASM, manifests, and the full `agent` method set
(including `checkpoint`/`restore`); the legacy `agent` exposes the earlier
10-method subset.

It is a bring-up implementation, not a claim of full conformance. It is written
in Python 3 (3.10+) with no third-party runtime dependencies. Execution uses the
typed-AST interpreter by default; `build` lowers the checked AST to LLVM IR by
default (assembled with `llc`, linked over the checked-in C runtime), with the
portable C backend (`--backend c`) and checked WASM core subset (`--backend
wasm`) available too. Packages resolve through `cerulean.toml` and a
deterministic `cerulean.lock`.

The newest normative intrinsic/ABI/numeric profile rules in
[`../../spec/10-foreign-and-asm.md`](../../spec/10-foreign-and-asm.md) and
[`../../spec/appendix-d-abi-and-runtime.md`](../../spec/appendix-d-abi-and-runtime.md)
are specification targets enforced by the self-hosted compiler but not by this
compiler (for example `E0217`, `E0613`, `E0810`, the declared intrinsic
registry, and absolute/path-like `link` rejection).

## Running

From the repository root:

```bash
python3 legacy/ceru check examples
python3 legacy/ceru fmt --check examples
python3 legacy/ceru run examples/hello.ceru
python3 legacy/ceru run examples/hello.ceru --native
python3 legacy/ceru test examples/contracts.ceru
python3 legacy/ceru verify examples
python3 legacy/ceru build examples/hello.ceru --out build/hello
python3 legacy/ceru build examples/hello.ceru --emit llvm --out build/hello.ll
python3 legacy/ceru build examples/gui_studio --out build/gui-studio --backend c
python3 legacy/ceru build examples/vlc_cerulean --out build/vlc_cerulean --backend c
python3 legacy/ceru lock tests/fixtures/manifest/app
```

`legacy/ceru` adds `legacy/compiler/` to `sys.path`; no installation step is
needed. Python 3.10+ is required. Legacy native builds need a host C compiler
and, for LLVM output, `llc`; C++ foreign execution also needs `g++`; the WASM
runner uses Node.js.

## Layout

```text
legacy/compiler/
  ceru/
    source.py       UTF-8 sources and byte spans
    diag.py         diagnostics, fixes, schema-shaped JSON
    lexer.py        tokens, comments, raw `code LANG ... end LANG` blocks
    ast.py          declaration/statement/expression/pattern/type nodes
    parser.py       recursive descent + Pratt parser and local recovery
    format.py       deterministic comment-preserving formatter
    program.py      module loading, path validation, imports, cfg gating
    builtins.py     prelude types, capability interfaces, builtin methods
    types.py        canonical type representation and cast rules
    model.py        resolved program model
    check.py        names, types, ownership, contracts, capabilities
    interp.py       typed-AST interpreter, contracts, tests, properties
    ffi.py          C/C++/asm shared-object FFI through ctypes
    llvmbackend.py  checked AST -> textual LLVM IR -> llc object -> native link
    cbackend.py     portable C code generation and executable build driver
    wasmbackend.py  checked AST subset -> WebAssembly binary + host ABI
    manifest.py     manifest/lockfile resolution and package hashes
    prover.py       linear-arithmetic contract prover (proved/counterexample/unknown)
    pkgconfig.py    native foreign-library include/link flag discovery
    trust.py / attest.py / slice.py / patch.py   proof-carrying change protocol
    driver.py       shared analyze/verify report construction
    cli.py          `ceru` command line and JSON-RPC agent subset
  tests/            unittest suite and schema validation
../../runtime/      shared C runtime, LLVM shim, freestanding runtime (repo root)
```

## Commands

All commands are invoked through `python3 legacy/ceru`, not `./ceru`.

| Command | Status |
|---|---|
| `check [paths] [--json]` | implemented |
| `fmt [paths] [--check] [--json]` | implemented |
| `run <file> [--native] [--backend llvm\|c\|wasm]` | interpreter by default; `--native` builds and runs the selected native backend |
| `test [paths] [--json] [--filter] [--seed]` | implemented |
| `verify [paths] [--json] [--certificate FILE]` | implemented; one report conforming to `cerulean.verify.v1` |
| `build [--out FILE] [--emit exe\|native\|c\|llvm\|wasm\|ir] [--backend llvm\|c\|wasm] [--release] [--repro]` | LLVM IR by default; C and WASM backends available; `--release` wraps arithmetic in optimized native builds |
| `prove [paths] [--json]` | proves supported linear contract clauses or reports a structured counterexample/unknown |
| `lock`, `vendor`, `add`, `remove`, `update` | manifest/lockfile resolution and local dependency management |
| `fix`, `explain`, `caps`, `context`, `impact`, `audit`, `doctor` | implemented |
| `checkpoint` / `restore` | implemented over `.ceru/checkpoints` |
| `identity`, `slice`, `patch`, `attest` | proof-carrying change protocol (`spec/18-agent-trust.md`); also implemented self-hosted |
| `agent` | JSON-RPC subset over stdio, including `check`, `verify`, `context`, `type_at`, `borrow_state`, `valid_next`, `capabilities`, `explain`, `fix`, and `impact` |

`verify` performs format, parse, name, type, ownership, capability, contract,
test, and policy checks. `run` and `test` run the same front-end checks before
executing anything.

## Supported subset and deviations

The legacy implementation is scoped to a working vertical slice. It declares
the following observed support, not full conformance:

| Level | Status |
|---|---|
| 0 — lexical/parser/formatter | Substantially implemented on all specification examples and the test suite. Comments are preserved by position rather than attached to a lossless CST; formatter line-width wrapping is not complete. |
| 1 — names/types | Implemented subset: modules/imports/visibility, nominal structs/enums/interfaces, generics with bounds, local inference, exhaustive matching, `Option`/`Result`, `unknown` narrowing and checked casts. |
| 2 — ownership | Implemented subset: places, moves, `inout`/`take`, `&place` views with last-use extents, definite initialization, borrow conflicts, no returned/stored views. `Drop` execution and full field-granular move tracking are not implemented. |
| 3 — contracts/capabilities | Implemented subset: `requires`/`ensures`/`invariant` runtime checks, `old`/`result`/`implies`, property tests with deterministic generation and shrinking, `@no_alloc`/`@no_panic`/`@pure` call-graph analyses, capability values and policy denial. `prove` covers straight-line linear arithmetic; unsupported clauses return `unknown`; attenuation widening is not statically checked. |
| 4 — FFI/assembly | Partial: C and C++ blocks compile and run through the C ABI; Rust and assembly execution are not implemented by this compiler; inline asm is checked but not executed; ABI layout cross-checks are not implemented. |
| 5 — build/determinism | Partial: LLVM IR/C/WASM generation, deterministic generated artifacts, source/artifact/runtime hashes, manifests, manifest/lockfile dependency graphs, and reproducible `build --repro` comparisons. WASM supports the checked core subset; manifest resolution is local/content-addressed with no registry fetching or incremental cache. |
| 6 — agent protocol | Partial: diagnostics/verify schema-shaped JSON, context, explain, fix, impact, checkpoints, proof-carrying trust commands, and a JSON-RPC subset. No LSP or MCP wrapper; `valid_next` is heuristic and `borrow_state` reports that position queries are not exposed. |
| 7 — ecosystem/media | Partial: pure source-first stdlib, ten-language process interop tests, pure software media/header model, and checked-in pure Cerulean GUI/media applications. Full media decoding and external-language toolchains are host prerequisites/targets. |

Other known deviations:

- Function return types may be omitted for unit functions, matching the
  examples rather than the strict `-> type` production.
- `@derive` does not generate `.clone()`/`Debug` method code; structural
  equality and `Copy` eligibility are recognized.
- `Drop` and resource cleanup are checked statically but not executed by the
  interpreter.
- `cerulean.lock` pins `package_hash` of the root package, which covers the
  project's own sources, so any source edit makes the lock stale until
  `lock` runs. `patch` therefore stages a patched manifest project without
  validating root-package lockfile freshness; its change certificate makes no
  claim about lockfile freshness.
- Native task scopes use pthread workers and join before the scope returns; the
  interpreter remains sequential. Cancellation is cooperative and no detach API
  is exposed. Data-race checking remains based on the explicit `Send`/`Sync`
  tables.
- The interpreter runtime provides real `Fs`, `Net`, `Clock`, `Rng`, `Env`,
  `Args`, and `Stdin` capability handles; `Proc` returns an explicit error.
  Tests receive fake handles constructed by test code.
- The legacy native runtime implements `Fs`, `Net`, `Args`, `Clock`, `Rng`,
  `Env`, `Stdin`, and `Proc`. TCP connect/listen/read/write and HTTP fetch are
  exercised by `test_stdlib.py`. Fake capabilities remain interpreter-only.
- `run` defaults to the interpreter; use `run --native` to exercise a generated
  executable. The LLVM and C backends share the dynamic runtime representation;
  `build --release` wraps `+`, `-`, and `*` while bounds, division, shifts, and
  memory safety remain checked.
- The shared source standard library lives under `stdlib/src/std/`. It is all
  Cerulean source with no inline C/C++/Rust/asm, linker libraries, or external
  runtime dependencies; `std.raw` and `std.platform` declare registry-backed
  `foreign "intrinsic"` blocks behind unsafe wrappers. See
  [`../../stdlib/README.md`](../../stdlib/README.md).
- The newest normative intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`,
  declared intrinsic registry, path-like `link` rejection) are not enforced by
  this compiler; they are enforced by the self-hosted compiler.

## Self-hosting

The self-hosted compiler lives in [`../../bootstrap/`](../../bootstrap/); see
its [`../../bootstrap/fixpoint.md`](../../bootstrap/fixpoint.md) for canonical
measurements. When no self-hosted seed exists, `bootstrap/bootstrap.sh` may
build its stage 0 with this Python compiler (`--backend c`); otherwise it uses
the checked-in self-hosted seed. The legacy suite also retains
`test_bootstrap.py`, which exercises the historical C-backend bootstrap profile
and negative fixtures.
See [`../../bootstrap/README.md`](../../bootstrap/README.md) and
[`../../spec/17-self-hosting.md`](../../spec/17-self-hosting.md).

## Tests

```bash
python3 -m unittest discover -s legacy/compiler/tests -v
python3 benchmark/run_benchmarks.py --quick \
  --output build/bench/quick.json --markdown build/bench/quick.md
python3 benchmark/native/run_native_benchmarks.py --validate-only \
  --output build/bench/native-validate.json --markdown build/bench/native-validate.md
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only \
  --output build/bench/comparative-validate.json --markdown build/bench/comparative-validate.md
```

Bootstrap tests can be skipped with `CERULEAN_SKIP_BOOTSTRAP=1`. The 23 test
modules cover lexer/parser spans, raw blocks, formatter idempotence and comment
preservation, module/import cycles, visibility, type inference, bootstrap
profiles, C/C++ FFI and native app builds, checker fixtures, checked-cast and
byte-growth runtime regressions, ownership and borrow diagnostics,
contract/capability checks, interpreter execution, property shrinking, LLVM/C
native executable build/run, WASM checks, CLI JSON, schema validation, fixing,
context, caps, audit, build determinism, differential C/LLVM output,
standard-library behavior, ten-language process interop, media/GUI self-tests,
agent RPC, and trust tooling. Historical GTK4 checks skip when GTK4 development
files are absent; the standard library and examples themselves have no host
library prerequisites.

`jsonschema` and `referencing` are used by tests when available; they are not
runtime dependencies. Benchmark documentation and report provenance are in
[`../../docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md).
