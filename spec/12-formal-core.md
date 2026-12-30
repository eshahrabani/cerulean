# 12 — Formal core and Lean verification

## 12.1 Purpose

This chapter defines the formal core of Cerulean and the machine-checked
verification obligation for the whole language. The formal core is no longer a
small illustrative subset: **all language features are formalized**, and the
safety claims of this specification are theorems in the Lean 4 project under
[`lean/`](lean/). A program is *safe* when it satisfies the definition in
§12.6 and is covered by a verified-program certificate (§12.8, Chapter
[`19-lean-verification.md`](19-lean-verification.md)).

The formal model covers the full surface language: lexical tokens, every
grammar production and statement/expression disambiguation rule, the canonical
formatter, type categories and typing rules, ownership and borrows, drop,
capabilities and attenuation, contracts and proofs, effect analyses,
integer/floating-point/conversion semantics, concurrency and structured scopes,
modules/packages/build determinism, foreign/ABI/intrinsic/assembly boundaries,
the agent diagnostic and trust protocol, the core operational semantics, and
the compiler/backend/runtime refinement interfaces.

## 12.2 Normative mechanization requirements

The Lean project under `spec/lean/` is normative:

- The toolchain is pinned in [`lean/lean-toolchain`](lean/lean-toolchain) and
  has no external package dependencies. The build command is
  `cd spec/lean && lake build`; it **MUST** exit 0.
- The project **MUST NOT** contain `sorry`, `admit`, or a project-declared
  `axiom`. The kernel axioms used by a theorem (`propext`, `Classical.choice`,
  `Quot.sound`) are reported by `#print axioms`; any additional axiom or
  `sorryAx` **MUST** be rejected. The master theorem
  `Cerulean.cerulean_safe_code_verified` currently reports only the Lean
  kernel's standard axioms.
- Every rule stated as normative in Chapters 04–11 and 16–18 **MUST** have a
  corresponding definition or theorem entry in the Lean formalization. The
  module map is §12.4; omissions are specification defects.
- A conforming implementation **MUST NOT** claim a safety guarantee, a
  Level 9 Lean-verified conformance, or that safe Cerulean code is formally
  verified unless the Lean formalization builds as above and the implementation
  carries the Lean-checked proofs and program certificates required by §12.8
  and Chapter [`19-lean-verification.md`](19-lean-verification.md).

## 12.3 Formal model

The model is structured so that every surface feature reduces to formal
objects in Lean:

- The complete surface AST, attributes, declarations, statements,
  expressions, patterns, types, manifest/lockfile records, diagnostics, RPC
  methods, CLI commands, and trust-protocol documents are in
  [`lean/Cerulean/Syntax.lean`](lean/Cerulean/Syntax.lean).
- Lexing is a deterministic token-class classifier plus scanner; raw-string LF
  normalization is a right-fold state machine; raw code blocks are scanned by
  explicit terminator lines ([`Lexer.lean`](lean/Cerulean/Lexer.lean)).
- Parsing is a deterministic one-token classifier plus disambiguation rules and
  a concrete fuel-bounded type parser over all type productions
  ([`Parser.lean`](lean/Cerulean/Parser.lean)); formatting is a canonical
  layout normalizer ([`Formatter.lean`](lean/Cerulean/Formatter.lean)).
- The typed evaluation core comprises values `CValue`, types `CTy`, value
  typing `ValTyped`, function table well-formedness `FnWF`, environments
  `EnvMatches`, typing `HasType` with `retTy` for `try`/`return`, sound
  operator specifications `BinSpec`/`UnSpec` in `Ops`, and a fuel-indexed
  evaluator `evalFuel` with outcomes `value`, `earlyReturn`, `panic`, and
  `outOfFuel` ([`Runtime.lean`](lean/Cerulean/Runtime.lean)). Surface features
  outside the small evaluation core are modeled by the feature modules listed
  in §12.4; a verified implementation connects its elaborator and checker to
  the core through the certificate in §12.8.
- Ownership is the place state machine of [`Ownership.lean`](lean/Cerulean/Ownership.lean)
  (`OwnState`, `PlaceWellFormed`, `WF`, `applyOp`, `runOps`, `ValidTrace`,
  second-class view extents `Within`).
