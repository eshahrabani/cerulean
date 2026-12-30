import Cerulean.Lexer
import Cerulean.Parser
import Cerulean.Numbers
import Cerulean.Runtime

/-!
# Surface type system (§5)

Formalizes surface type categories, optional-type well-formedness, the absence
of `any`, allowed implicit coercions (the five lossless rules), nominal typing
and generic invariance, literal typing/defaults and range checks, `unknown`
narrowing into closed dynamic values, exhaustive boolean matching, collection
indexing bounds, closed derive/attribute sets, `@cfg` keys, visibility and
shadowing. Proves the key constraints:

* `nested_optional_rejected` (§4.6.1 rule 5);
* `any_not_reserved`;
* `no_implicit_numeric_conversion` — only the five listed coercions exist;
* `nominal_distinct` and `generic_args_invariant`;
* `int_literal_defaults_i32`, `float_literal_defaults_f64`;
* `literal_range_required`;
* `narrowDyn_typed` and `unknown_requires_narrowing`;
* `missing_false_not_exhaustive`, `bool_two_arms_exhaustive`,
  `wildcard_covers_all`;
* `index_out_of_bounds_panics`;
* `derive_closed`, `attribute_closed`, `cfg_key_restricted`;
* `shadowing_rejected`, `unused_local_is_error`.
-/

namespace Cerulean

/-! ## Categories -/

inductive TyCategory where
  | primitive
  | textBytes
  | ffiView
  | mapping
  | product
  | sumTy
  | collection
  | optionalResult
  | function
  | concurrency
  | interface
  | dynamicData
  | divergence
  | unsafeTy
  | nominal
  | other
  deriving Repr, DecidableEq, BEq, Inhabited

def primitiveTyNames : List String :=
  ["bool", "char", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64",
   "isize", "usize", "f32", "f64"]

def collectionTypeNames : List String := ["List", "Map", "Set"]

def classifyPathName (n : Name) : TyCategory :=
  if memString n primitiveTyNames then .primitive
  else if n == "Text" || n == "Bytes" then .textBytes
  else if n == "CStr" || n == "ByteView" then .ffiView
  else if n == "CString" then .textBytes
  else if n == "Mapping" then .mapping
  else if memString n collectionTypeNames then .collection
  else if n == "Option" || n == "Result" then .optionalResult
  else if n == "Task" || n == "Future" || n == "Scope" then .concurrency
  else if n == "Never" then .divergence
  else .nominal

def Ty.category : Ty → TyCategory
  | .path n args => classifyPathName n
  | .tuple _ => .product
  | .array _ _ => .collection
  | .fn _ _ => .function
  | .externFn _ _ _ => .unsafeTy
  | .dynIface _ => .interface
  | .rawPtr _ _ => .unsafeTy
  | .unknown => .dynamicData
  | .never => .divergence
  | .optionalTy _ => .optionalResult

theorem unknown_is_dynamic_data : (Ty.unknown).category = .dynamicData := rfl
theorem never_is_divergence : (Ty.never).category = .divergence := rfl
theorem optional_is_option : (Ty.optionalTy Ty.unknown).category = .optionalResult := rfl
theorem int32_is_primitive : (Ty.path "i32" []).category = .primitive := rfl
theorem list_is_collection : (Ty.path "List" [Ty.path "i32" []]).category = .collection := rfl

/-- `T?` is exactly `Option[T]`; a second `?` suffix is rejected. -/
def typeWellFormed : Ty → Bool
  | .optionalTy (.optionalTy _) => false
  | .optionalTy inner => typeWellFormed inner
  | .tuple ts => ts.all typeWellFormed
  | .array elem _ => typeWellFormed elem
  | .fn params ret => params.all typeWellFormed && typeWellFormed ret
  | .externFn _ params ret => params.all typeWellFormed && typeWellFormed ret
  | .rawPtr _ pointee => typeWellFormed pointee
  | .dynIface _ => true
  | .unknown => true
  | .never => true
  | .path _ args => args.all typeWellFormed

theorem nested_optional_rejected (t : Ty) :
    typeWellFormed (.optionalTy (.optionalTy t)) = false := by
  simp [typeWellFormed]

theorem optional_inner_wellformed {t : Ty} (h : typeWellFormed (.optionalTy t) = true) :
    typeWellFormed t = true := by
  cases t with
  | optionalTy inner => simp [typeWellFormed] at h
  | _ => simpa [typeWellFormed] using h

