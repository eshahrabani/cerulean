# Conformance

An implementation may implement a subset of Cerulean, but it may claim only the conformance levels it passes. Conformance is defined by observable behavior and normative artifacts, not by sharing the reference implementation’s code. Safety guarantees and claims of formal verification are governed by the normative Lean formalization in [`lean/`](lean/) and Level 9; an implementation without the required Lean proofs **MUST NOT** claim that safe Cerulean code is formally verified or claim Level 9.

## Conformance levels

### Level 0 — Lexical and parser

Required:

- tokenize UTF-8 source with ASCII identifiers, comments, literals (including single-line strings and multiline raw strings with LF normalization), and the `code LANG ... end LANG` raw mode;
- parse the language defined by `grammar.ebnf` plus the statement/expression disambiguation rules in §4.6, with a deterministic parser that produces exactly one CST;
- build a lossless CST with spans and comments;
- format deterministically and idempotently;
- reject the deliberately absent forms with catalogued errors.

Tests:

- parser golden files for every declaration, statement, expression, pattern, type, attribute, raw block, and multiline raw string;
- multiline raw-string content preservation and CRLF/CR-to-LF normalization; unterminated raw string and newline in ordinary/interpolated strings report `E0004`;
- formatter round-trip and idempotence on all examples;
- comment preservation;
- invalid-token fixtures for `E0001`–`E0007`;
- raw-block terminator edge cases.

### Level 1 — Names and types

Required:

- module path validation and acyclic imports;
- name resolution and visibility;
- bidirectional local type inference;
- mandatory function/field/interface/foreign signatures;
- nominal types, interfaces, generics, bounds, exhaustive matching;
- `Option`, `Result`, `unknown`, `dyn`, casts, numeric conversion rules, and default IEEE-754 `f32`/`f64` semantics including explicit `@fastmath` opt-in;
- `E01xx` and `E02xx` diagnostics with expected/found types, including `E0217` for invalid numeric/floating-point conversions.

Tests:

- import/module/path fixtures;
- shadowing and visibility fixtures;
- type inference fixtures, including ambiguous inference;
- generic bound and coherence fixtures;
- exhaustive match fixtures (missing variant, extra arm);
- `unknown` narrowing and `as?` fixtures;
- numeric overflow/cast fixtures at the type level;
- `f32` width/rounding, signed zero, NaN comparison, and subnormal fixtures; a backend MUST reject unsupported `f32` arithmetic with `E0809` instead of widening;
- lossy `as` rejection (`E0217`), checked `as?`, `to_f32`/`to_f64`, `to_bits`/`from_bits`, and `trunc_*` conversion fixtures;
- `@fastmath` opt-in tests showing it is not implied by `--release` and is recorded in reports.

### Level 2 — Ownership

Required:

- place-based ownership and moves;
- parameter modes: shared borrow, `inout`, `take`;
- scoped `&place` views;
- no returned views, no stored views, no borrowed fields;
- `Copy`, `Drop`, definite initialization;
- flow-sensitive borrow extents;
- unsafe boundary and audit records, including raw-pointer operations, foreign/intrinsic calls, and raw memory preconditions;
- owned `Mapping` with `Drop`, call-scoped `ByteView` views for FFI, and alignment/provenance/endianness rules;
- `E03xx` diagnostics.

Tests:

- use-after-move, uninitialized use, double drop;
- mutation while borrowed, conflicting exclusive borrow;
- view escape and storage attempts;
- move out of a collection or borrowed field;
- drop order and early-return cleanup;
- borrow extent at last use;
- `inout`/`take` call-site checks;
- method receiver modes;
- `Mapping` drop/unmap, `ByteView` escape/storage/return rejection, and foreign callee non-retention contracts;
- negative fixtures for raw-pointer dereference/address conversion and foreign/intrinsic calls outside `unsafe` (`E0601`/`E0610`/`E0611`);
- alignment, bounds, and endianness raw-memory fixtures.

### Level 3 — Contracts and capabilities

Required:

- `requires`, `ensures`, `invariant`, `old`, `result`, `implies`;
- runtime contract checks and `@unchecked` audit;
- property tests, generators, shrinking, deterministic seeds;
- `@no_alloc`, `@no_panic`, `@pure` analyses;
- capability types and attenuation, including `Fs` mapping/`File` and `Gpu` memory-budget scope;
- no ambient fs/mapping/net/proc/env/clock/rng/spawn/args/stdin/gpu or dynamic native-library loading;
- capability graph and policy checks, including denial of `gpu` and native/dynamic foreign modules;
- `E04xx` and `E05xx` diagnostics;
- `ceru prove` over the linear-arithmetic subset with structured
  proved/counterexample/unknown results.

Tests:

- contract pass/fail/counterexample fixtures;
- impure or panicking contract rejection;
- invariant checking at construction and public mutation;
- property shrinking and seed reproduction;
- `@no_alloc`/`@no_panic` call-path reporting;
- capability missing/denied/widening fixtures for filesystem mapping, GPU, and dynamic foreign loading;
- fake capabilities in tests, including mapped-file fakes and `FakeGpu`;
- policy denial before code generation, including `gpu` and `foreign`;
- negative fixtures showing raw `open`/`mmap`/driver access without the required capability and unsafe wrapper;
- linear proof, counterexample, and unsupported-clause fixtures.

### Level 4 — FFI and assembly

Required:

- C ABI declarations and layout checks under the target ABI profile (x86-64 System V in v0.1), including arbitrary argument counts, stack alignment/argument area, aggregate pass/return, and callbacks;
- `foreign "c"` declarations and inline C blocks;
- `foreign "intrinsic"` declarations and one target intrinsic registry shared by checker and codegen;
- exact symbol names/versions, logical library names/SONAMEs, and optional dynamic foreign libraries with typed unavailable results;
- runtime profiles `freestanding` and `host`, with constructor/destructor, TLS, foreign-thread, callback, and process-wide exit rules;
- C++/Rust shims with `extern "C"`;
- assembly modules and inline asm;
- `@repr("C")`, `CStr`, `CString`, `ByteView`, raw pointers, callbacks;
- unsafe-by-default foreign and intrinsic calls;
- trust mode `native`/`sandbox`; dynamic native libraries and foreign threads require native trust;
- `E06xx`, `E0810`, `E0613`, and `F0xxx` diagnostics;
- audit inventory including intrinsics, ABI/runtime profiles, dynamic libraries, and foreign threads.

Tests:

- C function call and safe wrapper;
- C++ shim and exception boundary;
- Rust shim and panic boundary;
- assembly symbol and ABI;
- inline asm operand/clobber/target checks;
- layout/size/alignment cross-checks;
- null/length validation wrappers;
- callbacks with context pointers;
- >6 integer arguments, mixed integer/SSE arguments, stack alignment, MEMORY-class struct pass/return, and hidden return-pointer tests;
- exact symbol-version resolution and rejection of undeclared legacy alias substitution;
- optional dynamic library absence returning a typed result/fallback;
- `freestanding` rejection (`E0810`) for host-runtime/TLS/dynamic-library requirements;
- `host` constructor/destructor ordering, TLS initialization, foreign-thread creation/join/callback, and process-wide exit tests;
- intrinsic registry lookup, unknown/misplaced/target-unsupported `E0613`, and intrinsic calls outside `unsafe` (`E0601`/`E0611`);
- sandbox import allowlist;
- missing toolchain and ABI mismatch fixtures.

Reference-profile note: the checked-in B0 compiler implements the C/LLVM
foreign backends, intrinsic registry, and inline asm, but its raw loader has
declared limits (no symbol versioning, glibc init skipped, hash-only SONAME
dedup) and `ceru run --sandbox` currently enforces only the static deny-list
rather than a sandboxed foreign/WASM import allowlist. Those remain required
for conformance; see `bootstrap/README.md` and
[`17-self-hosting.md`](17-self-hosting.md) §17.4.

### Level 5 — Build and determinism

Required:

- manifest parsing;
- lockfile and content hashes;
- acyclic package/module graph;
- no build scripts;
- deterministic diagnostics and artifact hashes;
- `ceru build --repro`;
- incremental invalidation;
- target/profile/policy handling, including runtime profile, ABI manifest, fast-math mode, and foreign dynamic/optional declarations;
- `E08xx` diagnostics, including `E0810` for incompatible runtime profiles and rejection of path-like or absolute host library paths;
- deterministic `cerulean.lock` resolution over local package roots;
- a WASM backend for the checked primitive/control-flow subset with explicit
  `E0809` rejection for unsupported constructs;
- native parallel task scopes with join-before-scope-return semantics.

Tests:

- two builds produce identical hashes;
- lockfile determinism, dependency hash mismatch, and stale-lock rejection;
- WASM build/run and reproducible WASM artifacts;
- overlapping native task timing and scope join behavior;
- path remapping;
- locale/timezone/randomness independence;
- dependency hash mismatch;
- header/source change invalidation;
- policy/target/profile/runtime-profile/ABI/fast-math invalidation;
- cyclic import/package fixtures;
- invalid manifest fixtures, including path-like/absolute host paths and undeclared dynamic/optional libraries;
- build certificates recording capability, unsafe/foreign/intrinsic inventory, runtime/ABI profile, symbol/SONAME declarations, and fast-math mode.

### Level 6 — Agent protocol

Required:

- `ceru check --json` validates against `diagnostics.schema.json`;
- `ceru verify --json` validates against `verify.schema.json`;
- stable codes and deterministic ordering;
- `ceru context` with token budgets;
- `ceru impact` with conservative dependency sets;
- `ceru explain --json`;
- `ceru fix --dry-run` and `--safe`;
- `ceru agent` with at least `check`, `context`, `valid_next`, and `verify` as
  specified in [`11-agent-interface.md`](11-agent-interface.md) (the B0
  reference exposes the full 12-method surface);
- `ceru run` and `ceru test` refuse ill-typed safe code;
- `ceru checkpoint` only after a green verify (and `ceru restore` returns to it).

Proof-carrying change protocol (chapter [18](18-agent-trust.md)):

- `ceru identity --json` validates against `identity.schema.json` and is
  byte-identical across runs;
- `ceru slice --json` validates against `slice.schema.json`, and every document
  with `complete: true` has been recompiled standalone with a preserved target
  interface hash;
- `ceru patch --json` validates against `patch.schema.json` and rejects every
  case listed in §18.4: stale base, missing symbol hash, undeclared capability or
  trust addition, policy denial, undeclared contract/API/test change, declared
  change that did not occur, overlapping or out-of-range edits, non-canonical
  result, and malformed document; an applied patch writes all edits or none;
- `ceru attest --json` validates against `attest.schema.json`, is deterministic,
  and `ceru attest --verify` rejects a tampered document with `E0906`;
- trust documents contain no timestamps, durations, or absolute paths.

Tests:

- schema validation of every fixture;
- golden JSON for representative diagnostics;
- cascade suppression;
- fix application and overlap rejection;
- context token budget and stable ordering;
- impact inclusion of callers/tests/capability changes;
- valid-next grammar/type/borrow state;
- checkpoint/restore refusal on dirty or failed state;
- one-command verify with per-phase results;
- schema validation of identity, slice, patch, and attest fixtures;
- stale-base and missing-symbol-hash rejection;
- undeclared and declared authority deltas, including policy denial;
- undeclared and declared contract changes and removed tests;
- malformed, overlapping, out-of-range, and non-canonical patch rejection;
- slice completeness, budget behavior, and non-empty `--out` refusal;
- attestation determinism, tamper detection, and red-tree refusal.

### Level 7 — Ecosystem and media

A Level 7 implementation MUST pass Levels 0–6 and MUST provide:

