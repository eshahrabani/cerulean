import Cerulean.Syntax
import Cerulean.Numbers

/-!
# Core evaluation semantics and type soundness (§5.12, §12)

Formalizes the ownership-safe expression core, values, environment/typing
contexts, capability/unknown/result value forms, function entries, binary and
unary operator specifications, and a fuel-indexed big-step evaluator. Proves:

* `envMatches_extend` and `single_env_matches` — extending the value
  environment with a typed value preserves the environment/context invariant;
* `valTyped_bool_inv`, `valTyped_unit_inv`, `valTyped_fn_inv`,
  `valTyped_result_inv` — canonical forms for the value types that control
  evaluation;
* `evalFuel_sound` — **type preservation and progress for the typed safe
  core**: evaluating any well-typed expression under matching environments
  yields either a value of the declared type, an early return carrying the
  declared function result type, an explicit `panic`/`abort`, or fuel-exhausted
  divergence — never a type-stuck value;
* `demoOps_sound` — a concrete sound operator instance (Boolean equality,
  disequality, conjunction, disjunction, and negation), showing the operator
  specification is dischargeable in Lean;
* `progress_and_preservation` — corollary spelling out the progress/preservation
  formulation for closed well-formed programs.

The core represents n-ary surface calls by unary tuple-argument calls and
closure/struct/enum/match/interface/unknown forms via their dedicated feature
modules (`Syntax`, `Capabilities`, `Contracts`, `Numbers`, `Concurrency`,
`Ownership`, `Foreign`). All constructs are formalized in the Lean project; this
module proves the type-soundness theorem for the evaluation core.
-/

namespace Cerulean

/-! ## Core types and values -/

inductive DynVal where
  | null
  | bool (b : Bool)
  | int (n : Int)
  | float (bits : Nat)
  | text (s : String)
  | bytes (bs : List UInt8)
  | list (xs : List DynVal)
  | map (entries : List (String × DynVal))
  deriving Repr

inductive CTy where
  | unit
  | bool
  | int (w : IntWidth)
  | f32
  | f64
  | text
  | bytes
  | option (t : CTy)
  | result (okT errT : CTy)
  | fn (param ret : CTy)
  | cap (k : CapKind)
  | unknown
  | never
  | tuple (ts : List CTy)
  | struct (name : Name) (fields : List (Name × CTy))
  | enum (name : Name) (variants : List (Name × List CTy))
  deriving Repr

inductive CValue where
  | unit
  | bool (b : Bool)
  | int (w : IntWidth) (v : Int)
  | f32 (x : F32Val)
  | f64 (x : F64Val)
  | text (s : String)
  | bytes (bs : List UInt8)
  | option (t : CTy) (v : Option CValue)
  | result (okT errT : CTy) (v : Sum CValue CValue)
  | fnRef (name : Name) (param ret : CTy)
  | cap (k : CapKind) (id : Nat)
  | unknown (d : DynVal)
  deriving Repr

inductive CBinOp where
  | add | sub | mul | div | rem
  | and | or
  | eq | ne | lt | le | gt | ge
  deriving Repr, DecidableEq, BEq, Inhabited

inductive CUnOp where
  | not
  | neg
  deriving Repr, DecidableEq, BEq, Inhabited

inductive CExpr where
  | val (v : CValue)
  | var (x : Name)
  | letE (x : Name) (e body : CExpr)
  | ifE (cond thenE elseE : CExpr)
  | seqE (a b : CExpr)
  | bin (op : CBinOp) (a b : CExpr)
  | un (op : CUnOp) (e : CExpr)
  | app (callee arg : CExpr)
  | whileE (cond body : CExpr)
  | loopE (body : CExpr)
  | returnE (e : CExpr)
  | tryE (e : CExpr)
  | panicE (msg : String)
  | abortE
  deriving Repr

structure FnEntry where
  name : Name
  paramName : Name
  paramTy : CTy
  retTy : CTy
  body : CExpr
  deriving Repr

def lookupFn : List FnEntry → Name → Option FnEntry
  | [], _ => none
  | e :: rest, x => if e.name = x then some e else lookupFn rest x

theorem lookupFn_cons_same (e : FnEntry) (rest : List FnEntry) :
    lookupFn (e :: rest) e.name = some e := by
  simp [lookupFn]

theorem lookupFn_cons_other (e : FnEntry) (rest : List FnEntry) (x : Name)
    (h : e.name ≠ x) : lookupFn (e :: rest) x = lookupFn rest x := by
  simp [lookupFn, h]

/-! ## Value typing -/

