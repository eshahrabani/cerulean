# Self-hosted replacement matrix

This file tracks the concrete gap between the compiler written in Cerulean
(`bootstrap/src/main.ceru`) and the Python reference launcher. It is an
implementation plan, not a conformance claim. A box is checked only when the
self-hosted compiler performs the operation end to end, without invoking the
Python compiler for that operation.

## Compiler operations

| Operation | Self-hosted status | Evidence / gap |
|---|---|---|
| lex, parse, load modules | implemented | `bootstrap/src/lexer.ceru`, `parser.ceru`, `driver.ceru` |
| directory application entries | implemented | builds `examples/gui_studio`, `examples/vlc_cerulean` |
| name/arity/mutability/basic type checks | implemented subset | `check.ceru` |
| ownership/borrow checking | partial | moves, definite init, field-granular moves, stored-view storage/rebinding rejection, move-out-of-index rejection, borrow conflicts through last use, returned views, `inout`/`take`; view passing/storage/return rejection, no alias analysis |
| capability/policy checking | partial | direct `caps.<cap>` use plus call-graph propagation with `--deny`; no capability-type flow or least-authority analysis |
| attributes (`@pure`, `@no_alloc`, `@no_panic`, `@must_use`) | implemented | call-graph fixpoints; `@must_use` warnings promote to verify errors |
| `requires`/`ensures`/`old`/`result` runtime checks | implemented | contract tests and examples pass; impure calls, non-bool contracts, and `old` outside `ensures` are rejected |
| contract proving (`ceru prove`) | **missing** | no self-hosted linear prover |
| interfaces/`impl` dispatch | implemented | runtime method registry; missing/extra methods and arity/type/return compatibility are checked; bound names and bound method signatures are validated |
| closures | implemented | captured environments; native tests |
| async/await | **missing** | parsed then rejected |
| C/C++ foreign modules | implemented | includes, code, links, pkg-config, wrappers |
| foreign Rust/assembly, inline asm | **missing** | `E0809` |
| C backend | implemented | dynamic `CrValue` runtime |
| LLVM backend / release profile | partial | clang-backed C→LLVM IR pipeline for `--backend llvm`/`--emit llvm`; runtime dominance still fails with the dynamic runtime |
| WASM backend | **missing** | no self-hosted WASM emitter |
| deterministic C fixpoint | implemented | `stage1.c == stage2.c` |
| `check --json` | implemented subset | schema-valid; spans use zero byte offsets |
| `build`, `run`, `test` | implemented | native C backend |
| `./ceru` routing | partial | compiler core commands are self-host-only when installed; non-core tooling and unsupported `fmt`/`verify` paths fall back to Python |
| `verify` | partial | self-hosted report over check/tests and a whitespace format gate; no certificate or must-use promotion |
| `fmt` | partial | whitespace canonicalizer: trailing whitespace, leading tabs, two-space indentation, final newline; full layout remains Python-only |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact` | **missing** | Python-only today |
| manifest/lockfile/vendor | **missing** | directory scanning only |
| agent JSON-RPC, checkpoints | partial | self-hosted `agent` supports `check`, `verify`, `valid_next`, `capabilities`, and `context`; other methods and checkpoints are Python-only |

## Current release status

- Compiler core commands are self-host-only when installed; unsupported core
  flags are rejected rather than delegated to Python.
- The bootstrap fixpoint is 14 modules, 423 functions, and 1,384,138 generated
  C bytes; stage 1 and stage 2 are byte-identical.
- The self-hosted checker covers `@cfg` activity filtering, `is`-narrowing,
  private cross-module calls and missing
  returns in addition to ownership (including field-granular moves and
  stored-view rejection), capability policy, interface method compatibility,
  contract purity, all direct attribute checks, and `@must_use` promotion.
- The agent surface supports `check`, `verify`, `valid_next`, `capabilities`,
  and `context` over JSONL JSON-RPC.
- The full test suite is 163 tests; compiler benchmarks cover nine domains and
  publish schema-validated results.

Remaining before replacement: a self-hosted LLVM backend/runtime-dominance
result, generic-bound checking, and general interprocedural view-escape
analysis.

## Benchmarks

The runtime suite under `benchmark/` is complete and schema-validated. Running
it with the self-hosted C backend validates all nine checksums; the checked-in
`benchmark/results/selfhost-latest.*` report records the measured runtime gap.
The compiler suite under `benchmark/compiler/` measures check, emit, examples,
app builds, tests, runtime kernels, and fixpoint, with schema-validated results
under `benchmark/compiler/results/`.

A replacement release must publish both reports and must not replace the
LLVM-profile `benchmark/results/latest.*` numbers with the self-hosted C
backend numbers.

## Replacement acceptance criteria

The self-hosted compiler replaces the Python compiler only when all of the
following hold:

1. `./ceru` routes its supported commands to a compiler binary built from
   `bootstrap/src` and requires Python only as an explicit stage-0 seed.
   *Current:* `check/build/run/test/agent` use the installed binary
   unconditionally. `fmt`/`verify` use it for supported paths. Python remains
   the stage-0 seed, reference, and non-core tooling fallback.
2. `ceru check`, `ceru build`, `ceru run`, `ceru test`, `ceru fmt`, and
   `ceru verify` perform the documented contract without invoking Python.
3. The self-hosted checker enforces ownership, capability, contract, and
   interface rules, or the replacement is explicitly limited and declared.
4. The replacement supports the same source corpus: examples, stdlib, GUI,
   VLC, C/C++ FFI, and the runtime benchmark kernel.
5. `stage1.c == stage2.c`, all positive outputs match, and all negative
   diagnostics match catalogued codes.
6. The runtime-dominance report is either produced by the self-hosted backend
   with a passing ratio, or the release does not claim the reference compiler's
   runtime profile.
7. Compiler benchmark reports are reproducible, deterministic, and checked in.

## Falsification

The matrix is falsified by claiming a checked box whose command invokes Python,
by a self-hosted build that cannot reproduce its own C, by a benchmark report
whose checksums do not validate, or by publishing the self-hosted C-backend
runtime ratio as if it were the LLVM-profile result.
