# Cerulean reference implementation

> This is the retained **first-generation Python compiler**. It is not the
> product compiler: `./ceru` executes the self-hosted compiler under
> `bootstrap/`. The Python implementation is kept as the historical reference,
> optional stage-0 seed, and differential parity oracle.

This directory contains the v0.1 reference implementation of Cerulean: a
complete lexer, parser, canonical formatter, name resolver, type checker,
ownership/borrow checker, capability checker, contract checker, test/property
runner, SMT-style contract prover, manifest/lockfile resolver, reference
interpreter, source standard library, and native LLVM IR/C/WASM backends with
C/C++ foreign-block execution.

It is a **bring-up implementation**, not a claim of full conformance. It is
written in Python 3 with no third-party runtime dependencies. The front end
implements the normative grammar and emits the normative diagnostics JSON.
Execution uses the typed AST interpreter by default. `ceru build` lowers the
checked AST to LLVM IR, assembles it with `llc`, and links a checked-in C
runtime; the portable C backend remains available with `--backend c`, and the
WASM backend with `--backend wasm`. Packages resolve through `cerulean.toml`
and a deterministic `cerulean.lock`.

## Running

From the repository root:

```bash
./ceru check examples
./ceru fmt --check examples
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru
./ceru verify examples
./ceru build examples/hello.ceru --out build/hello
./ceru build examples/hello.ceru --emit llvm --out build/hello.ll
./ceru run examples/hello.ceru --native
./ceru build examples/gui_studio --out build/gui-studio
./ceru build examples/gui_studio --out build/gui-studio --backend c
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
./ceru build examples/vlc_cerulean --out build/vlc_cerulean --backend c
```

The launcher adds `compiler/` to `sys.path`; no installation step is needed.
Python 3.10+ is required (the development environment uses 3.14).

## Layout

```text
compiler/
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
    runtime/        C runtime and LLVM handle ABI used by generated executables
    driver.py       shared analyze/verify report construction
    cli.py          `ceru` command line and JSON-RPC agent subset
  tests/            unittest suite and schema validation
```

## Commands

| Command | Status |
|---|---|
| `ceru check [paths] [--json]` | implemented |
| `ceru fmt [paths] [--check]` | implemented |
| `ceru run <file> [--native]` | interpreter by default; `--native` builds and runs the LLVM-backend executable; C/C++ foreign blocks compile with the host compiler |
| `ceru test [paths] [--json] [--filter] [--seed]` | implemented |
| `ceru verify [paths] [--json] [--certificate FILE]` | implemented; one report conforming to `cerulean.verify.v1` |
| self-hosted `fmt` / `verify` | whitespace formatter for files/directories and multi-path `cerulean.verify.v1` JSON reports; full-layout formatting and certificates remain reference features |
| self-hosted `--backend llvm` / `--emit llvm` | textual LLVM IR emitted by the Cerulean compiler, assembled by `llc` and linked with the runtime; default for self-hosted `build`/`run`; C/C++ foreign objects linked; inline asm and non-C/C++ ABIs rejected with catalogued codes |
| `ceru fix [--dry-run] [--safe] [--all]` | implemented for structured fixes emitted by the checker |
| `ceru explain CODE [--json]` | implemented from the normative catalog |
| `ceru caps [--json]` | implemented |
| `ceru context --for SYMBOL [--budget N]` | implemented |
| `ceru impact --since REV` | conservative module/caller/test impact set |
| `ceru audit [--json]` | implemented inventory |
| `ceru build [--out FILE] [--emit exe\|c\|llvm\|wasm\|ir] [--backend llvm\|c\|wasm] [--repro]` | LLVM IR backend by default; `--backend c` selects portable C; `--backend wasm` emits a WebAssembly module; `--emit llvm/c/wasm/ir` writes the selected artifact |
| `ceru run <file> --backend wasm` | builds and executes the WASM module with Node.js |
| `ceru prove [paths] [--json]` | proves supported linear contract clauses or reports a structured counterexample/unknown |
| `ceru lock [path]`, `ceru vendor`, `ceru add`, `ceru remove`, `ceru update` | manifest/lockfile resolution and local dependency management |
| `ceru checkpoint` / `ceru restore` | implemented over `.ceru/checkpoints` |
| `ceru agent` | JSON-RPC subset: check, verify, context, type_at, borrow_state, valid_next, capabilities, explain, fix, impact |
| `ceru doctor` | toolchain/status report |
| `ceru identity [paths] [--for SYMBOL] [--all] [--json]` | reference-tooling command: `program_hash`, `artifact_hash`, and per-symbol semantic hashes (`cerulean.identity.v1`) |
| `ceru slice [paths] --for SYMBOL [--budget N] [--tests] [--out DIR] [--require-complete] [--json]` | reference-tooling command: a semantic slice that is recompiled standalone and certified (`cerulean.slice.v1`) |
| `ceru patch --patch FILE [paths] [--apply] [--certificate FILE] [--seed N] [--json]` | reference-tooling command: stale-base/authority/trust/obligation gated patch application with a change certificate (`cerulean.patch.v1`) |
| `ceru attest [paths] [--out FILE] [--verify FILE] [--seed N] [--json]` | reference-tooling command: deterministic whole-program attestation and recheck (`cerulean.attest.v1`) |

`ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest` are
**reference-tooling commands, not part of the self-hosted subset**. They are not
in the launcher's `CORE_COMMANDS` and are not methods of the self-hosted
`ceru agent` loop; `./ceru` falls back to this Python implementation for them.
Their documents are normative in
[`spec/18-agent-trust.md`](../spec/18-agent-trust.md).

`ceru verify` performs format, parse, name, type, ownership, capability,
contract, test, and policy checks. `ceru run` and `ceru test` run the same
front-end checks before executing anything. `ceru run --native` builds the
LLVM backend executable and runs it.

## Supported subset and deviations

The implementation is scoped to a working vertical slice. It declares the
following observed support, not full conformance:

| Level | Status |
|---|---|
| 0 — lexical/parser/formatter | Substantially implemented on all specification examples and the test suite. Comments are preserved by position rather than attached to a lossless CST; formatter line-width wrapping is not complete. |
| 1 — names/types | Implemented subset: modules/imports/visibility, nominal structs/enums/interfaces, generics with bounds, local inference, exhaustive matching, `Option`/`Result`, `unknown` narrowing and checked casts. |
| 2 — ownership | Implemented subset: places, moves, `inout`/`take`, `&place` views with last-use extents, definite initialization, borrow conflicts, no returned/stored views. `Drop` execution and full field-granular move tracking are not implemented. |
| 3 — contracts/capabilities | Implemented subset: `requires`/`ensures`/`invariant` runtime checks, `old`/`result`/`implies`, property tests with deterministic generation and shrinking, `@no_alloc`/`@no_panic`/`@pure` call-graph analyses, capability values and policy denial. `ceru prove` covers straight-line linear arithmetic; unsupported clauses return `unknown`; attenuation widening is not statically checked. |
| 4 — FFI/assembly | Partial: C and C++ blocks compile and run through the C ABI; Rust and assembly execution are unavailable in this environment; inline asm is checked but not executed; ABI layout cross-checks are not implemented. |
| 5 — build/determinism | Partial: LLVM IR/C/WASM generation, deterministic generated artifacts, source/artifact/runtime hashes, manifests, manifest/lockfile dependency graphs, and reproducible `build --repro` comparisons. The WASM backend supports the checked core subset; the manifest resolver is local/content-addressed with no registry fetching or incremental cache. |
| 6 — agent protocol | Partial: diagnostics/verify schema-shaped JSON, context, explain, fix, impact, checkpoints, the proof-carrying trust commands, and a JSON-RPC subset. No LSP or MCP wrapper; `valid_next` is heuristic; the trust commands are reference-only and are not in the self-hosted agent loop. |
| 7 — ecosystem/media | Partial: pure source-first stdlib, ten-language process interop tests, pure software media model, and checked-in pure Cerulean GUI/media applications. External-language toolchains are host prerequisites for the interop tests. |

Other known deviations:

- Function return types may be omitted for unit functions, matching the
  examples rather than the strict `-> type` production.
- `@derive` does not generate `.clone()`/`Debug` method code; structural
  equality and `Copy` eligibility are recognized.
- `Drop` and resource cleanup are checked statically but not executed by the
  interpreter.
- `cerulean.lock` pins `package_hash` of the root package, which covers the
  project's own sources, so any source edit makes the lock stale until
  `ceru lock` runs. `ceru patch` therefore stages a patched manifest project
  without validating root-package lockfile freshness; its change certificate
  makes no claim about lockfile freshness.
- Native task scopes use pthread workers and join before the scope returns;
  the interpreter remains sequential. Cancellation is cooperative and no
  detach API is exposed. Data-race checking remains based on the explicit
  `Send`/`Sync` tables.
- The interpreter runtime provides real `Fs`, `Net`, `Clock`, `Rng`, `Env`,
  `Args`, and `Stdin` capability handles; `Proc` returns an explicit error.
  Tests receive fake handles constructed by test code.
- The native runtime implements `Fs`, `Net`, `Args`, `Clock`, `Rng`, `Env`,
  `Stdin`, and `Proc`. TCP connect/listen/read/write and HTTP fetch are
  exercised by `test_stdlib.py`. Fake capabilities remain interpreter-only.
- `ceru build` produces an executable for the core language, interfaces with
  runtime dispatch, closures, structured task scopes, collections, and C/C++
  foreign modules. The LLVM and C backends use the same dynamic runtime
  representation; native task scopes use pthread workers and join before the
  scope returns. The interpreter executes the same scopes sequentially.
  `ceru run` still defaults to the interpreter;
  use `ceru run --native` to exercise the generated executable.
