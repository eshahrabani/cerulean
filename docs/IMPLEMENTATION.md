# Implementation blueprint

This document is an informative plan for building a Cerulean compiler and toolchain. It is not normative. If it conflicts with the specification under `../spec/`, the specification wins.

## 1. Current state

The repository contains the v0.1 specification, machine-readable grammar, diagnostics schema/catalog, conformance requirements, illustrative examples, a self-hosted compiler under `bootstrap/`, and the retained first-generation Python implementation under `legacy/compiler/`.

The implementation is a working vertical slice: programs parse, format, type-check, ownership-check, capability-check, elaborate contracts, run tests/properties, execute through a typed-AST interpreter, and build standalone native executables through a textual **LLVM IR** backend (`llc` + host linker) with a portable C backend as an oracle. C and C++ foreign blocks compile with the host toolchain. A pure Cerulean source standard library under `stdlib/src/std/` covers core utilities, math, text, collections, sorting, encoding, paths, IO/FS, time, randomness, environment/args, processes, JSON, logging, testing, interop, software media, and a software GUI canvas/PNG writer without foreign bindings or external runtime dependencies. `examples/gui_studio/` is a pure Cerulean software-rendered desktop dashboard. WASM code generation for the core subset, manifest/lockfile resolution, a linear-arithmetic contract prover, and pthread-backed native task scopes are implemented. Remaining work includes the full agent/LSP surface, WASM coverage for aggregates/foreign modules, and broader solver coverage. See `compiler/README.md` for the supported subset and deviations.

## 2. Recommended implementation language

The long-term reference compiler should use Rust unless there is a strong reason not to:

- ownership and lifetimes are a good fit for a compiler’s arena/IR work;
- excellent parser, diagnostics, and testing libraries;
- straightforward C ABI and LLVM/WASM integration;
- the team can reuse Rust knowledge while designing away Rust’s user-facing lifetime burden.

This is a recommendation, not a conformance requirement. An implementation in C++, Go, OCaml, or a bootstrapped Cerulean is allowed if it passes conformance. The checked-in bring-up implementation is Python so the front end and semantics can be exercised without a Rust toolchain; it is not the production backend plan.

## 3. Future repository layout

```
.
├── README.md
├── spec/                       normative specification (current)
├── docs/                       informative design and implementation notes
├── examples/                   illustrative Cerulean programs
├── compiler/
│   ├── Cargo.toml              workspace
│   ├── crates/
│   │   ├── ceru-syntax/        lexer, CST, parser, formatter
│   │   ├── ceru-diagnostics/   codes, spans, fixes, JSON emission
│   │   ├── ceru-hir/           name resolution, module graph, HIR
│   │   ├── ceru-types/         type checker, inference, interfaces
│   │   ├── ceru-own/           ownership, moves, borrows, drop
│   │   ├── ceru-caps/          capability graph, policy
│   │   ├── ceru-contracts/     contract elaboration, SMT bridge
│   │   ├── ceru-ir/            typed IR, verifier, serialization
│   │   ├── ceru-codegen-c/     C backend / bootstrap
│   │   ├── ceru-codegen-llvm/  LLVM backend
│   │   ├── ceru-codegen-wasm/  WASM backend
│   │   ├── ceru-ffi/           foreign manifests, ABI checks, shims
│   │   ├── ceru-agent/         JSON-RPC, valid_next, context, impact
│   │   ├── ceru-build/         manifest, lockfile, cache, reproducibility
│   │   ├── ceru-test/          test runner, generators, shrinking
│   │   └── ceru-cli/           `ceru` binary
│   └── tests/                  compiler unit/integration tests
├── stdlib/                     Cerulean standard library source
├── conformance/                language conformance suite
└── benchmark/                  Cerulean-native suite (native/), major-language comparison (comparative/), compiler suite (compiler/), and legacy LLVM runtime experiment; CADS tracks remain planned
```

The existing `spec/` and `examples/` remain at the root. Do not duplicate normative rules into compiler comments; link to the spec.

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

- Work from the CST to preserve comments.
- Emit canonical form deterministically.
- Verify idempotence on every test input.
- `ceru fmt --check` compares canonical output to source.
- Never reorder declarations; sort imports.

### 5.4 Module graph and name resolution

- Validate module declaration against file path.
- Resolve imports; reject cycles with the full path.
- Bind names with explicit visibility.
- Reject shadowing.
- Build a symbol table with fully qualified names and source spans.
- Compute a reverse dependency graph for `impact` and `test --affected`.

### 5.5 Type checker

