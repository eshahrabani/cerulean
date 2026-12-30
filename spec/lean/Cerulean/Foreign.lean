import Cerulean.Syntax

/-!
# Foreign code, assembly, intrinsics, ABI, and trust isolation (§10)

Models ABI-safe types, `@repr("C")` requirements, foreign/intrinsic block
well-formedness, the closed intrinsic registry, trust-requiring syntax and the
safe-evaluation isolation theorem, audit inventory completeness, symbol version
matching, dynamic optional libraries, runtime profiles, C++/Rust shim rules,
inline-asm option sets, callback/foreign-thread trust, and sandbox imports.
Proves:

* `text_not_abi`, `bytes_not_abi`, `list_not_abi`, `option_not_abi`,
  `result_not_abi`, `reprC_struct_is_abi`;
* `intrinsic_block_rejects_code` and `intrinsic_registry_closed`;
* `safe_program_no_trust_steps` and `safe_run_false_no_trust` — safe code
  cannot execute foreign, intrinsic, asm, raw-pointer, or `static mut`
  operations without crossing an `unsafe` boundary;
* `audit_complete` — every trust-requiring construct appears in the audit
  inventory;
* `freestanding_rejects_host`, `exact_symbol_match`, `optional_missing_typed`;
* `cpp_requires_c_linkage`, `rust_panic_boundary_required`;
* `capturing_callback_rejected`, `foreign_sandbox_import_requires_declaration`;
* `asm_unknown_option_rejected`.
-/

namespace Cerulean

/-! ## Simple membership helpers -/

def memStr (s : String) : List String → Bool
  | [] => false
  | x :: xs => if x = s then true else memStr s xs

theorem memStr_iff (s : String) (xs : List String) :
    memStr s xs = true ↔ s ∈ xs := by
  induction xs with
  | nil => simp [memStr]
  | cons x rest ih =>
      by_cases h : s = x
      · subst h
        simp [memStr]
      · have hx : x ≠ s := fun hh => h hh.symm
        simp [memStr, hx, h, ih]

theorem all_true_imp_g {α : Type} {p : α → Bool} {xs : List α}
    (h : xs.all p = true) {x : α} (hx : x ∈ xs) : p x = true := by
  induction xs with
  | nil => simp at hx
  | cons a rest ih =>
      simp only [List.all, Bool.and_eq_true] at h
      simp only [List.mem_cons] at hx
      rcases h with ⟨ha, hrest⟩
      rcases hx with rfl | hx
      · exact ha
      · exact ih hrest hx

/-! ## ABI-safe types (§10.8) -/

def abiPrimitives : List String :=
  ["bool", "char", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64",
   "isize", "usize", "f32", "f64"]

def abiSpecialViews : List String :=
  ["CStr", "CString", "ByteView"]

/-- Built-in non-ABI types are never ABI-safe, regardless of the `@repr("C")`
declaration list. -/
def nonABIPathNames : List String :=
  ["Text", "Bytes", "List", "Map", "Set", "Option", "Result", "Never", "unknown"]

def isABIPathName (reprC : List String) (name : Name) : Bool :=
  !memStr name nonABIPathNames &&
    (memStr name abiPrimitives || memStr name reprC || memStr name abiSpecialViews)

/-- ABI-safe types: integers/floats/bool, raw pointers, `extern "C"` function
pointers, `@repr("C")` structs/enums, fixed-size arrays of ABI-safe elements,
CStr/CString/ByteView, and unit (`()` for C void). -/
def isABIType (reprC : List String) : Ty → Bool
  | .path name args => args.isEmpty && isABIPathName reprC name
  | .rawPtr _ _ => true
  | .externFn _ params ret =>
      params.all (isABIType reprC) && isABIType reprC ret
  | .array elem _ => isABIType reprC elem
  | .tuple [] => true
  | _ => false

theorem text_not_abi (reprC : List String) :
    isABIType reprC (.path "Text" []) = false := by
  simp [isABIType, isABIPathName, memStr, abiPrimitives, abiSpecialViews, nonABIPathNames]

theorem bytes_not_abi (reprC : List String) :
    isABIType reprC (.path "Bytes" []) = false := by
  simp [isABIType, isABIPathName, memStr, abiPrimitives, abiSpecialViews, nonABIPathNames]

theorem list_not_abi (reprC : List String) :
    isABIType reprC (.path "List" (.path "i32" [] :: [])) = false := by
  simp [isABIType]

