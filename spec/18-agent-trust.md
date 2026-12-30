# 18 — Agent trust protocol

## 18.1 Problem and threat model

An agent that can edit source is part of the trusted computing base of every
change it makes. The protocol in this chapter makes the *change* checkable
instead of the agent:

- The agent has read/write access to source files.
- The agent may be mistaken or adversarial.
- The compiler implementation is in the trusted computing base unless its
  Lean refinement proofs are supplied and independently checked. A conforming
  Level 9 implementation carries Lean-checked proofs of compiler/backend/runtime
  refinement and emits a Lean-checked `AllProperties` certificate for accepted
  safe programs ([`12-formal-core.md`](12-formal-core.md),
  [`19-lean-verification.md`](19-lean-verification.md)). A forged certificate,
  an unproved compiler path, or a compromised proof outside the Lean kernel
  remains out of scope and MUST NOT be accepted as verified.
- Edits that bypass `ceru patch` are outside the protocol's guarantee. The
  protocol covers changes it applies; it does not detect a bypass after the
  fact, and no field in these documents claims otherwise.

The threat model has four concrete failure modes, each answered by one command:

| Failure mode | Answer |
|---|---|
| The agent edits a base it did not read. | `ceru identity` hashes the exact bytes and resolved effects; `ceru patch` refuses a stale base. |
| The agent grants itself authority or trust it did not have. | `ceru patch` compares the checker's capability map and trust inventory before and after, and requires an explicit declaration. |
| The agent deletes the tests or contracts that would catch the change. | `ceru patch` compares obligation hashes and requires an explicit declaration. |
| A reviewer cannot cheaply recheck the agent's prose claim. | `ceru attest` produces a deterministic record that another party recomputes. |

These checks are possible because authority is a value (§8), contracts are
first-class (§7), source is canonical (§4.9), and builds are deterministic
(§9). A language with ambient I/O and no contract surface cannot produce the
authority delta soundly.

## 18.2 Semantic identity

All hashes in this chapter are `sha256:` followed by 64 lowercase hexadecimal
digits. All spans are UTF-8 byte offsets, `start` inclusive, `end` exclusive
(§4.2). Structured hashes (`artifact_hash`, `symbol_hash`, `interface_hash`,
`obligation_hash`, `slice_hash`, `change_hash`, and `attestation_hash`) are
computed over canonical JSON: object keys sorted, no insignificant whitespace
(`separators=(",", ":")`), UTF-8 encoded. `program_hash` and the top-level
attestation `source_hash` are byte-concatenation hashes over source bytes.

| Name | Definition |
|---|---|
| `program_hash` | SHA-256 over every loaded module, in sorted module-name order: module name bytes, `0x00`, exact module source bytes, `0x00`. |
| `artifact_hash` | SHA-256 over the canonical typed-IR description of the program: module names and source hashes, sorted item names, function signatures with sorted capability sets, unsafe sites, and foreign-module names. It is a semantic hash, not a native binary hash. |
| `source_hash` | SHA-256 of one item's exact source bytes; in an attestation (§18.5), the top-level `source_hash` is the whole-program digest defined below instead. |
| `interface_hash` | Invariant of a function's callable surface (below). |
| `symbol_hash` | Identity of one declared item (below). |
| `obligation_hash` | Invariant of one symbol's proof obligations (below). |
| `test_hash` | Identity of one test or property declaration. |
| `item_text` | The exact source bytes of an item's span. |

An attestation's top-level `source_hash` is the whole-program source digest:
SHA-256 over every loaded module in sorted module-name order, concatenating
module name bytes, `0x00`, exact module source bytes, `0x00` (byte
concatenation, not canonical JSON, the same layout as `program_hash`). It is
distinct from the item-level `source_hash` used in `symbol_hash` and related
documents.

`symbol_hash` is `sha256:` over canonical JSON of:

```json
{"kind": "function", "symbol": "mod.name", "source_hash": "sha256:...", "interface_hash": "sha256:..."}
```

The `kind` is `function`, `type`, `const`, `static`, `foreign`, or `test`. The
second hash field depends on kind: `interface_hash` for functions, `type_hash`
for types, `value_hash` for constants and statics, `foreign_hash` for foreign
declarations, and `test_hash` for tests.

- `type_hash` covers the declaration source and the invariant source when
  present.
