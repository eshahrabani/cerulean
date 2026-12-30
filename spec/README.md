# Cerulean specification v0.1

This directory is the normative specification of Cerulean. It is written to be implementable: syntax has a machine-readable grammar, diagnostics have a stable schema and catalog, semantics have explicit ownership and capability rules, and conformance requirements define what an implementation must pass.

## Normative language

- **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, and **MAY** are used as in RFC 2119.
- A **safe program** is one containing no `unsafe` block, no foreign or intrinsic call, no inline asm, and no `static mut` access.
- A **conforming implementation** is defined in [`CONFORMANCE.md`](CONFORMANCE.md). An implementation may be partial, but it must not claim conformance for a level it does not pass.

## Reading order

| Chapter | Contents |
|---|---|
| [00 — Scope and claims](00-scope-and-claims.md) | What is specified, what is not, and the two-part “provably better” claim |
| [01 — Evidence](01-evidence.md) | Research findings that drive the design |
| [02 — Principles](02-principles.md) | P1–P7 and the feature-admission test |
| [03 — Overview](03-overview.md) | The language in one page |
| [04 — Lexical and syntax](04-lexical-and-syntax.md) | Lexing, grammar properties, mandatory forms, canonical formatter |
| [05 — Types](05-types.md) | Optional annotations, nominal types, generics, `unknown`, numeric semantics |
| [06 — Ownership](06-ownership.md) | Places, moves, `inout`/`take`, scoped views, no lifetimes, unsafe, concurrency |
| [07 — Errors and contracts](07-errors-contracts.md) | `Result`, `try`, panic policy, contracts, tests, resource analyses |
| [08 — Capabilities](08-capabilities.md) | Authority as a value, attenuation, policy, sandboxing |
| [09 — Modules and builds](09-modules-and-builds.md) | One file = one module, imports, manifest, determinism, backends |
| [10 — Foreign code and assembly](10-foreign-and-asm.md) | C/C++/Rust/asm islands, C ABI, inline asm, trust boundaries |
| [11 — Agent interface](11-agent-interface.md) | CLI and 12-method agent RPC, diagnostics, fixes, context, impact, valid-next, checkpoints/restore |
| [12 — Formal core](12-formal-core.md) | Full-language Lean 4 formalization, judgments, theorems T1–T12, certificate/master theorem, non-guarantees |
| [13 — Evaluation](13-evaluation.md) | Dominance contract, benchmarks, baselines, ablations, statistics |
| [14 — Comparison](14-comparison.md) | Cerulean versus Rust, TypeScript, C/C++, Go, Python, Hylo |
| [15 — Risks and roadmap](15-risks-and-roadmap.md) | Risks, open questions, phased plan, kill criteria |
| [16 — Ecosystem, interop, and media](16-ecosystem-and-media.md) | Source-first standard library, cross-language process interop, media application profile |
| [17 — Self-hosting bootstrap](17-self-hosting.md) | A compiler written in Cerulean, bootstrap subset, fixpoint evidence, declared deviations |
| [18 — Agent trust protocol](18-agent-trust.md) | Semantic identity, proven-complete slices, semantic patches, attestations, trust diagnostics |
| [19 — Lean verification](19-lean-verification.md) | Verified-program certificates, compiler/backend/runtime refinement obligations, Level 9 Lean-verified profile |
| [Appendix A — Grammar](appendix-a-grammar.md) | How to read the normative grammar and precedence |
| [Appendix B — Diagnostics](appendix-b-diagnostics.md) | Diagnostic schema, code ranges, fixes |
| [Appendix C — References](appendix-c-references.md) | Research and prior art |
| [Appendix D — ABI and runtime profiles](appendix-d-abi-and-runtime.md) | Target C ABI, symbol versions, optional dynamic libraries, `freestanding`/`host` runtime profiles, foreign-thread lifecycle |

## Normative artifacts

These files are part of the specification, not generated documentation:

