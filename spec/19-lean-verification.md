# 19 — Lean verification profile

## 19.1 Problem

A language claim that safe code is memory-safe, authority-confined,
contract-checked, and deterministic is only as strong as its mechanism. Prose
proofs and trusted compilers leave gaps an agent or reviewer cannot inspect
mechanically: the checker may disagree with the model, a backend may erase a
check, float width may silently widen, or a certificate may assert a property
that was never proved. The specification therefore makes the entire safe
language — from surface syntax through compiler passes and runtime behavior —
subject to Lean 4 proofs.

"100% formally verified" in this specification means: every safety property
claimed in Chapter [`00-scope-and-claims.md`](00-scope-and-claims.md) §0.4 and
Chapter [`12-formal-core.md`](12-formal-core.md) §12.7 is proved in Lean for
every feature of the full language, every accepted safe program carries a
Lean-checked proof of those properties, and every compiler phase, backend, and
runtime service claimed by a Level 9 implementation carries a Lean-checked
refinement proof from the verified semantics to its observable behavior. It
does not mean functional correctness or termination; those remain outside the
proof (§19.6).

## 19.2 The normative formalization artifact

The normative formalization is the Lean 4 project under
[`lean/`](lean/), pinned by `lean/lean-toolchain` and defined by
`lean/lakefile.toml`. It must build offline with no external package
dependencies:

```bash
cd spec/lean
lake build
```

The build **MUST** exit 0. The project is also required to satisfy:

- no `sorry`, `admit`, or project-declared `axiom` in any Lean source;
- no `sorryAx` in the axiom dependency of any theorem (checked with
  `#print axioms`, e.g. `#print axioms Cerulean.cerulean_safe_code_verified`);
- every normative rule in Chapters 04–11 and 16–18 has a formalization entry
  in the module map of [`12-formal-core.md`](12-formal-core.md) §12.4;
- the formalization version (`Cerulean.Basics.formalizationVersion`) is
  published with every proof digest and build certificate.

The Lean kernel's standard axioms (`propext`, `Classical.choice`,
`Quot.sound`) MAY appear in proof dependencies and MUST be reported; any other
axiom, or any use of `sorryAx`, makes the affected proof non-verified and
fails Level 9. The normative artifact is self-contained: its definitions and
proofs are part of the specification, not generated documentation.

## 19.3 Rules imposed on conforming implementations

A conforming implementation of the safe language performs static checking and
evaluation that MUST refine the Lean model:

1. **Checker soundness.** For every program the implementation reports as safe
   and accepted, it MUST produce (or reference) a Lean proof of
   `Cerulean.AllProperties` for a `VerifiedProgramCertificate` covering that
   program's accepted core, ownership trace, capability context, contract
   call/invariant evidence, effect annotation, concurrency accesses, module
   graph/rank certificate, build inputs, trust/registry evidence, numeric
   profile, protocol gate, and compiler/backend refinement obligations. The
   Lean kernel checks the proof; the implementation's own judgement is not a
   substitute.
2. **No verified-safe false positives.** A program containing `unsafe`,
   foreign/intrinsic calls, inline asm, raw-pointer operations, `static mut`,
   or an unverified contract reason MUST NOT receive a safe certificate. A
   program with an unproved frontend, backend, or runtime path MUST NOT be
   reported as formally verified.
3. **Compiler phase refinement.** Every phase in §9.5 (lex/parse, formatter,
   resolver, type checker, ownership checker, capability/policy checker,
   contract elaboration, typed-IR lowering, optimization/codegen, linking)
   MUST have a Lean refinement proof connecting its input/output to the
   corresponding formal model; typed IR MUST preserve ownership modes,
   capabilities, contracts, unsafe/foreign/asm boundaries, and spans
   (`lower_preserves_annotations`, `backendPreserves`).
4. **Backend and runtime refinement.** Every claimed backend profile and
   runtime behavior MUST carry a `BackendVerification` (or equivalent) whose
   `runtimeBehaviorPreserved` proposition has a Lean proof. The proof must
   connect emitted artifact behavior to the verified evaluator/runtime model
   (`evalFuel`, ownership, capability, contract, numeric, concurrency, FFI,
   and determinism semantics), across the declared target ABI/runtime profile
   and fast-math mode. An execution path that lacks this proof is a trust gap,
   MUST be declared, and MUST NOT be covered by a formal-verification claim.
5. **Certificate and report binding.** `ceru verify --certificate`,
   build certificates, and `ceru attest` outputs MUST record the Lean proof
   digest, formalization version, Lean toolchain version, and the verified
   language/profile subset. The attestation hash binds the proof digest;
   `ceru attest --verify` rechecks it. `ceru verify` MUST fail if the proof
   digest is missing, stale, or not Lean-checkable, and `ceru patch` MUST
   reject a change whose resulting certificate cannot be Lean-checked.
6. **Independently checkable proof artifacts.** An independent reviewer with
   the pinned Lean toolchain MUST be able to recheck the emitted proof
   artifacts (`lake build` / Lean kernel recheck or `leanchecker`) without
   trusting the implementation's prose. Proof artifacts are content-addressed;
   no timestamps, durations, absolute paths, or unordered collections appear
   in their certificate documents.

## 19.4 Formal verification levels and claims

Verification status is separate from feature conformance levels 0–8. An
implementation may implement a subset and declare the verified subset, but it
MUST NOT describe unverified paths as formally verified.

- **Verified subset declaration.** A claim MUST list the Lean-verified
  features, backends, targets, runtime profiles, and fast-math modes, the
  formalization version, the Lean version, and every declared trust gap
  (unsafe/native foreign/asm/raw boundaries that remain outside the theorems).
