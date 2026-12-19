# Implementation blueprint

This document is an informative plan for building a Cerulean compiler and toolchain. It is not normative. If it conflicts with the specification under `../spec/`, the specification wins.

## 1. Current state

The repository contains the v0.1 specification, machine-readable grammar, diagnostics schema/catalog, conformance requirements, illustrative examples, a self-hosted compiler under `bootstrap/`, the Cerulean source standard library under `stdlib/src/std/` (27 modules), and the retained first-generation Python implementation under `legacy/compiler/`. Both reference implementations are partial and declare their subsets; neither claims full conformance for Levels 0–7.

The self-hosted compiler is the product compiler behind `./ceru`:

- It runs a lexer, recursive-descent/Pratt parser, full-layout canonical formatter, module loader, and conservative checkers for names, types, ownership, capabilities/policy, contracts, attributes, and interfaces.
- On x86-64 Linux its default build path is the C-free machine backend: static ELF executables with direct syscalls, an mmap arena, and a raw ELF loader for C ABI libraries. Unsupported programs fall back to the retained textual LLVM IR (`--backend llvm`/`--emit llvm`) or portable C (`--backend c`) backends; foreign forms outside the machine subset fall back to C with `--link-c`. `--backend wasm` emits the self-hosted core WASM subset, and `run --backend wasm` requires Node.js.
- It implements the full CLI surface: `check`, `parse`, `build`, `emit`, `run`, `test`, `verify`, `fmt`, `fix`, `prove`, `explain`, `context`, `caps`, `impact`, `audit`, `doc`, `diff`, `doctor`, `intrinsics`, `identity`, `slice`, `patch`, `attest`, `checkpoint`, `restore`, `lock`, `update`, `vendor`, `add`, `remove`, and `agent`.
- It implements the full JSON-RPC `agent` method set (`check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, `restore`) and enforces the 2026-12 intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`, declared intrinsic registry, ambient `Raw.*` rejection, path-like `link` rejection, `f32`/NaN semantics, and opt-in `@fastmath`/`--fast-math` recording; the machine backend applies fast-math relaxations).
- Self-hosted WASM emission, manifest/lockfile/vendor/package commands, and all replacement deviations are implemented (`bootstrap/DEVIATIONS.md` count 0). The current fixpoint is a byte-identical three-stage C-free static ELF (`stage1 == stage2 == stage3`) over the current 26-module, 1,935-function self-build graph, recorded in `bootstrap/fixpoint.md`.

Remaining self-hosted gaps are partial alias/lifetime inference beyond last-use line extents; partial least-authority analysis for indirect/dynamic dispatch (capability-type flow covers aliases, aggregates, and `impl` methods); sandboxed foreign compilation/WASM import allowlists (`run --sandbox` currently adds a static check-policy deny list for fs/net/proc/env/clock/rng/spawn/args/stdin/gpu/foreign/unsafe); and raw-loader limits (no symbol versioning, glibc init skipped, hash-only soname dedup).

The retained Python compiler supplies the typed-AST interpreter, optional stage-0 seed, and differential parity oracle. Its scope is narrower: 10 agent methods (no `checkpoint`/`restore`), no `Drop` execution or full field-granular move tracking, no Rust/assembly foreign execution, inline asm checked but not executed, and no enforcement of the newest intrinsic/ABI/numeric rules. The source standard library is pure Cerulean with no C/C++/Rust/assembly code or linker libraries; its only foreign declarations are registry-backed `foreign "intrinsic"` blocks in `std.raw` and `std.platform` behind unsafe wrappers. `std.gui` provides both a pure software canvas and a native Wayland window backend (xdg-shell, wl_shm, seat input, software cursor, client-side titlebar controls, move/resize, HiDPI buffer scale, viewport scaling, TrueType font rasterization, and PNG capture). `examples/gui_studio/` is a pure software-rendered application, and `examples/vlc_cerulean/` runs a native Wayland media cockpit through `std.gui` with keyboard and mouse input, viewport-scaled rendering, and headless screenshot/self-test modes (no codec decode); `examples/qwen4_infer/` is a GGUF/Qwen4 inference prototype that imports `std.raw` wrappers and declares an optional `foreign "c" cuda` block linked to `libcuda.so.1`, probing a host driver path at runtime; it has no manifest.