- [`lean/`](lean/) — the normative Lean 4 formalization of the full language. It builds with `cd spec/lean && lake build` and contains no `sorry`, `admit`, or project-declared `axiom`; its master theorem `Cerulean.cerulean_safe_code_verified` is the machine-checked form of §12.7. The formalization is required through compiler and runtime refinement as specified in Chapter [19](19-lean-verification.md).
- [`grammar.ebnf`](grammar.ebnf) — the normative grammar. Expression grammar is Pratt-parsed with the precedence table in Appendix A.
- [`diagnostics.schema.json`](diagnostics.schema.json) — the normative JSON Schema for `ceru check --json` and diagnostics in `ceru verify --json`.
- [`verify.schema.json`](verify.schema.json) — the normative outer schema for `ceru verify --json`, `ceru run --json`, and `ceru test --json`.
- [`identity.schema.json`](identity.schema.json) — the normative schema for `ceru identity --json`.
- [`slice.schema.json`](slice.schema.json) — the normative schema for `ceru slice --json`.
- [`patch.schema.json`](patch.schema.json) — the normative schema for `ceru patch --json` and the change certificate.
- [`attest.schema.json`](attest.schema.json) — the normative schema for `ceru attest --json` and `ceru attest --verify --json`.
- [`diagnostics/catalog.md`](diagnostics/catalog.md) — stable diagnostic codes and their meanings.
- [`fixtures/`](fixtures/) — schema and diagnostic fixtures used by conformance tests.
- [`CONFORMANCE.md`](CONFORMANCE.md) — conformance levels and required test categories.
- [`appendix-d-abi-and-runtime.md`](appendix-d-abi-and-runtime.md) — normative ABI/runtime profiles referenced by foreign declarations, intrinsics, and build certificates.

## Performance and benchmark artifacts

Benchmark reports are informative evidence, not normative language artifacts.
They are kept outside `spec/` so results can be regenerated without changing
the specification.

- [`13-evaluation.md`](13-evaluation.md) §13.10 defines the reference runtime
  protocol and the separate self-hosted comparative profile.
- [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) is the canonical index of
  every checked-in benchmark record and its compiler/backend provenance,
  including the legacy reference-LLVM suite under
  [`../benchmark/results/`](../benchmark/results/), the absolute Cerulean-only
  suite under [`../benchmark/native/`](../benchmark/native/), the
  major-language comparison under
  [`../benchmark/comparative/`](../benchmark/comparative/), and the
  self-hosted compiler suite under [`../benchmark/compiler/`](../benchmark/compiler/).
- Consult the per-benchmark READMEs and [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md)
  before citing a result: checked-in native and compiler records predate the
  machine-backend default, and the current default machine backend has no
  checked-in cross-language comparative record. Benchmark numbers are not
  repeated in this specification.

## Conventions

- Source files are UTF-8. Identifiers are ASCII-only.
- Module paths are lowercase `snake_case`, derived from file paths under `src/`.
- Type names are `UpperCamelCase`; values are `snake_case`; constants are `SCREAMING_SNAKE_CASE`. The formatter/linter enforces these.
- A **place** is a local binding, parameter, field, array element, slice element, or temporary.
- A **view** is a second-class shared borrow created by `&place`. Views cannot be named in type syntax, stored in fields, returned, or captured by escaping closures.
- A **capability** is an unforgeable value that grants authority over an external resource.
- A **foreign island** is a `foreign` block containing declarations and/or explicitly terminated `code LANG ... end LANG` source.
- A **compiler/runtime intrinsic** is an implementation-provided operation declared in a `foreign "intrinsic"` block and resolved through the target intrinsic registry (§10.14). There is no ambient `Raw` namespace.
- An **ABI profile** is the target-specific calling convention, argument/return classification, stack alignment, symbol naming, and dynamic-library contract (Appendix D).
- A **runtime profile** is `freestanding` (no host C runtime assumed) or `host` (host loader, TLS, constructors/destructors, host threads, and process-wide exit are available) (Appendix D).
- **Canonical form** is the output of `ceru fmt`. `ceru verify` requires canonical form.

## Versioning

- The specification uses semantic versioning. v0.1 is a draft; breaking changes are expected before v1.0.
- Once v1.0 is declared, an **edition** may add syntax but may not change the meaning of existing code without an edition opt-in.
- Diagnostic codes are stable. A code may be deprecated but not reused with a different meaning.
- `diagnostics.schema.json` has a `schema` constant (`cerulean.diagnostics.v1`). A breaking schema change requires a new constant and a new conformance level.
- The grammar and diagnostic catalog are normative; an implementation that disagrees with them is non-conforming.

