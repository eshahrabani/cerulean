# Self-hosted replacement acceptance record

This file records the self-hosted compiler's acceptance status. It is an
implementation record, not a conformance claim. B0 subset details live in
[`README.md`](README.md), measurements in [`fixpoint.md`](fixpoint.md), and
replacement deviations in [`DEVIATIONS.md`](DEVIATIONS.md) (count 0).

## Compiler operations

| Operation | Self-hosted status | Evidence / notes |
|---|---|---|
| lex, parse, load modules | implemented | `bootstrap/src/lexer.ceru`, `parser.ceru`, `driver.ceru` |
| directory application entries | implemented | builds `examples/gui_studio`, `examples/vlc_cerulean`, `examples/qwen4_infer` |
| name/arity/mutability/basic type checks | implemented subset | `check.ceru` |
| ownership/borrow checking | partial | moves, definite init, field-granular moves, stored/rebound/passed-view rejection, move-out-of-index rejection, borrow conflicts through last use, returned views, `inout`/`take`; partial alias/lifetime inference beyond last-use line extents |
| capability/policy checking | partial | `--deny` propagation plus capability-type flow through aliases, aggregates, and `impl` methods; least-authority analysis is partial (no indirect/dynamic dispatch) |
| attributes (`@pure`, `@no_alloc`, `@no_panic`, `@must_use`) | implemented | call-graph fixpoints with transitive propagation; `@must_use` warnings promote to verify errors |
| `requires`/`ensures`/`old`/`result` runtime checks | implemented | contract tests and examples pass; impure calls, non-bool contracts, and `old` placement are rejected |
| contract proving (`ceru prove`) | implemented | self-hosted linear prover with structured counterexample/unknown; parity tested |
| interfaces/`impl` dispatch | implemented | runtime method registry; missing/extra methods and arity/type/return compatibility checked; bound names and signatures validated |
| closures | implemented | captured environments; native tests |
| `async`/`await` | implemented | synchronous lowering |
| `static mut` behind `unsafe` | implemented | enforced by the checker |
| C/C++/Rust/asm foreign modules, inline asm | implemented with backend limits | machine loads C ABI shared libraries (SysV stack args beyond six; only `rdtsc`/`nop`/`pause` inline asm without `inout`, rejects other inline asm and Rust/asm with `E0809`); LLVM supports C/C++/Rust/asm modules and rejects inline asm (`E0809`); C supports all four module types plus inline GCC asm |
| C backend | implemented (retained) | dynamic `CrValue` runtime; cross-platform and foreign forms outside the machine subset |
| LLVM backend | implemented (retained) | self-hosted textual LLVM IR for `--backend llvm`/`--emit llvm`, assembled by `opt`/`llc` and linked over `runtime/`; machine backend is default on x86-64 Linux |
| WASM backend | implemented | self-hosted core subset in `bootstrap/src/wasmgen.ceru`; `run --backend wasm` requires Node.js |
| deterministic C-free machine fixpoint | implemented | `stage1 == stage2 == stage3` byte-identical static x86-64 ELF binaries; script compares stage2 to stage3, and checked-in artifacts also match stage1 |
| `check --json` | implemented | schema-valid; token/AST UTF-8 byte spans, lines, columns, and `E0112` fixes match the legacy reference |
| `build`, `run`, `test` | implemented | C-free machine backend by default on x86-64 Linux; retained LLVM/C backends for unsupported forms; tests use the C-free machine harness |
| `./ceru` routing | implemented | executes the installed self-hosted binary for every command; no Python fallback |
| `verify` | implemented | per-file and directory verification, format gate, aggregate checks, per-source native test harnesses, schema-valid `cerulean.verify.v1`, `verify --certificate` report emission |
| `fmt` | implemented | full-layout canonical printer over the self-hosted AST: items, statements, expressions, contracts, comments, attributes, foreign `code` blocks, inline-asm text, f-strings, `async`, and `static mut`; `--check`, `--json`, files and directories; bytes match the legacy reference on the corpus, examples, and compiler/stdlib sources |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact`, `prove`, `identity`, `checkpoint`, `restore`, `attest`, `slice`, `patch`, `doctor` | implemented | self-hosted and differential-parity tested; attestation, slice, and patch documents and hashes are byte-identical |
| manifest, lockfile, vendor, package commands | implemented | `ceru lock`, `update`, `add`, `remove`, `vendor`, manifest validation, local content-addressed dependencies and foreign manifest metadata in `src/manifest.ceru` |
| agent JSON-RPC | implemented | `check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, `restore` |