- `value_hash` covers the displayed type text and the value source.
- `foreign_hash` covers the ABI and the full declaration source.
- `test_hash` covers the module, the test name, and the body source.

`interface_hash` is `sha256:` over canonical JSON of `symbol`, `signature`,
`params`, `ret`, `requires`, `ensures`, `capabilities`, `attrs`, and
`is_unsafe`. `signature` is the rendered signature text; `params` is the ordered
list of rendered parameter types; `ret` is the displayed return type;
`requires` and `ensures` are ordered lists of rendered contract expressions;
`capabilities` is sorted; `attrs` is sorted by rendered text.

`obligation_hash` is `sha256:` over canonical JSON of `symbol`, `signature`,
`contracts`, `test_hashes`, and `type_shape`.

- `contracts` is the sorted list of `(kind, rendered expression)` pairs.
- `test_hashes` is the sorted list of `(test symbol, test hash)` pairs for tests
  associated with the symbol.
- `type_shape` is the sorted field names with displayed types, sorted variant
  names with displayed positional or field types, the rendered invariant, and
  the sorted list of public method `(name, interface_hash)` pairs.
- Capabilities are excluded. Authority deltas are checked separately (§18.4),
  so one change is never required to be declared twice.

A test symbol is `<module>::test::<name>`.

An implementation MUST NOT include absolute paths, timestamps, durations, or
unordered collections in any document defined by this chapter.

## 18.3 Slices

A context slice is a set of source files that contains the target symbol and
every project symbol the target's resolution needs.

A slice MUST carry the target symbol, the full-program `program_hash`, one entry
per emitted file with its text and the `symbol_hash` of every emitted symbol,
the target's interface, and a certificate.

`complete` MUST be true only when the emitted files recompile standalone with a
green analysis and the recomputed `interface_hash` of the target equals the
`interface_hash` recorded from the full program. A slice that cannot satisfy
both conditions MUST report `complete: false`. An implementation MUST NOT widen
a slice silently to make it compile.

A slice MUST exclude builtin symbols. It MUST emit only imports whose local name
is referenced by an emitted item, because an unused import is an error
(`E0107`). It MUST emit items in original source order. Module paths MUST be
relative to the source root.

`slice_hash` is the canonical hash of the `files` array.

`ceru slice --require-complete` exits nonzero with `E0905` when `complete` is
false. Without that flag, an incomplete slice exits zero with `complete: false`.

A token budget MAY drop optional content in this order: associated tests, the
omission list, then the target interface's rendered text. It MUST set
`over_budget: true` when it does. A budget MUST NOT drop a required file and
MUST NOT change `complete`.

## 18.4 Patches

A patch is a set of byte-range edits bound to the exact base it was authored
against.

A patch document MUST contain `schema`, `base`, and a non-empty `edits`. It
SHOULD contain `intent`. `base.program_hash` and `base.symbols` are required;
`base.symbols` MAY be empty only when no edit touches a symbol, and MUST
contain the `symbol_hash` of every symbol whose span an edit touches. Each edit
is `{file, start, end, replacement}` with UTF-8 byte offsets; `start == end`
inserts, an empty replacement deletes.
`file` MUST be a POSIX path relative to the source root; absolute paths, `..`
segments, and paths outside the root are rejected.

`declared` is optional and MAY contain `capabilities_added` (a map from
function symbol to capability names), `trust_added` (a subset of `unsafe`,
`foreign`, `asm`), `obligations_changed` (a list of symbols or test symbols),
and `reason`. `reason` MUST be present and non-empty whenever any of those
lists or maps is non-empty.

A conforming checker MUST reject, with the codes in §18.6:

1. a missing or stale `base.program_hash`, or a touched symbol whose current
   `symbol_hash` is absent from `base.symbols` or does not match;
2. overlapping edits, out-of-range offsets, a file outside the source root, an
   empty edit list, or a wrong-typed field;
3. a patched tree that does not analyze green, or whose edited file is not in
   canonical form;
4. a capability authorization, broad authority, `unsafe` site, foreign
   declaration, or asm block that is present after the patch and was not
   present before, unless declared;
5. a capability denial from policy after the patch;
6. a removed or changed contract, public signature, public type, or test, or a
   newly added public function or type, unless declared;
7. a declaration that names a change that did not occur.
8. a resulting tree whose Lean proof certificate is missing, stale, mismatched
   to the resulting proof digest, or not Lean-checkable (Level 9; Chapter
   [`19-lean-verification.md`](19-lean-verification.md)).

