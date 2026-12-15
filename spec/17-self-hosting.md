# 17 — Self-hosting bootstrap

This chapter defines what it means for a Cerulean implementation to provide a
compiler written in Cerulean and to claim the self-hosting bootstrap profile.
It does not require the bootstrap compiler to implement the full language; it
requires the compiler to declare its subset and to prove that the subset is
closed under compilation of the compiler itself.

## 17.1 Problem

A language that cannot express its own implementation has an unproven
expressive core. A self-hosting compiler written in the language it compiles is
the strongest practical falsification of that gap: the compiler's own sources
exercise the subset, and the fixpoint check exercises the compiler's
determinism. Without a defined profile, “self-hosting” can be claimed by a
compiler that delegates parsing or checking to another implementation, or by a
one-way port that cannot be rebuilt by its own output.

## 17.2 Terms

- **Stage 0** — a compiler produced by any already-conforming toolchain from
  the self-hosted compiler's sources. Stage 0 is not part of the self-hosted
  claim; it is the seed.
- **Stage 1** — the compiler produced by stage 0 from the self-hosted sources.
- **Stage 2** — the compiler produced by stage 1 from the same sources.
- **Bootstrap subset** — the declared language subset accepted by the
  self-hosted compiler. It MUST include every construct used by the compiler's
  own sources and by the published bootstrap corpus.
- **Fixpoint** — compiling the same sources, with the same flags, runtime, and
  host toolchain, at successive stages produces byte-identical compiler
  artifacts (or, where artifacts are not bit-reproducible, byte-identical
  generated C or IR text plus a documented artifact-equivalence check).

## 17.3 Requirements

An implementation claims the self-hosting bootstrap profile only if all of the
following hold.

1. **Written in Cerulean.** The stage-1 compiler's lexer, parser, semantic
   checks, and code generator are implemented in Cerulean source. Small
   platform bindings may use documented foreign islands; the reference
   bootstrap compiler uses only the language and its standard library.
2. **Declared subset.** The implementation publishes the bootstrap subset, the
   unsupported constructs, and a backend/profile support matrix covering target
   ABI profile, runtime profiles (`freestanding`/`host`), intrinsics and the
   intrinsic registry, floating-point width/fast-math behavior, foreign
   ABI/symbol/dynamic-loading support, TLS/threads, SIMD, and accelerator/GPU
   support. Unsupported constructs MUST fail with catalogued diagnostics using
   `E0809` (backend unsupported), `E0613` (intrinsic), or `E0810` (runtime/ABI
   incompatibility) as applicable; a backend MUST NOT silently widen `f32`,
   accept an intrinsic it cannot implement, or ignore a runtime-profile
   mismatch. A profile that does not enforce a mandatory unsafe or capability
   check MUST declare that unchecked area and MUST NOT report affected code as
   conforming safe code. The reference profile accepts C and C++ foreign blocks
   subject to its published runtime profile; it rejects foreign Rust/assembly
   execution, inline assembly, and `async`.
3. **Fixpoint evidence.** Stage 0 MUST build stage 1 from the published
   sources. Stage 1 MUST build stage 2 from the same sources. The generated
   C/IR text for stage 1 and stage 2 MUST be byte-identical. If the final
   executable is not bit-reproducible, the implementation MUST publish the
   comparison it actually performs and the reason the executable bytes differ.
4. **Positive corpus.** Stage 2 MUST compile and run the published bootstrap
   corpus, including modules, structs, enums with payloads, pattern matching,
   `List`, `Map`, `Option`, `Result`, f-strings, `inout` parameters, calls
   through imported modules, and the standard-library modules the compiler
   itself imports. Expected outputs are checked, not only exit codes.
5. **Negative corpus.** The published corpus MUST include programs that trigger
   unknown names, wrong arity, assignment to an immutable binding, non-boolean
   conditions, missing fields, and non-exhaustive matches. Each MUST fail with
   the catalogued code and meaning from `diagnostics/catalog.md`.
6. **Departures declared.** The implementation MUST state which semantic
   checks are not performed by the bootstrap stage, including any unchecked
   unsafe/foreign/intrinsic boundary, capability flow, ownership, contract
   purity, interface conformance, floating-point width, or runtime-profile
   behavior. The reference bootstrap checker does not claim ownership,
   capability, or contract-purity conformance; those remain the reference
   implementation's responsibility. A bootstrap compiler MUST NOT claim a
   conformance level whose checks it does not perform, and it MUST reject or
   explicitly mark as outside the safe subset any foreign/intrinsic operation
   accepted outside an `unsafe` block.
7. **Bounded output.** Diagnostic collection MUST be bounded, and every parser
   loop MUST make progress or terminate. A compiler that can emit an unbounded
   diagnostic or print stream on malformed input does not satisfy the profile.

## 17.4 Reference bootstrap profile (informative)

The reference implementation's bootstrap compiler lives in `bootstrap/` and
declares profile **B0**:

- modules and imports (local and `std.*`), functions, structs, enums,
  constants, aliases, `test`/`property` declarations with native execution;
- `let`, `var`, assignment, `if`, `match`, `while`, `for`, `loop`, `return`,
  `break`, `continue`, `assume`;
- primitive types, `Text`, `Bytes`, `List`, `Map`, `Set`, `Option`, `Result`,
  `Caps` and capability values, f-strings, arrays, tuples, casts, `is`,
  ranges, `try`, and `&`;
- closures with captured environments, including `move` closures;
- C and C++ foreign modules with checked-in foreign code, includes, link
  names, `pkg-config` discovery, and C-ABI conversion wrappers;
