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
| ownership/borrow checking | partial | moves, definite init, borrow conflicts through last use, returned views, `inout`/`take`; no field-granular or stored-view analysis |
| capability/policy checking | **missing** | no capability flow or policy analysis |
| `requires`/`ensures`/`old`/`result` runtime checks | implemented | contract tests and examples pass |
| contract proving (`ceru prove`) | **missing** | no self-hosted linear prover |
| interfaces/`impl` dispatch | implemented | runtime method registry; conformance not statically checked |
| closures | implemented | captured environments; native tests |
| async/await | **missing** | parsed then rejected |
| C/C++ foreign modules | implemented | includes, code, links, pkg-config, wrappers |
| foreign Rust/assembly, inline asm | **missing** | `E0809` |
| C backend | implemented | dynamic `CrValue` runtime |
| LLVM backend / release profile | **missing** | C backend is ~12× slower on runtime kernels after inline numeric fast paths |
| WASM backend | **missing** | no self-hosted WASM emitter |
| deterministic C fixpoint | implemented | `stage1.c == stage2.c` |
| `check --json` | implemented subset | schema-valid; spans use zero byte offsets |
| `build`, `run`, `test` | implemented | native C backend |
| `./ceru` routing | partial | core commands use the installed self-hosted binary; other commands/flags fall back to Python |
| `verify` | **missing** | needs formatter and verify report |
| `fmt` | **missing** | no self-hosted canonical formatter |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact` | **missing** | Python-only today |
| manifest/lockfile/vendor | **missing** | directory scanning only |
| agent JSON-RPC, checkpoints | partial | self-hosted `agent` supports `check`; other methods and checkpoints are Python-only |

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
   *Current:* core `check/build/run/test` do this when installed; the remaining
   commands still fall back to Python.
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