## 2. Implementation language

The product compiler is written in Cerulean under `bootstrap/`; that self-hosting bootstrapping is part of the project's falsification story. The first-generation compiler was written in Python 3 with no third-party runtime dependencies and remains under `legacy/` as the typed-AST interpreter, optional stage-0 seed, and differential parity oracle.

Any future full reference implementation in Rust, C++, Go, OCaml, or Cerulean is allowed if it passes conformance. If a new implementation is started, Rust is a reasonable default for a compiler's arena/IR work, parser and diagnostic tooling, and LLVM/C ABI integration; that is a recommendation, not a conformance requirement.

## 3. Repository layout

```text
.
├── spec/                       normative specification and schema fixtures
├── docs/                       informative notes and canonical benchmark index
├── examples/                   illustrative Cerulean programs and applications
├── stdlib/src/std/             Cerulean source standard library
├── bootstrap/                  self-hosted compiler, fixpoint script, corpus, resolved deviations
├── legacy/compiler/            first-generation Python compiler and tests
├── runtime/                    checked-in C runtime, LLVM shim, freestanding runtime
├── benchmark/                  native, comparative, compiler, and legacy reference-LLVM suites
├── tests/                      acceptance, parity, spec-fixture, and C-free gates
├── ceru, ceru-self             launchers for the installed self-hosted compiler
└── build/                      generated artifacts (not versioned)
```

Keep normative rules in `spec/`; do not duplicate them into compiler comments or informative docs.

## 4. Core data types

Use stable IDs and arenas rather than references across phases.

```text
FileId, Span, SymbolId, ModuleId, TypeId, DefId, PlaceId, BorrowId,
CapId, ContractId, ForeignId, AsmId, TestId, CheckpointId
```

Suggested structures:

```text
Span { file: FileId, start: u32, end: u32 }
Diagnostic { code, severity, category, message, primary, labels, expected, found, rule, fixes, docs }
Fix { title, confidence, semantics_preserving, edits }
Edit { file, start, end, replacement }
Place { id, kind, projection, ty, state }
Borrow { id, place, mode, start, end }
Capability { id, ty, scope }
Contract { kind, expr, span, old_bindings }
ForeignDecl { abi, symbol, params, ret, trust, layout_hash }
AsmBlock { target, template, operands, clobbers, options, span }
```

Use interned strings and canonical types. Do not key caches on pointers or mtimes.

## 5. Compiler pipeline

### 5.1 Lexer

- Decode UTF-8 and reject non-ASCII identifiers.
- Skip whitespace/comments.
- Recognize keywords, contextual words, literals, operators, and delimiters.
- Enter raw mode after `code LANG`; emit a `RawCode` token with the full body and terminator span.
- Record spans as UTF-8 byte offsets.
- Emit `E000x` diagnostics.

### 5.2 Parser

- Parse `grammar.ebnf` into a lossless CST.
- Preserve comments, raw blocks, and token spans.
- Build an AST/HIR with stable IDs and parent links.
- Use a Pratt parser for expressions with the precedence table in Appendix A.
- Reject the deliberately absent forms with catalogued errors.
- Recover locally: insert missing semicolon/delimiter fixes, poison the node, continue.

### 5.3 Formatter

- Emit canonical form deterministically and preserve comments.
- Verify idempotence on every test input.
- `ceru fmt --check` compares canonical output to source.
- Never reorder declarations; sort imports.

### 5.4 Module graph and name resolution

- Validate module declarations against file paths.
- Resolve imports; reject cycles with the full path. Resolve `std.*` from `stdlib/src/` on demand.
- Bind names with explicit visibility.
- Reject shadowing.
- Build a symbol table with fully qualified names and source spans.
- Compute a reverse dependency graph for `impact`.

### 5.5 Type checker

- Check function bodies against declared signatures.
- Bidirectional inference for locals, closure params, `if`, `match`, literals, and generic calls.
- No whole-program inference; no turbofish.
- Nominal types; interface coherence; object safety.
- Exhaustive match; definite initialization; all paths return.
- `unknown` as a closed tagged union; `dyn` as an interface object.
- Emit `E02xx` with expected/found and a fix where possible.