- a source standard library under `stdlib/src/std/` whose application logic is Cerulean, with any foreign declarations limited to documented platform bindings (`std.math`, `std.simd`, `std.gpu`, `std.sys`, `std.raw`, `std.platform`, `std.gui`, `std.media`); pure-Cerulean implementations with no foreign declarations are permitted, and the reference stdlib uses declared `foreign "intrinsic"` wrappers only for its `std.raw`/`std.platform` bindings (see [`../stdlib/README.md`](../stdlib/README.md));
- a scalar Cerulean reference/fallback for `std.math` and `std.simd`; documented math domains/special values/accuracy bounds with correctly rounded `sqrt`; target SIMD implementations matching scalar semantics or declaring reduction order/tolerance;
- optional `std.gpu` under the `Gpu` capability with CPU fallback and declared driver/PTX/platform trust boundary;
- observable process interop tests for C, C++, Rust, Go, Python, Java,
  JavaScript/TypeScript, C#/.NET, Swift, and Zig, or a documented missing
  toolchain reported as an unavailable prerequisite;
- a checked-in Cerulean media application built by `ceru build` that loads,
  plays, pauses, seeks, changes volume, advances a playlist, and captures a
  screenshot;
- WAV, OGG, and MP4 fixture playback tests, including a decoded video frame;
- the checks in [`16-ecosystem-and-media.md`](16-ecosystem-and-media.md) §16.5, including math accuracy, SIMD scalar equivalence, GPU capability/fallback if claimed, and no ambient raw OS/device access.

A Level 7 claim MUST publish the host toolchain, codec engine, fixture
formats, and any skipped language or media path. Exit code alone is not
sufficient evidence.

### Level 8 — Self-hosting bootstrap (profile)

Level 8 is a self-hosting **profile**, not a cumulative language level. A
Level 8 claim does not assert Levels 0–7; it asserts that the implementation
contains a compiler written in Cerulean for a declared bootstrap subset, and
that the subset is closed under compilation of that compiler. An
implementation MUST publish the lower levels it actually passes alongside a
Level 8 claim.

Required:

- satisfy [`17-self-hosting.md`](17-self-hosting.md) §17.3;
- stage 0 builds the self-hosted compiler from its published sources; stage 1
  builds stage 2 from the same sources; and stage 1 and stage 2 compiler
  artifacts are byte-identical (or, where final artifacts are not
  bit-reproducible, generated C/IR text is byte-identical with a documented
  artifact-equivalence check);
- the stage-2 compiler compiles and runs the published positive corpus;
- negative corpus programs fail with catalogued codes and meanings;
- the declaration of unsupported constructs, unchecked semantic areas, host toolchain, runtime dependency/profile, ABI, intrinsic registry, floating-point/fast-math support, foreign/dynamic/TLS/thread/SIMD/GPU support matrix, and measured memory/output bounds;
- unsupported intrinsics, `f32` width requirements, and runtime-profile/ABI mismatches fail with `E0613`/`E0809`/`E0810`;
- a foreign or intrinsic operation outside `unsafe` is never reported as conforming safe code;
- diagnostics are bounded and parser loops are progress-checked.

Tests:

- a script that performs the stage 0 → stage 1 → stage 2 fixpoint;
- byte comparison of stage-1 and stage-2 artifacts (or generated C/IR where
  artifacts are not bit-reproducible);
- module/import, struct, enum-payload, match, collection, f-string, `inout`,
  and standard-library corpus programs compiled by stage 2 and compared on
  output;
- negative fixtures for unknown names, arity, immutability, conditions, fields, and match exhaustiveness;
- negative fixtures for unknown/unsupported intrinsics, incompatible runtime profile/ABI, unsafe-boundary violations, and `f32` widening;
- published support-matrix checks that agree with actual compilation results;
- malformed-input tests that terminate with bounded diagnostics.

A Level 8 claim MUST publish the bootstrap subset, stage commands, runtime and
toolchain inputs, fixpoint artifacts (or hashes), corpus outputs, and known
deviations. A one-way port that cannot be rebuilt by its own output does not
qualify. The checked-in B0 compiler implements the 2026-12 intrinsic/ABI/numeric
rules for its supported backends (including `Raw.*` rejection, catalogued
`E0217`/`E0613`/`E0809`/`E0810` diagnostics, and the stage 1 → stage 2 → stage 3
fixpoint) but retains declared reference-profile gaps in
[`17-self-hosting.md`](17-self-hosting.md) §17.4 and
`bootstrap/README.md`: partial alias/lifetime inference beyond last-use extents,
no indirect/dynamic-dispatch least-authority check, no sandboxed foreign/WASM
import allowlist, fast-math lowering only on the machine backend, and raw-loader
limits (no symbol versioning, glibc init skipped, hash-only SONAME dedup). It MUST NOT be cited as satisfying the corresponding parts of §17.3 until those
gaps are closed.