## Changing the specification

Every normative change must include:

1. **Problem statement** — what agent or implementation failure it addresses.
2. **Decision** — the smallest rule that addresses it.
3. **Evidence** — benchmark, usability, or formal argument; “it feels nicer” is not evidence.
4. **Artifact updates** — chapter, grammar, diagnostics schema/catalog, conformance fixture, example.
5. **Compatibility** — whether it introduces a second way to express something, changes an error code, or breaks existing programs.
6. **Falsification** — how the change could be shown to be wrong.

The default is to reject features that add hidden context, non-local inference, a second syntax for the same meaning, or unchecked escape hatches.

## Normative change record — runtime, ABI, numerics, and intrinsics (2026-12)

**Problem statement.** Building a pure-Cerulean GGUF/Qwen4 inference engine with optional CUDA acceleration exposed normative gaps: an undeclared ambient `Raw` namespace bypassed `unsafe` and capabilities; the spec assumed ambient C ABI support without defining argument marshalling, symbol versions, optional dynamic libraries, or host-runtime/TLS/thread lifecycle; `f32` could be silently widened and lossy numeric casts were unregulated; acceleration and math needed explicit library and determinism boundaries; and raw data embedding lacked a usable multiline representation.

**Decision.** Add the smallest rules that close those gaps: declared `foreign "intrinsic"` intrinsics + shared registry and unsafe/Result boundaries; `Fs` mapping and `Gpu` capability/authority; typed pointer/`ByteView`/`Mapping` and endian-explicit memory; Appendix D target ABI/runtime profiles, symbol versions, logical library names, and optional dynamic libraries; default IEEE-754 `f32`/`f64` semantics, explicit conversion methods, opt-in `@fastmath`, and `std.math` accuracy contracts; multiline raw strings with LF normalization; library boundaries for math/SIMD/GPU/model formats; and backend/profile support matrices with catalogued diagnostics.

**Evidence.** The implementation exercised the gaps directly: hundreds of `Raw.*` call sites across 28 undeclared methods, foreign calls without `unsafe` wrappers, an absolute CUDA `link` path, `cuMemAlloc`/`cuMemAlloc_v2` version ambiguity, foreign calls with more than six arguments, glibc TLS/rseq/`init_array`/`exit_group` dependencies for a dynamically loaded driver, `f32` lowered through `f64`, non-lossless casts used in numeric loops, PTX embedding requiring escaped concatenation, and GPU/CPU logits differing by about `1e-5` while greedy continuations matched.

**Artifact updates.** Updated `00`, `02`, `03`, `04`, `05`, `06`, `07`, `08`, `09`, `10`, `11`, `12`, `13`, `16`, `17`, `grammar.ebnf`, Appendices A–D, `CONFORMANCE.md`, diagnostic catalog/fixtures, and the fixture conformance test. Added three stable diagnostic codes: `E0217`, `E0613`, and `E0810`.

**Compatibility.** Before v0.1 freeze this is a normative tightening: `Raw.*` is no longer portable or ambient; old code must import a declared intrinsic wrapper and use `unsafe`; absolute host paths, lossy `as` conversions, implicit `f32` widening, and unprofiled host/dynamic foreign dependencies become errors or declared-profile requirements. `Caps` gains `gpu`; runtime profiles and ABI declarations are additive manifest metadata with target-profile defaults. Multiline `r"..."` is additive to the existing raw-string token; `@fastmath` is opt-in and never implied by `--release`.

**Falsification.** These rules are falsified if any safe program can open/map files, load native code, access a device, call a foreign/intrinsic operation, dereference a raw pointer, or perform an unchecked numeric conversion without the required capability/`unsafe` boundary; if a backend silently widens `f32`, substitutes a symbol alias, accepts an unsupported intrinsic/runtime profile, or reports such code as conforming safe code; if `freestanding` silently relies on host libc/TLS/threads; if default floating-point arithmetic violates §5.9.2; or if a fixture/catalog entry or conformance test in the updated artifacts fails.

## Normative change record — Lean-verified full-language formalization (2026-12)

