# Self-hosted replacement matrix

This file records the self-hosted compiler's coverage relative to the retained
Python compiler and the accepted replacement criteria. It is an implementation
record, not a conformance claim. A box is complete only when the self-hosted
compiler performs the operation end to end without invoking Python for that
operation.

## Compiler operations

| Operation | Self-hosted status | Evidence / gap |
|---|---|---|
| lex, parse, load modules | implemented | `bootstrap/src/lexer.ceru`, `parser.ceru`, `driver.ceru` |
| directory application entries | implemented | builds `examples/gui_studio`, `examples/vlc_cerulean`, `examples/qwen4_infer` |
| name/arity/mutability/basic type checks | implemented subset | `check.ceru` |
| ownership/borrow checking | partial | moves, definite init, field-granular moves, stored/rebound/passed-view rejection, move-out-of-index rejection, borrow conflicts through last use, returned views, `inout`/`take`; no full alias analysis |
| capability/policy checking | partial | direct `caps.<cap>` use plus call-graph propagation with `--deny`; no capability-type flow or least-authority analysis |
| attributes (`@pure`, `@no_alloc`, `@no_panic`, `@must_use`) | implemented | call-graph fixpoints with transitive propagation; `@must_use` warnings promote to verify errors |
| `requires`/`ensures`/`old`/`result` runtime checks | implemented | contract tests and examples pass; impure calls, non-bool contracts, and `old` placement are rejected |
| contract proving (`ceru prove`) | implemented | self-hosted linear prover with structured counterexample/unknown; parity tested |
| interfaces/`impl` dispatch | implemented | runtime method registry; missing/extra methods and arity/type/return compatibility checked; bound names and signatures validated |
| closures | implemented | captured environments; native tests |
| async/await | **missing** | parsed then rejected |
| C/C++ foreign modules | implemented with backend limits | C ABI shared libraries load through the machine raw ELF loader; inline C/C++ code, includes, and `pkg-config` discovery work through retained C/LLVM backends |
| foreign Rust/assembly, inline asm | **missing** | `E0809` |
| C backend | implemented (retained fallback) | dynamic `CrValue` runtime; cross-platform/foreign forms outside the machine subset |
| LLVM backend / release profile | implemented (retained fallback) | self-hosted textual LLVM IR for `--backend llvm`/`--emit llvm`, assembled by `opt`/`llc` and linked over `runtime/`; machine backend is default on x86-64 Linux |
| WASM backend | **missing** | legacy-only deviation (`DEVIATIONS.md`) |
| deterministic C-free machine fixpoint | implemented | `stage1 == stage2 == stage3` byte-identical static x86-64 ELF binaries; no C source or C runtime |
| `check --json` | implemented | schema-valid; token/AST UTF-8 byte spans, lines, columns, and `E0112` fixes match the legacy reference |
| `build`, `run`, `test` | implemented | C-free machine backend by default on x86-64 Linux; retained LLVM/C backends for unsupported forms; tests use the C-free machine harness |
| `./ceru` routing | implemented | executes the installed self-hosted binary for every command; no Python fallback. Commands outside the self-hosted surface are available only via `python3 legacy/ceru` |
| `verify` | implemented | per-file and directory verification, format gate, aggregate checks, per-source native test harnesses, schema-valid `cerulean.verify.v1`; certificate remains `null` |
| `fmt` | implemented | full-layout canonical printer over the self-hosted AST: items, statements, expressions, contracts, comments, attributes, foreign `code` blocks, inline-asm text, f-strings, `async`, and `static mut`; `--check`, `--json`, files and directories; bytes match the legacy reference on the corpus, examples, and compiler/stdlib sources |
| `fix`, `explain`, `caps`, `audit`, `context`, `impact`, `prove`, `identity`, `checkpoint`, `restore`, `attest`, `slice`, `patch`, `doctor` | implemented | self-hosted and differential-parity tested; attestation, slice, and patch documents and hashes are byte-identical |
| manifest/lockfile/vendor/package commands | **missing** | legacy-only deviation (`DEVIATIONS.md`); directory scanning plus `std.*` only |
| agent JSON-RPC | partial | self-hosted `agent` supports `check`, `verify`, `valid_next`, `capabilities`, and `context`; `type_at`, `borrow_state`, `explain`, `fix`, `impact` remain legacy-only |

## Current release status

- The self-hosted compiler is the product compiler. `./ceru` executes
  `build/selfhost/ceru-self` for every command and never invokes Python; a
  missing binary is an error, not a fallback.