## Evidence summary

- `./ceru` executes `build/selfhost/ceru-self` for every command and never
  invokes Python; a missing binary is an error, not a fallback.
- The Python implementation under `legacy/` is retained as the
  first-generation compiler, optional stage-0 seed, and differential parity
  oracle (`python3 legacy/ceru ...`).
- The bootstrap fixpoint is 26 modules and 1,934 functions; stages 1, 2, and 3
  are byte-identical 4,782,944-byte static x86-64 Linux ELFs with SHA-256
  `2578d932873c1ae3296388c056e313108c8e73e1205c35394c738bbed5ae3107`.
  `bootstrap/bootstrap.sh` asserts stage2 == stage3 and rejects `stage2.c` /
  `stage3.c`; the checked-in stage1/stage2/stage3 artifacts also compare
  equal. See [`fixpoint.md`](fixpoint.md).
- Diagnostics carry UTF-8 byte spans derived from tokens and AST nodes, and
  `E0112` emits the same structured fix as the legacy reference.
- Differential parity (`tests/parity/run_parity.py`) passes 168/168 cases with
  codes, spans, lines, columns, structured fixes, and self-hosted `explain`,
  `caps`, `audit`, `impact`, `context` (including `--budget`), `prove`,
  `identity` (default, `--all`, `--for`, and error documents), and
  `fix --dry-run` compared. Corpus kinds: check 6, check_json 63, fmt_check 2,
  fmt_bytes 14, run 6, test 1, verify 6, cli 67, build 1, patch_apply 2. It
  does not cover WASM, manifest/package commands, agent RPC, or actual
  Rust/asm/inline-asm execution.
- The self-hosted checker covers `@cfg` filtering, `is`-narrowing, private
  cross-module calls, missing returns, ownership checks, capability policy,
  interface method compatibility, contract purity, direct attribute checks,
  and `@must_use` promotion.
- Checked-in benchmarks are historical records predating the machine-backend
  default; see [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md). No checked-in
  comparative report measures the machine backend.

## Replacement acceptance criteria

1. `./ceru` routes its supported commands to a compiler binary built from
   `bootstrap/src`. **Met** — `./ceru` execs the installed binary for every
   command and has no Python fallback; Python remains only under `legacy/`.
2. `ceru check`, `build`, `run`, `test`, `fmt`, and `verify` perform their
   documented contract without invoking Python. **Met** for the declared B0
   subset.
3. The self-hosted checker enforces ownership, capability, contract, and
   interface rules, or the replacement is explicitly limited and declared.
   **Met with declared limits** — partial alias/lifetime inference and partial
   least-authority analysis for indirect/dynamic dispatch; see
   [`README.md`](README.md#resolved-replacement-deviations-and-gaps).
4. The replacement supports the same source corpus: examples, stdlib, GUI,
   VLC, C/C++ FFI, and the runtime benchmark kernel. **Met**.
5. `stage1 == stage2 == stage3` byte-identical C-free machine ELF binaries, all
   positive outputs match, and all negative diagnostics match catalogued codes.
   **Met** — verified fixpoint and 168/168 parity cases (with the coverage
   limits above).
6. The runtime-dominance report is produced by the self-hosted backend with a
   passing ratio, or the release does not claim the reference compiler's
   runtime profile. **Met by disclosure** — self-hosted records are published
   separately and do not claim the §13.10.3 target.
7. Compiler benchmark reports are reproducible, deterministic, and checked in.
   **Open for current default** — the checked-in compiler report predates the
   machine-backend cutover and still checks C-text emission/fixpoint; the
   current-default criterion is open.

## Falsification

The matrix is falsified by claiming a checked box whose command invokes Python,
by a self-hosted build that cannot reproduce its own ELF fixpoint, by a
benchmark report whose checksums do not validate, or by publishing a
self-hosted runtime ratio as if it were the §13.10.3 LLVM-profile result.