- Capability authority is the `CapAuth`/`Attenuate`/`CapExpr` calculus of
  [`Capabilities.lean`](lean/Cerulean/Capabilities.lean) with `CapTyped`,
  `UsesCap`, attenuation, tokens, policy grants, sandbox imports, and fakes.
- Contracts are `PureExpr`/`evalPure`, `FnContract`/`evaluateCall`,
  `checkInvariant`, `SolverResult` over assignments, and property-test cases in
  [`Contracts.lean`](lean/Cerulean/Contracts.lean); effects are `EffectSet`,
  annotations, call-path analysis, and ambient exceptions in
  [`Effects.lean`](lean/Cerulean/Effects.lean).
- Numbers are `fits`/`evalCheckedBin`/`wrap`/`narrowTo`/`isLossless`,
  `FloatProfile` with `IEEE754Lawful`, width-preserving `evalFloat32`/
  `evalFloat64`, `@fastmath` mode selection, exact bit conversions, and
  endian-explicit raw memory in [`Numbers.lean`](lean/Cerulean/Numbers.lean).
- Modules, coherence, lockfiles, build inputs, IR annotation preservation,
  backend profiles, and the WASM subset are in [`Modules.lean`](lean/Cerulean/Modules.lean).
- Foreign ABI types, intrinsic blocks and registry, intrinsic call checks,
  the trust fragment `TrustExpr`/`SafeTrustExpr`/`TrustSafeRun`, audit
  inventory, symbols, dynamic libraries, shims, callbacks, foreign threads,
  sandbox imports, and inline-asm options are in [`Foreign.lean`](lean/Cerulean/Foreign.lean).
- Concurrency `Send`/`Sync`, captures, access conflicts, structured scope
  closure, cancellation, detach, await, and foreign-thread trust are in
  [`Concurrency.lean`](lean/Cerulean/Concurrency.lean).
- Surface type constraints — categories, optional-type well-formedness,
  allowed coercions, nominal typing, generic invariance, literal defaults and
  range checks, `unknown` narrowing, exhaustive matching, indexing, derives,
  attributes, `@cfg`, visibility, shadowing, option chains, and result/option
  coverage — are in [`Types.lean`](lean/Cerulean/Types.lean).
- Diagnostics, fixes, verification gate, checkpoints, contexts, impact,
  valid-next, RPC/CLI surfaces, hash determinism, attestations, slices, and all
  patch rejection/atomicity rules are in [`Protocol.lean`](lean/Cerulean/Protocol.lean).
- Composition and the master theorem are in [`Verification.lean`](lean/Cerulean/Verification.lean).

## 12.4 Module and theorem map