### 5.6 Ownership checker

Implement the analysis over places:

1. **Place construction**: locals, params, fields, indexes, slice elements, temporaries.
2. **Mode assignment**: each parameter is shared/`inout`/`take`; each `self` is shared/`inout`/`take`.
3. **Borrow creation**: `&place`, calls, `for`, `match`, method receivers.
4. **Borrow extents**: compute last-use regions with a backward liveness pass.
5. **Exclusivity**: at each point, a place has either one exclusive borrow or any number of shared borrows, not both.
6. **Moves**: a move invalidates the source place and transfers drop responsibility.
7. **Initialization**: definite assignment before use.
8. **Drop**: insert drops at scope exit and early returns; ensure exactly once.
9. **Escapes**: reject returning a view, storing a view, capturing in an escaping closure, or letting a view outlive its place.
10. **Diagnostics**: report conflicting borrows with both spans, the place path, and a fix.

The current self-hosted ownership checker implements flow-sensitive last-use borrow extents, field-granular moves, definite initialization, borrow conflicts, move-while-borrowed, and stored/returned/passed-view rejection; alias/lifetime inference beyond last-use line extents remains partial.

Use property-based tests on generated small programs to check invariants and differential-test against a reference interpreter.

### 5.7 Capability checker

- Build a `CapGraph` per function from parameters, receivers, captured values, and callees.
- Treat `dyn` calls and function values conservatively.
- Propagate capability requirements through generics and closures.
- Reject a capability operation when the capability is not in scope.
- Check attenuation: the derived capability scope must be a subset of the original.
- Check policy: denied capabilities fail before code generation.
- Emit `E05xx` with the missing capability and propagation path.

The current self-hosted checker propagates capabilities through direct `caps.<cap>` uses, aliases, aggregates, and `impl` methods, and checks least authority for public functions and methods; indirect/dynamic-dispatch analysis remains partial. `run --sandbox` adds a static check-policy deny list rather than a full WASM import allowlist.

### 5.8 Contracts and resource analyses

- Elaborate `requires`, `ensures`, `invariant`, `old`, `result`, `implies` into typed IR.
- Insert entry checks and return checks, including `try` early returns.
- Restrict contract expressions to `@pure`, allocation-free, panic-free functions.
- Implement `@no_alloc` and `@no_panic` as call-graph reachability fixpoints.
- Implement `@pure` as no capabilities, unsafe, I/O, mutable globals, allocation, or panic.
- For `ceru prove`, lower the straight-line linear subset; return `proved`, a structured counterexample, or `unknown`. Current `@fastmath`/`--fast-math` is recorded across backends and applied by the machine backend; C, LLVM, and WASM do not lower fast-math.

### 5.9 Typed IR and backends

The IR should preserve types/generic instantiations, ownership modes, capability requirements, contract checks, unsafe/foreign/asm boundaries, source spans, symbol IDs, and canonical hashes. A backend must not be able to "forget" a capability or safety check.

Current backends:

- **machine** (default on x86-64 Linux): direct static ELF emission with raw syscalls, raw C ABI dynamic loader, and no C runtime; C-free bootstrap fixpoint. Inline asm is limited to `rdtsc`/`nop`/`pause` without `inout`; other inline asm and Rust/asm foreign modules are rejected with `E0809`.
- **LLVM** (`--backend llvm`/`--emit llvm`): textual LLVM IR, `opt`/`llc`, host C toolchain and checked-in runtime; supports C/C++/Rust/asm foreign modules and rejects inline asm with `E0809`.
- **C** (`--backend c`): portable C over the dynamic runtime, useful as a portability and differential-testing oracle; supports C/C++/Rust/asm foreign modules and inline GCC asm.
- **WASM** (`--backend wasm`): self-hosted checked core subset; execution (`run --backend wasm`) requires Node.js; structs, closures, and foreign blocks are unsupported.

### 5.10 FFI and runtime profiles