### Level 9 — Lean-verified implementation (profile)

Level 9 is the formal-verification implementation profile. It is not implied by
Levels 0–8, and a Level 9 claim does not by itself assert them; an
implementation MUST publish the lower levels it actually passes alongside a
Level 9 claim. A claim of full “100% formally verified Cerulean” or “all safe
Cerulean code formally verified using Lean” MUST satisfy Level 9 for the full
language and every claimed compiler backend and runtime path.

Required:

- the normative Lean project (`spec/lean/`) builds with
  `cd spec/lean && lake build`, exits 0, and satisfies Chapter
  [`12-formal-core.md`](12-formal-core.md) §12.2 and Chapter
  [`19-lean-verification.md`](19-lean-verification.md) §19.2: no `sorry`,
  `admit`, or project-declared `axiom`; the master theorem
  `Cerulean.cerulean_safe_code_verified` axiom audit reports no `sorryAx` and
  no axiom outside the Lean kernel's standard set; every normative language
  feature has a formalization entry;
- every program the implementation accepts and reports as safe is accompanied
  by a Lean-checked proof of `AllProperties` (via the
  `VerifiedProgramCertificate` interface or an equivalent theorem importing
  the normative Lean modules); `ceru verify` fails when the proof is missing,
  stale, or not Lean-checkable;
- every compiler phase in §9.5, every claimed backend, and every claimed
  runtime behavior path carries a Lean refinement proof connecting it to the
  verified semantics and preserving ownership modes, capability requirements,
  contracts, unsafe/foreign/asm boundaries, and spans; unproved paths are
  declared trust gaps and are not covered by verified certificates;
- verification, build, and attestation outputs record the Lean proof digest,
  formalization version (`Cerulean.Basics.formalizationVersion`), and Lean
  toolchain version; attestation hashes bind the proof digest; an independent
  recheck with the pinned Lean toolchain (`lake build`/Lean kernel recheck or
  `leanchecker`) succeeds; `ceru attest --verify` rechecks the digest;
- `ceru patch` refuses changes whose post-patch certificate is missing or not
  Lean-checkable, and the patch authority/obligation rules remain enforced;
- the implementation publishes the verified feature/backend/target/runtime
  profile/fast-math subset, Lean version, formalization version, proof
  digests, and every declared trust boundary;
- the implementation MUST NOT claim Level 9 for a backend/runtime/feature path
  whose Lean proof is absent or declared incomplete.

Tests:

- the Lean build gate (`lake build` exit 0, source audit for
  `sorry`/`admit`/project `axiom`, axiom audit for `cerulean_safe_code_verified`
  showing no `sorryAx`/non-kernel axiom);
- positive corpus certificates whose `AllProperties` proof is checked by Lean;
- negative fixtures rejecting a missing certificate, forged/mismatched proof
  digest, `sorryAx`, or an extra axiom;
- compiler-phase, backend, and runtime refinement proof checks, including
  typed-IR annotation preservation and end-to-end behavior agreement;
- build/verify/attest proof-digest binding and tamper checks;
- support-matrix agreement between declared verified paths and actual proof
  coverage.

The checked-in B0 self-hosted compiler and retained legacy compiler do not yet
carry the Lean refinement proofs or verified-program certificates required by
Level 9; they MUST declare that gap and MUST NOT claim Level 9, “100%
formally verified”, or that safe code is formally verified until those proofs
and certificates are supplied and checked.

## Required artifacts

A conforming distribution must ship:

- the grammar and parser;
- the formatter;
- the type checker;
- the ownership checker;
- the capability/policy checker;
- the diagnostic catalog and schema;
- the applied target ABI/runtime profile support matrix and intrinsic registry for every claimed profile;
- the test runner;
- the build system;
- the agent CLI/JSON-RPC;
- for a Level 9 claim, the normative Lean formalization proofs, the
  verified-program certificate checker, compiler/backend/runtime refinement
  proofs, and their proof digests.