theorem option_not_abi (reprC : List String) :
    isABIType reprC (.optionalTy (.path "i32" [])) = false := by
  simp [isABIType]

theorem result_not_abi (reprC : List String) :
    isABIType reprC (.path "Result" (.path "i32" [] :: .path "i32" [] :: [])) = false := by
  simp [isABIType]

theorem reprC_struct_is_abi (reprC : List String) (name : Name)
    (hNotBuiltin : memStr name nonABIPathNames = false)
    (h : memStr name reprC = true) :
    isABIType reprC (.path name []) = true := by
  unfold isABIType isABIPathName
  simp [hNotBuiltin, h]

theorem unmarked_struct_not_abi (reprC : List String) (name : Name)
    (hPrim : memStr name abiPrimitives = false)
    (hRepr : memStr name reprC = false)
    (hView : memStr name abiSpecialViews = false) :
    isABIType reprC (.path name []) = false := by
  unfold isABIType isABIPathName
  simp [hPrim, hRepr, hView]

theorem extern_fn_abi_requires_parts (reprC : List String) (abi : String)
    (params : List Ty) (ret : Ty)
    (h : isABIType reprC (.externFn abi params ret) = true) :
    params.all (isABIType reprC) = true ∧ isABIType reprC ret = true := by
  unfold isABIType at h
  exact (Bool.and_eq_true _ _).mp h

/-! ## Foreign blocks and intrinsic blocks -/

def isIntrinsicSignatureItem : ForeignItem → Bool
  | .decl _ => true
  | _ => false

def isForeignKindAllowed (k : String) : Bool :=
  k == "c" || k == "c++" || k == "rust" || k == "asm"

def foreignBlockWellFormed (b : ForeignBlock) : Bool :=
  if b.kind == "intrinsic" then
    b.items.all isIntrinsicSignatureItem
  else
    isForeignKindAllowed b.kind

theorem intrinsic_block_only_signatures {b : ForeignBlock} {it : ForeignItem}
    (hk : b.kind = "intrinsic") (hwf : foreignBlockWellFormed b = true)
    (hit : it ∈ b.items) : isIntrinsicSignatureItem it = true := by
  unfold foreignBlockWellFormed at hwf
  simp only [hk, beq_self_eq_true, ↓reduceIte] at hwf
  exact all_true_imp_g hwf hit

theorem intrinsic_block_rejects_code {b : ForeignBlock} {cb : CodeBlock}
    (hk : b.kind = "intrinsic") (hwf : foreignBlockWellFormed b = true)
    (hit : ForeignItem.code cb ∈ b.items) : False := by
  have h := intrinsic_block_only_signatures hk hwf hit
  simp [isIntrinsicSignatureItem] at h

theorem intrinsic_block_rejects_include {b : ForeignBlock} {path : String}
    (hk : b.kind = "intrinsic") (hwf : foreignBlockWellFormed b = true)
    (hit : ForeignItem.include path ∈ b.items) : False := by
  have h := intrinsic_block_only_signatures hk hwf hit
  simp [isIntrinsicSignatureItem] at h

theorem intrinsic_block_rejects_link {b : ForeignBlock} {lib : String}
    (hk : b.kind = "intrinsic") (hwf : foreignBlockWellFormed b = true)
    (hit : ForeignItem.link lib ∈ b.items) : False := by
  have h := intrinsic_block_only_signatures hk hwf hit
  simp [isIntrinsicSignatureItem] at h

theorem unknown_foreign_kind_rejected {k : String}
    (h : isForeignKindAllowed k = false) : isForeignKindAllowed k ≠ true := by
  simpa using h

/-! ## Intrinsic registry (§10.14) -/

def closedEffectClasses : List String :=
  ["pure", "mem.read", "mem.write", "alloc", "sync", "target"]

structure IntrinsicEntry where
  moduleName : Name
  name : Name
  effectClass : String
  targets : List String
  mayTrap : Bool
  deriving Repr, DecidableEq, BEq, Inhabited

def intrinsicEntryValid (e : IntrinsicEntry) : Bool :=
  memStr e.effectClass closedEffectClasses

def registryValid (reg : List IntrinsicEntry) : Bool :=
  reg.all intrinsicEntryValid

theorem intrinsic_registry_closed {reg : List IntrinsicEntry} {e : IntrinsicEntry}
    (h : registryValid reg = true) (he : e ∈ reg) :
    e.effectClass ∈ closedEffectClasses := by
  unfold registryValid at h
  exact (memStr_iff e.effectClass closedEffectClasses).mp (all_true_imp_g h he)