- interfaces and `impl` blocks with runtime method registration, generic
  impl targets, and dynamic `self` dispatch;
- directory entries containing several modules and application `src/` trees;
- native `run` and `test` commands, deterministic property sampling, and a
  native `FakeFs`;
- a JSON-RPC `agent` subset with the `check`, `verify`, `valid_next`, `capabilities`, and `context` methods;
- a whitespace formatter (`fmt`) and a schema-valid `verify` report for one
  source file, with a format gate and native test execution;
- a clang-backed LLVM path for `--backend llvm` and `--emit llvm`;
- ownership checks for moves, field-granular moves, definite initialization,
  borrow conflicts through a view's last use, returned views, stored-view
  storage/rebinding rejection, move-out-of-index rejection, and `inout`/`take`
  places.

B0 rejects `async`, inline assembly, foreign Rust/assembly execution, and
`static mut`. It checks moves, field-granular moves, definite initialization,
borrow conflicts through a view's last use, returned views, stored/rebound/passed-view
rejection, move-out-of-index rejection, and `inout`/`take`
places, but not full alias analysis, capability-type flow, or generic-bound method
resolution beyond declared interface bounds. `@must_use` warnings are emitted and promoted by `verify`. Interface method bodies are compiled and
dispatched dynamically; the bootstrap checker verifies method names, arity,
parameter types, and return types, and validates generic bound names and calls through bound interfaces. `requires` clauses are emitted as runtime checks; `ensures`/`old`/`result` are
parsed but not evaluated by the bootstrap backend. Contract purity, boolean
contract types, and `old` placement are checked.

The reference bootstrap compiler publishes its active backend, target ABI
profile, runtime profile, and intrinsic registry as declared build inputs. The
checked-in v0.1 reference fixpoint uses the direct C-free x86-64 machine-code
backend; retained LLVM/C paths and any host-runtime use are separate declared
backend profiles and do not silently change the fixpoint profile. Any checked-in
runtime used by a stage is part of the trust base: a change to that runtime
requires a new bootstrap fixpoint run. The B0 profile MUST NOT claim support for
C++/Rust/asm execution, host dynamic loading, TLS, foreign threads, or an
intrinsic absent from its published registry.

## 17.5 Evidence

The reference implementation publishes:

```bash
bootstrap/bootstrap.sh
python3 -m unittest discover -s tests -p 'test_selfhost.py' -v
```

The script builds stage 0 with the reference implementation, checks stage 0 on
its own sources, builds stage 1, checks stage 1 on its own sources, builds
stage 2, compares the stage artifacts according to §17.3 item 3, runs the
feature fixture with stage 2, and asserts the negative fixtures fail with
catalogued codes. The checked-in test file performs the same fixpoint, profile,
and fixture checks under its declared resource limits.

The reference implementation publishes its current module/function counts,
artifact sizes, byte comparison, and SHA-256 hashes in
[`../bootstrap/fixpoint.md`](../bootstrap/fixpoint.md). Those values are
informative measurements, not conformance thresholds. Peak memory bounds and
the active backend/profile are published with the profile evidence.

The compiler benchmark suite in `benchmark/compiler/` publishes schema-validated
measurements for checking, emitting, checking the examples tree, building the
GUI and VLC applications, running the contract tests, running all nine runtime
kernel checksums, and the stage-1/stage-2 fixpoint. It fails on a checksum,
build, determinism, or fixpoint mismatch; it is descriptive compiler evidence,
not the runtime-dominance contract.

The major-language comparative profile in `benchmark/comparative/` measures the
same 19 workloads in Cerulean and the top-ten general-purpose TIOBE languages.
At the 2026-12 snapshot it reports the self-hosted C backend about 28–34x slower
than Rust, C++, C, and Go on the geometric mean. That gap does not invalidate
the fixpoint claim, but it MUST be cited when describing self-hosted runtime
performance; the profile MUST NOT be substituted for the §13.10.3 reference
LLVM target.

## 17.6 Compatibility

- The profile is additive: it does not change the meaning of existing
  programs, the grammar, or the diagnostics schema.
- Bootstrap diagnostics are human-readable and reuse catalog codes; a
  bootstrap compiler that does not implement the Level 6 JSON contract MUST
  NOT claim Level 6.
- The profile may be claimed alongside any subset of Levels 0–7 that the
  implementation actually passes. It is not implied by, and does not imply,
  full conformance.
- A bootstrap compiler that relies on a checked-in runtime must treat the
  runtime, target ABI profile, runtime profile, and intrinsic registry as part
  of its build inputs; changing any of them invalidates the fixpoint evidence.
- Declaring a new backend profile, host dynamic-library support, TLS/thread
  support, or accelerator/GPU support requires publishing its support matrix
  and conformance evidence; it does not implicitly expand the B0 claim.

## 17.7 Falsification

The profile is falsified by any of the following:

- stage 0 cannot build stage 1 from the published sources;
- stage 1 cannot build stage 2 from the same sources;
- the published generated C/IR differs between stage 1 and stage 2;
- a stage-2-compiled corpus program produces the wrong output or crashes;
- a negative fixture exits successfully;
- a negative fixture reports a code whose catalog meaning does not match the failure;
- an unsupported intrinsic, `f32` width requirement, or runtime-profile/ABI mismatch is accepted or silently lowered instead of producing `E0613`/`E0809`/`E0810`;
- a foreign or intrinsic operation outside `unsafe` is accepted and reported as conforming safe code;
- the published backend/profile support matrix disagrees with observable compilation results.
- a malformed input causes unbounded diagnostics or a non-terminating parser.
