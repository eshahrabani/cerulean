# Conformance

An implementation may implement a subset of Cerulean, but it may claim only the conformance levels it passes. Conformance is defined by observable behavior and normative artifacts, not by sharing the reference implementation’s code.

## Conformance levels

### Level 0 — Lexical and parser

Required:

- tokenize UTF-8 source with ASCII identifiers, comments, literals, and the `code LANG ... end LANG` raw mode;
- parse the language defined by `grammar.ebnf` plus the statement/expression disambiguation rules in §4.6.1, with a deterministic parser that produces exactly one CST;
- build a lossless CST with spans and comments;
- format deterministically and idempotently;
- reject the deliberately absent forms with catalogued errors.

Tests:

- parser golden files for every declaration, statement, expression, pattern, type, attribute, and raw block;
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
- `Option`, `Result`, `unknown`, `dyn`, casts, numeric rules;
- `E01xx` and `E02xx` diagnostics with expected/found types.

Tests:

- import/module/path fixtures;
- shadowing and visibility fixtures;
- type inference fixtures, including ambiguous inference;
- generic bound and coherence fixtures;
- exhaustive match fixtures (missing variant, extra arm);
- `unknown` narrowing and `as?` fixtures;
- numeric overflow/cast fixtures at the type level.

### Level 2 — Ownership

Required:

- place-based ownership and moves;
- parameter modes: shared borrow, `inout`, `take`;
- scoped `&place` views;
- no returned views, no stored views, no borrowed fields;
- `Copy`, `Drop`, definite initialization;
- flow-sensitive borrow extents;
- unsafe boundary and audit records;
- `E03xx` diagnostics.

Tests:

- use-after-move, uninitialized use, double drop;
- mutation while borrowed, conflicting exclusive borrow;
- view escape and storage attempts;
- move out of a collection or borrowed field;
- drop order and early-return cleanup;
- borrow extent at last use;
- `inout`/`take` call-site checks;
- method receiver modes.

### Level 3 — Contracts and capabilities

Required:

- `requires`, `ensures`, `invariant`, `old`, `result`, `implies`;
- runtime contract checks and `@unchecked` audit;
- property tests, generators, shrinking, deterministic seeds;
- `@no_alloc`, `@no_panic`, `@pure` analyses;
- capability types and attenuation;
- no ambient fs/net/proc/env/clock/rng/spawn/args/stdin;
- capability graph and policy checks;
- `E04xx` and `E05xx` diagnostics;
- `ceru prove` over the linear-arithmetic subset with structured
  proved/counterexample/unknown results.

Tests:

- contract pass/fail/counterexample fixtures;
- impure or panicking contract rejection;
- invariant checking at construction and public mutation;
- property shrinking and seed reproduction;
- `@no_alloc`/`@no_panic` call-path reporting;
- capability missing/denied/widening fixtures;
- fake capabilities in tests;
- policy denial before code generation;
- linear proof, counterexample, and unsupported-clause fixtures.

### Level 4 — FFI and assembly

Required:

- C ABI declarations and layout checks;
- `foreign "c"` declarations and inline C blocks;
- C++/Rust shims with `extern "C"`;
- assembly modules and inline asm;
- `@repr("C")`, `CStr`, `CString`, raw pointers, callbacks;
- unsafe-by-default foreign calls;
- trust mode `native`/`sandbox`;
- `E06xx` and `F0xxx` diagnostics;
- audit inventory.

Tests:

- C function call and safe wrapper;
- C++ shim and exception boundary;
- Rust shim and panic boundary;
- assembly symbol and ABI;
- inline asm operand/clobber/target checks;
- layout/size/alignment cross-checks;
- null/length validation wrappers;
- callbacks with context pointers;
- sandbox import allowlist;
- missing toolchain and ABI mismatch fixtures.

### Level 5 — Build and determinism

Required:

- manifest parsing;
- lockfile and content hashes;
- acyclic package/module graph;
- no build scripts;
- deterministic diagnostics and artifact hashes;
- `ceru build --repro`;
- incremental invalidation;
- target/profile/policy handling;
- `E08xx` diagnostics;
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
- policy/target/profile invalidation;
- cyclic import/package fixtures;
- invalid manifest fixtures.

### Level 6 — Agent protocol

Required:

- `ceru check --json` validates against `diagnostics.schema.json`;
- `ceru verify --json` validates against `verify.schema.json`;
- stable codes and deterministic ordering;
- `ceru context` with token budgets;
- `ceru impact` with conservative dependency sets;
- `ceru explain --json`;
- `ceru fix --dry-run` and `--safe`;
- `ceru agent` with `check`, `context`, `valid_next`, `verify`;
- `ceru run` and `ceru test` refuse ill-typed safe code;
- `ceru checkpoint` only after a green verify.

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

- a source standard library under `stdlib/src/std/` whose application logic
  is Cerulean, with foreign declarations limited to documented platform
  bindings (`std.math`, `std.gui`, `std.media`);
- observable process interop tests for C, C++, Rust, Go, Python, Java,
  JavaScript/TypeScript, C#/.NET, Swift, and Zig, or a documented missing
  toolchain reported as an unavailable prerequisite;
- a checked-in Cerulean media application built by `ceru build` that loads,
  plays, pauses, seeks, changes volume, advances a playlist, and captures a
  screenshot;
- WAV, OGG, and MP4 fixture playback tests, including a decoded video frame;
- the checks in [`16-ecosystem-and-media.md`](16-ecosystem-and-media.md) §16.5.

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
  builds stage 2 from the same sources; and stage 1 and stage 2 generated
  C/IR text are byte-identical;
- the stage-2 compiler compiles and runs the published positive corpus;
- negative corpus programs fail with catalogued codes and meanings;
- the declaration of unsupported constructs, unchecked semantic areas, host
  toolchain, runtime dependency, and measured memory/output bounds;
- diagnostics are bounded and parser loops are progress-checked.

Tests:

- a script that performs the stage 0 → stage 1 → stage 2 fixpoint;
- byte comparison of generated C/IR for stage 1 and stage 2;
- module/import, struct, enum-payload, match, collection, f-string, `inout`,
  and standard-library corpus programs compiled by stage 2 and compared on
  output;
- negative fixtures for unknown names, arity, immutability, conditions,
  fields, and match exhaustiveness;
- malformed-input tests that terminate with bounded diagnostics.

A Level 8 claim MUST publish the bootstrap subset, stage commands, runtime and
toolchain inputs, fixpoint artifacts (or hashes), corpus outputs, and known
deviations. A one-way port that cannot be rebuilt by its own output does not
qualify.

## Required artifacts

A conforming distribution must ship:

- the grammar and parser;
- the formatter;
- the type checker;
- the ownership checker;
- the capability/policy checker;
- the diagnostic catalog and schema;
- the test runner;
- the build system;
- the agent CLI/JSON-RPC.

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
  the measured gap. The current self-hosted C backend is about 28–34x slower
  than Rust/C++/C/Go on the geometric mean; that result MUST NOT be reported as
  meeting the §13.10.3 target
  ([`../benchmark/comparative/results/latest.md`](../benchmark/comparative/results/latest.md)).

An implementation that cannot approach these targets does not meet the agent-first goal, even if it is semantically correct.

## Claiming conformance

A distribution must publish:

- supported levels;
- unsupported features;
- toolchain versions;
- target triples;
- conformance test results;
- known deviations.

It may not claim “Cerulean conformant” without listing levels and deviations. The reference implementation is not privileged; any implementation that passes the tests is conformant.

## Versioning

- Conformance levels are tied to a specification version.
- Adding a diagnostic code or optional feature does not break existing conformance.
- Changing a code meaning, grammar production, or safety rule requires a new specification version and a conformance update.
- Old editions remain supported by the reference toolchain.

## Test suite layout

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