Delta definitions are exact:

- **Authority.** `caps(fn)` is the function's capability set; a function with a
  `Caps` parameter also counts as broad authority, represented literally as
  `"Caps"` in `caps(fn)` and `capabilities_added`. `added` maps each function
  whose post-patch set is a strict superset of its pre-patch set to the sorted
  new capabilities; `removed` maps each function that lost capabilities to the
  sorted lost ones. Functions that did not exist before count as added when
  they have any capability. Only `added` requires a declaration.
- **Trust.** `unsafe` is the set of `(function, reason, item source hash)` triples
  from `unsafe` blocks; `foreign` is the set of `(module, abi, declaration hash)`
  triples; `asm` is the set of `(function, item source hash)` pairs for inline
  assembly. A category is added when its post-patch set contains an element the
  pre-patch set did not. Only added categories require a declaration.
- **Obligations.** Every public function and public type contributes its
  `obligation_hash`; every test contributes its `test_hash`. A key is changed
  when it existed before and is missing or different after, or when it is a
  newly added public function or type. A newly added test is not a change. The
  changed keys are reported in sorted order.

`ceru patch` MUST NOT write source unless `--apply` is given, and MUST NOT run
tests unless `--apply` is given. `--apply` MUST require the full verification
gate — format, check, policy, and tests with the requested seed — on the staged
tree before writing anything.

An applying implementation MUST:

- write all edits or none;
- re-read every target file immediately before writing and abort if any byte
  differs from the bytes the patch was validated against, reporting `E0901`;
- replace files atomically per file, and restore already-replaced files if a
  replacement fails, reporting `E0904` and the affected paths;
- re-analyze the real tree afterwards and confirm the resulting
  `program_hash` equals the staged result, restoring all originals if it does
  not;
- never report a successful apply after a failed restore.

When the analyzed tree resolves a `cerulean.toml`, the staged analysis loads
the same dependency roots but does not validate the project's own lockfile: the
lock pins a hash of the root package's own sources, so it goes stale on any
source edit by construction. `ceru lock` regenerates it. A change certificate
makes no claim about lockfile freshness, and it MUST NOT claim a check the
staged analysis did not perform.

A change certificate is the patch output document for an applied patch. It MUST
carry `change_hash` (the canonical hash of the document excluding
`change_hash`), the base and result `program_hash` values with symbol hashes,
the actual authority and trust deltas, the changed and declared obligations
with the declaration reason, the per-check booleans, and the test results. A
check-only run MUST report `applied: false` and `change_hash: null`, and MUST
omit `checks` and `tests`: a check-only document claims nothing about tests.

## 18.5 Attestations

An attestation is a deterministic whole-program record that another party can
recompute.

An attestation MUST include the toolchain string, the target triple, the test
seed, the whole-program `source_hash` (§18.2), the artifact hash, the lockfile
hash, the `symbol_hash` of every public function, public type, public constant,
and test, the sorted
capability map, the policy status, the `unsafe` and foreign inventories, the
contract proof results, the test results with seeds and hashes, the per-check
booleans, and a canonical `attestation_hash`. For a Level 9/verified claim it
MUST also include the Lean proof digest, the Lean toolchain version, and the
formalization version (`Cerulean.Basics.formalizationVersion`); the
`attestation_hash` binds them, and `ceru attest --verify` MUST recheck the Lean
proof digest with the pinned toolchain. A red tree or an uncheckable proof MUST
report `ok: false` and `attestation_hash: null`.

`attestation_hash` is the canonical hash of the record excluding
`attestation_hash` and excluding `verify`.

An attestation MUST NOT include timestamps, durations, absolute paths, or
unordered collections. Test results MUST NOT include a duration. Contract
results MUST be sorted by `(function, clause)`; test results MUST be sorted by
name.

`ok` MUST be true only when format, check, policy, and tests are green and no
contract clause produced a counterexample. An `unknown` proof result does not
make an attestation fail; it is recorded.

On a red tree, an implementation MUST report `ok: false`, an `attestation_hash`
of `null`, empty hash and map fields, and the diagnostics. It MUST NOT write an
attestation file.

`ceru attest --verify FILE` MUST rebuild the current attestation with the
stored seed and compare every top-level field other than `verify` and
`attestation_hash` by canonical JSON. A mismatch MUST exit nonzero with
`E0906` and MUST appear in `verify.mismatches` as `{field, expected, actual}`.
`--verify` MUST NOT write.

