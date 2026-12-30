# 15 — Risks, open questions, and roadmap

## 15.1 Risks

1. **Training-data scarcity.** Cerulean is absent from pretraining. Mitigations: familiar surface, Rosetta corpus, machine-readable spec, fine-tuning experiment. Still the largest adoption risk.
2. **No lifetimes is restrictive.** Returning views, self-referential structs, and lending iterators are unavailable in safe code. Agents may over-clone, over-index, or reach for `unsafe`. The standard library must provide arena/index patterns and clear diagnostics.
3. **Capability plumbing is verbose.** Every effectful function needs a capability parameter. Attenuation and bundles help, but easy tasks may pay a token tax. The benchmark must measure this.
4. **C++ interop is C-ABI-only.** Agents must write shims for classes, templates, and exceptions. That is real work; the alternative is ABI fragility.
5. **Native foreign code is a trust boundary.** Sandboxed WASM is safer but slower and less capable. Policy must default to sandbox for agent-generated foreign code.
6. **Contracts can be expensive.** Runtime checks and invariants add overhead. The optimizer must prove and elide; `@unchecked` must remain audited and rare.
7. **Compile speed.** Monomorphization, borrow checking, and contracts can slow builds. Incremental, query-based compilation is mandatory.
8. **Benchmark validity.** Models, harnesses, and tasks drift. Pre-registration, held-out tasks, and multiple seeds are required.
9. **Tooling quality.** The language is only as good as its reference diagnostics and formatter. A slow or ambiguous `ceru` fails the thesis.
10. **“Provably better” overreach.** Universal dominance is not provable. The project must publish the scoped contract and its failures.
11. **Ecosystem.** A systems language needs a standard library, package registry, build tooling, and bindings. Agents can port libraries, but the core must be usable first.
12. **Async complexity.** Borrows across `await`, cancellation, and executor choice are hard. v0.1 restricts async to avoid a second ownership model.
13. **Self-hosting can overclaim.** A compiler written in Cerulean but backed by a dynamic runtime and a partial checker may pass a fixpoint while missing the language's static guarantees. The Level 8 profile is therefore separate from Levels 0–7 ([`CONFORMANCE.md`](CONFORMANCE.md)), requires declared unchecked areas, and does not count as conformance evidence for them.
14. **The bootstrap runtime is far from native performance.** Checked-in
    comparative records (indexed in
    [`docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) and summarized in §14.6)
    show the self-hosted C and LLVM backends far from the native target; the
    current default machine backend has no checked-in comparative report yet.
    A self-hosted fixpoint is not evidence of runtime viability. Mitigation:
    keep the reference LLVM target separate, publish all records with backend
    provenance, add machine-backend measurements, and close the gap with
    typed/native code generation and measured fast paths before claiming
    systems readiness.
15. **Verification-proof gap and cost.** The normative Lean formalization
    (`spec/lean/`) and the Level 9 obligations make verification machinery
    mandatory, but the current B0 and legacy compilers do not yet emit
    Lean-checked program certificates or carry refinement proofs for every
    compiler phase, backend, and runtime path. Proof engineering for code
    generation, runtime behavior, and all target profiles is substantial.
    Mitigation: keep the spec formalization green (`lake build`, no
    `sorry`/`admit`/project axioms/`sorryAx`), require certificate/refinement
    proofs per claimed profile, publish declared trust gaps, and never claim
    Level 9 or “100% formally verified” until the proofs are supplied and
    checked.

## 15.2 Open questions

- Should private function return types be inferable? v0.1 requires explicit signatures for all functions; this may be relaxed if agent-cost data supports it.
- Should `print` require a `Stdio` capability? v0.1 exempts stdout/stderr to keep hello-world and CLI code cheap; the authority theorem documents the exception.
- Should capabilities be linear (must be explicitly consumed) rather than shareable handles? v0.1 uses shareable, attenuable handles; linearity may improve revocation and audit.
- Should `&place` support exclusive local views? v0.1 supports shared views only; `inout` parameters and methods cover mutation.
- Should contracts be runtime-checked in release for private functions, or only public boundaries? v0.1 checks public boundaries; private checks are debug/test plus proven elision.
- Should `@derive` be expanded beyond the closed set? Each addition weakens “no macros”; the bar is high.
- Should async be core or a library? v0.1 defines syntax and structured-task restrictions; the executor is a capability/library.
- Should the language expose a `valid_next` tokenizer hook directly, or only grammar/type state? v0.1 exposes state; tokenizer mapping is external.
- Should C++ interop eventually support a stable subset of the Itanium ABI, or remain C-ABI-only? v0.1 says C-ABI-only.
- Should the standard library use monomorphization everywhere, or dictionary passing for binary size? v0.1 leaves this to the implementation if semantics and targets are preserved.

## 15.3 Roadmap

### Phase 0 — Specification and formal core

Deliverables:

- complete normative grammar;
- diagnostics schema and catalog;
- ownership/capability/foreign rules;
- full-language Lean 4 formalization (`spec/lean/`) building with `lake build`
  and no `sorry`/`admit`/project axiom/`sorryAx`, including the master theorem
  `Cerulean.cerulean_safe_code_verified`;
- pre-registered CADS protocol;
- examples and conformance fixtures.

Exit criteria:

- grammar plus disambiguation rules have no unresolved ambiguity; parser golden tests and an ambiguity checker agree;
- schema and fixtures validate;
- the Lean project builds green; master theorem axiom audit shows no
  `sorryAx`/non-kernel axiom; every normative language feature has a
  formalization entry;
- an independent implementer can answer syntax/type/ownership questions from the spec.

### Phase 1 — Bootstrap compiler

Deliverables:

- lexer/parser/CST;
- canonical formatter;
- name resolution and module graph;
- type checker;
- ownership/borrow checker;
- C backend or LLVM;
- C FFI;
- CLI: `check`, `fmt`, `fix`, `test`, `verify`;
- JSON diagnostics with fixes;
- context packets;
- a self-hosted B0 compiler with a stage 0 → stage 1 → stage 2 → stage 3
  fixpoint (stage 2 == stage 3; the checked-in stage 1/2/3 also compare equal)
  under the Level 8 profile ([`CONFORMANCE.md`](CONFORMANCE.md)).

Exit criteria:

- real programs compile and run;
- safe-code examples pass;
- diagnostics have stable codes and machine fixes;
- `ceru verify` is one command with one result;
- formatter is idempotent on the example corpus;
- compiler phases, backends, and runtime paths claimed for verification carry
  Lean refinement proofs as required by Level 9.

### Phase 2 — Safety and authority

Deliverables:

- contracts, invariants, property tests;
- capability interfaces, attenuation, policy;
- `@no_alloc`/`@no_panic`/`@pure`;
- C++/Rust/asm foreign modules;
- WASM sandbox for foreign code;
- audit manifest;
- impact analysis and checkpoints.

Exit criteria:

- safe core properties hold under tests and the reference checker;
- foreign trust boundaries are explicit;
- policy denial prevents codegen;
- capability graph is complete on the example corpus;
- audit output is SARIF/JSON.

### Phase 3 — Performance and ecosystem

Deliverables:

- LLVM release backend;
- incremental query compiler;
- async/concurrency;
- standard library;
- package registry/vendoring;
- LSP/MCP adapters;
- documentation generator.

Exit criteria:

- compile-latency targets are met on a 100k-line project;
- stdlib covers common systems tasks;
- context/impact are useful on large repositories;
- package builds are hermetic and reproducible;
- FFI overhead is within the declared margin;
- the self-hosted comparative gap is narrowed and republished, or the
  bootstrap backend remains explicitly labeled non-production.

### Phase 4 — Dominance evaluation

Deliverables:

- Rosetta corpus;
- tokenizer study;
- fine-tuning experiment;
- CADS benchmark with ablations;
- published results and artifacts;
- language revisions or a documented failure.

Exit criteria:

- the formal properties hold;
- CADS results meet or fail the pre-registered thresholds with confidence intervals;
- ablations identify which features matter;
- the outcome is published, including negative results.

## 15.4 Kill criteria

The normative kill criteria are in
[`13-evaluation.md`](13-evaluation.md) §13.9. They are not duplicated here.
A kill criterion is a successful experiment, not a failure of the project.

## 15.5 Next implementation actions

1. Keep the 2026-12 intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`, declared intrinsic registry, path-like `link` rejection `E0806`, retirement of ambient `Raw.*`) enforced by self-hosted B0 and reflected in the examples; the legacy Python compiler does not enforce the newest rules and MUST NOT be cited as evidence for them.
2. Measure and publish the current default machine backend in the native and comparative suites; close the runtime gap with typed/native code generation and fast paths.
3. Keep the replacement-deviations count at 0 (`bootstrap/DEVIATIONS.md`): self-hosted WASM, manifest/lockfile/vendor/package commands, and the additional agent JSON-RPC methods are implemented; cover them in product and differential tests.
4. Complete the Level 7 media/profile work: decoded audio/video frames with a host codec engine beyond the current header/state/screenshot example; `std.simd` and `std.gpu` now exist.
5. Close the remaining B0 gaps listed in `bootstrap/README.md` and §17.4 — partial alias/lifetime inference beyond last-use extents, least-authority analysis for indirect/dynamic dispatch, the documented raw-loader limits, and fast-math lowering beyond the machine backend — while keeping unsupported constructs explicitly declared.
6. Implement the Level 9 Lean verification path: emit Lean-checked `AllProperties` certificates for accepted safe programs, discharge compiler phase/backend/runtime refinement proofs, bind proof digests into verify/build/attest outputs, and add negative certificate/proof tests; until then keep B0/legacy claims explicitly below Level 9.
7. Run the first CADS pilot, publish the failures, and revise.
8. Regenerate benchmark reports with exact current-compiler provenance, including default-machine comparative and native records, and keep the Level 8 fixpoint evidence green (`bootstrap/fixpoint.md`, `docs/BENCHMARKS.md`).

See [`../docs/IMPLEMENTATION.md`](../docs/IMPLEMENTATION.md) for a concrete compiler/toolchain plan.