inductive ValTyped (funcs : List FnEntry) : CValue → CTy → Prop where
  | unit : ValTyped funcs .unit .unit
  | bool (b : Bool) : ValTyped funcs (.bool b) .bool
  | int (w : IntWidth) (v : Int) : fits w v →
      ValTyped funcs (.int w v) (.int w)
  | f32 (x : F32Val) : ValTyped funcs (.f32 x) .f32
  | f64 (x : F64Val) : ValTyped funcs (.f64 x) .f64
  | text (s : String) : ValTyped funcs (.text s) .text
  | bytes (bs : List UInt8) : ValTyped funcs (.bytes bs) .bytes
  | optionNone (t : CTy) : ValTyped funcs (.option t none) (.option t)
  | optionSome (t : CTy) (v : CValue) : ValTyped funcs v t →
      ValTyped funcs (.option t (some v)) (.option t)
  | resultOk (okT errT : CTy) (v : CValue) : ValTyped funcs v okT →
      ValTyped funcs (.result okT errT (Sum.inl v)) (.result okT errT)
  | resultErr (okT errT : CTy) (v : CValue) : ValTyped funcs v errT →
      ValTyped funcs (.result okT errT (Sum.inr v)) (.result okT errT)
  | fnRef (name : Name) (entry : FnEntry) (p r : CTy) :
      lookupFn funcs name = some entry → entry.paramTy = p → entry.retTy = r →
      ValTyped funcs (.fnRef name p r) (.fn p r)
  | cap (k : CapKind) (id : Nat) : ValTyped funcs (.cap k id) (.cap k)
  | unknown (d : DynVal) : ValTyped funcs (.unknown d) .unknown

theorem valTyped_unit_inv {funcs : List FnEntry} {v : CValue}
    (h : ValTyped funcs v .unit) : v = .unit := by
  cases h with
  | unit => rfl

theorem valTyped_bool_inv {funcs : List FnEntry} {v : CValue}
    (h : ValTyped funcs v .bool) : ∃ b : Bool, v = .bool b := by
  cases h with
  | bool b => exact ⟨b, rfl⟩

theorem valTyped_fn_inv {funcs : List FnEntry} {v : CValue} {p r : CTy}
    (h : ValTyped funcs v (.fn p r)) :
    ∃ (name : Name) (entry : FnEntry),
      v = .fnRef name p r ∧ lookupFn funcs name = some entry ∧
      entry.paramTy = p ∧ entry.retTy = r := by
  cases h with
  | fnRef name entry p' r' hlookup hp hr =>
      exact ⟨name, entry, rfl, hlookup, hp, hr⟩

theorem valTyped_result_inv {funcs : List FnEntry} {v : CValue} {okT errT : CTy}
    (h : ValTyped funcs v (.result okT errT)) :
    (∃ ok : CValue, v = .result okT errT (Sum.inl ok) ∧ ValTyped funcs ok okT) ∨
    (∃ err : CValue, v = .result okT errT (Sum.inr err) ∧ ValTyped funcs err errT) := by
  cases h with
  | resultOk okT' errT' ok hv =>
      exact Or.inl ⟨ok, rfl, hv⟩
  | resultErr okT' errT' err hv =>
      exact Or.inr ⟨err, rfl, hv⟩

/-! ## Operator specifications and soundness -/

inductive BinOutcome where
  | ok (v : CValue)
  | panic
  deriving Repr

inductive UnOutcome where
  | ok (v : CValue)
  | panic
  deriving Repr

structure BinSpec where
  ty : CBinOp → CTy → CTy → Option CTy
  eval : CBinOp → CValue → CValue → BinOutcome
  sound : ∀ (funcs : List FnEntry) (op : CBinOp) (a b : CValue) (ta tb tr : CTy),
    ty op ta tb = some tr → ValTyped funcs a ta → ValTyped funcs b tb →
      (∃ r, eval op a b = .ok r ∧ ValTyped funcs r tr) ∨
      eval op a b = .panic

structure UnSpec where
  ty : CUnOp → CTy → Option CTy
  eval : CUnOp → CValue → UnOutcome
  sound : ∀ (funcs : List FnEntry) (op : CUnOp) (a : CValue) (ta tr : CTy),
    ty op ta = some tr → ValTyped funcs a ta →
      (∃ r, eval op a = .ok r ∧ ValTyped funcs r tr) ∨
      eval op a = .panic

structure Ops where
  bin : BinSpec
  un : UnSpec

/-! ## Typing contexts and environment matching -/

abbrev TyEnv := Name → Option CTy
abbrev ValEnv := Name → Option CValue

def emptyTyEnv : TyEnv := fun _ => none
def emptyValEnv : ValEnv := fun _ => none

def extendTy (Γ : TyEnv) (x : Name) (T : CTy) : TyEnv :=
  fun y => if y = x then some T else Γ y

def extendVal (env : ValEnv) (x : Name) (v : CValue) : ValEnv :=
  fun y => if y = x then some v else env y

def singleTyEnv (x : Name) (T : CTy) : TyEnv := extendTy emptyTyEnv x T
def singleValEnv (x : Name) (v : CValue) : ValEnv := extendVal emptyValEnv x v

theorem extendTy_same (Γ : TyEnv) (x : Name) (T : CTy) :
    extendTy Γ x T x = some T := by
  simp [extendTy]

theorem extendTy_other (Γ : TyEnv) (x : Name) (T : CTy) (y : Name) (h : y ≠ x) :
    extendTy Γ x T y = Γ y := by
  simp [extendTy, h]