- The Python implementation is retained under `legacy/` as the first-generation
  compiler, optional stage-0 seed, and differential parity oracle.
  `python3 legacy/ceru ...` is its entry point.
- The bootstrap fixpoint is 23 modules and 1,381 functions; stages 1, 2, and 3
  are byte-identical 4,549,344-byte static x86-64 Linux ELF binaries with no C
  runtime (SHA-256 `ddff4c0e…`). Each machine stage is emitted directly with
  raw syscalls; no C source or external toolchain participates. Evidence is in
  [`fixpoint.md`](fixpoint.md).
- Diagnostics carry UTF-8 byte spans derived from tokens and AST nodes, and
  `E0112` emits the same structured ``prefix with `_` `` fix as the legacy
  reference. The differential corpus (`tests/parity/run_parity.py`, 168 cases:
  examples, positive corpus, and every `err_*.ceru` fixture) passes 168/168
  with codes, spans, lines, columns, fixes, and self-hosted `explain`, `caps`,
  `audit`, `impact`, `context` (including `--budget`), `prove`, `identity`
  (default, `--all`, `--for`, and error documents), and `fix --dry-run`
  compared.
- The self-hosted checker covers `@cfg` filtering, `is`-narrowing, private
  cross-module calls, missing returns, ownership checks (including
  field-granular moves and stored-view rejection), capability policy, interface
  method compatibility, contract purity, direct attribute checks, and
  `@must_use` promotion.
- The agent surface supports `check`, `verify`, `valid_next`, `capabilities`,
  and `context` over JSONL JSON-RPC.
- Checked-in benchmarks are historical records with exact compiler/backend
  provenance; see [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md). The
  Cerulean-only native suite and comparative C-backend report were generated
  with the self-hosted C backend; the optimized comparative report measured the
  optimized LLVM backend; the current default machine backend has no checked-in
  comparative report yet.

### Declared replacement deviations

The fixed list of capabilities outside the self-hosted surface is maintained in
[`DEVIATIONS.md`](DEVIATIONS.md): WASM emission, manifest/lockfile/vendor and
package commands, and the additional agent JSON-RPC methods. They are available
through `python3 legacy/ceru`, not `./ceru`. The newest normative
intrinsic/ABI/numeric profile rules are also not yet enforced by B0; see
[`README.md`](README.md#declared-deviations-and-gaps).

Differential parity (`tests/parity/run_parity.py`) pins the supported compiler
contract: 168/168 cases match with codes, spans, lines, columns, structured
fixes, `explain`, `caps`, `audit`, `impact`, `context` (including `--budget`),
`prove`, `identity` (default/`--all`/`--for`/errors), and `fix --dry-run`
compared.

## Replacement acceptance criteria

1. `./ceru` routes its supported commands to a compiler binary built from
   `bootstrap/src`. **Met** — `./ceru` execs the installed binary for every
   command and has no Python fallback; Python remains only under `legacy/`.
2. `ceru check`, `build`, `run`, `test`, `fmt`, and `verify` perform their
   documented contract without invoking Python. **Met** for the declared B0
   subset.
3. The self-hosted checker enforces ownership, capability, contract, and
   interface rules, or the replacement is explicitly limited and declared.
   **Met with declared limits** — no full alias analysis or capability-type
   flow; latest intrinsic/ABI/numeric profile rules are pending.
4. The replacement supports the same source corpus: examples, stdlib, GUI,
   VLC, C/C++ FFI, and the runtime benchmark kernel. **Met**.
5. `stage1 == stage2 == stage3` byte-identical C-free machine ELF binaries, all
   positive outputs match, and all negative diagnostics match catalogued codes.
   **Met**.
6. The runtime-dominance report is produced by the self-hosted backend with a
   passing ratio, or the release does not claim the reference compiler's
   runtime profile. **Met by disclosure** — self-hosted records are published
   separately and do not claim the §13.10.3 target.
7. Compiler benchmark reports are reproducible, deterministic, and checked in.
   **Open for current default** — the checked-in compiler report predates the
   machine-backend cutover and still checks C-text emission/fixpoint; regenerate
   it for the current default path.

## Falsification

The matrix is falsified by claiming a checked box whose command invokes Python,
by a self-hosted build that cannot reproduce its own ELF fixpoint, by a
benchmark report whose checksums do not validate, or by publishing a
self-hosted runtime ratio as if it were the §13.10.3 LLVM-profile result.