**Problem statement.** The v0.1 mechanical guarantees were stated as proof
obligations for a smaller formal core, with mechanization left as a proof
strategy (“Lean or Coq”) and implementations trusted for compilation and
runtime behavior. That left room for an implementation to disagree with the
model, omit features from the proof core, erase checks in intermediate/backend
code, or report safe code as verified without a machine-checked proof. The
project requires 100% formal, mathematical verification of all safe Cerulean
code using Lean, from specification through compiler to runtime behavior.

**Decision.** Make the Lean 4 project under `spec/lean/` the normative
full-language formalization: all grammar productions and language features,
lexer/parser/formatter determinism, typing/judgments, progress and preservation
(type soundness), ownership, capabilities, contracts, effects, numerics,
concurrency, modules/builds, foreign/ABI/intrinsics/asm boundaries, diagnostics
and trust protocol, and the compositional master theorem
`Cerulean.cerulean_safe_code_verified`. Require `lake build` to exit 0 with no
`sorry`/`admit`/project `axiom` and no `sorryAx`/non-kernel axioms in the
master theorem. Tighten the conformance contract: every accepted safe program
must carry a Lean-checked `AllProperties` certificate, every compiler phase,
backend, and runtime path claimed must carry a Lean refinement proof, and
verification/build/attestation certificates must bind the Lean proof digest.
Add Chapter 19 (Lean verification profile) and Level 9 in
`CONFORMANCE.md`; implementations lacking these proofs (including the current
B0 and legacy compilers) MUST declare the gap and MUST NOT claim Level 9 or
that safe code is formally verified.

**Evidence.** The Lean project in `spec/lean/` builds offline with the pinned
toolchain (Lean 4.37.1) and `lake build` exits 0; sources contain no `sorry`,
`admit`, or project-declared `axiom`; `#print axioms
Cerulean.cerulean_safe_code_verified` reports only the Lean kernel's standard
axioms (`propext`, `Classical.choice`, `Quot.sound`), no `sorryAx`. The
project is a 17-module machine-checked development covering the
feature map in §12.4, including concrete proofs of progress/preservation for
the typed evaluation core, ownership invariant preservation, capability
confinement, contract enforcement, effect bounds, race freedom/scope join,
numeric safety, deterministic builds, FFI isolation, audit completeness, and
the trust-protocol rejection/atomicity rules. The specification fixture gate
(`python3 -m unittest tests.test_spec_fixtures -v`) and `git diff --check`
remain green.

**Artifact updates.** Rewrote `12-formal-core.md`; added
`19-lean-verification.md` and the normative Lean project under `lean/`;
updated `README.md`, `00-scope-and-claims.md`, `02-principles.md`,
`CONFORMANCE.md`, `05-types.md`, `06-ownership.md`, `07-errors-contracts.md`,
`08-capabilities.md`, `09-modules-and-builds.md`, `10-foreign-and-asm.md`,
`11-agent-interface.md`, `15-risks-and-roadmap.md`, `16-ecosystem-and-media.md`,
`17-self-hosting.md`, and `18-agent-trust.md` to point to the Lean theorems and
the Level 9 obligations. No schema, grammar, diagnostic catalog, or fixture
shape was changed.

**Compatibility.** This is a normative tightening of verification claims, not
a source-language break: existing Cerulean programs keep their syntax and
diagnostic meanings. Unsafe/native/foreign/asm code and `@unchecked`
contracts remain declared trust boundaries outside the memory-safety theorems.
Implementations that cannot yet carry Lean proofs or certificates remain
usable as partial conformance implementations of Levels 0–8, must declare the
verification gap, and MUST NOT claim Level 9, "100% formally verified", or
"all safe code formally verified".

**Falsification.** Falsified if `lake build` in `spec/lean/` fails; if any Lean
source contains `sorry`, `admit`, or a project-declared `axiom`; if the master
theorem depends on `sorryAx` or a non-kernel axiom; if a normative language
feature lacks a Lean formalization entry; if an accepted safe program has no
Lean-checked certificate or the certificate does not imply `AllProperties`;
if a compiler phase, backend, or runtime path claimed as verified lacks a Lean
refinement proof; or if an implementation claims Level 9/100% formal
verification without satisfying Chapter 19 §19.5.