structure IntrinsicCallSite where
  callee : Name
  trust : Bool -- true iff lexically inside an `unsafe "reason"` block
  deriving Repr, DecidableEq, BEq, Inhabited

def regAllowsEntry : List IntrinsicEntry → IntrinsicCallSite → String → Bool
  | [], _, _ => false
  | e :: es, site, target =>
      ((e.name == site.callee) && memStr target e.targets) ||
        regAllowsEntry es site target

theorem regAllowsEntry_sound {reg : List IntrinsicEntry} {site : IntrinsicCallSite}
    {target : String} (h : regAllowsEntry reg site target = true) :
    ∃ e ∈ reg, e.name = site.callee ∧ memStr target e.targets = true := by
  induction reg with
  | nil => simp [regAllowsEntry] at h
  | cons e es ih =>
      unfold regAllowsEntry at h
      rw [Bool.or_eq_true] at h
      rcases h with hhead | htail
      · rw [Bool.and_eq_true] at hhead
        refine ⟨e, by simp, ?_, hhead.2⟩
        exact beq_iff_eq.mp hhead.1
      · rcases ih htail with ⟨e', he', hcallee, htarget⟩
        exact ⟨e', by simp [he'], hcallee, htarget⟩

def intrinsicCallAllowed (reg : List IntrinsicEntry) (target : String)
    (site : IntrinsicCallSite) : Bool :=
  site.trust && regAllowsEntry reg site target

theorem intrinsic_call_requires_unsafe {reg : List IntrinsicEntry} {target : String}
    {site : IntrinsicCallSite} (h : intrinsicCallAllowed reg target site = true) :
    site.trust = true := by
  unfold intrinsicCallAllowed at h
  exact (Bool.and_eq_true _ _).mp h |>.1

theorem intrinsic_call_requires_registry {reg : List IntrinsicEntry} {target : String}
    {site : IntrinsicCallSite} (h : intrinsicCallAllowed reg target site = true) :
    ∃ e ∈ reg, e.name = site.callee ∧ memStr target e.targets = true := by
  unfold intrinsicCallAllowed at h
  have hreg := (Bool.and_eq_true _ _).mp h |>.2
  exact regAllowsEntry_sound hreg

/-! ## Trust boundaries, safe programs, and FFI isolation -/

/-- Syntax fragment recording every trust-requiring construct. -/
inductive TrustExpr where
  | safe (n : Nat)
  | unsafeBlock (reason : String) (body : TrustExpr)
  | foreignCall (name : String) (body : TrustExpr)
  | intrinsicCall (name : String)
  | asmBlock (ops : String)
  | rawDeref (x : String)
  | staticMutRead (name : String)
  | seq (a b : TrustExpr)
  | branch (a b : TrustExpr)
  | call (f : TrustExpr)
  deriving Repr

/-- Safe programs contain no `unsafe` block, no foreign or intrinsic call, no
inline asm, no raw-pointer dereference/address conversion, and no `static mut`
access (§12.4). -/
inductive SafeTrustExpr : TrustExpr → Prop where
  | safe (n : Nat) : SafeTrustExpr (.safe n)
  | seq {a b : TrustExpr} : SafeTrustExpr a → SafeTrustExpr b →
      SafeTrustExpr (.seq a b)
  | branch {a b : TrustExpr} : SafeTrustExpr a → SafeTrustExpr b →
      SafeTrustExpr (.branch a b)
  | call {f : TrustExpr} : SafeTrustExpr f → SafeTrustExpr (.call f)

/-- Trust-requiring constructs are executable only when the current trust
context is `true` (inside an `unsafe` block); safe constructs always execute. -/
inductive TrustSafeRun : Bool → TrustExpr → Prop where
  | safeRun (trust : Bool) (n : Nat) : TrustSafeRun trust (.safe n)
  | unsafeEnter (reason : String) (body : TrustExpr) :
      TrustSafeRun true (.unsafeBlock reason body)
  | foreignRun (name : String) (body : TrustExpr) :
      TrustSafeRun true (.foreignCall name body)
  | intrinsicRun (name : String) : TrustSafeRun true (.intrinsicCall name)
  | asmRun (ops : String) : TrustSafeRun true (.asmBlock ops)
  | rawDerefRun (x : String) : TrustSafeRun true (.rawDeref x)
  | staticMutRun (name : String) : TrustSafeRun true (.staticMutRead name)
  | seqRun {trust : Bool} {a b : TrustExpr} :
      TrustSafeRun trust a → TrustSafeRun trust b → TrustSafeRun trust (.seq a b)
  | branchRun {trust : Bool} {a b : TrustExpr} :
      TrustSafeRun trust a → TrustSafeRun trust b → TrustSafeRun trust (.branch a b)
  | callRun {trust : Bool} {f : TrustExpr} :
      TrustSafeRun trust f → TrustSafeRun trust (.call f)