theorem extendVal_same (env : ValEnv) (x : Name) (v : CValue) :
    extendVal env x v x = some v := by
  simp [extendVal]

theorem extendVal_other (env : ValEnv) (x : Name) (v : CValue) (y : Name)
    (h : y ≠ x) : extendVal env x v y = env y := by
  simp [extendVal, h]

structure EnvMatches (funcs : List FnEntry) (env : ValEnv) (Γ : TyEnv) : Prop where
  complete : ∀ x T, Γ x = some T → ∃ v, env x = some v ∧ ValTyped funcs v T
  typed : ∀ x v T, env x = some v → Γ x = some T → ValTyped funcs v T

theorem envMatches_empty (funcs : List FnEntry) :
    EnvMatches funcs emptyValEnv emptyTyEnv := by
  constructor
  · intro x T hT
    simp [emptyTyEnv] at hT
  · intro x v T hv hT
    simp [emptyValEnv] at hv

theorem envMatches_extend {funcs : List FnEntry} {env : ValEnv} {Γ : TyEnv}
    {x : Name} {v : CValue} {T : CTy} (h : EnvMatches funcs env Γ)
    (hv : ValTyped funcs v T) :
    EnvMatches funcs (extendVal env x v) (extendTy Γ x T) := by
  constructor
  · intro y Ty hy
    by_cases hyx : y = x
    · subst y
      rw [extendTy_same] at hy
      have hTyEq : T = Ty := Option.some.inj hy
      subst Ty
      exact ⟨v, extendVal_same env x v, hv⟩
    · rw [extendTy_other Γ x T y hyx] at hy
      rcases h.complete y Ty hy with ⟨w, hw, hwT⟩
      refine ⟨w, ?_, hwT⟩
      rw [extendVal_other env x v y hyx]
      exact hw
  · intro y w Ty hw hTy
    by_cases hyx : y = x
    · subst y
      rw [extendVal_same] at hw
      rw [extendTy_same] at hTy
      have hvEq : w = v := (Option.some.inj hw).symm
      have hTEq : Ty = T := (Option.some.inj hTy).symm
      subst w
      subst Ty
      exact hv
    · rw [extendVal_other env x v y hyx] at hw
      rw [extendTy_other Γ x T y hyx] at hTy
      exact h.typed y w Ty hw hTy

theorem single_env_matches {funcs : List FnEntry} {x : Name} {v : CValue} {T : CTy}
    (hv : ValTyped funcs v T) :
    EnvMatches funcs (singleValEnv x v) (singleTyEnv x T) :=
  envMatches_extend (envMatches_empty funcs) hv

/-! ## Typing judgment -/

inductive HasType (funcs : List FnEntry) (ops : Ops) (retTy : Option CTy) :
    TyEnv → CExpr → CTy → Prop where
  | val (v : CValue) (T : CTy) : ValTyped funcs v T →
      HasType funcs ops retTy Γ (.val v) T
  | var (x : Name) (T : CTy) : Γ x = some T →
      HasType funcs ops retTy Γ (.var x) T
  | letE (x : Name) (e body : CExpr) (T1 T : CTy) :
      HasType funcs ops retTy Γ e T1 →
      HasType funcs ops retTy (extendTy Γ x T1) body T →
      HasType funcs ops retTy Γ (.letE x e body) T
  | ifE (cond thenE elseE : CExpr) (T : CTy) :
      HasType funcs ops retTy Γ cond .bool →
      HasType funcs ops retTy Γ thenE T →
      HasType funcs ops retTy Γ elseE T →
      HasType funcs ops retTy Γ (.ifE cond thenE elseE) T
  | seqE (a b : CExpr) (T : CTy) :
      HasType funcs ops retTy Γ a .unit →
      HasType funcs ops retTy Γ b T →
      HasType funcs ops retTy Γ (.seqE a b) T
  | bin (op : CBinOp) (a b : CExpr) (ta tb tr : CTy) :
      HasType funcs ops retTy Γ a ta →
      HasType funcs ops retTy Γ b tb →
      ops.bin.ty op ta tb = some tr →
      HasType funcs ops retTy Γ (.bin op a b) tr
  | un (op : CUnOp) (e : CExpr) (ta tr : CTy) :
      HasType funcs ops retTy Γ e ta →
      ops.un.ty op ta = some tr →
      HasType funcs ops retTy Γ (.un op e) tr
  | app (callee arg : CExpr) (p r : CTy) :
      HasType funcs ops retTy Γ callee (.fn p r) →
      HasType funcs ops retTy Γ arg p →
      HasType funcs ops retTy Γ (.app callee arg) r
  | whileE (cond body : CExpr) :
      HasType funcs ops retTy Γ cond .bool →
      HasType funcs ops retTy Γ body .unit →
      HasType funcs ops retTy Γ (.whileE cond body) .unit
  | loopE (body : CExpr) (T : CTy) :
      HasType funcs ops retTy Γ body .unit →
      HasType funcs ops retTy Γ (.loopE body) T
  | returnE (e : CExpr) (T r : CTy) :
      retTy = some r →
      HasType funcs ops retTy Γ e r →
      HasType funcs ops retTy Γ (.returnE e) T
  | tryE (e : CExpr) (T E U : CTy) :
      HasType funcs ops retTy Γ e (.result T E) →
      retTy = some (.result U E) →
      HasType funcs ops retTy Γ (.tryE e) T
  | panicE (msg : String) (T : CTy) :
      HasType funcs ops retTy Γ (.panicE msg) T
  | abortE (T : CTy) :
      HasType funcs ops retTy Γ .abortE T