- **Unverified constructs.** Any construct without a Lean rule/proof MUST be
  listed as unverified, rejected, or outside the safe subset; it MUST NOT be
  silently accepted and reported as safe or verified.
- **No partial "100%" claim.** A claim of "100% formally verified" or "all
  safe Cerulean code formally verified using Lean" is permitted only for an
  implementation satisfying Level 9 (§19.5) for the full language and every
  claimed backend/runtime path. A partial implementation may claim only its
  declared verified subset and partial conformance.

## 19.5 Conformance Level 9 — Lean-verified implementation (profile)

Level 9 is the Lean-verified implementation profile. A Level 9 claim asserts
that the implementation satisfies the language's safety guarantees with
machine-checked proofs and carries the verification artifacts through the
compiler and runtime. It is separate from Levels 0–8 and does not implicitly
claim them unless also published; a complete "formally verified Cerulean"
claim MUST publish Level 9 and the feature levels it passes.

Required:

- pass Levels 0–7 for the claimed full language features (or declare every
  language feature it does not implement; safe-code verification claims cover
  only implemented features, and "100%" requires all of them);
- the normative `spec/lean` project builds with `lake build`, exits 0, has no
  `sorry`/`admit`/project-declared `axiom`, and its master theorem axiom audit
  shows no `sorryAx` or non-kernel axiom;
- every accepted safe program is accompanied by a Lean-checked proof of
  `AllProperties` (via `VerifiedProgramCertificate` or an equivalent theorem
  importing the normative modules), and `ceru verify` rejects any program
  without a valid proof;
- every compiler phase, backend, runtime service, and target/profile path
  claimed is backed by Lean refinement proofs as required by §19.3, including
  IR annotation preservation, ownership/capability/contract/FFI/concurrency/
  numeric semantics, and build determinism;
- proof digests, formalization version, and Lean version are recorded in
  build/verify/attest certificates and bound by attestation hashes; an
  independent recheck with the pinned Lean toolchain succeeds;
- the implementation's support matrix lists verified features/backends and
  declared trust boundaries, and negative tests cover: missing proof, forged
  certificate, `sorryAx`/extra axiom rejection, stale/mismatched proof digest,
  unproved backend/runtime path, and a safe-classified program missing any
  certificate component;
- the implementation MUST NOT claim Level 9 for a backend/runtime path whose
  refinement proof is absent or has a declaration gap; gaps are published
  rather than hidden.

The checked-in B0 self-hosted compiler and the retained legacy Python compiler
do **not** yet carry Lean refinement proofs or verified-program certificates;
they do not claim Level 9 or formal verification of safe code. This is a
declared reference-profile gap, not an exception to this chapter. Closing it
requires the Lean proof artifacts described in §19.3 and Chapter
[`12-formal-core.md`](12-formal-core.md) §12.10.

## 19.6 Trust boundaries and non-guarantees

The Lean proofs cover safe Cerulean behavior. They do not prove:

- safety or functional correctness inside native foreign code, inline asm,
  `unsafe` blocks, raw-pointer code, or other `unsafe` operations; those are
  explicit trust boundaries and are audited;
- functional correctness, termination, logic correctness, side-channel or
  constant-time behavior, or resource-exhaustion bounds beyond `@no_alloc`;
- hardware, OS, dynamic loader, driver, or JIT behavior except as explicitly
  modeled in a checked refinement proof;
- C++ ABI behavior beyond the C-linkage shim, or bitwise NaN-payload/shared
  floating-point identity across platforms/drivers.

Foreign/sandbox trust modes, `SafeTrustExpr`, audit inventory, and registry/
ABI checking are themselves Lean-verified (§12.7 T5). The trust assumption is
only about what native/unsafe code does, and a safe wrapper's obligations are
checked.

## 19.7 Evidence and falsification

The verification gate for the normative formalization is:

```bash
cd spec/lean && lake build
```

plus the source audit (no `sorry`, `admit`, project `axiom`) and the axiom
audit of `Cerulean.cerulean_safe_code_verified`, which MUST report no
`sorryAx` and no axiom outside the Lean kernel's standard set. Specification
fixtures and diff hygiene remain required (`python3 -m unittest
tests.test_spec_fixtures -v`, `git diff --check`).

The chapter is falsified if any of the following occurs:

- `lake build` fails, or any Lean source contains `sorry`, `admit`, or a
  project-declared `axiom`;
- `#print axioms` reports `sorryAx` or an axiom outside the declared kernel
  set for any theorem claimed as verified;
- a normative language feature lacks a formalization entry while the spec
  claims all features formalized;
- an accepted safe program lacks a Lean-checked `AllProperties` proof, or a
  certificate is accepted with a forged/mismatched proof digest;
- a compiler phase, backend, or runtime path claimed as verified has no Lean
  refinement proof, or a safe-classified program uses an unproved/unsafe path;
- an implementation claims "100% formally verified", "all safe code formally
  verified", or Level 9 without satisfying §19.5;
- the prove/verify/attest output fails to bind proof digest, formalization
  version, and Lean version, or an independent recheck disagrees.

## 19.8 Compatibility

This chapter and Chapter 12 tighten the v0.1 draft's mechanical guarantees from
"proof obligations for a smaller core" to a full-language Lean formalization
and verified-implementation requirement. Existing programs keep their
syntax and diagnostic meanings; safe programs gain the normative requirement
that their safety evidence be machine-checked. Unsafe/native/foreign code and
`@unchecked` contracts remain outside the memory-safety theorems as declared
trust boundaries. Implementations that cannot yet supply the proofs must
declare that gap and MUST NOT claim formal verification or Level 9; they may
still be evaluated as partial implementations of the non-verification
conformance levels.