def hasTrustOp : TrustExpr → Bool
  | .safe _ => false
  | .unsafeBlock _ _ => true
  | .foreignCall _ _ => true
  | .intrinsicCall _ => true
  | .asmBlock _ => true
  | .rawDeref _ => true
  | .staticMutRead _ => true
  | .seq a b => hasTrustOp a || hasTrustOp b
  | .branch a b => hasTrustOp a || hasTrustOp b
  | .call f => hasTrustOp f

theorem safeTrustExpr_run_false : ∀ {e : TrustExpr}, SafeTrustExpr e →
    TrustSafeRun false e := by
  intro e h
  induction h with
  | safe n => exact .safeRun false n
  | seq ha hb iha ihb => exact .seqRun iha ihb
  | branch ha hb iha ihb => exact .branchRun iha ihb
  | call hf ih => exact .callRun ih

theorem trustRun_sound : ∀ (trust : Bool) (e : TrustExpr),
    TrustSafeRun trust e → trust = true ∨ hasTrustOp e = false := by
  intro trust e h
  induction h with
  | safeRun t n => exact Or.inr rfl
  | unsafeEnter r b => exact Or.inl rfl
  | foreignRun n b => exact Or.inl rfl
  | intrinsicRun n => exact Or.inl rfl
  | asmRun ops => exact Or.inl rfl
  | rawDerefRun x => exact Or.inl rfl
  | staticMutRun n => exact Or.inl rfl
  | seqRun ha hb iha ihb =>
      rcases iha with ht | ha'
      · exact Or.inl ht
      · rcases ihb with ht | hb'
        · exact Or.inl ht
        · exact Or.inr (by simp [hasTrustOp, ha', hb'])
  | branchRun ha hb iha ihb =>
      rcases iha with ht | ha'
      · exact Or.inl ht
      · rcases ihb with ht | hb'
        · exact Or.inl ht
        · exact Or.inr (by simp [hasTrustOp, ha', hb'])
  | callRun hf ih =>
      rcases ih with ht | hf'
      · exact Or.inl ht
      · exact Or.inr (by simp [hasTrustOp, hf'])

theorem safe_run_false_no_trust {e : TrustExpr}
    (h : TrustSafeRun false e) : hasTrustOp e = false := by
  have hs := trustRun_sound false e h
  rcases hs with ht | hf
  · exact absurd ht (by decide)
  · exact hf

/-- FFI isolation: a safe program runs entirely within trust context `false`
and contains no trust-requiring operation. -/
theorem safe_program_no_trust_steps {e : TrustExpr} (h : SafeTrustExpr e) :
    TrustSafeRun false e ∧ hasTrustOp e = false := by
  have hrun := safeTrustExpr_run_false h
  exact ⟨hrun, safe_run_false_no_trust hrun⟩

theorem unsafeblock_not_safe (r : String) (b : TrustExpr) :
    ¬ SafeTrustExpr (.unsafeBlock r b) := by
  intro h; cases h

theorem asm_not_safe (ops : String) : ¬ SafeTrustExpr (.asmBlock ops) := by
  intro h; cases h

theorem foreign_call_not_safe (n : String) (b : TrustExpr) :
    ¬ SafeTrustExpr (.foreignCall n b) := by
  intro h; cases h

theorem intrinsic_call_not_safe (n : String) :
    ¬ SafeTrustExpr (.intrinsicCall n) := by
  intro h; cases h

/-! ## Audit inventory completeness (§6.6, §10.12) -/

def trustInventory : TrustExpr → List String
  | .safe _ => []
  | .unsafeBlock r body => ("unsafe:" ++ r) :: trustInventory body
  | .foreignCall n body => ("foreign:" ++ n) :: trustInventory body
  | .intrinsicCall n => ["intrinsic:" ++ n]
  | .asmBlock ops => ["asm:" ++ ops]
  | .rawDeref x => ["raw:" ++ x]
  | .staticMutRead n => ["static-mut:" ++ n]
  | .seq a b => trustInventory a ++ trustInventory b
  | .branch a b => trustInventory a ++ trustInventory b
  | .call f => trustInventory f

theorem audit_complete : ∀ (e : TrustExpr), hasTrustOp e = true →
    trustInventory e ≠ [] := by
  intro e
  induction e with
  | safe n => intro h; simp [hasTrustOp] at h
  | unsafeBlock r body ih => intro _; simp [trustInventory]
  | foreignCall n body ih => intro _; simp [trustInventory]
  | intrinsicCall n => intro _; simp [trustInventory]
  | asmBlock ops => intro _; simp [trustInventory]
  | rawDeref x => intro _; simp [trustInventory]
  | staticMutRead n => intro _; simp [trustInventory]
  | seq a b iha ihb =>
      intro h
      simp only [hasTrustOp, Bool.or_eq_true] at h
      rcases h with ha | hb
      · exact List.append_ne_nil_of_left_ne_nil (iha ha) _
      · exact List.append_ne_nil_of_right_ne_nil _ (ihb hb)
  | branch a b iha ihb =>
      intro h
      simp only [hasTrustOp, Bool.or_eq_true] at h
      rcases h with ha | hb
      · exact List.append_ne_nil_of_left_ne_nil (iha ha) _
      · exact List.append_ne_nil_of_right_ne_nil _ (ihb hb)
  | call f ih =>
      intro h
      simp only [hasTrustOp] at h
      simpa [trustInventory] using ih h

theorem safe_program_audit_empty {e : TrustExpr} (h : SafeTrustExpr e) :
    trustInventory e = [] := by
  cases e with
  | safe n => rfl
  | unsafeBlock r b => cases h
  | foreignCall n b => cases h
  | intrinsicCall n => cases h
  | asmBlock ops => cases h
  | rawDeref x => cases h
  | staticMutRead n => cases h
  | seq a b =>
      cases h with
      | seq ha hb =>
          simp only [trustInventory, List.append_eq_nil_iff]
          exact ⟨safe_program_audit_empty ha, safe_program_audit_empty hb⟩
  | branch a b =>
      cases h with
      | branch ha hb =>
          simp only [trustInventory, List.append_eq_nil_iff]
          exact ⟨safe_program_audit_empty ha, safe_program_audit_empty hb⟩
  | call f =>
      cases h with
      | call hf => simpa [trustInventory] using safe_program_audit_empty hf

/-! ## ABI/runtime profiles, symbols, dynamic libraries -/

inductive RuntimeFeature where
  | libc
  | dynamicLibrary
  | tls
  | hostThreads
  | constructors
  | processExit
  deriving Repr, DecidableEq, BEq, Inhabited

def runtimeSupports : RuntimeProfile → RuntimeFeature → Bool
  | .freestanding, _ => false
  | .host, _ => true

theorem freestanding_rejects_host (f : RuntimeFeature) :
    runtimeSupports .freestanding f = false := by
  cases f <;> rfl

theorem freestanding_rejects_libc : runtimeSupports .freestanding .libc = false := rfl
theorem host_supports_libc : runtimeSupports .host .libc = true := rfl
theorem host_supports_tls : runtimeSupports .host .tls = true := rfl

structure SymbolVersion where
  name : String
  version : Option String
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Exact symbol name/version matching; a legacy alias with a different version
never matches. -/
def exactMatch (want avail : SymbolVersion) : Bool :=
  (want.name == avail.name) && (want.version == avail.version)

theorem exact_symbol_match {want avail : SymbolVersion}
    (h : exactMatch want avail = true) :
    want.name = avail.name ∧ want.version = avail.version := by
  unfold exactMatch at h
  simp [Bool.and_eq_true, beq_iff_eq] at h
  exact h

theorem legacy_alias_not_substituted {want avail : SymbolVersion}
    (hname : want.name = avail.name) (hver : want.version ≠ avail.version) :
    exactMatch want avail = false := by
  unfold exactMatch
  have hbeq : (want.name == avail.name) = true := by simp [hname]
  have hvfalse : (want.version == avail.version) = false := by
    cases hw : want.version with
    | none =>
        cases ha : avail.version with
        | none => exfalso; exact hver (by rw [hw, ha])
        | some _ => simp [hw, ha]
    | some a =>
        cases ha : avail.version with
        | none => simp [hw, ha]
        | some b =>
            have hab : a ≠ b := by
              intro h
              apply hver
              calc want.version = some a := hw
                _ = some b := by rw [h]
                _ = avail.version := ha.symm
            have hbf : (a == b) = false := by
              cases hb : (a == b)
              · rfl
              · exact absurd (beq_iff_eq.mp hb) hab
            simp [hw, ha, hbf]
  simp [hbeq, hvfalse]

inductive LibResolution where
  | available (soname : String)
  | unavailable
  deriving Repr, DecidableEq, BEq, Inhabited

def resolveDynamic (present : Bool) (soname : String) : LibResolution :=
  if present then .available soname else .unavailable

theorem optional_missing_typed (soname : String) :
    resolveDynamic false soname = .unavailable := rfl

theorem optional_present_available (soname : String) :
    resolveDynamic true soname = .available soname := rfl

/-- C++ shims must expose C linkage, never mangled C++ symbols. -/
def cppShimOk (cLinkage : Bool) : Bool := cLinkage

theorem cpp_requires_c_linkage : cppShimOk false = false := rfl

/-- Rust shims must expose C linkage and catch panics at the boundary. -/
def rustShimOk (cLinkage panicBoundary : Bool) : Bool :=
  cLinkage && panicBoundary

theorem rust_panic_boundary_required : rustShimOk true false = false := rfl
theorem rust_c_linkage_required : rustShimOk false true = false := rfl

theorem rust_shim_ok {cLinkage panicBoundary : Bool}
    (h : rustShimOk cLinkage panicBoundary = true) :
    cLinkage = true ∧ panicBoundary = true := by
  unfold rustShimOk at h
  exact (Bool.and_eq_true _ _).mp h

/-- Callbacks cannot capture state. -/
def callbackOk (captures : Bool) : Bool := !captures

theorem capturing_callback_rejected : callbackOk true = false := rfl
theorem stateless_callback_ok : callbackOk false = true := rfl

/-- Foreign threads require the `host` runtime profile's TLS contract. -/
def foreignThreadOk (runtime : RuntimeProfile) (trust : TrustMode) : Bool :=
  runtimeSupports runtime .tls && (trust == .native)

theorem sandbox_foreign_thread_rejected :
    foreignThreadOk .host .sandbox = false := by
  decide

theorem freestanding_foreign_thread_rejected :
    foreignThreadOk .freestanding .native = false := by
  decide

theorem host_native_foreign_thread_ok :
    foreignThreadOk .host .native = true := by
  decide

/-- Sandboxed foreign modules may import only capabilities declared in the
manifest; an undeclared import is rejected at link time. -/
def sandboxImportAllowed (declared : List String) (required : String) : Bool :=
  memStr required declared

theorem foreign_sandbox_import_allowed_iff (declared : List String) (required : String) :
    sandboxImportAllowed declared required = true ↔ required ∈ declared :=
  memStr_iff required declared

theorem foreign_sandbox_import_requires_declaration {declared : List String} {required : String}
    (h : sandboxImportAllowed declared required = true) : required ∈ declared :=
  (memStr_iff required declared).mp h

theorem foreign_sandbox_undeclared_import_rejected {declared : List String} {required : String}
    (h : required ∉ declared) : sandboxImportAllowed declared required = false := by
  cases hb : sandboxImportAllowed declared required
  · rfl
  · exact absurd ((memStr_iff required declared).mp hb) h

/-! ## Inline assembly (§10.7) -/

def asmOptionSet : List String :=
  ["nostack", "nomem", "preserves_flags", "pure"]

def asmOptionsValid (opts : List String) : Bool :=
  opts.all (fun o => memStr o asmOptionSet)

theorem asm_option_in_closed_set {opts : List String} {o : String}
    (h : asmOptionsValid opts = true) (ho : o ∈ opts) : o ∈ asmOptionSet := by
  unfold asmOptionsValid at h
  exact (memStr_iff o asmOptionSet).mp (all_true_imp_g h ho)

theorem asm_unknown_option_rejected {opts : List String} {o : String}
    (h : o ∉ asmOptionSet) : asmOptionsValid (o :: opts) = false := by
  unfold asmOptionsValid
  have hf : memStr o asmOptionSet = false := by
    cases hv : memStr o asmOptionSet
    · rfl
    · exact absurd ((memStr_iff o asmOptionSet).mp hv) h
  simp [List.all, hf]

/-- Inline assembly and foreign calls are unsafe: calling them outside an
`unsafe` block is rejected. -/
theorem foreign_call_requires_unsafe (trust : Bool) :
    TrustSafeRun trust (.foreignCall "f" (.safe 0)) → trust = true := by
  intro h
  cases h with
  | foreignRun name body => rfl

end Cerulean