An attestation is evidence about one tree at one toolchain version. It is not a
proof of functional correctness and it does not survive an edit: any change to
source, policy, seed, toolchain, or target changes `attestation_hash`.

## 18.6 Diagnostics

Codes `E0901`–`E0906` are defined in
[`diagnostics/catalog.md`](diagnostics/catalog.md); all are non-fixable. An
unknown or ambiguous symbol selector in `ceru identity` or `ceru slice` uses
the existing `E0102` and names the candidates in the message.

## 18.7 Guarantees and non-guarantees

The protocol guarantees, for a change applied by `ceru patch`:

1. The change was authored against the exact base bytes it was applied to.
2. No capability, broad authority, `unsafe` site, foreign declaration, or asm
   block was added without an explicit, reviewable declaration.
3. No contract, public signature, public type, or test was removed or changed
   without an explicit, reviewable declaration.
4. The tree after the change passes format, check, policy, and tests when the
   certificate says so.
5. The resulting state has a content-addressed identity that a third party
   recomputes with `ceru attest --verify`.

It does not guarantee:

- that the patch does what its `intent` or `reason` says. A declaration makes a
  change visible and reviewable; it does not prove the stated reason true;
- functional correctness;
- anything about edits applied without `ceru patch`, including edits made by a
  different tool;
- anything about a malicious or compromised compiler or proof outside the Lean
  kernel, or about a foreign or `unsafe` block behaving as declared (Lean
  refinement proofs and certificates bound by proof digests are the mechanism
  that makes compiler/runtime behavior checkable; recheck with the pinned
  toolchain is required for verified claims);
- native binary reproducibility. `artifact_hash` is the semantic typed-IR hash,
  not a hash of an executable;
- that a slice exposing a symbol is complete for *behavioral* reasoning about
  that symbol; `complete` is a recompilation and interface-invariance claim.

## 18.8 Conformance and falsification

Conformance for this chapter requires:

- `ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest` with the
  documents defined in `identity.schema.json`, `slice.schema.json`,
  `patch.schema.json`, and `attest.schema.json`;
- deterministic output: two runs over the same tree produce byte-identical
  documents;
- a slice whose `complete` claim is backed by a standalone recompilation;
- every patch rejection rule in §18.4, each with a fixture that triggers it;
- tamper detection: a modified attestation is rejected with `E0906`.

The chapter is falsified if:

- an agent obtains a capability, `unsafe` site, foreign declaration, or asm
  block through `ceru patch` without a declaration and without a diagnostic;
- a patch applies on a stale base, or applies partially;
- a slice reports `complete: true` while failing to recompile standalone;
- a modified attestation verifies;
- output is not byte-identical across two runs on the same tree;
- a patch or attestation accepts a missing, stale, forged, or non-Lean-checkable
  proof digest, or claims verified/Level 9 status for an unproved compiler,
  backend, or runtime path.

Falsification is a defect in this chapter, not in the tests.

## 18.9 Lean verification receipts

A Level 9 implementation attaches a **Lean verification receipt** to every
accepted safe program, verification report, build certificate, and attestation:

- the proof term or proof artifact digest of the Lean-checked
  `AllProperties` certificate (`Cerulean.cerulean_safe_code_verified` or an
  equivalent theorem importing the normative modules);
- the Lean toolchain version, formalization version, target triple, runtime
  profile, ABI profile, fast-math mode, and the list of verified
  compiler/backend/runtime paths whose refinement proofs were used;
- the content-addressed certificate fields (core typing, ownership trace,
  capability context, contract/invariant evidence, effects, concurrency,
  modules/build, trust/registry, numeric profile, protocol gate, compiler
  refinement) summarized by their digests.

An independent reviewer with the pinned Lean toolchain MUST be able to
recompute each digest and recheck the proof (`lake build`/Lean kernel recheck
or `leanchecker`). Receipts MUST NOT contain timestamps, durations, absolute
paths, or unordered collections. A receipt that cannot be rechecked, or whose
digest differs from the tree/toolchain/profile it claims, invalidates the
verified claim and any dependent attestation (`E0906` for attestation
mismatches; a verification/build failure otherwise, without introducing a new
diagnostic code). A patch that changes source, policy, profiles, proof
artifacts, or tests MUST regenerate the receipt and rebind its digest before
the tree can be reported as verified.