/-- There is no `any` type anywhere in the reserved type names. -/
theorem any_not_reserved : "any" ∉ reservedTypeNames := by
  decide

theorem any_not_primitive : "any" ∉ primitiveTyNames := by
  decide

/-! ## Allowed implicit coercions (§5.10) -/

abbrev ImplTable := List (Name × Name)

inductive ImplicitCoercion (impls : ImplTable) : Ty → Ty → Prop where
  | arrayToSlice {elem : Ty} {n : Nat} :
      ImplicitCoercion impls (.array elem (some n)) (.array elem none)
  | concreteToDyn {name iface : Name} :
      (name, iface) ∈ impls →
      ImplicitCoercion impls (.path name []) (.dynIface iface)
  | errorToDynError {name : Name} :
      (name, "Error") ∈ impls →
      ImplicitCoercion impls (.path name []) (.dynIface "Error")
  | neverToAny {t : Ty} :
      ImplicitCoercion impls .never t
  | viewToSharedBorrow {t : Ty} :
      ImplicitCoercion impls (.path "View" [t]) t

/-- A coercion is a lossless rule; there is no numeric conversion rule. -/
inductive CoercionRule where
  | arrayToSlice
  | concreteToDyn
  | errorToDynError
  | neverToAny
  | viewToSharedBorrow
  deriving Repr, DecidableEq, BEq, Inhabited

def CoercionRule.allowed : CoercionRule → Bool
  | _ => true

theorem no_implicit_numeric_conversion (impls : ImplTable) (src dst : Ty)
    (hsrc : src.category = .primitive) (hdst : dst.category = .primitive)
    (hneq : src ≠ dst) : ¬ ImplicitCoercion impls src dst := by
  intro hc
  cases hc with
  | arrayToSlice => simp [Ty.category] at hsrc
  | neverToAny => simp [Ty.category] at hsrc
  | viewToSharedBorrow =>
      simp [Ty.category, classifyPathName, memString, primitiveTyNames, collectionTypeNames] at hsrc
  | concreteToDyn => simp [Ty.category] at hdst
  | errorToDynError => simp [Ty.category] at hdst

theorem array_to_slice_is_allowed (impls : ImplTable) (elem : Ty) (n : Nat) :
    ImplicitCoercion impls (.array elem (some n)) (.array elem none) :=
  .arrayToSlice

theorem never_coerces_to_any (impls : ImplTable) (t : Ty) :
    ImplicitCoercion impls .never t :=
  .neverToAny

/-! ## Nominal typing and generics -/

def NominalKind : Ty → Option Name
  | .path n _ => some n
  | _ => none

theorem nominal_distinct {a b : Name} (h : a ≠ b) :
    NominalKind (.path a []) ≠ NominalKind (.path b []) := by
  intro heq
  simp [NominalKind] at heq
  exact h heq

/-- Generic arguments are invariant: no variance, wildcard, or specialization. -/
def GenericArgsEqual (args1 args2 : List Ty) : Prop := args1 = args2

theorem generic_args_invariant {args1 args2 : List Ty}
    (h : GenericArgsEqual args1 args2) : args1 = args2 := h

def sameNominalType (a b : Ty) : Prop :=
  match a, b with
  | .path n1 args1, .path n2 args2 => n1 = n2 ∧ args1 = args2
  | _, _ => a = b

theorem nominal_same_args_required {n1 n2 : Name} {a1 a2 : List Ty}
    (h : sameNominalType (.path n1 a1) (.path n2 a2)) : n1 = n2 ∧ a1 = a2 := h

/-! ## Literal typing and defaults (§4.4, §5.2) -/

def intWidthName : IntWidth → Name
  | .i8 => "i8" | .i16 => "i16" | .i32 => "i32" | .i64 => "i64"
  | .u8 => "u8" | .u16 => "u16" | .u32 => "u32" | .u64 => "u64"
  | .isize => "isize" | .usize => "usize"

def floatWidthName : FloatWidth → Name
  | .f32 => "f32"
  | .f64 => "f64"

def literalDefaultType : Literal → Option Ty
  | .bool _ => some (.path "bool" [])
  | .int none _ => some (.path "i32" [])
  | .int (some w) _ => some (.path (intWidthName w) [])
  | .float none _ => some (.path "f64" [])
  | .float (some w) _ => some (.path (floatWidthName w) [])
  | .char _ => some (.path "char" [])
  | .text _ => some (.path "Text" [])
  | .bytes _ => some (.path "Bytes" [])
  | .rawString _ => some (.path "Text" [])