- Parse `foreign` declarations and ABI metadata; reject unsupported ABIs with `E0809`.
- C foreign modules work through the machine raw ELF loader (declared link library; the loader supports SysV stack args beyond six) or the retained C/LLVM backends; C++/Rust/assembly foreign modules work through the retained C/LLVM backends (Rust/asm require host toolchains); LLVM rejects inline asm with `E0809`. Inline asm is full on C and limited on machine (`rdtsc`/`nop`/`pause` without `inout`). Default builds fall back from machine to C with `--link-c` for foreign forms outside the machine subset.
- Specify target ABI/runtime profiles, logical library names/SONAMEs, symbol versions, optional libraries, trust mode, layout checks, TLS/thread lifecycle, and foreign diagnostics in the manifest and build certificate (`spec/10-foreign-and-asm.md`, `spec/appendix-d-abi-and-runtime.md`).
- Map foreign diagnostics to `F0xxx` with both foreign and Cerulean spans.
- For `trust = "sandbox"`, the specified profile compiles to WASM and generates an import allowlist; this is not yet implemented. Current `run --sandbox` adds a static check-policy deny list (`fs`, `net`, `proc`, `env`, `clock`, `rng`, `spawn`, `args`, `stdin`, `gpu`, `foreign`, `unsafe`).

## 6. Diagnostics engine

- Central `DiagnosticSink` with stable ordering, deduplication, and a bound (200 entries in B0).
- Codes from `spec/diagnostics/catalog.md`.
- Spans from `FileId` + byte offsets.
- Fixes as data; never format text into an edit.
- `--max-errors` and cascade suppression.
- JSON emission validated against `spec/diagnostics.schema.json`.
- `ceru explain` generated from the catalog.
- Every diagnostic gets a golden test and, if fixable, a fix test.

## 7. Build system

- Parse `cerulean.toml`; resolve dependencies by version + hash (self-hosted manifest/lockfile/vendor/package commands; no registry fetch).
- Write a lockfile; never fetch during build.
- Compute content-addressed query keys per module and foreign unit.
- Cache parse/type/ownership/caps/contract results separately.
- Invalidate on source, lockfile, toolchain, target, profile, policy changes.
- Remap paths; sort outputs; no timestamps.
- `ceru build --repro` builds twice and compares hashes.
- `ceru verify` runs fmt/check/tests/policy and emits one report.
- Treat the runtime, target ABI/runtime profile, intrinsic registry, and fast-math mode as declared build inputs.

## 8. Agent server