| Lean module | Formalized features | Key definitions/theorems |
|---|---|---|
| `Basics.lean` | names, spans, formalization version | `Name`, `Span` |
| `Syntax.lean` | every grammar production, all declarations/expressions/types/patterns, attributes, foreign/asm/intrinsic blocks, manifests, diagnostics, protocol documents, RPC/CLI methods | complete AST |
| `Lexer.lean` | ASCII identifiers, keywords/reserved/contextual sets, comments, literals, raw strings with LF normalization, raw code blocks | `lexStep_unique`, `lexRun_unique`, `normalizeLF_idempotent`, `ident_char_ascii` |
| `Parser.lean` | one-token classification, statement/expression disambiguation, concrete type parser, double-optional rejection | `parser_unique`, `parseType_unique`, `value_context_is_expr`, `final_block_like_is_expr`, `nonfinal_block_like_is_stmt`, `block_stmt_takes_no_semicolon` |
| `Formatter.lean` | canonical gaps/indentation, comments/tokens preserved, semantics preservation and idempotence | `formatLayout_idempotent`, `formatLayout_preserves_tokens`, `formatLayout_preserves_comments`, `formatLayout_semantics`, `normalizeGap_canonical` |
| `Types.lean` | type categories, optional type rules, `any` absence, coercions, nominal/generic typing, literals, `unknown` narrowing, exhaustive matching, indexing, derives/attributes, `@cfg`, visibility/lints, option chains | `nested_optional_rejected`, `no_implicit_numeric_conversion`, `nominal_distinct`, `generic_args_invariant`, `literal_range_required`, `narrowDyn_typed`, `missing_false_not_exhaustive`, `index_out_of_bounds_panics`, `derive_closed`, `attribute_closed`, `cfg_key_restricted` |
| `Ownership.lean` | places, modes, borrows, views, drop, copy/drop, drop order, call parameter modes | `applyOp_wf`, `runOps_wf`, `no_use_after_move`, `no_use_after_drop`, `dropStep_once`, `exclusive_borrow_blocks_all`, `shared_borrow_blocks_mutation`, `returned_view_rejected`, `within_trans`, `take_mode_requires_move` |
| `Capabilities.lean` | authority/attenuation, capability context, policy, sandbox grants, tokens, fakes | `attenuate_le_parent`, `authLe_trans`, `capTyped_uses_mem`, `no_authority_without_caps`, `capsBundle_complete`, `denied_cap_not_granted`, `sandbox_allows_iff` |
| `Contracts.lean` | pure contracts, `old`/`result`/`implies`, runtime checking, `@unchecked`, invariants, proving interface, deterministic properties/shrinking | `requires_failure_yields_violation`, `checked_success_implies_ensures`, `checked_ensures_failure_violation`, `unchecked_has_reason`, `checkInvariant_sound`, `solver_result_sound`, `shrink_decreases` |
| `Effects.lean` | effect sets, `@pure`/`@no_alloc`/`@no_panic`, call-graph fixpoint, ambient exceptions | `traceEffects_subset`, `pure_field_false`, `noAlloc_forbids_alloc`, `noPanic_forbids_panic`, `trace_pure_no_capability`, `pure_excludes_ambient` |
| `Numbers.lean` | integer bounds/checked arithmetic/wrapping, lossless and checked conversions, IEEE profile laws, float width, `@fastmath`, bits, endianness/alignment | `evalCheckedBin_fits`, `wrap_fits`, `lossless_preserved`, `f32_arithmetic_stays_f32`, `fastmath_opt_in`, `ieee_nan_comparisons`, `float_to_int_checked_fits`, `endian_orders_distinct`, `unaligned_raw_rejected` |
| `Concurrency.lean` | `Send`/`Sync`, captures, access conflicts, structured scopes, detach, await, cancellation, panic join, foreign threads | `rc_not_send`, `arc_sync_requires_send_sync`, `noRaces_append`, `spawnTask_noRaces`, `closeScope_requires_finished`, `closed_scope_no_live_borrow`, `safe_detach_disallowed`, `await_rejects_live_borrow`, `panic_becomes_task_error` |
| `Modules.lean` | module/import graphs, rank certificates, impl coherence/orphan, manifests/lockfiles, deterministic builds, cache keys, compilation phases, IR preservation, backends/WASM | `rankedGraph_acyclic`, `moduleGraph_acyclic`, `impl_coherent_unique`, `stale_lock_rejected`, `build_eq_of_same_inputs`, `build_independent_of_ambient`, `cache_key_independent_of_mtime`, `lower_preserves_annotations`, `wasm_unsupported_diagnostic` |
| `Foreign.lean` | ABI types, `@repr("C")`, intrinsic blocks/registry/calls, FFI isolation, audit inventory, profiles, symbols, dynamic libraries, shims, callbacks, threads, sandbox imports, asm options | `text_not_abi`, `reprC_struct_is_abi`, `intrinsic_block_rejects_code`, `intrinsic_registry_closed`, `intrinsic_call_requires_unsafe`, `safe_program_no_trust_steps`, `audit_complete`, `freestanding_rejects_host`, `exact_symbol_match`, `rust_shim_ok`, `foreign_sandbox_import_requires_declaration`, `asm_option_in_closed_set` |
| `Runtime.lean` | values/types/env/function tables, operator specifications, `evalFuel`, type soundness, concrete sound operator instance | `evalFuel_sound`, `valTyped_fn_inv`, `valTyped_result_inv`, `envMatches_extend`, `single_env_matches`, `demoOps_sound` |
| `Protocol.lean` | diagnostic codes, structured fixes, verification gate, checkpoints/restore, context budget, impact, valid-next, RPC/CLI surfaces, hashes, attestation, slices, patch validity/rejection/atomicity | `valid_code_example`, `overlapping_fix_rejected`, `verify_ok_requires_all_checks`, `make_checkpoint_green`, `trim_preserves_required_context`, `impact_includes_direct_dependency`, `all_rpc_methods_covered`, `tampered_attestation_rejected`, `complete_slice_interface_preserved`, `stale_base_rejected`, `failed_apply_leaves_tree_unchanged` |
| `Verification.lean` | certificate composition, master theorem, compiler/backend refinement interface | `VerifiedProgramCertificate`, `AllProperties`, `cerulean_safe_code_verified`, `VerifiedCompiler`, `verified_compiler_refines` |