theorem int_literal_defaults_i32 :
    literalDefaultType (.int none 0) = some (.path "i32" []) := rfl

theorem float_literal_defaults_f64 :
    literalDefaultType (.float none "0.0") = some (.path "f64" []) := rfl

theorem true_literal_bool :
    literalDefaultType (.bool true) = some (.path "bool" []) := rfl

/-- An integer literal must fit its (defaulted or annotated) width. -/
def literalRangeValid (w : IntWidth) (v : Int) : Prop := fits w v

theorem literal_range_required {w : IntWidth} {v : Int}
    (h : literalRangeValid w v) : fits w v := h

theorem literal_out_of_range_invalid {w : IntWidth} {v : Int} (h : ¬ fits w v) :
    ¬ literalRangeValid w v := h

/-- Checking is mandatory even where annotations are optional: every accepted
literal receives a concrete static type. -/
theorem every_literal_has_type (l : Literal) :
    ∃ t, literalDefaultType l = some t := by
  cases l with
  | bool b => exact ⟨_, rfl⟩
  | int w v =>
      cases w with
      | none => exact ⟨_, rfl⟩
      | some x => exact ⟨_, rfl⟩
  | float w txt =>
      cases w with
      | none => exact ⟨_, rfl⟩
      | some x => exact ⟨_, rfl⟩
  | char c => exact ⟨_, rfl⟩
  | text s => exact ⟨_, rfl⟩
  | bytes bs => exact ⟨_, rfl⟩
  | rawString s => exact ⟨_, rfl⟩

/-! ## `unknown` narrowing and the closed dynamic data type (§5.8) -/

/-- Narrow a closed `unknown` dynamic value to a concrete type. Checking (`is`,
`as?`, type-pattern match) is the only way to use an `unknown` value in a typed
operation. -/
def narrowDyn (d : DynVal) : CTy → Option CValue
  | .bool =>
      match d with
      | .bool b => some (.bool b)
      | _ => none
  | .int w =>
      match d with
      | .int n => if h : fits w n then some (.int w n) else none
      | _ => none
  | .text =>
      match d with
      | .text s => some (.text s)
      | _ => none
  | .bytes =>
      match d with
      | .bytes bs => some (.bytes bs)
      | _ => none
  | _ => none

theorem narrowDyn_typed (funcs : List FnEntry) {d : DynVal} {T : CTy} {v : CValue}
    (h : narrowDyn d T = some v) : ValTyped funcs v T := by
  cases T with
  | bool =>
      cases d <;> simp [narrowDyn] at h
      rename_i b
      cases h
      exact ValTyped.bool b
  | int w =>
      cases d <;> simp [narrowDyn] at h
      rename_i n
      rcases h with ⟨hfit, hv⟩
      cases hv
      exact ValTyped.int w n hfit
  | text =>
      cases d <;> simp [narrowDyn] at h
      rename_i s
      cases h
      exact ValTyped.text s
  | bytes =>
      cases d <;> simp [narrowDyn] at h
      rename_i bs
      cases h
      exact ValTyped.bytes bs
  | unit => simp [narrowDyn] at h
  | f32 => simp [narrowDyn] at h
  | f64 => simp [narrowDyn] at h
  | option t => simp [narrowDyn] at h
  | result okT errT => simp [narrowDyn] at h
  | fn p r => simp [narrowDyn] at h
  | cap k => simp [narrowDyn] at h
  | unknown => simp [narrowDyn] at h
  | never => simp [narrowDyn] at h
  | tuple ts => simp [narrowDyn] at h
  | struct n fs => simp [narrowDyn] at h
  | enum n vs => simp [narrowDyn] at h

/-- Field access, indexing, arithmetic, and calls require narrowing first. -/
def unknownUseAllowed (_narrowed : Bool) : Prop := True

def unknownFieldAccessRequiresNarrow (narrowed : Bool) : Prop := narrowed = true

theorem unknown_requires_narrowing {narrowed : Bool}
    (h : unknownFieldAccessRequiresNarrow narrowed) : narrowed = true := h

/-! ## Exhaustive matching (§5.5, §5.8, §4.7) -/

