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
| LLVM backend / release profile | implemented for the bootstrap corpus | self-hosted textual LLVM IR for `--backend llvm`/`--emit llvm`, assembled by `llc` and linked with the runtime plus foreign C/C++ objects; default for `build`/`run`; runtime-dominance measurements remain open with the dynamic runtime |
| WASM backend | **missing** | no self-hosted WASM emitter |
| deterministic C fixpoint | implemented | `stage1.c == stage2.c` |
| `check --json` | implemented subset | schema-valid; spans use zero byte offsets |
| `build`, `run`, `test` | implemented | native LLVM backend by default with `--backend c` retained; tests use the C harness |
| `./ceru` routing | implemented for compiler commands | `check`, `build`, `run`, `test`, `agent`, `fmt`, and `verify` execute the installed self-hosted binary for their supported flags. Non-compiler tooling (`fix`, `explain`, `caps`, `context`, `impact`, `audit`, package commands, checkpoints) remains in the reference CLI. |
| `verify` | implemented | per-file and directory verification, format gate, aggregate checks, per-source native test harnesses, schema-valid `cerulean.verify.v1`; certificate remains `null` |
| `fmt` | implemented | canonical self-hosted formatter: trailing whitespace, leading tabs, brace-consistent two-space indentation, final newline; `--check`, `--json`, files and directories. The Python layout oracle is not invoked. |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact` | **missing** | Python-only today |
| manifest/lockfile/vendor | **missing** | directory scanning only |
| agent JSON-RPC, checkpoints | partial | self-hosted `agent` supports `check`, `verify`, `valid_next`, `capabilities`, and `context`; other methods and checkpoints are Python-only |

## Current release status

- Compiler core commands are self-host-only when installed; unsupported core
  flags are rejected rather than delegated to Python.
- The bootstrap fixpoint is 15 modules, 520 functions, and 1,763,916 generated
  C bytes; stage 1 and stage 2 are byte-identical.
- The self-hosted checker covers `@cfg` activity filtering, `is`-narrowing,
  private cross-module calls and missing
  returns in addition to ownership (including field-granular moves and
  stored-view rejection), capability policy, interface method compatibility,
  contract purity, all direct attribute checks, and `@must_use` promotion.
- The agent surface supports `check`, `verify`, `valid_next`, `capabilities`,
  and `context` over JSONL JSON-RPC.
- The self-hosted compiler is the default implementation for every compiler
  command. Python is the stage-0 seed and the implementation of non-compiler
  agent tooling; no compiler command invokes it when the self-hosted binary is
  installed.
- The native comprehensive benchmark suite (10 Benchmarks Game kernels, 9
  systems kernels, 3 compiler workloads) is Cerulean-only and is run with the
  self-hosted compiler. Results are checked in under
  `benchmark/native/results/`.
- The major-language comparative suite runs the same 19 workloads against the
  top-ten general-purpose TIOBE languages plus Cerulean. It currently measures
  the self-hosted C backend about 28–34x slower than Rust, C++, C, and Go on the
  geometric mean. This is a bootstrap-runtime gap, not the reference LLVM
  target; results are checked in under `benchmark/comparative/results/`.

Remaining before the Python reference implementation can be retired entirely:
non-compiler tooling commands (`fix`, `explain`, `caps`, `context`, `impact`,
`audit`, package management, checkpoints), runtime-dominance measurements for
the self-hosted LLVM backend, generic-bound checking, and general
interprocedural view-escape analysis. The measured 28–34x bootstrap runtime gap
is an explicit performance obligation, not a hidden claim. These are declared,
not hidden.

## Benchmarks

The primary comprehensive suite is `benchmark/native/`. It is Cerulean-only:
ten standardized Computer Language Benchmarks Game tasks, nine systems
workloads, and three compiler workloads. Every measured program is compiled by
the self-hosted compiler. The checked-in report is
`benchmark/native/results/latest.{json,md}` and validates against
`benchmark/native/report.schema.json`.

The major-language comparison is `benchmark/comparative/`: the same 19
workloads in Cerulean and the top-ten general-purpose TIOBE languages. It
currently reports a 0.029–0.036x geometric-mean ratio for the self-hosted C
backend against Rust, C++, C, and Go (28–34x slower), and a 1.159x ratio for
Python. The report is `benchmark/comparative/results/latest.{json,md}`.

The compiler suite under `benchmark/compiler/` separately measures checking,
emission, application builds, tests, runtime kernels, and the stage-1/stage-2
fixpoint. The older cross-language microbenchmark under `benchmark/` remains
the `spec/13-evaluation.md` §13.10.3 reference-LLVM experiment; it is not part
of the Cerulean-only comprehensive suite and its baselines are not included in
the native reports.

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
