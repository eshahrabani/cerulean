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
| [11 — Agent interface](11-agent-interface.md) | CLI, diagnostics, fixes, context, impact, valid-next, checkpoints |
| [12 — Formal core](12-formal-core.md) | Judgments, theorems, proof strategy, non-guarantees |
| [13 — Evaluation](13-evaluation.md) | Dominance contract, benchmarks, baselines, ablations, statistics |
| [14 — Comparison](14-comparison.md) | Cerulean versus Rust, TypeScript, C/C++, Go, Python, Hylo |
| [15 — Risks and roadmap](15-risks-and-roadmap.md) | Risks, open questions, phased plan, kill criteria |
| [16 — Ecosystem, interop, and media](16-ecosystem-and-media.md) | Source-first standard library, cross-language process interop, media application profile |
| [17 — Self-hosting bootstrap](17-self-hosting.md) | A compiler written in Cerulean, bootstrap subset, fixpoint evidence, declared deviations |
| [18 — Agent trust protocol](18-agent-trust.md) | Semantic identity, proven-complete slices, semantic patches, attestations, trust diagnostics |
| [Appendix A — Grammar](appendix-a-grammar.md) | How to read the normative grammar and precedence |
| [Appendix B — Diagnostics](appendix-b-diagnostics.md) | Diagnostic schema, code ranges, fixes |
| [Appendix C — References](appendix-c-references.md) | Research and prior art |
| [Appendix D — ABI and runtime profiles](appendix-d-abi-and-runtime.md) | Target C ABI, symbol versions, optional dynamic libraries, `freestanding`/`host` runtime profiles, foreign-thread lifecycle |

## Normative artifacts

These files are part of the specification, not generated documentation:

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
- [`../benchmark/results/latest.md`](../benchmark/results/latest.md) is the
  legacy reference-LLVM C/C++/Rust experiment (0.942x best C/Rust, interval
  [0.795, 1.073]).
- [`../benchmark/native/`](../benchmark/native/) is the absolute Cerulean-only
  comprehensive suite; its checked-in report measures the C backend and
  predates the machine-backend default.
- [`../benchmark/comparative/`](../benchmark/comparative/) is the major-language
  comparison; checked-in records cover the C backend (2026-12-04, about 28–34x
  slower than Rust/C++/C/Go on the geometric mean), the pre-optimization LLVM
  backend, and the optimized LLVM backend (2026-12-07, 1.37x slower than the
  per-workload best of C/C++/Rust). The current default machine backend has no
  checked-in comparative record yet.
- [`../benchmark/compiler/`](../benchmark/compiler/) measures the self-hosted
  compiler's check, emit, application-build, test, and fixpoint costs; its
  checked-in report predates the machine-backend cutover.
- [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) indexes every record and its
  exact compiler/backend provenance.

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