## 12.5 Judgments

The formal judgments have the following meanings:

- \(\Gamma \vdash e : T\) is `HasType funcs ops retTy Γ e T` in
  `Runtime.lean`: environment \(\Gamma\) maps names to `CTy`, `retTy` is the
  enclosing function's return type for `try`/`return`, and `ops` carries sound
  binary/unary operator specifications.
- \(\Gamma \vdash p : T @ m\) is the place judgment represented by the
  `OwnState`/`PlaceState` machine in `Ownership.lean`: each place has a mode in
  `{own, moved, uninit, shared, exclusive, dropped}`, shared/exclusive borrow
  counters, and a drop count; `WF` is the per-place invariant and `ValidTrace`
  records checked transitions.
- \(\Gamma; K \vdash e : T\) is the capability-aware judgment `CapTyped K e`
  in `Capabilities.lean`, where \(K\) is the list of capability kinds reachable
  from parameters/`Caps`/attenuation; `UsesCap e c` records free capability
  requirements.
- \(P \models \text{requires/ensures}\) is `evaluateCall` in
  `Contracts.lean`: checked calls test `requires` at entry and `ensures` at
  every return, and violations yield `contractViolation` panics; `@unchecked`
  is governed by `FnContract.wellFormed`.
- `SafeTrustExpr` is the syntactic safety predicate for foreign, intrinsic,
  asm, raw-pointer, and `static mut` constructs; `TrustSafeRun trust e` is the
  trust-indexed execution relation in `Foreign.lean`.

## 12.6 Safe program

A program is safe if:

- it contains no `unsafe` block or `unsafe fn` call;
- it contains no foreign or intrinsic call and no inline asm, and no raw
  pointer dereference or address conversion;
- it contains no `static mut` access;
- any `@unchecked` contract is audited with a non-empty reason; contracts do
  not affect memory safety, so `@unchecked` does not disable any memory-safety
  check;
- all capability values originate from `Caps` or attenuation, including `Gpu`;
- all `Drop` implementations are safe (no unsafe in `drop`);
- no `any` type or unchecked cast exists; `unknown` is narrowed before use;
- it is accepted by a Lean-verified checker whose certificate proves the
  properties in §12.7.

Safe code may panic, abort, allocate, and print; those are defined outcomes and
ambient exceptions (`panic`/`outOfFuel`/ambient effects in the model). `unsafe`
adds operations; it never disables type, ownership, capability, or contract
checking.

## 12.7 Theorems

Every theorem below is machine-checked in `spec/lean/`; theorem names are the
Lean declarations.

### T1 — Parse determinism

`lexStep_unique`, `lexRun_unique`: at every source position at most one token
and remainder exists, so the complete token sequence is unique.
`parser_unique` and `parseType_unique`: a deterministic parser produces at most
one AST/type and remainder; `disambiguate` fixes statement/expression roles by
context (`value_context_is_expr`, `final_block_like_is_expr`,
`nonfinal_block_like_is_stmt`, `block_stmt_takes_no_semicolon`). The concrete
type parser covers all type productions; a second `?` suffix is rejected
(`nested_optional_rejected`). `normalizeLF_idempotent` proves raw-string LF
normalization determinism.

### T2 — Type soundness (progress and preservation)

`evalFuel_sound`: for every fuel bound, a well-typed expression under a
matching environment evaluates to a value of its declared type, an early return
carrying the declared function result type, an explicit `panic`/abort, or
fuel-exhausted divergence — there is no type-stuck value. Environment extension
preserves matching (`envMatches_extend`, `single_env_matches`); canonical value
forms are `valTyped_unit_inv`, `valTyped_bool_inv`, `valTyped_fn_inv`,
`valTyped_result_inv`. Surface constraints are mechanized: no implicit numeric
conversion (`no_implicit_numeric_conversion`), nominal distinctness
(`nominal_distinct`), generic invariance (`generic_args_invariant`), literal
defaults/ranges (`int_literal_defaults_i32`, `float_literal_defaults_f64`,
`literal_range_required`), `unknown` narrowing (`narrowDyn_typed`), exhaustive
matching (`missing_false_not_exhaustive`, `bool_two_arms_exhaustive`,
`option_requires_none_and_some`, `result_requires_ok_and_err`), index bounds
(`index_out_of_bounds_panics`).

