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
| C/C++ foreign modules | implemented | C ABI foreign libraries via raw ELF loader in machine backend; includes/code/pkg-config through retained C/LLVM backends |
| foreign Rust/assembly, inline asm | **missing** | `E0809` |
| C backend | implemented (retained fallback) | dynamic `CrValue` runtime; used for cross-platform/foreign forms outside the machine subset |
| LLVM backend / release profile | retained fallback | self-hosted textual LLVM IR for `--backend llvm`/`--emit llvm`, assembled by `llc` and linked with the runtime plus foreign C/C++ objects; machine backend is default on x86_64 Linux; runtime-dominance measurements remain open |
| WASM backend | **missing** | no self-hosted WASM emitter |
| deterministic C-free machine fixpoint | implemented | `stage1 == stage2 == stage3` byte-identical static x86-64 ELF binaries; no C source or C runtime |
| `check --json` | implemented | schema-valid; token/AST UTF-8 byte spans, lines, columns, and `E0112` fixes match the reference |
| `build`, `run`, `test` | implemented | C-free machine backend by default on x86_64 Linux; legacy LLVM/C backends retained for unsupported foreign forms; tests use the C-free machine harness |
| `./ceru` routing | implemented for compiler commands | `check`, `build`, `run`, `test`, `agent`, `fmt`, `verify`, `fix`, `explain`, `caps`, `context`, `impact`, `audit`, `prove`, `identity`, `checkpoint`, `restore`, `attest`, `slice`, and `patch` execute the installed self-hosted binary. Package commands remain in the reference CLI. |
| `verify` | implemented | per-file and directory verification, format gate, aggregate checks, per-source native test harnesses, schema-valid `cerulean.verify.v1`; certificate remains `null` |
| `fmt` | implemented | full-layout canonical printer over the self-hosted AST: items, statements, expressions, contracts, comments, attributes, foreign `code` blocks, inline-asm text, f-strings, `async`, and `static mut`; `--check`, `--json`, files and directories. `fmt` bytes match the reference on the corpus, every example, and the compiler/stdlib sources. |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact`, `prove`, `identity`, `checkpoint`, `restore`, `attest`, `slice`, `patch` | implemented | self-hosted and differential-parity tested; attestation, slice, and patch documents and hashes are byte-identical |
| manifest/lockfile/vendor | **missing** | directory scanning only |
| agent JSON-RPC | partial | self-hosted `agent` supports `check`, `verify`, `valid_next`, `capabilities`, and `context`; other methods remain reference-only |

## Current release status

- The self-hosted compiler is the product compiler. `./ceru` executes
  `build/selfhost/ceru-self` for every command and never invokes Python; a
  missing binary is an error, not a fallback.
- The Python implementation is retained unchanged in behavior under `legacy/`
  as the first-generation compiler, stage-0 seed, and differential parity
  oracle. `python3 legacy/ceru ...` is its entry point.
- The bootstrap fixpoint is 23 modules and 1,329 functions; stages 1, 2, and 3
  are byte-identical 4,521,032-byte static x86-64 Linux ELF binaries with no C
  runtime (`2646e7e2…`). Each machine stage is emitted directly with raw
  syscalls; no C source or external toolchain participates. Evidence is
  recorded in [`fixpoint.md`](fixpoint.md).
- Diagnostics carry UTF-8 byte spans derived from tokens and AST nodes, and
  `E0112` emits the same structured `prefix with `_`` fix as the reference.
  The differential corpus (135 cases: examples, positive corpus, and every
  `err_*.ceru` fixture) passes 168/168 with codes, spans, lines, columns, fixes, and the
  self-hosted `explain`, `caps`, `audit`, `impact`, `context` (including
  `--budget`), `prove`, `identity` (default, `--all`, `--for`, and error
  documents), and `fix --dry-run` compared.
- The self-hosted checker covers `@cfg` activity filtering, `is`-narrowing,
  private cross-module calls and missing
  returns in addition to ownership (including field-granular moves and
  stored-view rejection), capability policy, interface method compatibility,
  contract purity, all direct attribute checks, and `@must_use` promotion.
- The agent surface supports `check`, `verify`, `valid_next`, `capabilities`,
  and `context` over JSONL JSON-RPC.
- The native comprehensive benchmark suite (10 Benchmarks Game kernels, 9
  systems kernels, 3 compiler workloads) is Cerulean-only and is run with the
  self-hosted compiler. Results are checked in under
  `benchmark/native/results/`.
- The major-language comparative suite runs the same 19 workloads against the
  top-ten general-purpose TIOBE languages plus Cerulean. It currently measures
  the self-hosted C backend about 28–34x slower than Rust, C++, C, and Go on the
  geometric mean. This is a bootstrap-runtime gap, not the reference LLVM
  target; results are checked in under `benchmark/comparative/results/`.

### Declared replacement deviations

The Python implementation is out of the product path, but these capabilities
remain legacy-only or narrower in B0 and are explicitly declared:

- package management runs only through `legacy/ceru`. `explain`, `caps`,
  `audit`, `impact`, `context`, `prove`, `identity`, `fix`, `checkpoint`,
  `restore`, `attest`, `slice`, and `patch` are self-hosted and
  differential-parity tested, including explicit test seeds. `verify` reports (checks, per-test entries and
  property seeds, diagnostics) are byte-identical on the corpus. `fix` currently applies
  the self-hosted checker's structured fixes (`E0112`); parser/import fixes
  remain reference-only;
- WASM emission, manifest/lockfile resolution, and the additional agent
  methods remain the fixed, declared deviations in
  [`DEVIATIONS.md`](DEVIATIONS.md);


Differential parity (`tests/parity/run_parity.py`) pins the supported compiler
contract: 168/168 cases match with codes, spans, lines, columns, structured
fixes, `explain`, `caps`, `audit`, `impact`, `context` (including
`--budget`), `prove`, `identity` (default/`--all`/`--for`/errors), and
`fix --dry-run` compared.

Remaining, fixed deviations are listed in [`DEVIATIONS.md`](DEVIATIONS.md):
WASM emission, manifest/lockfile/package management, and the additional agent
JSON-RPC methods. The measured 28–34x bootstrap runtime gap is an explicit
performance obligation, not a functional deviation.

## Benchmarks

The primary comprehensive suite is `benchmark/native/`. It is Cerulean-only:
ten standardized Computer Language Benchmarks Game tasks, nine systems
workloads, and three compiler workloads. Every measured program is compiled by
the self-hosted compiler. On x86_64 Linux the installed compiler defaults to
the C-free machine backend; generated executables are static ELF images with
direct Linux syscalls and no C runtime or libc. The checked-in report is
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
   *Current:* `./ceru` execs the installed self-hosted binary for every
   command and has no Python fallback. Python remains only under `legacy/` as
   the documented first-generation compiler, optional stage-0 seed, and
   differential parity oracle.
2. `ceru check`, `ceru build`, `ceru run`, `ceru test`, `ceru fmt`, and
   `ceru verify` perform the documented contract without invoking Python.
3. The self-hosted checker enforces ownership, capability, contract, and
   interface rules, or the replacement is explicitly limited and declared.
4. The replacement supports the same source corpus: examples, stdlib, GUI,
   VLC, C/C++ FFI, and the runtime benchmark kernel.
5. `stage1 == stage2 == stage3` byte-identical C-free machine ELF binaries, all positive outputs match, and all negative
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