A partial implementation may ship a subset, but must declare the level and the unsupported features.

## Diagnostics conformance

- Every emitted code must be in `diagnostics/catalog.md`.
- Every code meaning must match the catalog.
- Every fix must be structured and deterministic.
- Errors must include a primary span.
- Foreign diagnostics must include the foreign span and the Cerulean declaration span.
- The implementation must suppress cascades and sort deterministically.
- The JSON must validate against the schema with no extra required fields.

## Formatter conformance

- `ceru fmt` is idempotent.
- It preserves comments and raw blocks.
- It does not change semantics.
- It uses the canonical style in `04-lexical-and-syntax.md`.
- `ceru fmt --check` fails on non-canonical input.
- Formatting an already formatted file produces no diff.

## Determinism conformance

- No network during build.
- No wall-clock, random, locale, hostname, or absolute-path inputs.
- Build inputs include target ABI/runtime profile, ABI manifest, and fast-math mode, and the build certificate records them.
- Stable symbol and artifact hashes.
- Stable diagnostic order.
- `ceru build --repro` compares two builds.
- Cache keys use content hashes, not mtimes.

## Performance conformance

These are targets, not pass/fail gates before v1.0:

- incremental check of a changed function in a 100k-line project: under 150 ms;
- clean build of a 10k-line project excluding cold foreign compilers: under 2 s;
- `ceru context` for a symbol: under 50 ms warm;
- `ceru impact` for a small change: under 100 ms warm;
- reference runtime benchmark: publish the geometric-mean ratio against C
  and Rust for the domains in [`13-evaluation.md`](13-evaluation.md) §13.10,
  naming the optimization profile (C++ may be reported alongside);
- self-hosted comparative benchmark: publish the same 19 workloads against
  the major-language set, separately from the reference LLVM target, and state
  the measured gap with compiler/backend provenance. Checked-in records and
  their exact results are indexed in
  [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) and the benchmark READMEs;
  the current default machine backend has no checked-in comparative record yet.
  None of the checked-in results may be reported as meeting the §13.10.3
  target.

An implementation that cannot approach these targets does not meet the agent-first goal, even if it is semantically correct.

## Claiming conformance

A distribution must publish:

- supported levels;
- unsupported features;
- toolchain versions (including the pinned Lean toolchain and formalization
  version when claiming Lean-verified features or Level 9);
- target triples;
- conformance test results;
- Lean proof digests and the verified feature/backend/runtime subset for any
  formal-verification claim;
- known deviations and declared trust gaps.

It may not claim “Cerulean conformant” without listing levels and deviations,
and it may not claim “100% formally verified”, “all safe code formally
verified”, or Level 9 without the checked proofs required by Chapter
[`19-lean-verification.md`](19-lean-verification.md) §19.5. The reference
implementation is not privileged; any implementation that passes the tests is
conformant.

## Versioning

- Conformance levels are tied to a specification version.
- Adding a diagnostic code or optional feature does not break existing conformance.
- Changing a code meaning, grammar production, or safety rule requires a new specification version and a conformance update.
- Old editions remain supported by the reference toolchain.

## Test suite layout

The tree below is the normative target layout. Current development check
suites under `tests/` (including `test_spec_fixtures.py`, `test_selfhost.py`,
and their fixtures) do not yet populate every directory; a conformance claim
still requires the complete result set described above.

```
tests/
  conformance/
    lexer/
    parser/
    formatter/
    names/
    types/
    ownership/
    contracts/
    capabilities/
    ffi/
    floats/
    intrinsics/
    abi/
    runtime/
    concurrency/
    build/
    agent/
    ecosystem/
    media/
    selfhost/
    wasm/
    manifest/
    prove/
  golden/
    diagnostics/
    verify/
  fixtures/
```

Each test directory contains input files, expected diagnostics (validated against the schema), and expected output artifacts. A test that only checks an exit code is not sufficient for a language conformance claim.