### T3 — Ownership safety

`applyOp_wf` and `runOps_wf` prove the ownership invariant is preserved by every
checked operation and every checked trace (`ValidTrace_wf`).
`no_use_after_move`, `no_use_after_drop`, `moved_blocks_use`,
`moved_assigns_ok`: moved/dropped places cannot be read, copied, borrowed, or
dropped until legally reassigned/initialized. `dropStep_once` proves a dropped
place cannot be dropped twice; `dropStep_count_le_one` bounds drop counts;
`exclusive_borrow_blocks_all` proves an exclusive borrow blocks all other
accesses; `shared_borrow_blocks_mutation` blocks mutation/move/drop/exclusive
borrowing while shared borrows live. `returned_view_rejected` and
`stored_view_rejected` enforce extent containment (`within_trans`); drop order
is deterministic (`localDropOrder_nodup`, `fieldDropOrder_nodup`); parameter
modes enforce move/exclusive/shared rules (`take_mode_requires_move`,
`inout_mode_requires_exclusive`, `shared_mode_not_move`); `Copy` types cannot
implement `Drop` (`copy_type_no_drop`).

### T4 — Authority confinement

`capTyped_uses_mem`: every free capability requirement of a well-typed
capability expression is in its context; `no_authority_without_caps`: an empty
capability context cannot use any capability. `attenuate_le_parent`,
`attenuate_chain_no_widen`, `authLe_trans`: attenuation never widens and
composition stays within the parent authority. `capsBundle_complete`: the
runtime `Caps` bundle contains every capability kind (the only runtime source).
Policy and sandbox: `denied_cap_not_granted`, `runtimeGrant_not_denied`,
`policy_allows_grant`, `sandbox_allows_iff`,
`sandbox_import_requires_declaration`, `deny_foreign_blocks`. There is no user
capability constructor in `CapExpr`/`CapTyped`; capability tokens are runtime
values attenuated only through `attenuateToken`. stdout/stderr, allocation, and
panic remain the documented ambient exceptions (`ambient_no_capability`,
`ambient_no_unsafe`).

### T5 — FFI isolation

`safeTrustExpr_run_false`, `safe_run_false_no_trust`, and
`safe_program_no_trust_steps`: a safe program executes in trust context
`false` and contains no foreign, intrinsic, asm, raw-pointer, `static mut`, or
`unsafe` operation. `audit_complete`: every trust-requiring construct yields a
non-empty audit inventory; `safe_program_audit_empty` for safe programs.
`intrinsic_call_requires_unsafe`, `intrinsic_call_requires_registry`:
intrinsics require an `unsafe` context and a registry entry with matching
target; `intrinsic_registry_closed` restricts effect classes to the closed set;
`intrinsic_block_rejects_code`, `intrinsic_block_rejects_include`,
`intrinsic_block_rejects_link`: intrinsic blocks contain only signatures.
ABI checks: `text_not_abi`, `bytes_not_abi`, `list_not_abi`,
`option_not_abi`, `result_not_abi`, `unmarked_struct_not_abi` exclude non-ABI
types; `reprC_struct_is_abi` admits declared `@repr("C")` types.
Profile/symbol rules: `freestanding_rejects_host`,
`freestanding_profile_rejects_libc`, `exact_symbol_match`,
`legacy_alias_not_substituted`, `optional_missing_typed`,
`cpp_requires_c_linkage`, `rust_c_linkage_required`,
`rust_panic_boundary_required`, `capturing_callback_rejected`,
`sandbox_forbids_foreign_threads`, `asm_option_in_closed_set`,
`asm_unknown_option_rejected`.

### T6 — Contract enforcement