- Check function bodies against declared signatures.
- Bidirectional inference for locals, closure params, `if`, `match`, literals, and generic calls.
- No whole-program inference; no turbofish.
- Nominal types; interface coherence; object safety.
- Exhaustive match; definite initialization; all paths return/checked.
- `unknown` as a closed tagged union; `dyn` as an interface object.
- Emit `E02xx` with expected/found and a fix where possible.

### 5.6 Ownership checker

This is the hardest phase. Implement it as a dataflow analysis over places.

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

Use property-based tests on generated small programs to check the invariants. Differential-test against a reference interpreter.

### 5.7 Capability checker

- Build a `CapGraph` per function from parameters, receivers, captured values, and callees.
- Treat `dyn` calls and function values conservatively.
- Propagate capability requirements through generics and closures.
- Reject a capability operation when the capability is not in scope.
- Check attenuation: the derived capability’s scope must be a subset of the original.
- Check policy: denied capabilities fail before code generation.
- Emit `E05xx` with the missing capability and propagation path.

### 5.8 Contracts and resource analyses

- Elaborate `requires`, `ensures`, `invariant`, `old`, `result`, `implies` into typed IR.
- Insert entry checks and return checks, including `try` early returns.
- Restrict contract expressions to `@pure`, allocation-free, panic-free functions.
- Implement `@no_alloc` as allocation reachability over the call graph.
- Implement `@no_panic` as panic reachability.
- Implement `@pure` as the conjunction of no capabilities, unsafe, I/O, mutable globals, allocation, and panic.
- For `ceru prove`, lower a contract subset to SMT; return proved/counterexample/unknown.

### 5.9 Typed IR

The IR should preserve:

- types and generic instantiations;
- ownership modes, moves, borrows, drops;
- capability requirements;
- contract checks;
- unsafe/foreign/asm boundaries;
- source spans and symbol IDs;
- canonical hashes.

Add an IR verifier that rejects a lowering that drops a safety-relevant node. A backend must not be able to “forget” a capability check.

### 5.10 Backends

Start with a C backend for bring-up:

- lower safe Cerulean to C with explicit ownership/drop calls;
- emit capability checks at API boundaries;
- emit contract checks and panic/abort paths;
- link foreign C objects;
- preserve debug spans.

Then add LLVM for performance and WASM for sandboxing. Keep the C backend as a portability and differential-testing oracle.

## 6. Diagnostics engine

- Central `DiagnosticSink` with stable ordering and deduplication.
- Codes from `spec/diagnostics/catalog.md`.
- Spans from `FileId` + byte offsets.
- Fixes as data; never format text into an edit.
- `--max-errors` and cascade suppression.
- JSON emission validated against `spec/diagnostics.schema.json`.
- `ceru explain` generated from the catalog.
- Every diagnostic gets a golden test and, if fixable, a fix test.

## 7. FFI orchestration

- Parse `foreign` declarations into `ForeignDecl` with ABI types.
- Generate a C header/shim for C++/Rust as needed.
- Invoke pinned Clang/rustc/assembler with declarative flags.
- Validate layout/size/alignment and symbol existence.
- Catch C++ exceptions/Rust panics at the shim; convert to error codes.
- Map foreign diagnostics to `F0xxx` with both foreign and Cerulean spans.
- Build a `ForeignManifest` with trust mode and ABI hash.
- For `trust = "sandbox"`, compile to WASM and generate an import allowlist.
- Record everything in the build certificate and `ceru audit`.

## 8. Build system

- Parse `cerulean.toml`; resolve dependencies by version + hash.
- Write a lockfile; never fetch during build.
- Compute a content-addressed query key per module and foreign unit.
- Cache parse/type/ownership/caps/contract results separately.
- Invalidate on source, lockfile, toolchain, target, profile, policy changes.
- Remap paths; sort outputs; no timestamps.
- `ceru build --repro` builds twice and compares hashes.
- `ceru verify` runs fmt/check/tests/policy and emits one report.

## 9. Agent server

`ceru agent` is a JSON-RPC server over stdio. Start with:

- `check` — diagnostics;
- `context` — token-budgeted symbol packet;
- `impact` — semantic change set;
- `valid_next` — grammar/type/borrow state;
- `verify` — full report;
- `fix` — dry-run/apply;
- `checkpoint`/`restore`.

Keep the CLI and JSON-RPC on the same query layer; do not implement two semantic engines. The LSP is a third adapter over the same layer.

## 10. Testing strategy

### Unit and golden tests

- Lexer token streams, including raw blocks.
- Parser CST/AST for every syntax form.
- Formatter idempotence and comment preservation.
- Diagnostic JSON against the schema.
- Type/ownership/capability fixtures.
- ABI layout fixtures.

