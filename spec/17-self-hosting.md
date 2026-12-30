# 17 — Self-hosting bootstrap

This chapter defines what it means for a Cerulean implementation to provide a
compiler written in Cerulean and to claim the self-hosting bootstrap profile
([`CONFORMANCE.md`](CONFORMANCE.md), Level 8). It does not require the bootstrap
compiler to implement the full language; it requires the compiler to declare
its subset and to prove that the subset is closed under compilation of the
compiler itself.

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
- **Stage 3** — the compiler produced by stage 2 from the same sources; the
  bootstrap script compares the stage-2 and stage-3 artifacts.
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
   bootstrap compiler uses the language and the source standard library, with
   two small documented foreign C islands (`exit`, `chmod`) that its machine
   backend lowers directly.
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
   conforming safe code. The reference profile B0 supports C, C++, Rust, and
   assembly foreign modules through the retained C/LLVM backends (the machine
   backend's dynamic C ABI loader also handles C foreign declarations),
   synchronous `async`/`await` lowering, `static mut` behind `unsafe`,
   capability-type flow through aliases, aggregates, and impl methods, and
   least-authority checks for public functions and methods. The 2026-12
   intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`, the declared
   intrinsic registry, path-like `link` rejection `E0806`, and retirement of
   ambient `Raw.*`) are enforced by B0. Remaining declared gaps include partial
   alias/lifetime inference beyond last-use extents, least-authority analysis
   for indirect/dynamic dispatch, no sandboxed foreign/WASM import allowlist,
   raw-loader limits (no symbol versioning, glibc initialization skipped,
   hash-only soname dedup), and fast-math lowering currently on the machine
   backend only.
3. **Fixpoint evidence.** Stage 0 MUST build stage 1 from the published
   sources. Stage 1 MUST build stage 2 from the same sources. The stage-1 and
   stage-2 compiler artifacts MUST be byte-identical. The reference script also
   has stage 2 build stage 3 and asserts stage 2 == stage 3; the checked-in
   stage-1, stage-2, and stage-3 artifacts are all byte-identical. If the final
   artifacts are not bit-reproducible, the implementation MUST instead publish
   byte-identical generated C/IR text for the compared stages plus a documented
   artifact-equivalence check and the reason the executable bytes differ. The
   reference fixpoint compares byte-identical C-free machine ELFs directly.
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
   behavior. The reference bootstrap checker performs the declared ownership,
   capability-policy, contract-purity, attribute, interface, capability-type
   flow (aliases, aggregates, impl methods), least-authority (public functions
   and methods), and 2026-12 intrinsic/ABI/numeric checks listed in §17.4. It
   does not claim full alias/lifetime inference beyond last-use extents or
   complete least-authority analysis for indirect/dynamic dispatch, and
   declares the remaining gaps in §17.4. A bootstrap compiler MUST NOT claim a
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
  constants, type aliases, and `test`/`property` declarations with native
  execution;
- `let`, `var`, assignment, `if`, `match`, `while`, `for`, `loop`, `return`,
  `break`, `continue`, `assume`, primitive/`Text`/`Bytes`/`List`/`Map`/`Set`/
  `Option`/`Result`/`Caps` values, f-strings, arrays, tuples, casts, `is`,
  ranges, `try`, and `&`;
- closures with captured environments, including `move` closures, and erased
  generic functions over dynamic values;
- interfaces and `impl` blocks with runtime method registration, generic impl
  targets, dynamic `self` dispatch, method-name/arity/type/return compatibility
  checks, and generic-bound name/method resolution;
- directory entries containing several modules and application `src/` trees;
- native `run` and `test` commands, deterministic property sampling, and a
  native `FakeFs`;
- a C-free x86-64 Linux machine backend used by default: static ELF output,
  direct syscalls, mmap arena, text/value objects, structs/enums, lists/maps,
  f64, closures, clone/futex threads, process execution, loopback sockets,
  filesystem scopes, contract checks, test/property harness, and a raw ELF
  loader for C ABI shared libraries;
- retained LLVM IR (`--backend llvm`/`--emit llvm`) and portable C
  (`--backend c`) backends over `runtime/`; C foreign modules work through the
  machine loader or retained backends, C++/Rust/asm foreign modules through the
  retained backends; unsupported programs fall back unless `--backend machine`
  is forced;
- a full-layout canonical `fmt`, schema-valid `verify` over files and
  directories, linear contract `prove`, `explain`, `caps`, `audit`, `context`,
  `impact`, `fix`, `checkpoint`/`restore`, `doctor`, and the `identity`/`slice`/
  `patch`/`attest` trust commands; self-hosted WASM via `--backend wasm` and
  `run --backend wasm` (the latter requires Node.js); manifest/package commands
  `lock`, `update`, `vendor`, `add`, and `remove`; and the full agent JSON-RPC
  method set (`check`, `verify`, `context`, `capabilities`, `type_at`,
  `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`,
  `restore`);
- ownership checks for moves, field-granular moves, definite initialization,
  borrow conflicts through a view's last use, returned views, stored/rebound/
  passed-view rejection, move-out-of-index rejection, and `inout`/`take`
  places, plus `@cfg` filtering, `is`-narrowing, naming/visibility/unused-local
  checks, and required-return checking;
- `@pure`, `@no_alloc`, and `@no_panic` call-graph fixpoint checks with
  transitive propagation, `@must_use` warnings promoted by `verify`, contract
  purity/boolean/`old`-placement checks, and runtime-checked `requires`/
  `ensures` (including `old`/`result`) on the current native backends;
- capability-policy checking for `--deny <cap>` by direct `caps.<cap>` use and
  call-graph propagation.

B0 supports synchronous `async`/`await` lowering, `static mut` behind `unsafe`,
and foreign C/C++/Rust/asm modules through the retained C/LLVM backends; the
machine backend's raw ELF loader also loads C ABI shared libraries for C
foreign declarations and supports SysV stack arguments beyond six. Inline
assembly is fully lowered on the C backend, limited on the machine backend to
`rdtsc`/`nop`/`pause` without `inout`, and rejected with `E0809` on LLVM.
Capability-type flow covers aliases, aggregates, and impl methods, and
least-authority checks cover public functions and methods. Remaining gaps are
partial alias/lifetime inference beyond last-use extents, least-authority
analysis for indirect/dynamic dispatch, no sandboxed foreign/WASM import
allowlist, raw-loader limits (no symbol versioning, glibc initialization
skipped, hash-only soname dedup), and fast-math lowering currently only on the
machine backend. The 2026-12 intrinsic/ABI/numeric rules are enforced
end-to-end: `E0217`, `E0613`, `E0810`, the declared intrinsic registry,
path-like `link` rejection `E0806`, and retirement of ambient `Raw.*`. The
originally listed legacy-only deviations (WASM, manifests/lockfiles/packages,
extra agent methods) are implemented; the replacement-deviation count is 0 in
`bootstrap/DEVIATIONS.md`.

The reference bootstrap compiler publishes its active backend, target ABI
profile, runtime profile, and declared gaps in `bootstrap/README.md`. The
checked-in v0.1 reference fixpoint uses the direct C-free x86-64 machine-code
backend; retained LLVM/C paths and any host-runtime
use are separate declared backend profiles and do not silently change the
fixpoint profile. The machine backend's raw ELF loader (with its declared
limits), clone/futex threads, and TLS relocation support are declared
machine-profile extensions, not a claim of C++/Rust/asm execution, host C
runtime/TLS/thread support, or an intrinsic absent from the published surface.
Any checked-in runtime used by a stage is part of the trust base: a change to
that runtime requires a new bootstrap fixpoint run.

## 17.5 Evidence

The reference implementation publishes:

```bash
bootstrap/bootstrap.sh
python3 -m unittest discover -s tests -p 'test_selfhost.py' -v
```

The script prefers the checked-in self-hosted seed (falling back to an installed
seed or the legacy compiler only if none exists), checks stage 0 on its own
sources, builds stage 1, checks stage 1, builds stage 2, checks stage 2, builds
stage 3, compares the stage-2 and stage-3 ELF artifacts byte-for-byte, and uses
stage 3 to run the feature fixture and negative checker fixtures. The checked-in
test file performs the same fixpoint, static-ELF/no-libc, profile, and fixture
checks under its declared resource limits. The script and test assert only
stage 2 == stage 3; the checked-in stage 1, stage 2, and stage 3 artifacts also
compare equal manually.

The reference implementation publishes its current module/function counts,
artifact sizes, byte comparison, and SHA-256 hashes in
[`../bootstrap/fixpoint.md`](../bootstrap/fixpoint.md). Those values are
informative measurements, not conformance thresholds. Peak memory bounds and
the active backend/profile are published with the profile evidence.

The compiler benchmark suite in `benchmark/compiler/` publishes schema-validated
measurements for checking, emitting, checking the examples tree, building the
GUI and VLC applications, running the contract tests, running the eight
non-startup runtime kernel checksums (startup is omitted), and a historical
C-text fixpoint. Its checked-in report
predates the machine-backend cutover and has not been regenerated for the
current default; it is descriptive compiler evidence, not the runtime-dominance
contract.

The major-language comparative profile in `benchmark/comparative/` measures the
same 19 workloads in Cerulean and the top-ten general-purpose TIOBE languages.
Checked-in records predate the default machine backend; see §14.6 and
[`docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) for ratios and provenance. Those
gaps do not invalidate the fixpoint claim, but they MUST be cited with their
backend provenance when describing self-hosted runtime performance; the profile
MUST NOT be substituted for the §13.10.3 reference LLVM target.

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
- Level 8 is separate from Lean verification (Level 9 in
  [`CONFORMANCE.md`](CONFORMANCE.md) and Chapter
  [`19-lean-verification.md`](19-lean-verification.md)). A self-hosting
  fixpoint does not imply that the compiler, backends, or runtime are
  Lean-verified, and a Level 8 claim MUST NOT be cited as evidence for Level 9
  or “100% formally verified”. A self-hosted implementation claiming Level 9
  MUST carry the Lean refinement proofs and checked program certificates for
  its claimed compiler stages, backend, and runtime; the checked-in B0
  compiler does not yet carry them and does not claim Level 9.

## 17.7 Falsification

The profile is falsified by any of the following:

- stage 0 cannot build stage 1 from the published sources;
- stage 1 cannot build stage 2 from the same sources;
- stage 2 cannot build stage 3 from the same sources;
- the published fixpoint artifacts (or the generated C/IR fallback text) differ
  between stage 1 and stage 2, or the reference script finds stage 2 differing from stage 3;
- a corpus program compiled by stage 2 or stage 3 produces the wrong output or crashes;
- a negative fixture exits successfully;
- a negative fixture reports a code whose catalog meaning does not match the failure;
- an unsupported intrinsic, `f32` width requirement, or runtime-profile/ABI mismatch is accepted or silently lowered instead of producing `E0613`/`E0809`/`E0810`;
- a foreign or intrinsic operation outside `unsafe` is accepted and reported as conforming safe code;
- the published backend/profile support matrix disagrees with observable compilation results.
- a malformed input causes unbounded diagnostics or a non-terminating parser;
- a Level 8 claim is represented as Level 9 or “100% formally verified” without
  the Lean proofs and certificates required by Chapter 19.