`requires_failure_yields_violation`: a failed precondition produces a
`contractViolation` panic at entry. `checked_ensures_failure_violation`: a
failed postcondition produces a violation at return. `checked_success_implies_ensures`:
any checked call that returns satisfies both `requires` and `ensures`.
`unchecked_skips_checks` and `unchecked_has_reason`: `@unchecked` skips runtime
checks only with an audited, non-empty reason and never disables type or
memory safety. `checkInvariant_sound`: checked construction/public mutation
returns only values satisfying the invariant. `evalPure` is total and
side-effect-free (`evalPure_pure`, `evalPure_determined`). `solver_result_sound`:
`proved` carries a universally valid proof, `counterexample` a refuting
assignment, `unknown` is conservative and never a false proof;
`shrink_decreases` proves shrinking strictly reduces input size;
`runProperty_deterministic` proves seeded property runs are deterministic.

### T7 — Effect analyses and ambient exceptions

`traceEffects_subset`: the union of direct effects along any reachable call
trace is contained in the declared bound. `pure_field_false`,
`pure_subset_empty_eq`, `pure_no_alloc`, `pure_no_panic`, `pure_no_io`,
`pure_no_cap`, `pure_no_unsafe`, `pure_no_mutable_global`: `@pure` excludes all
listed effects; `noAlloc_forbids_alloc`, `reachable_no_alloc`,
`noPanic_forbids_panic`, `reachable_no_panic`: `@no_alloc`/`@no_panic` are
call-graph-attested; `trace_pure_no_capability`, `pure_excludes_ambient`
exclude ambient exceptions from `@pure`.

### T8 — Concurrency and data-race freedom

`rc_not_send`, `rc_not_sync`, `cell_not_sync`, `rawPtr_not_send`,
`arc_sync_requires_send_sync`: auto-trait rules. `capture_checked_implies_send_or_sync`:
closure captures require `Send` by value or `Sync` by shared borrow.
`noRaces_append`, `spawnTask_noRaces`, `spawnTask_rejects_conflict`: a
capture-checked spawn preserves race freedom or rejects a conflict.
`closeScope_requires_finished`, `closed_scope_no_running_task`,
`closed_scope_no_live_borrow`: a scope returns only after all tasks finish, so
borrowed state cannot outlive the scope. `safe_detach_disallowed`:
`await_rejects_live_borrow`: `panic_becomes_task_error`: task panics become
`TaskError.Panic`; `taskStatusAfterCancel` models cooperative cancellation;
`sandbox_forbids_foreign_threads`.

### T9 — Numeric, floating-point, and conversion semantics

`fits`/`evalCheckedBin_fits`: checked integer operations always produce
in-range integers or panic; `checked_div_zero_fails`, `checked_overflow_fails`.
`wrap_fits` and `release_result_fits`: explicit release wrapping stays in the
declared width; the default profile remains checked. `narrowTo_some_fits`,
`narrowTo_none_iff`: checked `as?` returns a value only when it fits and
`none` exactly when it does not; `lossless_preserved`: `as` lossless
conversions preserve every source value. `f32_arithmetic_stays_f32`,
`f64_arithmetic_stays_f64`, `f32_comparison_is_bool`: no silent widening.
`fastmath_opt_in`: `--release` does not enable relaxations; only `@fastmath`/
`--fast-math` selects `fastmath`. `ieee_nan_comparisons`,
`nan_ne_true`, `strict_comparison_laws`: NaN unordered comparison laws hold for
any `IEEE754Lawful` profile. `float_to_int_checked_fits`,
`from_bits_roundtrip`/`f32_bits_roundtrip`; `endian_orders_distinct`,
`short_buffer_load_none`, `unaligned_raw_rejected`, `undersized_raw_rejected`.

### T10 — Formatting, modules, builds, and IR determinism

`formatLayout_idempotent`, `formatLayout_preserves_tokens`,
`formatLayout_preserves_comments`, `formatLayout_semantics`: canonical
formatting is idempotent, preserves comments/tokens, and preserves meaning for
any token-stream semantics. `rankedGraph_acyclic`, `moduleGraph_acyclic`:
ranked module/import graphs are acyclic; `impl_coherent_unique`: at most one
impl per (interface, type); `checkImplOrphan`/`orphan_impl_rejected`.
`build_eq_of_same_inputs`, `build_independent_of_ambient`,
`cache_key_independent_of_mtime`: builds are pure functions of declared inputs
and independent of ambient values/mtimes; `stale_lock_rejected` and
`linkEntryValid_iff` enforce lockfile and path-like-link rejection.
`lower_preserves_annotations`: lowered IR preserves ownership modes,
capabilities, contracts, unsafe sites, foreign modules, and spans;
`all_compile_phases_complete`; `wasm_rejects_structural`,
`wasm_rejects_foreign`, `wasm_rejects_async`, `wasm_unsupported_diagnostic`.