### Property tests

- Generated small programs for ownership invariants: no double drop, no use-after-move, no conflicting borrows accepted.
- Formatter round-trip: `fmt(parse(fmt(x))) == fmt(x)`.
- Parser: no panic on arbitrary UTF-8; errors are diagnostics, not crashes.
- Capability graph: attenuation only shrinks.
- Deterministic builds: two runs produce identical hashes.

### Differential tests

- Reference interpreter vs. C backend vs. LLVM backend on the same programs.
- C ABI layouts vs. Clang.
- Contract checker vs. SMT solver on small formulas.
- `ceru context` vs. hand-written expected packets.

### Agent tests

- Run a scripted agent through `check`/`fix`/`verify` and assert it reaches green.
- Validate every JSON output against the schemas.
- Measure repair turns and token cost on a small CADS pilot.

## 11. Milestones

### M0 — Skeleton

- workspace, CI, spec links;
- lexer for a small subset;
- diagnostic sink;
- parser for `module`, `fn`, `let`, `var`, calls, literals, `return`;
- formatter;
- `ceru check` JSON.

### M1 — Types

- structs, enums, interfaces, generics;
- local inference;
- `Option`, `Result`, `try`;
- exhaustive match;
- `E02xx` diagnostics with fixes.

### M2 — Ownership

- places, moves, `inout`, `take`, `&place`;
- drop insertion;
- borrow conflicts;
- no returned/stored views;
- `E03xx` diagnostics.

### M3 — Capabilities and contracts

- `Caps`, capability interfaces, attenuation, policy;
- `requires`/`ensures`/`invariant`;
- property tests with fakes;
- `@no_alloc`, `@no_panic`, `@pure`.

### M4 — C backend and FFI

- compile hello world and the ownership examples;
- C foreign block and safe wrapper;
- ABI layout checks;
- `ceru run`, `ceru build`, `ceru verify`.

### M5 — Agent protocol

- `context`, `impact`, `valid_next`;
- `ceru fix --safe`;
- checkpoints;
- JSON-RPC server.

### M6 — C++/Rust/asm and sandbox

- C++/Rust shims;
- assembly modules and inline asm;
- WASM trust mode;
- audit manifest.

### M7 — CADS pilot

- 20–50 tasks across greenfield, repair, FFI, ownership;
- restricted Rust/TypeScript/Go/Python baselines;
- ablations A1–A5;
- publish results and revise.

## 12. First ten implementation tasks

1. Freeze `grammar.ebnf` plus the §4.6.1 disambiguation rules; validate with parser golden tests and an ambiguity checker. A parser generator is optional analysis, not the normative parser.
2. Implement the lexer with raw `code` blocks and spans.
3. Implement the CST/parser for module, fn, let/var, expressions, and return.
4. Implement canonical formatting and idempotence tests.
5. Implement the diagnostic sink and JSON schema validation.
6. Implement `ceru check` for parse-only programs.
7. Implement name resolution and module path validation.
8. Implement the type checker for primitives, functions, structs, enums, and `Result`.
9. Implement the ownership checker for locals, moves, and `inout`/`take`.
10. Implement the C backend for hello world and `ceru verify`.

## 13. Performance plan

- Measure from the first vertical slice, not after the language is complete.
- Keep the parser and formatter linear in input size.
- Use arenas and interning; avoid cloning ASTs.
- Cache query results by content hash.
- Parallelize independent modules and foreign units.
- Keep diagnostics streaming but sort only at the end.
- Profile the agent loop: check + format + test. Optimize the common path.
- Publish two runtime records separately: the reference LLVM pipeline against
  C/Rust (§13.10.3) and the self-hosted C backend against the major languages
  (§13.10.5). Never substitute the bootstrap profile for the reference target.
- Treat the current bootstrap gap as measured work: the self-hosted C backend
  is about 28–34x slower than Rust, C++, C, and Go on the geometric mean. The
  remediation path is typed/LLVM code generation and numeric fast paths, not a
  weaker benchmark.

## 13a. Self-hosting bring-up

A self-hosted bootstrap compiler now lives under `bootstrap/`. It implements a
front end (lexer, recursive-descent/Pratt parser), conservative checks (names,
duplicates, arity, immutability, conditions, fields, match exhaustiveness,
basic primitive types), module and directory loading, closures, C/C++ foreign
modules, link discovery, native run/test harnesses, and a C emitter over the
dynamic runtime. Stage 0 is built by the Python reference implementation;
stage 1 builds itself; stage 1 and stage 2 generated C are byte-identical. The
module graph includes `std.collections`, `std.path`, and `std.text`, so
standard library source is part of the fixpoint. It also checks the complete
examples tree and builds both the GUI studio and VLC-style applications.

