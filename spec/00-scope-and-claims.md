# 00 — Scope and claims

## 0.1 Status

This is the v0.1 specification of Cerulean. It is normative for syntax, static semantics, the safe ownership model, capability confinement, foreign boundaries, and the agent-facing diagnostic protocol. It is backed by the self-hosted B0 reference compiler under `bootstrap/` and a retained first-generation implementation under `legacy/compiler/`; neither claims full conformance. B0 implements the 2026-12 intrinsic/ABI/numeric rules for its supported backends, WASM, manifest/lock/vendor handling, the full 12-method agent RPC, `static mut` behind `unsafe`, C/C++/Rust/asm foreign modules, and least-authority checks for public functions and methods. Declared reference-profile gaps remain — partial alias/lifetime inference beyond last-use extents, no indirect/dynamic-dispatch least-authority check, no sandboxed foreign/WASM import allowlist, fast-math lowering only on the machine backend, and raw-loader limits (no symbol versioning, skipped glibc init, hash-only SONAME dedup) — and are listed in `bootstrap/README.md` and [`17-self-hosting.md`](17-self-hosting.md) §17.4.

The specification is intentionally implementation-oriented. Where a design choice is not yet proved, it is stated as a target or an open question in [`15-risks-and-roadmap.md`](15-risks-and-roadmap.md), not hidden as a guarantee.

The formal core and safety guarantees are mechanized in Lean 4 under [`lean/`](lean/) and are normative ([`12-formal-core.md`](12-formal-core.md), [`19-lean-verification.md`](19-lean-verification.md)). Every language feature in Chapters 04–11 and 16–18 has a formalization entry; the master theorem `Cerulean.cerulean_safe_code_verified` composes the component proofs. An implementation claiming that safe Cerulean code is formally verified **MUST** satisfy the Lean-verified profile (Level 9 in [`CONFORMANCE.md`](CONFORMANCE.md)): accepted safe programs carry Lean-checked certificates, and every compiler phase, backend, and runtime path claimed carries Lean refinement proofs. The checked-in B0 and legacy compilers do not yet carry those proofs and therefore do not claim Level 9 or formal verification of safe code.

## 0.2 Scope

Cerulean is a compiled systems language for programs that need:

- native or WASM execution;
- predictable memory layout and no mandatory garbage collector;
- memory safety without lifetime annotations;
- explicit authority over filesystem, file mapping, network, processes, environment, clock, randomness, arguments, stdin, concurrency, and accelerator/device resources;
- reliable interoperation with C, C++, Rust, and assembly through a specified ABI and runtime profile;
- machine-readable compiler output that an AI agent can use without an editor or LSP;
- deterministic builds and a single verification gate.

The primary users are AI coding agents operating through tools, and humans reviewing, debugging, and governing the resulting software. The language is designed to be readable by humans, but agent cost and correctness are first-class design constraints.

## 0.3 Non-goals

Cerulean v0.1 is not:

- a drop-in replacement for C++ or a full C++ ABI interop layer;
- a dynamically typed scripting language;
- a proof assistant or a dependently typed surface language for users (Lean verification is internal to the language's definition and implementation, not a surface proof syntax);
- a replacement for an operating system sandbox;
- a guarantee that AI-written programs are functionally correct;
- a universal “best language” for every task;
- a finished standard library or ecosystem.

C++ classes, templates, and exceptions across the boundary are out of scope for v0.1. C++ code is compiled and exposed through C ABI shims. Direct Rust ABI interop is also out of scope; Rust code is exposed through `extern "C"` shims.

## 0.4 Claim A — mechanical guarantees

Safe Cerulean is specified to have all of the following:

1. **Deterministic parse.** The grammar plus the statement/expression disambiguation rules produce at most one CST; every accepted source has exactly one. The reference parser is a hand-written recursive-descent/Pratt parser; the grammar is not claimed to be LR(1). There is no automatic semicolon insertion, no significant whitespace/indentation, and no user macro expansion. The only lexical mode switch is the explicitly terminated `code LANG ... end LANG` foreign block.
2. **Sound optional typing.** Every expression is statically typed. Annotations are optional on local bindings and closure parameters but mandatory on function signatures, fields, interfaces, constants, and foreign declarations. There is no `any`. `unknown` is a closed dynamic data type that must be narrowed before use. `as` is lossless, `as?` is checked, and `as!` is unsafe; default `f32`/`f64` semantics are IEEE-754 with opt-in `@fastmath`.
3. **Memory safety without lifetimes.** Safe code has no use-after-free, double-free, use-after-move, dangling borrow, mutable aliasing, or data race. Borrows are second-class, cannot escape their extent, and require no lifetime annotations. `Drop` runs exactly once.
4. **Authority confinement.** Safe code cannot perform filesystem, file-mapping, network, process, environment, clock, randomness, spawn, argument, stdin, or accelerator/device operations without a capability value. There is no global capability constructor. Attenuation cannot widen authority. stdout/stderr, allocation, and panic are documented ambient exceptions.
5. **FFI isolation.** Foreign functions, compiler/runtime intrinsics, inline assembly, and unsafe functions are callable only through `unsafe "reason"` blocks. Foreign declarations use checked ABI types, target ABI/runtime profiles, and an intrinsic registry, and are recorded in the audit manifest. Native foreign code remains a trust boundary.
6. **Deterministic build.** The build output and diagnostics are a pure function of source, lockfile, toolchain versions, target triple, runtime profile, ABI manifest, fast-math mode, profile, and policy. No network, clock, randomness, locale, hostname, or absolute path affects the result. Deterministic builds do not imply bit-identical execution across different runtime libraries or accelerators; such reports must name their runtime environment and tolerance under [`13-evaluation.md`](13-evaluation.md) §13.11.
7. **Canonical form.** `ceru fmt` is deterministic, semantics-preserving, and idempotent. `ceru verify` requires canonical form, a single exit code, and one JSON report.
8. **Lean formal verification of all safe code.** All properties 1–7 — and the language features on which they depend — are machine-checked theorems in the Lean 4 project under [`spec/lean/`](lean/), including the full surface syntax, typing judgments, progress and preservation, ownership, capability confinement, contract enforcement, effect/resource analyses, numeric semantics, concurrency, modules/build determinism, foreign/ABI/intrinsic/asm boundaries, and the agent/trust protocol. Every accepted safe program **MUST** be covered by a Lean-checked `AllProperties` certificate; every compiler phase, backend, and runtime behavior claimed **MUST** carry a Lean refinement proof. The master theorem is `Cerulean.cerulean_safe_code_verified` ([`12-formal-core.md`](12-formal-core.md) §12.7–§12.8). Implementations without these proofs **MUST NOT** claim Level 9, “100% formally verified”, or that safe code is formally verified.

These properties are verified in the full-language Lean formalization in [`12-formal-core.md`](12-formal-core.md) and [`19-lean-verification.md`](19-lean-verification.md). They are claims about safety, authority, contracts, determinism, and compiler/runtime refinement, not claims about functional correctness or agent intelligence.

## 0.5 Claim B — agent dominance contract

Let:

- \(S_L\) be the task success rate for language \(L\);
- \(C_L\) be normalized cost: tokens, tool calls, wall time, and human review, weighted by the evaluation protocol;
- \(\mathcal B\) be a pre-registered baseline set including restricted Rust, TypeScript strict, Go, and Python.

Cerulean is **\((\delta,\varepsilon)\)-dominant** over \(\mathcal B\) if, for every \(L \in \mathcal B\),

\[
S_C \ge S_L - \delta
\quad\text{and}\quad
C_C \le (1-\varepsilon) C_L
\]

or, at equal cost,

\[
S_C \ge S_L + \delta.
\]

The initial targets are:

- \(\delta = 0.02\) (no more than 2 percentage points worse on success);
- \(\varepsilon = 0.15\) (at least 15% lower cost);
- 95% confidence intervals on paired tasks;
- no regression in safety or runtime beyond declared margins.

The full protocol, tracks, ablations, and statistics are in [`13-evaluation.md`](13-evaluation.md).

## 0.6 Falsification

The claim fails if any of the following occurs:

1. A baseline beats Cerulean by more than \(\delta\) on a primary track at lower cost.
2. The formal properties in [`12-formal-core.md`](12-formal-core.md) do not hold for the safe core.
3. The observed advantage disappears when the agent-first features are ablated, indicating the result was caused by novelty, a stronger standard library, or benchmark bias rather than the language design.
4. Native foreign code or `unsafe` use accounts for most of the measured success, meaning the safe language did not carry the result.
5. The implementation cannot meet the compile-latency targets, so agents pay more in build loops than they save in tokens or repairs.
6. The Lean formalization fails to build, contains `sorry`/`admit`/project-declared axioms or `sorryAx`, omits a normative language feature, or a claimed theorem is false/unproved.
7. An accepted safe program lacks a Lean-checked `AllProperties` certificate, or a claimed compiler phase, backend, or runtime path lacks its Lean refinement proof (including an implementation claiming Level 9/100% formal verification without satisfying Chapter 19 §19.5).

Falsification is a feature. It prevents the project from becoming a slogan.

## 0.7 What “provably better” does not mean

No language can be proven better for all AI agents and all tasks. A proof would require a formal model of arbitrary neural policies, an open-ended task distribution, and training-data effects that change with every model release. Any claim of universal superiority is marketing.

Cerulean instead separates:

- **proofs about the language**, which are possible for syntax, types, ownership, authority, and determinism;
- **measurements of agents using the language**, which are empirical and must be pre-registered, replicated, and reported with failures.

The phrase “optimized for agents” is therefore not a vibe. It means every design decision must either remove a specified failure mode or improve a measured metric, and the evaluation must be able to show that.

“Provably better” also does not mean native runtime parity. Checked-in
comparative results and their compiler/backend provenance are indexed in
[`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) and the benchmark READMEs; the
current default machine backend has no checked-in cross-language report yet.
The runtime target in [`13-evaluation.md`](13-evaluation.md) §13.10.3 applies
to the reference LLVM pipeline, measured separately from self-hosted bootstrap
records, and the self-hosted comparative results do not yet meet it. The gaps
are published rather than hidden.

## 0.8 Success criteria for the specification

This specification is successful when:

1. An independent implementer can build a lexer, parser, formatter, type checker, ownership checker, capability checker, diagnostic engine, and CLI from the normative artifacts without asking design questions that the spec leaves unanswered.
2. A conformance suite can be generated from the grammar, diagnostic catalog, schema, and examples.
3. The safe-language theorems are mechanized in Lean 4 (`spec/lean/`), build with `lake build` with no `sorry`/`admit`/project axiom/`sorryAx`, cover all language features, and connect compiler and runtime behavior to the verified semantics through Lean-checked refinement proofs and program certificates.
4. The evaluation protocol can be run without changing the language after seeing results.
5. A reasonable implementer can explain why each major feature exists and what failure mode it addresses.

## 0.9 Relationship to implementation

The specification is normative; [`../docs/IMPLEMENTATION.md`](../docs/IMPLEMENTATION.md) is an informative blueprint. If they conflict, the specification wins. The implementation plan may suggest crate boundaries, data structures, and milestones, but it does not add language features.

## 0.10 Editions and compatibility

Before v1.0, breaking changes are allowed but must be documented in the changelog and reflected in the grammar, schema, catalog, and conformance suite. After v1.0:

- an edition may add syntax or standard-library APIs;
- an edition may not silently change the meaning of existing safe code;
- diagnostic codes are stable;
- old editions remain compilable by the reference toolchain;
- the formatter has one canonical style for all editions, unless an edition explicitly changes it.