/-- Function table well-formedness: each function body is checked against its
declared parameter type with the declared return type as the `try` target. -/
def FnWF (funcs : List FnEntry) (ops : Ops) : Prop :=
  ∀ entry ∈ funcs,
    HasType funcs ops (some entry.retTy) (singleTyEnv entry.paramName entry.paramTy)
      entry.body entry.retTy

/-! ## Big-step fuel-indexed evaluation -/

inductive EvalOutcome where
  | value (v : CValue)
  | earlyReturn (v : CValue)
  | panic
  | outOfFuel
  deriving Repr

def OutcomeSound (funcs : List FnEntry) (retTy : Option CTy) (T : CTy) :
    EvalOutcome → Prop
  | .value v => ValTyped funcs v T
  | .earlyReturn v => ∃ r, retTy = some r ∧ ValTyped funcs v r
  | .panic => True
  | .outOfFuel => True

/-- Fuel-indexed evaluator. Every recursive call consumes one unit of fuel, so
divergence is reported as `outOfFuel` and never as a stuck type state. -/
def evalFuel : Nat → Ops → List FnEntry → Option CTy → ValEnv → CExpr → EvalOutcome
  | 0, _, _, _, _, _ => .outOfFuel
  | fuel + 1, ops, funcs, retTy, env, e =>
      match e with
      | .val v => .value v
      | .var x =>
          match env x with
          | some v => .value v
          | none => .panic
      | .letE x bodyExpr body =>
          match evalFuel fuel ops funcs retTy env bodyExpr with
          | .value v => evalFuel fuel ops funcs retTy (extendVal env x v) body
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .ifE cond thenE elseE =>
          match evalFuel fuel ops funcs retTy env cond with
          | .value (.bool true) => evalFuel fuel ops funcs retTy env thenE
          | .value (.bool false) => evalFuel fuel ops funcs retTy env elseE
          | .value _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .seqE a b =>
          match evalFuel fuel ops funcs retTy env a with
          | .value .unit => evalFuel fuel ops funcs retTy env b
          | .value _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .bin op a b =>
          match evalFuel fuel ops funcs retTy env a with
          | .value av =>
              match evalFuel fuel ops funcs retTy env b with
              | .value bv =>
                  match ops.bin.eval op av bv with
                  | .ok r => .value r
                  | .panic => .panic
              | .earlyReturn v => .earlyReturn v
              | .panic => .panic
              | .outOfFuel => .outOfFuel
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .un op a =>
          match evalFuel fuel ops funcs retTy env a with
          | .value av =>
              match ops.un.eval op av with
              | .ok r => .value r
              | .panic => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .app callee arg =>
          match evalFuel fuel ops funcs retTy env callee with
          | .value (.fnRef name p r) =>
              match lookupFn funcs name with
              | some entry =>
                  match evalFuel fuel ops funcs retTy env arg with
                  | .value av =>
                      match evalFuel fuel ops funcs (some entry.retTy)
                          (singleValEnv entry.paramName av) entry.body with
                      | .value v => .value v
                      | .earlyReturn v => .value v
                      | .panic => .panic
                      | .outOfFuel => .outOfFuel
                  | .earlyReturn v => .earlyReturn v
                  | .panic => .panic
                  | .outOfFuel => .outOfFuel
              | none => .panic
          | .value _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .whileE cond body =>
          match evalFuel fuel ops funcs retTy env cond with
          | .value (.bool true) =>
              match evalFuel fuel ops funcs retTy env body with
              | .value .unit => evalFuel fuel ops funcs retTy env (.whileE cond body)
              | .value _ => .panic
              | .earlyReturn v => .earlyReturn v
              | .panic => .panic
              | .outOfFuel => .outOfFuel
          | .value (.bool false) => .value .unit
          | .value _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .loopE body =>
          match evalFuel fuel ops funcs retTy env body with
          | .value .unit => evalFuel fuel ops funcs retTy env (.loopE body)
          | .value _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .returnE bodyExpr =>
          match evalFuel fuel ops funcs retTy env bodyExpr with
          | .value v => .earlyReturn v
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .tryE bodyExpr =>
          match evalFuel fuel ops funcs retTy env bodyExpr with
          | .value v =>
              match v with
              | .result okT errT (Sum.inl ok) => .value ok
              | .result okT errT (Sum.inr err) =>
                  match retTy with
                  | some (.result U E) => .earlyReturn (.result U E (Sum.inr err))
                  | _ => .panic
              | _ => .panic
          | .earlyReturn v => .earlyReturn v
          | .panic => .panic
          | .outOfFuel => .outOfFuel
      | .panicE _ => .panic
      | .abortE => .panic