Remaining work before the bootstrap compiler could replace the Python front
end:

- complete ownership/borrow-conflict analysis (moves, definite initialization,
  `inout`/`take`, and view restrictions are implemented), capability-type flow,
  contract-purity, and interface conformance checking;
- evaluation of `ensures`/`old`/`result` (only `requires` is emitted today);
- async, foreign Rust/assembly, and inline assembly;
- a full canonical-layout formatter (the current self-hosted formatter is a
  whitespace/indent normalizer) and a broader agent protocol (check/fmt/verify/
  agent JSON are implemented);
- typed/optimizing code generation: the self-hosted C backend is a
  dynamic-value backend; the checked-in comparative suite measures it about
  28–34x slower than Rust, C++, C, and Go on the geometric mean, far behind the
  reference LLVM pipeline;
- lower memory use and incremental caching (C emission peaks near 1.3 GiB
  and re-parses the module graph from source);
- a plan for the checked-in runtime ABI, which remains the trust base.

The bootstrap profile is defined in [`../spec/17-self-hosting.md`](../spec/17-self-hosting.md);
its declared subset and memory/output bounds are in
[`../bootstrap/README.md`](../bootstrap/README.md). Level 8 is a self-hosting
profile, not evidence for Levels 0–7.

## 14. Risks

- The ownership checker can become a research project. Start with the restricted model in the spec; do not add lifetimes to “fix” limitations.
- The type checker can accidentally grow global inference. Keep signatures authoritative.
- FFI can consume the schedule. Ship C first; C++/Rust/asm after the vertical slice.
- The agent protocol can drift from the compiler. Use one query layer and schema tests.
- The language can overfit to one model. Measure across models and keep the spec model-agnostic.
- Contract proving can become a solver project. Start with runtime checks and a small SMT subset.
- A dynamic-value bootstrap backend can hide type and ownership bugs that the
  static language promises to catch. Keep the bootstrap checker's unchecked
  areas declared, and keep the reference checker authoritative until the
  self-hosted checker proves the same invariants.
- The bootstrap runtime leaks allocations by design. Checking the compiler
  peaks near 0.8 GiB and emitting C near 1.3 GiB in the development
  environment. Bound diagnostics, keep parser progress checks, and treat
  memory as a bring-up constraint rather than a production performance claim.

## 15. Definition of done for the first public compiler

- A real program using structs, enums, `Result`, ownership, capabilities, and a C FFI wrapper compiles and runs.
- `ceru check`, `fmt`, `fix`, `test`, `verify`, `context`, and `impact` work.
- Diagnostics validate against the schema; at least the catalogued common errors have fixes.
- The C backend and interpreter agree on the example suite.
- Builds are deterministic; `ceru build --repro` passes.
- A CADS pilot is published, including failures.
- The README no longer says “no compiler”; it links to the implementation and conformance results.

Current bring-up status: front end, checker, interpreter, LLVM IR/C/WASM
backends, C/C++ FFI, pure source standard library, software-rendered examples, tests,
schema-shaped diagnostics/verify reports, manifest/lockfile resolution,
SMT-style contract proving, native pthread task scopes, a Cerulean-only
comprehensive benchmark suite (ten Benchmarks Game tasks, systems workloads,
and compiler workloads), the CLI/agent subset, and a self-hosted bootstrap
compiler with a verified stage-0 → stage-1 → stage-2 fixpoint exist. The
self-hosted compiler is the default implementation for compiler commands.
Remaining for the definition above: the CADS pilot and the broader
language/runtime features listed as deviations. LLVM, C, and WASM artifacts
are tested on the core examples and standard library; LLVM and C backends are
checked for differential output. The primary absolute record is
[`../benchmark/native/results/latest.md`](../benchmark/native/results/latest.md);
it records self-hosted runtime, build latency, binary size, peak RSS, raw
samples, confidence intervals, checksums, and compiler workloads with no
other-language implementation. The major-language comparison is
[`../benchmark/comparative/results/latest.md`](../benchmark/comparative/results/latest.md);
it currently reports the self-hosted C backend at roughly 0.029–0.036x the
Rust/C++/C/Go geometric mean (28–34x slower) and faster than Python only on the
geometric mean. The legacy cross-language
[`../benchmark/results/latest.md`](../benchmark/results/latest.md) remains the
`spec/13-evaluation.md` §13.10.3 reference-LLVM runtime experiment; its
geometric-mean ratio is 0.942x with a [0.795, 1.073] interval. The self-hosted
comparative result MUST NOT be substituted for that target.