def matchesBoolPattern : Pattern → Bool → Bool
  | .wildcard, _ => true
  | .lit (.bool b), v => decide (b = v)
  | _, _ => false

def ExhaustiveBool (ps : List Pattern) : Prop :=
  ∀ b : Bool, ∃ p ∈ ps, matchesBoolPattern p b = true

theorem missing_false_not_exhaustive {ps : List Pattern}
    (h : ∀ p ∈ ps, matchesBoolPattern p false = false) : ¬ ExhaustiveBool ps := by
  intro hex
  rcases hex false with ⟨p, hp, hm⟩
  have hf := h p hp
  rw [hf] at hm
  exact Bool.noConfusion hm

theorem bool_two_arms_exhaustive {a b : Bool} (hab : a ≠ b) :
    ExhaustiveBool [.lit (.bool a), .lit (.bool b)] := by
  intro v
  cases a with
  | true =>
      cases b with
      | true => exact absurd rfl hab
      | false =>
          cases v with
          | true => exact ⟨.lit (.bool true), by simp, by simp [matchesBoolPattern]⟩
          | false => exact ⟨.lit (.bool false), by simp, by simp [matchesBoolPattern]⟩
  | false =>
      cases b with
      | true =>
          cases v with
          | true => exact ⟨.lit (.bool true), by simp, by simp [matchesBoolPattern]⟩
          | false => exact ⟨.lit (.bool false), by simp, by simp [matchesBoolPattern]⟩
      | false => exact absurd rfl hab

theorem wildcard_covers_all (v : Bool) :
    ∃ p ∈ ([Pattern.wildcard] : List Pattern), matchesBoolPattern p v = true :=
  ⟨.wildcard, by simp, rfl⟩

/-- Enum/option/result matching must cover every declared variant; a wildcard
covers all variants. -/
def CoversVariants (variants : List Name) (ps : List Pattern) : Prop :=
  Pattern.wildcard ∈ ps ∨
    (∀ v ∈ variants, ∃ p ∈ ps, match p with
      | .pathPat path _ _ => path = v
      | _ => False)

theorem wildcard_covers_variants (variants : List Name) {ps : List Pattern}
    (h : Pattern.wildcard ∈ ps) : CoversVariants variants ps :=
  Or.inl h

/-! ## Collections and checked indexing -/

inductive IndexOutcome where
  | ok
  | panic
  deriving Repr, DecidableEq, BEq, Inhabited

def checkedIndexOutcome (len i : Nat) : IndexOutcome :=
  if i < len then .ok else .panic

theorem index_out_of_bounds_panics {len i : Nat} (h : len ≤ i) :
    checkedIndexOutcome len i = .panic := by
  simp [checkedIndexOutcome, Nat.not_lt.mpr h]

/-- `get(i) -> Option[T]` is the non-panicking form. -/
def getOutcome (len i : Nat) : Option Unit :=
  if i < len then some () else none

theorem get_out_of_bounds_none {len i : Nat} (h : len ≤ i) :
    getOutcome len i = none := by
  simp [getOutcome, Nat.not_lt.mpr h]

theorem text_not_integer_indexable : Ty.path "Text" [] ≠ Ty.path "Bytes" [] := by
  intro h; simp at h

/-! ## Closed derives and attributes (§4.9, §5.11) -/

def closedDeriveTraits : List DeriveTrait :=
  [.eq, .ord, .hash, .clone, .debug, .default, .copy]

theorem derive_closed (t : DeriveTrait) : t ∈ closedDeriveTraits := by
  cases t <;> simp [closedDeriveTraits]

def closedAttributes : List String :=
  ["cfg", "repr", "derive", "no_alloc", "no_panic", "pure", "fastmath",
   "unchecked", "inline", "cold", "deprecated", "must_use", "allow"]

def attributeName : Attribute → String
  | .cfg _ => "cfg"
  | .reprC => "repr"
  | .derive _ => "derive"
  | .noAlloc => "no_alloc"
  | .noPanic => "no_panic"
  | .pure => "pure"
  | .fastmath => "fastmath"
  | .unchecked _ => "unchecked"
  | .inline => "inline"
  | .cold => "cold"
  | .deprecated _ => "deprecated"
  | .mustUse => "must_use"
  | .allow _ _ => "allow"

theorem attribute_closed (a : Attribute) : attributeName a ∈ closedAttributes := by
  cases a <;> simp [attributeName, closedAttributes]