- The source standard library lives under `stdlib/src/std/`. It includes core
  utilities, pure math, text, collections, sorting, encoding, paths, IO/FS,
  time, randomness, environment/args, processes, JSON, logging, testing,
  interop, a pure software media model, and a pure software GUI canvas/PNG
  writer. The standard library and product examples are pure Cerulean without
  foreign bindings or external runtime dependencies.

## Self-hosting bootstrap

When `build/selfhost/ceru-self` is installed, `./ceru` routes core `check`,
`build`, `run`, `test`, `fmt`, `verify`, and `agent` commands to this compiler
for supported paths and falls back to Python for unsupported commands or flags.
`bootstrap/` contains the compiler written
in Cerulean: lexer,
recursive-descent/Pratt parser, name/arity/mutability/basic-type checker,
module and directory loader, C emitter over the checked-in dynamic runtime,
closures, C/C++ FFI, link discovery, and native run/test harnesses. It
compiles its own sources plus `std.collections`, `std.path`, `std.text`, `std.json`, and the compiler's `fmt` module,
builds the pure Cerulean software GUI/media applications and the supported examples, and serves
the JSON-RPC `check` method over `agent`.

```bash
bootstrap/bootstrap.sh
```

The script builds stage 0 with this Python implementation, builds stage 1 with
itself, builds stage 2 from the same sources, verifies `stage1.c` and
`stage2.c` are byte-identical, runs the feature fixture with stage 2, and
asserts the negative checker fixtures fail with catalogued codes. The compiler
also builds the examples tree, GUI studio, VLC-style player, benchmark kernel,
and native test/property harnesses. Level 8 is a self-hosting profile, not
full conformance; the supported subset and unchecked semantic areas are in
[`../bootstrap/README.md`](../bootstrap/README.md) and
[`../spec/17-self-hosting.md`](../spec/17-self-hosting.md).

The runtime's checked-cast and byte-buffer growth paths were corrected as part
of bootstrapping: 64-bit signed casts no longer overflow the fit check, and
`Bytes.push` grows geometrically instead of reallocating per byte.

## Tests

```bash
python3 -m unittest discover -s compiler/tests -v
./ceru build --release benchmark/kernels/cerulean/all.ceru --out build/bench/cerulean-bench
python3 benchmark/run_benchmarks.py --quick
python3 benchmark/native/run_native_benchmarks.py --validate-only
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only
```

`--release` is an explicit LLVM profile that wraps `+`, `-`, and `*`; bounds,
division, shifts, and memory safety remain checked. The default build is fully
checked. The suite includes ten-language process interop and the VLC-style media
application on both native backends.

The suite covers lexer/parser spans, raw blocks, formatter idempotence and
comment preservation, module/import cycles, visibility, type inference,
self-hosted bootstrap fixpoint, C/C++ FFI and native app builds, checker
fixtures, checked-cast/byte-growth runtime regressions,
ownership and borrow diagnostics, contract/capability checks, interpreter
execution, property shrinking, C and C++ FFI, LLVM and C native executable build/run,
CLI JSON, diagnostics/verify schema validation, fixing, context, caps, audit,
build determinism, LLVM IR/native execution and differential C/LLVM output,
standard-library behavior, ten-language process interop, VLC media
playback/screenshot tests, software GUI build/self-test, agent RPC, and
checkpoint/restore. The historical GTK GUI skip remains when GTK4 is
unavailable; the standard library itself has no host library prerequisites.

`jsonschema` and `referencing` are used by tests when available; they are not
runtime dependencies. Benchmarks live under [`../benchmark/`](../benchmark/):
`native/` is the Cerulean-only comprehensive suite, `comparative/` is the
major-language comparison, `compiler/` measures the self-hosted compiler, and
the legacy C/C++/Rust suite remains the reference-LLVM runtime experiment. All
runners validate every kernel checksum before timing.

The self-hosted C backend is currently about 28–34x slower than Rust, C++, C,
and Go on the comparative geometric mean, while the reference LLVM pipeline is
near the C/Rust point estimate. The bootstrap result is a runtime gap, not a
native-performance claim.

## Standard library and native backends

`stdlib/src/std/` is loaded on demand when a source imports `std.*`. The
standard library is pure Cerulean: `std.math`, `std.gui`, and `std.media`
contain no foreign blocks, inline C, or linker libraries. Native foreign
modules declare includes and link names in their `foreign` block. The
LLVM backend emits one textual module, assembles it with `llc`
(`-relocation-model=pic`), compiles the runtime and foreign C/C++ units with
the host toolchain, and links the final executable. `--emit llvm` exposes the
module for inspection and tooling.
