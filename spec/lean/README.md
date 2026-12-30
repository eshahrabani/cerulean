# Cerulean Lean 4 formalization

This directory is the normative machine-checked formalization of the Cerulean
specification (Chapters [`12-formal-core.md`](../12-formal-core.md) and
[`19-lean-verification.md`](../19-lean-verification.md)). It is a Lean 4 project
with no external package dependencies; the toolchain is pinned in
`lean-toolchain`.

## Build and audit

```bash
cd spec/lean
lake build
```

The build **MUST** exit 0. Source audit and master-theorem axiom audit:

```bash
cd spec/lean
grep -rnE '\b(sorry|admit|axiom)\b' Cerulean.lean Cerulean   # must print nothing
printf 'import Cerulean.Verification\n#print axioms Cerulean.cerulean_safe_code_verified\n' \
  | lake env lean --stdin
```

The axiom audit currently reports only the Lean kernel's standard axioms
(`propext`, `Classical.choice`, `Quot.sound`); there is no `sorryAx` and no
project-declared axiom.

## Module map

| Module | Formalizes | Representative proved theorems |
|---|---|---|
| `Cerulean/Basics.lean` | names, spans, `formalizationVersion` | definitions |
| `Cerulean/Syntax.lean` | every grammar production and language construct: modules/imports, functions, structs, enums, interfaces, impls, aliases, constants, statics, foreign/intrinsic/asm blocks, tests/properties, contracts, attributes, statements, expressions, patterns, types, manifests/lockfiles, diagnostics, RPC/CLI methods, trust documents | complete AST |
| `Cerulean/Lexer.lean` | token classes/scanner, ASCII identifiers, keywords/reserved/contextual sets, raw strings with LF normalization, raw code blocks | `lexStep_unique`, `lexRun_unique`, `normalizeLF_idempotent` |
| `Cerulean/Parser.lean` | parser determinism, one-token classification, statement/expression disambiguation rules, concrete full type parser, double-optional rejection | `parser_unique`, `parseType_unique`, `value_context_is_expr`, `final_block_like_is_expr`, `nonfinal_block_like_is_stmt`, `block_stmt_takes_no_semicolon`, `nested_optional_rejected` |
| `Cerulean/Formatter.lean` | canonical gaps/indentation, token/comment preservation, semantics preservation, idempotence | `formatLayout_idempotent`, `formatLayout_preserves_tokens`, `formatLayout_preserves_comments`, `formatLayout_semantics`, `normalizeGap_canonical` |
| `Cerulean/Types.lean` | type categories, optional types, no `any`, allowed coercions, nominal typing, generic invariance, literal defaults/ranges, `unknown` narrowing, exhaustive matching, indexing, derives/attributes, `@cfg`, visibility/lints, option chains | `no_implicit_numeric_conversion`, `nominal_distinct`, `generic_args_invariant`, `literal_range_required`, `narrowDyn_typed`, `missing_false_not_exhaustive`, `bool_two_arms_exhaustive`, `index_out_of_bounds_panics`, `derive_closed`, `attribute_closed`, `cfg_key_restricted` |
| `Cerulean/Ownership.lean` | places, modes, borrows, views/extents, drop/copy rules, drop order, parameter modes | `applyOp_wf`, `runOps_wf`, `no_use_after_move`, `no_use_after_drop`, `dropStep_once`, `exclusive_borrow_blocks_all`, `shared_borrow_blocks_mutation`, `returned_view_rejected`, `within_trans`, `take_mode_requires_move` |
| `Cerulean/Capabilities.lean` | authority, attenuation, capability typing, policy, sandbox grants, tokens, fakes | `attenuate_le_parent`, `authLe_trans`, `capTyped_uses_mem`, `no_authority_without_caps`, `capsBundle_complete`, `denied_cap_not_granted`, `sandbox_allows_iff` |
| `Cerulean/Contracts.lean` | pure expressions, `old`/`result`/`implies`, runtime contract checking, `@unchecked`, invariants, `ceru prove` soundness interface, property-test determinism/shrinking | `requires_failure_yields_violation`, `checked_success_implies_ensures`, `checked_ensures_failure_violation`, `unchecked_has_reason`, `checkInvariant_sound`, `solver_result_sound`, `shrink_decreases` |
| `Cerulean/Effects.lean` | effect sets, `@pure`/`@no_alloc`/`@no_panic`, call-graph bounds, ambient exceptions | `traceEffects_subset`, `pure_field_false`, `noAlloc_forbids_alloc`, `noPanic_forbids_panic`, `trace_pure_no_capability`, `pure_excludes_ambient` |
| `Cerulean/Numbers.lean` | integer checked/wrapping arithmetic, lossless and checked conversions, IEEE profile laws, float widths, `@fastmath`, bits, endianness/alignment | `evalCheckedBin_fits`, `wrap_fits`, `lossless_preserved`, `f32_arithmetic_stays_f32`, `fastmath_opt_in`, `ieee_nan_comparisons`, `float_to_int_checked_fits`, `endian_orders_distinct`, `unaligned_raw_rejected` |
| `Cerulean/Concurrency.lean` | `Send`/`Sync`, captures, access conflicts, structured scopes, detach, await, cancellation, task panic, foreign threads | `rc_not_send`, `arc_sync_requires_send_sync`, `noRaces_append`, `spawnTask_noRaces`, `closeScope_requires_finished`, `closed_scope_no_live_borrow`, `safe_detach_disallowed`, `await_rejects_live_borrow`, `panic_becomes_task_error` |
| `Cerulean/Modules.lean` | module/import graphs, rank certificates, impl coherence/orphan, manifests/lockfiles, deterministic builds, cache keys, compilation phases, IR annotation preservation, backends/WASM subset | `rankedGraph_acyclic`, `moduleGraph_acyclic`, `impl_coherent_unique`, `stale_lock_rejected`, `build_eq_of_same_inputs`, `build_independent_of_ambient`, `cache_key_independent_of_mtime`, `lower_preserves_annotations`, `wasm_unsupported_diagnostic` |
| `Cerulean/Foreign.lean` | ABI types, `@repr("C")`, intrinsic blocks/registry/calls, trust isolation, audit inventory, runtime profiles, symbol versions, dynamic libraries, shims, callbacks, foreign threads, sandbox imports, inline-asm options | `text_not_abi`, `reprC_struct_is_abi`, `intrinsic_block_rejects_code`, `intrinsic_registry_closed`, `intrinsic_call_requires_unsafe`, `safe_program_no_trust_steps`, `audit_complete`, `freestanding_rejects_host`, `exact_symbol_match`, `rust_shim_ok`, `foreign_sandbox_import_requires_declaration`, `asm_option_in_closed_set` |
| `Cerulean/Runtime.lean` | core values/types/environments/function tables, operator specifications, fuel-indexed evaluation, type soundness/progress-preservation, concrete sound operator instance | `evalFuel_sound`, `valTyped_fn_inv`, `valTyped_result_inv`, `envMatches_extend`, `single_env_matches`, `demoOps_sound` |
| `Cerulean/Protocol.lean` | diagnostic codes, fix validation, verification gate, checkpoints/restore, context budgets, impact, valid-next, RPC/CLI surfaces, hash/attestation/slice/patch protocol | `valid_code_example`, `overlapping_fix_rejected`, `verify_ok_requires_all_checks`, `make_checkpoint_green`, `trim_preserves_required_context`, `impact_includes_direct_dependency`, `all_rpc_methods_covered`, `tampered_attestation_rejected`, `complete_slice_interface_preserved`, `stale_base_rejected`, `failed_apply_leaves_tree_unchanged` |
| `Cerulean/Verification.lean` | verified-program certificate, `AllProperties`, master theorem, compiler/backend refinement interface | `VerifiedProgramCertificate`, `AllProperties`, `cerulean_safe_code_verified`, `VerifiedCompiler`, `verified_compiler_refines` |

## Compiler/runtime proof obligations

The Lean project proves the language model and the composition theorem. A
conforming Level 9 implementation must additionally supply Lean proofs that its
compiler phases, backends, and runtime refine the verified semantics, and must
emit a Lean-checked `AllProperties` certificate for every accepted safe
program. The interfaces are `VerifiedCompiler` and `BackendVerification` in
`Cerulean/Verification.lean`; the requirements are Chapter
[`19-lean-verification.md`](../19-lean-verification.md) §19.3–§19.5. The
checked-in B0 and legacy compilers do not yet carry these proofs and do not
claim Level 9.