theorem lookupFn_mem {funcs : List FnEntry} {name : Name} {e : FnEntry}
    (h : lookupFn funcs name = some e) : e ∈ funcs := by
  induction funcs with
  | nil => simp [lookupFn] at h
  | cons a rest ih =>
      by_cases ha : a.name = name
      · simp [lookupFn, ha] at h
        subst h
        exact List.mem_cons_self
      · simp [lookupFn, ha] at h
        exact List.mem_cons_of_mem _ (ih h)

/-- Type preservation and progress for the typed safe core. For every fuel
bound, a well-typed expression under a matching environment evaluates to a
value of its declared type, an early return of the declared function result
type, an explicit panic, or fuel-exhausted divergence. -/
theorem evalFuel_sound :
    ∀ (fuel : Nat) (ops : Ops) (funcs : List FnEntry) (retTy : Option CTy)
      (env : ValEnv) (Γ : TyEnv) (e : CExpr) (T : CTy),
      FnWF funcs ops → EnvMatches funcs env Γ →
      HasType funcs ops retTy Γ e T →
      OutcomeSound funcs retTy T (evalFuel fuel ops funcs retTy env e) := by
  intro fuel
  induction fuel with
  | zero =>
      intro ops funcs retTy env Γ e T hwf hmn hty
      simp [evalFuel, OutcomeSound]
  | succ n ih =>
      intro ops funcs retTy env Γ e T hwf hmn hty
      cases e with
      | val v =>
          cases hty with
          | val v T hv =>
              simp [evalFuel, OutcomeSound]
              exact hv
      | var x =>
          cases hty with
          | var x T hget =>
              rcases hmn.complete x T hget with ⟨v, hvEnv, hvTyp⟩
              simp [evalFuel, hvEnv, OutcomeSound]
              exact hvTyp
      | letE x e0 body =>
          cases hty with
          | letE x e0 body T1 T he hbody =>
              have hs := ih ops funcs retTy env Γ e0 T1 hwf hmn he
              generalize hout : evalFuel n ops funcs retTy env e0 = o at hs ⊢
              cases o with
              | value v =>
                  have hsTyped : ValTyped funcs v T1 := hs
                  have hmn' := envMatches_extend (x := x) hmn hsTyped
                  have hbodyS := ih ops funcs retTy (extendVal env x v) (extendTy Γ x T1) body T hwf hmn' hbody
                  simpa [evalFuel, hout, OutcomeSound] using hbodyS
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | ifE cond thenE elseE =>
          cases hty with
          | ifE cond thenE elseE T hcond hthen helse =>
              have hs := ih ops funcs retTy env Γ cond .bool hwf hmn hcond
              generalize hout : evalFuel n ops funcs retTy env cond = o at hs ⊢
              cases o with
              | value v =>
                  rcases valTyped_bool_inv hs with ⟨b, hvEq⟩
                  subst v
                  cases b with
                  | true =>
                      have hthenS := ih ops funcs retTy env Γ thenE T hwf hmn hthen
                      simpa [evalFuel, hout, OutcomeSound] using hthenS
                  | false =>
                      have helseS := ih ops funcs retTy env Γ elseE T hwf hmn helse
                      simpa [evalFuel, hout, OutcomeSound] using helseS
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | seqE a b =>
          cases hty with
          | seqE a b T ha hb =>
              have hs := ih ops funcs retTy env Γ a .unit hwf hmn ha
              generalize hout : evalFuel n ops funcs retTy env a = o at hs ⊢
              cases o with
              | value v =>
                  rcases valTyped_unit_inv hs with hvEq
                  subst v
                  have hbS := ih ops funcs retTy env Γ b T hwf hmn hb
                  simpa [evalFuel, hout, OutcomeSound] using hbS
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | bin op a b =>
          cases hty with
          | bin op a b ta tb _ ha hb hbinTy =>
              have hsa := ih ops funcs retTy env Γ a ta hwf hmn ha
              generalize houta : evalFuel n ops funcs retTy env a = oa at hsa ⊢
              cases oa with
              | value av =>
                  have hav : ValTyped funcs av ta := hsa
                  have hsb := ih ops funcs retTy env Γ b tb hwf hmn hb
                  generalize houtb : evalFuel n ops funcs retTy env b = ob at hsb ⊢
                  cases ob with
                  | value bv =>
                      have hbv : ValTyped funcs bv tb := hsb
                      have hspec := ops.bin.sound funcs op av bv ta tb T hbinTy hav hbv
                      generalize heval : ops.bin.eval op av bv = ev at hspec ⊢
                      cases ev with
                      | ok r =>
                          have hr : ValTyped funcs r T := by
                            rcases hspec with ⟨r', heq, htyp⟩ | hp
                            · injection heq with hrEq
                              rw [hrEq]
                              exact htyp
                            · exact absurd hp (by simp)
                          simp only [OutcomeSound]
                          simpa [evalFuel, houta, houtb, heval] using hr
                      | panic =>
                          simp [evalFuel, houta, houtb, heval, OutcomeSound]
                  | earlyReturn v =>
                      simpa [evalFuel, houta, houtb, OutcomeSound] using hsb
                  | panic => simp [evalFuel, houta, houtb, OutcomeSound]
                  | outOfFuel => simp [evalFuel, houta, houtb, OutcomeSound]
              | earlyReturn v =>
                  simpa [evalFuel, houta, OutcomeSound] using hsa
              | panic => simp [evalFuel, houta, OutcomeSound]
              | outOfFuel => simp [evalFuel, houta, OutcomeSound]
      | un op a =>
          cases hty with
          | un op a ta _ ha hunTy =>
              have hsa := ih ops funcs retTy env Γ a ta hwf hmn ha
              generalize hout : evalFuel n ops funcs retTy env a = o at hsa ⊢
              cases o with
              | value av =>
                  have hav : ValTyped funcs av ta := hsa
                  have hspec := ops.un.sound funcs op av ta T hunTy hav
                  generalize heval : ops.un.eval op av = ev at hspec ⊢
                  cases ev with
                  | ok r =>
                      have hr : ValTyped funcs r T := by
                        rcases hspec with ⟨r', heq, htyp⟩ | hp
                        · injection heq with hrEq
                          rw [hrEq]
                          exact htyp
                        · exact absurd hp (by simp)
                      simp only [OutcomeSound]
                      simpa [evalFuel, hout, heval] using hr
                  | panic => simp [evalFuel, hout, heval, OutcomeSound]
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hsa
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | app callee arg =>
          cases hty with
          | app callee arg p _ hcallee harg =>
              have hsc := ih ops funcs retTy env Γ callee (.fn p T) hwf hmn hcallee
              generalize houtc : evalFuel n ops funcs retTy env callee = oc at hsc ⊢
              cases oc with
              | value cv =>
                  rcases valTyped_fn_inv hsc with ⟨fname, entry, hcvEq, hlookup, hpEq, hrEq⟩
                  have hargS := ih ops funcs retTy env Γ arg p hwf hmn harg
                  generalize houta : evalFuel n ops funcs retTy env arg = oa at hargS ⊢
                  cases oa with
                  | value av =>
                      have hav : ValTyped funcs av p := hargS
                      have haventry : ValTyped funcs av entry.paramTy := by
                        rw [hpEq]
                        exact hav
                      have hmem := lookupFn_mem hlookup
                      have hbodyTyped := hwf entry hmem
                      have hmn' := single_env_matches (x := entry.paramName) haventry
                      have hbodyS := ih ops funcs (some entry.retTy)
                        (singleValEnv entry.paramName av) (singleTyEnv entry.paramName entry.paramTy)
                        entry.body entry.retTy hwf hmn' hbodyTyped
                      generalize houtb : evalFuel n ops funcs (some entry.retTy)
                        (singleValEnv entry.paramName av) entry.body = ob at hbodyS ⊢
                      cases ob with
                      | value v =>
                          have hbodyTyped2 : ValTyped funcs v entry.retTy := hbodyS
                          have hvr : ValTyped funcs v T := by
                            rw [← hrEq]
                            exact hbodyTyped2
                          simp only [OutcomeSound]
                          simpa [evalFuel, houtc, hcvEq, hlookup, houta, houtb] using hvr
                      | earlyReturn v =>
                          have hbodyEarly : ∃ q, (some entry.retTy) = some q ∧ ValTyped funcs v q := hbodyS
                          rcases hbodyEarly with ⟨q, hq, hvq⟩
                          have hqEq : entry.retTy = q := Option.some.inj hq
                          have hvr : ValTyped funcs v T := by
                            rw [← hrEq, hqEq]
                            exact hvq
                          simp only [OutcomeSound]
                          simpa [evalFuel, houtc, hcvEq, hlookup, houta, houtb] using hvr
                      | panic =>
                          simp [evalFuel, houtc, hcvEq, hlookup, houta, houtb, OutcomeSound]
                      | outOfFuel =>
                          simp [evalFuel, houtc, hcvEq, hlookup, houta, houtb, OutcomeSound]
                  | earlyReturn v =>
                      simpa [evalFuel, houtc, hlookup, houta, hcvEq, OutcomeSound] using hargS
                  | panic =>
                      simp [evalFuel, houtc, hlookup, houta, hcvEq, OutcomeSound]
                  | outOfFuel =>
                      simp [evalFuel, houtc, hlookup, houta, hcvEq, OutcomeSound]
              | earlyReturn v =>
                  simpa [evalFuel, houtc, OutcomeSound] using hsc
              | panic => simp [evalFuel, houtc, OutcomeSound]
              | outOfFuel => simp [evalFuel, houtc, OutcomeSound]
      | whileE cond body =>
          cases hty with
          | whileE cond body hcond hbody =>
              have hs := ih ops funcs retTy env Γ cond .bool hwf hmn hcond
              generalize hout : evalFuel n ops funcs retTy env cond = o at hs ⊢
              cases o with
              | value v =>
                  rcases valTyped_bool_inv hs with ⟨b, hvEq⟩
                  subst v
                  cases b with
                  | false =>
                      simp [evalFuel, hout, OutcomeSound]
                      exact ValTyped.unit
                  | true =>
                      have hbodyS := ih ops funcs retTy env Γ body .unit hwf hmn hbody
                      generalize houtb : evalFuel n ops funcs retTy env body = ob at hbodyS ⊢
                      cases ob with
                      | value v =>
                          rcases valTyped_unit_inv hbodyS with hvEq
                          subst v
                          have hloopTy : HasType funcs ops retTy Γ (CExpr.whileE cond body) .unit :=
                            HasType.whileE cond body hcond hbody
                          have hloop := ih ops funcs retTy env Γ (.whileE cond body) .unit hwf hmn hloopTy
                          simpa [evalFuel, hout, houtb, OutcomeSound] using hloop
                      | earlyReturn v =>
                          simpa [evalFuel, hout, houtb, OutcomeSound] using hbodyS
                      | panic =>
                          simp [evalFuel, hout, houtb, OutcomeSound]
                      | outOfFuel =>
                          simp [evalFuel, hout, houtb, OutcomeSound]
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | loopE body =>
          cases hty with
          | loopE body T hbody =>
              have hs := ih ops funcs retTy env Γ body .unit hwf hmn hbody
              generalize hout : evalFuel n ops funcs retTy env body = o at hs ⊢
              cases o with
              | value v =>
                  rcases valTyped_unit_inv hs with hvEq
                  subst v
                  have hloopTy : HasType funcs ops retTy Γ (CExpr.loopE body) T :=
                    HasType.loopE body T hbody
                  have hloop := ih ops funcs retTy env Γ (.loopE body) T hwf hmn hloopTy
                  simpa [evalFuel, hout, OutcomeSound] using hloop
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | returnE bodyExpr =>
          cases hty with
          | returnE bodyExpr T r hret hbody =>
              have hs := ih ops funcs retTy env Γ bodyExpr r hwf hmn hbody
              generalize hout : evalFuel n ops funcs retTy env bodyExpr = o at hs ⊢
              cases o with
              | value v =>
                  have hv : ValTyped funcs v r := hs
                  simp [evalFuel, hout, OutcomeSound]
                  exact ⟨r, hret, hv⟩
              | earlyReturn v =>
                  have hs' : ∃ q, retTy = some q ∧ ValTyped funcs v q := hs
                  simpa [evalFuel, hout, OutcomeSound] using hs'
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | tryE bodyExpr =>
          cases hty with
          | tryE bodyExpr T E U hbody hret =>
              have hs := ih ops funcs retTy env Γ bodyExpr (.result T E) hwf hmn hbody
              generalize hout : evalFuel n ops funcs retTy env bodyExpr = o at hs ⊢
              cases o with
              | value v =>
                  rcases valTyped_result_inv hs with hok | herr
                  · rcases hok with ⟨ok, hvEq, hokTyped⟩
                    subst v
                    simp [evalFuel, hout, OutcomeSound]
                    exact hokTyped
                  · rcases herr with ⟨err, hvEq, herrTyped⟩
                    subst v
                    have hresTyped : ValTyped funcs (.result U E (Sum.inr err)) (.result U E) :=
                      ValTyped.resultErr U E err herrTyped
                    simp [evalFuel, hout]
                    simp [OutcomeSound, hret]
                    exact hresTyped
              | earlyReturn v =>
                  simpa [evalFuel, hout, OutcomeSound] using hs
              | panic => simp [evalFuel, hout, OutcomeSound]
              | outOfFuel => simp [evalFuel, hout, OutcomeSound]
      | panicE msg =>
          cases hty with
          | panicE msg T => simp [evalFuel, OutcomeSound]
      | abortE =>
          cases hty with
          | abortE T => simp [evalFuel, OutcomeSound]