### T11 — Diagnostics, agent interface, and trust protocol

`valid_code_example`/`invalid_code_example`: stable code format;
`overlapping_fix_rejected` and `safe_fix_semantics_preserving`: fixes are
validated and safe fixes are preserving; `verify_ok_requires_all_checks`,
`verify_ok_implies_phase_ok`: the single verification gate requires all checks;
`make_checkpoint_green`, `restoreAllowed`, `dirty_restore_disallowed`:
checkpoints/restore rules; `trim_preserves_required_context`: context budgets
never drop signature/contracts/capabilities/callers/callees;
`impact_includes_direct_dependency`: impact sets include dependents;
`all_rpc_methods_covered`, `all_cli_commands_covered`: full protocol surfaces.
`canonical_hash_deterministic`; `tampered_attestation_rejected` (`E0906` by
construction); `complete_slice_interface_preserved`: complete slices recompile
and preserve interface hashes. Patch rules: `stale_base_rejected`,
`empty_patch_rejected`, `overlapping_patch_rejected`,
`out_of_range_patch_rejected`, `policy_denied_patch_rejected`,
`noncanonical_patch_rejected`, `red_tree_patch_rejected`,
`undeclared_authority_patch_rejected`, `undeclared_trust_patch_rejected`,
`undeclared_obligation_patch_rejected`, `ghost_declaration_rejected`,
`authority_delta_requires_reason`; `failed_apply_leaves_tree_unchanged` and
`successful_apply_writes_tree`: application is all-or-none.

### T12 — Verified compilation and runtime behavior

The model distinguishes the proved specification core from implementation
refinement obligations. `verified_compiler_refines`: a verified compiler
preserves IR annotations and carries Lean proofs of IR annotation preservation
and runtime behavior agreement. `VerifiedCompiler`, `BackendVerification`,
`lower_preserves_annotations`, and `evalFuel_sound` define and prove the
interfaces. Every compiler phase in §9.5, every claimed backend, and the
runtime MUST carry Lean proofs refining the verified semantics to emitted
behavior; these proofs are certificate fields and are type-checked by Lean.
`cerulean_safe_code_verified` composes every component into `AllProperties`
(§12.8). An implementation without these proofs **MUST NOT** claim Level 9 or
formal verification of safe code.

## 12.8 Verified-program certificate and master theorem

A verified implementation associates each accepted safe program with a
`VerifiedProgramCertificate` (or a type-checked proof of the same obligations
in an implementation module that imports the normative Lean modules). The
certificate contains:

- `CoreTypingCertificate`: well-formed function table, environment matching,
  and an accepted core typing derivation;
- `OwnershipCertificate`: a checked ownership trace from a `WF` start state;
- `CapabilityCertificate`: a `CapTyped` derivation;
- `ContractCertificate`: a checked call returning under contract;
- `EffectsCertificate`: annotation and call-graph effect analysis;
- `ConcurrencyCertificate`: race-free accesses with a checked spawn;
- `ModuleCertificate`: module graph well-formedness with a rank certificate;
- `BuildCertificate`: declared deterministic build inputs;
- `ForeignCertificate`: `SafeTrustExpr` and closed registry evidence;
- `NumericCertificate`: an `IEEE754Lawful` profile and NaN test case;
- `CompilerCertificate`: backend/IR/runtime refinement proofs;
- `ProtocolCertificate`: a green verification report.

The master theorem `Cerulean.cerulean_safe_code_verified` proves: for every
`cert : VerifiedProgramCertificate`, `AllProperties cert` holds. Its fields
cover lexer/parser uniqueness and disambiguation, formatter idempotence and
meaning preservation, core type preservation/progress, surface type constraints
(no implicit numeric conversion, `unknown` narrowing, exhaustive matching,
index bounds, nominal/generic rules), ownership safety (drop once, view extent
containment), authority confinement and attenuation monotonicity, contract
enforcement, effect analysis bounds, data-race freedom and scope closure,
numeric/conversion/endianness/alignment safety, FFI isolation, audit
completeness and closed intrinsic registry effects, module-graph acyclicity
and deterministic builds, the diagnostic/agent gate and patch/attestation
rejection rules, IR annotation preservation, and the T12 compiler/backend/
runtime refinement obligation. A conforming Level 9 implementation MUST provide
the Lean proof of `AllProperties` (or an equivalent theorem importing this
module) for every program it reports as safe, and MUST record the proof digest
in its verify, build, and attest outputs.