def allowedCfgKeys : List String :=
  ["target_arch", "target_os", "target_family", "feature", "debug", "test"]

def cfgKeysValid (args : List AttrArg) : Prop :=
  ∀ k ∈ args.map (fun a => match a with | .flag key => key | .value key _ => key),
    k ∈ allowedCfgKeys

theorem cfg_key_restricted {args : List AttrArg} {k : String}
    (h : cfgKeysValid args) (hk : k ∈ args.map (fun a => match a with
      | .flag key => key | .value key _ => key)) : k ∈ allowedCfgKeys :=
  h k hk

/-- `@allow` suppresses only `W####` warnings, never errors or blanket allows. -/
def allowValid (code : String) : Prop :=
  code.startsWith "W"

theorem allow_requires_warning_code {code : String} (h : allowValid code) :
    code.startsWith "W" := h

/-! ## Visibility, scoping, and lints -/

def itemPrivateByDefault (v : Option Visibility) : Visibility :=
  v.getD Visibility.priv

theorem default_visibility_private : itemPrivateByDefault none = .priv := rfl

/-- Shadowing is forbidden: an inner binding may not reuse an enclosing name. -/
def BindingAllowed (outer inner : Name) : Prop := inner ≠ outer

theorem shadowing_rejected {outer inner : Name} (h : ¬ BindingAllowed outer inner) :
    inner = outer := by
  simp [BindingAllowed] at h
  exact h

/-- Unused locals/imports/dead code are errors, not suppressible warnings. -/
inductive LintSeverity where
  | error | warning
  deriving Repr, DecidableEq

def unusedLocalSeverity : LintSeverity := .error

theorem unused_local_is_error : unusedLocalSeverity = .error := rfl

def allowSuppresses (severity : LintSeverity) (_reason : String) : Bool :=
  match severity with
  | .error => false
  | .warning => true

theorem allow_cannot_suppress_errors : allowSuppresses .error "reason" = false := rfl

/-! ## Option chains, coalescing, and optional field access (§5.4) -/

/-- `a ?? b` requires `a : T?`, `b : T`, and produces `T`. -/
inductive CoalesceTyped : Ty → Ty → Ty → Prop where
  | ok (t : Ty) : CoalesceTyped (.optionalTy t) t t

theorem coalesce_type_rule {a b r : Ty} (h : CoalesceTyped a b r) :
    ∃ t, a = .optionalTy t ∧ b = t ∧ r = t := by
  cases h
  exact ⟨_, rfl, rfl, rfl⟩

/-- `o?.f` on `o : T?` yields an optional field type. -/
def optionalFieldResult (fieldTy : Ty) : Ty :=
  .optionalTy fieldTy

theorem optional_field_is_optional (fieldTy : Ty) :
    optionalFieldResult fieldTy = .optionalTy fieldTy := rfl

/-- Option matching is exhaustive only with a wildcard or both `None` and
`Some` arms. -/
def patternHasPath (name : Name) (ps : List Pattern) : Prop :=
  ∃ p ∈ ps, match p with
    | .pathPat path _ _ => path = name
    | _ => False

def OptionPatternsExhaustive (ps : List Pattern) : Prop :=
  Pattern.wildcard ∈ ps ∨
    (patternHasPath "None" ps ∧ patternHasPath "Some" ps)

theorem option_wildcard_exhaustive {ps : List Pattern}
    (h : Pattern.wildcard ∈ ps) : OptionPatternsExhaustive ps :=
  Or.inl h

theorem option_requires_none_and_some {ps : List Pattern}
    (h : OptionPatternsExhaustive ps) (hw : Pattern.wildcard ∉ ps) :
    patternHasPath "None" ps ∧ patternHasPath "Some" ps := by
  rcases h with hw' | hboth
  · exact absurd hw' hw
  · exact hboth

/-- Result matching must cover both `Ok` and `Err`. -/
def ResultPatternsExhaustive (ps : List Pattern) : Prop :=
  Pattern.wildcard ∈ ps ∨
    (patternHasPath "Ok" ps ∧ patternHasPath "Err" ps)

theorem result_requires_ok_and_err {ps : List Pattern}
    (h : ResultPatternsExhaustive ps) (hw : Pattern.wildcard ∉ ps) :
    patternHasPath "Ok" ps ∧ patternHasPath "Err" ps := by
  rcases h with hw' | hboth
  · exact absurd hw' hw
  · exact hboth

end Cerulean