`ceru agent` is a JSON-RPC server over stdio. The CLI and JSON-RPC server must share one query layer; do not implement two semantic engines. The self-hosted implementation supports `check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, and `restore`; the legacy implementation has 10 methods without `checkpoint`/`restore`. The LSP remains a future adapter.

## 9. Testing strategy

### Unit, golden, and property tests

- Lexer token streams including raw blocks and multiline raw strings.
- Parser AST/CST for every syntax form.
- Formatter idempotence and comment preservation.
- Diagnostic JSON against the schema.
- Type/ownership/capability/contract fixtures and ABI layout fixtures.
- Generated small programs for ownership invariants; formatter round-trip; parser no-panic on arbitrary UTF-8; deterministic builds.

### Differential tests

- Legacy interpreter vs. C/LLVM backends vs. self-hosted machine backend on the same programs.
- Self-hosted vs. legacy compiler observable contract (`tests/parity/run_parity.py`: 168 cases covering check 6, check_json 63, fmt_check 2, fmt_bytes 14, run 6, test 1, verify 6, cli 67, build 1, patch_apply 2; it does not cover WASM, manifest/package commands, agent RPC, or actual Rust/asm/inline-asm execution).
- Product acceptance: `tests/test_selfhost.py` (12 tests, including static C-free ELF checks and the four C-free gates), `tests/test_spec_fixtures.py` (2 tests), and 40 `bootstrap/tests/err_*.ceru` negative fixtures plus 10 `ok_*.ceru` positives.
- C ABI layouts vs. host compiler; contract prover vs. solver on small formulas.

### Agent tests

- Scripted agent through `check`/`fix`/`verify` reaching green.
- Schema validation of every JSON output.
- Repair-turn and token-cost measurement on a small CADS pilot.

## 10. Milestones

- **M0–M5 (complete for the declared subsets):** parser/formatter, types, ownership, capabilities/contracts, machine/LLVM/C/WASM backends, host-toolchain C/C++/Rust/asm foreign modules (with backend limits), inline asm on C and limited machine support, manifest/lockfile/vendor/package commands, full agent JSON-RPC methods, self-hosted B0 fixpoint.
- **M6 (partial):** remaining gaps are partial alias/lifetime inference beyond last-use extents, partial least-authority analysis for indirect/dynamic dispatch, sandboxed foreign compilation/WASM import allowlists, raw-loader limits (no symbol versioning, glibc init skipped, hash-only soname dedup), and full media codec decoding.
- **M7 (not started):** CADS pilot across 20–50 tasks and restricted Rust/TypeScript/Go/Python baselines, ablations A1–A5, published results.

## 11. Performance plan

- Measure from the first vertical slice, not after the language is complete.
- Keep the parser and formatter linear in input size.
- Use arenas and interning; avoid cloning ASTs.
- Cache query results by content hash; parallelize independent modules where safe.
- Keep diagnostics streaming but sort only at the end.
- Profile the agent loop: check + format + test.
- Publish runtime records separately and never substitute the bootstrap profile for the §13.10.3 reference LLVM target. Current checked-in reports, ratios, dates, compiler hashes, and reproduction caveats are indexed in `../docs/BENCHMARKS.md`; the checked-in comparative reports predate the machine-backend default, and none measures the current default machine backend.
- Remediation is typed/native code generation and measured fast paths, not weaker benchmarks. See `../docs/BENCHMARKS.md` and `../benchmark/README.md` for exact hashes and dates.

## 12. Risks

- The ownership checker can become a research project. Keep the restricted model in the spec; do not add lifetimes to "fix" limitations.
- The type checker can accidentally grow global inference. Keep signatures authoritative.
- The self-hosted checker can diverge from the normative static semantics; declare unchecked areas and keep the legacy reference checker in the parity loop.
- FFI/profile enforcement can lag the spec. The 2026-12 intrinsic/ABI/numeric rules are enforced by B0; remaining gaps are partial alias/lifetime inference, partial least-authority analysis for indirect/dynamic dispatch, sandbox limitations, and raw-loader limits. Close or declare them before claiming a profile.
- The agent protocol can drift from the compiler. Use one query layer and schema tests.
- The language can overfit to one model. Measure across models and keep the spec model-agnostic.
- Contract proving can become a solver project. Keep the straight-line linear subset and structured `unknown`.
- The bootstrap runtime leaks allocations by design, so peak memory is proportional to source size and AST shape; development-environment measurements and safe `ulimit` guidance are in `../bootstrap/README.md#memory-and-output-bounds` and are environment-specific, not production claims. Bound diagnostics, keep parser progress checks, and treat memory as a bring-up constraint.

## 13. Definition of done for the first public compiler

- A real program using structs, enums, `Result`, ownership, capabilities, and a C FFI wrapper compiles and runs.
- `ceru check`, `fmt`, `fix`, `test`, `verify`, `context`, and `impact` work.
- Diagnostics validate against the schema; catalogued common errors have fixes.
- Builds are deterministic; self-hosted fixpoint evidence is checked in.
- A CADS pilot is published, including failures.
- Supported levels, deviations, toolchain versions, targets, and test results are published.

Current status: the specification, grammar, schemas, catalog, examples, 27-module Cerulean source standard library (only registry-backed `foreign "intrinsic"` declarations in `std.raw` and `std.platform`), retained legacy compiler, self-hosted compiler (parser, checker, formatters, machine/LLVM/C/WASM backends, manifest/lockfile/vendor/package commands, contracts/proving, verify, trust tooling, full agent JSON-RPC methods, intrinsic/ABI/numeric enforcement), static C-free fixpoint, and native/comparative/compiler benchmark infrastructure exist. Remaining for the definition: the CADS pilot, closed self-hosted gaps (partial alias/lifetime inference, partial least-authority for indirect/dynamic dispatch, sandbox/WASM import allowlist, raw-loader limits, full media codec decoding), and benchmark records for the current default machine backend. The canonical benchmark index is `../docs/BENCHMARKS.md`; the legacy reference-LLVM report at `../benchmark/results/latest.md` remains the `spec/13-evaluation.md` §13.10.3 experiment (0.942×, [0.795, 1.073]; Cerulean/best, lower is faster) and must not be replaced by a self-hosted result.