The certificate is not a substitute for the proofs: making a certificate field
`True` does not prove `AllProperties`; each field has the exact type of its
module theorem, and the Lean kernel checks the master theorem application.

## 12.9 Trust boundaries and what is not proved

Cerulean does not prove:

- functional correctness of a program;
- termination or absence of infinite loops (divergence appears as
  fuel-exhausted `outOfFuel`);
- absence of logic bugs;
- memory safety or semantic correctness of native foreign code, inline
  assembly, or `unsafe` blocks; those are trust boundaries, governed by the
  declared contracts, ABI/runtime profiles, audit inventory, and sandbox/native
  trust modes;
- constant-time or side-channel resistance;
- freedom from resource exhaustion beyond `@no_alloc`;
- C++ ABI compatibility beyond the C-linkage shim;
- bitwise identity of NaN payloads or of fast-math/accelerator results across
  platforms or drivers;
- availability/version identity of host dynamic libraries or JIT compilers
  across deployments;
- that an AI agent writes functionally correct code.

The compiler and runtime implementations are inside the trusted computing base
unless their Lean refinement proofs are supplied and checked. Level 9 requires
those proofs; until an implementation supplies them, it MUST NOT claim
"100% formally verified", "all safe code formally verified", or Level 9
conformance. The checked-in B0 and legacy compilers currently do not carry the
required Lean proofs and certificates; they do not claim Level 9 or formal
verification of safe code. Closing those gaps is a normative implementation
requirement tracked in Chapter [`19-lean-verification.md`](19-lean-verification.md).

## 12.10 Relationship to implementation

| Formal concept | Implementation component | Required Lean proof (Level 9) |
|---|---|---|
| `lexRun`, deterministic parser, `disambiguate` | lexer/parser | parser produces the Lean-accepted AST/token relation |
| `formatLayout` | formatter | idempotence and token/comment preservation |
| `ValTyped`, `HasType`, `evalFuel_sound` | type/ownership/capability checkers and evaluator | accepted program maps to `CoreTypingCertificate`; evaluator refines `evalFuel` |
| `WF`, `applyOp`, `runOps` | ownership/borrow/drop checker | checked trace preserves `WF` |
| `CapTyped`, `UsesCap`, attenuation | capability/policy checker | capability context and attenuation lemmas |
| `evaluateCall`, `PureExpr`, `checkInvariant` | contract elaboration/runtime | contract certificate and invariant proofs |
| `EffectSet`, `EffectsWithin` | `@pure`/`@no_alloc`/`@no_panic` analyses | call-graph effect bounds |
| `evalCheckedBin`, `FloatProfile`, `IEEE754Lawful` | numeric checks/backends | arithmetic/conversion/width/NaN proofs |
| `SafeTrustExpr`, intrinsic registry, ABI types | IR/backend FFI boundary | trust isolation, registry, audit proofs |
| `spawnTask`, `closeScope`, `Send`/`Sync` | concurrency checker/runtime | race-freedom and scope-join proofs |
| `ModuleGraphWellFormed`, `GraphRanked`, `LockMatches` | module/package/build system | acyclic graph, lock, deterministic build proofs |
| `VerifiedProgramCertificate`, `AllProperties` | `ceru verify`/`ceru build`/`ceru attest` | certificate proof checked by Lean and digest recorded |
| `VerifiedCompiler`, `BackendVerification` | each compiler phase and backend | refinement proofs from IR to target/runtime behavior |

A backend that erases ownership modes, capability requirements, contracts,
unsafe/foreign/asm boundaries, or spans, or that does not carry its refinement
proof, is non-conforming. The reference compiler's current profile gaps are
declared in `bootstrap/README.md` and [`17-self-hosting.md`](17-self-hosting.md)
§17.4; they are implementation gaps, not exceptions to this chapter.