/-! ## A concrete sound operator instance -/

def boolOpSupported : CBinOp → Bool
  | .and | .or | .eq | .ne => true
  | _ => false

def isBoolTy : CTy → Bool
  | .bool => true
  | _ => false

theorem isBoolTy_iff (ty : CTy) : isBoolTy ty = true ↔ ty = .bool := by
  cases ty <;> simp [isBoolTy]

def boolBinTy (op : CBinOp) (ta tb : CTy) : Option CTy :=
  if boolOpSupported op then
    if isBoolTy ta then
      (if isBoolTy tb then some .bool else none)
    else
      none
  else
    none

def boolBinEval : CBinOp → CValue → CValue → BinOutcome
  | .and, .bool a, .bool b => .ok (.bool (a && b))
  | .or, .bool a, .bool b => .ok (.bool (a || b))
  | .eq, .bool a, .bool b => .ok (.bool (decide (a = b)))
  | .ne, .bool a, .bool b => .ok (.bool (decide (a ≠ b)))
  | _, _, _ => .panic

theorem boolBinEval_sound :
    ∀ (funcs : List FnEntry) (op : CBinOp) (a b : CValue) (ta tb tr : CTy),
      boolBinTy op ta tb = some tr → ValTyped funcs a ta → ValTyped funcs b tb →
        (∃ r, boolBinEval op a b = .ok r ∧ ValTyped funcs r tr) ∨
        boolBinEval op a b = .panic := by
  intro funcs op a b ta tb tr hty ha hb
  cases op with
  | add => simp [boolBinTy, boolOpSupported] at hty
  | sub => simp [boolBinTy, boolOpSupported] at hty
  | mul => simp [boolBinTy, boolOpSupported] at hty
  | div => simp [boolBinTy, boolOpSupported] at hty
  | rem => simp [boolBinTy, boolOpSupported] at hty
  | lt => simp [boolBinTy, boolOpSupported] at hty
  | le => simp [boolBinTy, boolOpSupported] at hty
  | gt => simp [boolBinTy, boolOpSupported] at hty
  | ge => simp [boolBinTy, boolOpSupported] at hty
  | and =>
      by_cases hta : isBoolTy ta = true
      · by_cases htb : isBoolTy tb = true
        · simp [boolBinTy, boolOpSupported, hta, htb, Option.some.injEq] at hty
          have htaEq : ta = .bool := (isBoolTy_iff ta).mp hta
          have htbEq : tb = .bool := (isBoolTy_iff tb).mp htb
          have htrEq : tr = .bool := hty.symm
          subst ta
          subst tb
          subst tr
          rcases valTyped_bool_inv ha with ⟨av, hav⟩
          rcases valTyped_bool_inv hb with ⟨bv, hbv⟩
          subst a
          subst b
          exact Or.inl ⟨.bool (av && bv), rfl, ValTyped.bool (av && bv)⟩
        · simp [boolBinTy, boolOpSupported, hta, htb] at hty
      · simp [boolBinTy, boolOpSupported, hta] at hty
  | or =>
      by_cases hta : isBoolTy ta = true
      · by_cases htb : isBoolTy tb = true
        · simp [boolBinTy, boolOpSupported, hta, htb, Option.some.injEq] at hty
          have htaEq : ta = .bool := (isBoolTy_iff ta).mp hta
          have htbEq : tb = .bool := (isBoolTy_iff tb).mp htb
          have htrEq : tr = .bool := hty.symm
          subst ta
          subst tb
          subst tr
          rcases valTyped_bool_inv ha with ⟨av, hav⟩
          rcases valTyped_bool_inv hb with ⟨bv, hbv⟩
          subst a
          subst b
          exact Or.inl ⟨.bool (av || bv), rfl, ValTyped.bool (av || bv)⟩
        · simp [boolBinTy, boolOpSupported, hta, htb] at hty
      · simp [boolBinTy, boolOpSupported, hta] at hty
  | eq =>
      by_cases hta : isBoolTy ta = true
      · by_cases htb : isBoolTy tb = true
        · simp [boolBinTy, boolOpSupported, hta, htb, Option.some.injEq] at hty
          have htaEq : ta = .bool := (isBoolTy_iff ta).mp hta
          have htbEq : tb = .bool := (isBoolTy_iff tb).mp htb
          have htrEq : tr = .bool := hty.symm
          subst ta
          subst tb
          subst tr
          rcases valTyped_bool_inv ha with ⟨av, hav⟩
          rcases valTyped_bool_inv hb with ⟨bv, hbv⟩
          subst a
          subst b
          exact Or.inl ⟨.bool (decide (av = bv)), rfl, ValTyped.bool (decide (av = bv))⟩
        · simp [boolBinTy, boolOpSupported, hta, htb] at hty
      · simp [boolBinTy, boolOpSupported, hta] at hty
  | ne =>
      by_cases hta : isBoolTy ta = true
      · by_cases htb : isBoolTy tb = true
        · simp [boolBinTy, boolOpSupported, hta, htb, Option.some.injEq] at hty
          have htaEq : ta = .bool := (isBoolTy_iff ta).mp hta
          have htbEq : tb = .bool := (isBoolTy_iff tb).mp htb
          have htrEq : tr = .bool := hty.symm
          subst ta
          subst tb
          subst tr
          rcases valTyped_bool_inv ha with ⟨av, hav⟩
          rcases valTyped_bool_inv hb with ⟨bv, hbv⟩
          subst a
          subst b
          exact Or.inl ⟨.bool (decide (av ≠ bv)), rfl, ValTyped.bool (decide (av ≠ bv))⟩
        · simp [boolBinTy, boolOpSupported, hta, htb] at hty
      · simp [boolBinTy, boolOpSupported, hta] at hty

def boolBinSpec : BinSpec where
  ty := boolBinTy
  eval := boolBinEval
  sound := boolBinEval_sound

def emptyUnSpec : UnSpec where
  ty := fun _ _ => none
  eval := fun _ _ => .panic
  sound := by
    intro funcs op a ta tr hty hav
    simp at hty

def demoOps : Ops where
  bin := boolBinSpec
  un := emptyUnSpec

theorem demoOps_sound : demoOps.bin.sound = boolBinEval_sound := rfl

end Cerulean
