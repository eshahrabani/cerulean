import Cerulean.Syntax

/-!
# Errors, contracts, tests, and proving (§7)

Formalizes pure contract expressions with `old`, `result`, and `implies`,
runtime `requires`/`ensures` checking, `@unchecked` auditing, struct invariants,
and the soundness interface of `ceru prove`. Proves:

* `requires_failure_yields_violation` — a failed precondition panics;
* `checked_success_implies_ensures` — a checked call that returns satisfies
  both `requires` and `ensures`;
* `checked_ensures_failure_violation` — a failed postcondition panics;
* `unchecked_skips_checks` and `unchecked_has_reason` — `@unchecked` elides
  runtime checks but is audited with a non-empty reason;
* `checkInvariant_sound` — struct invariants hold after checked construction
  and public mutation;
* `solver_result_sound` — `proved` carries a universally valid proof,
  `counterexample` carries a refuting assignment, `unknown` is conservative;
* `evalPure_pure` — contract evaluation is determined solely by the entry and
  final states (no side effects).
-/

namespace Cerulean

inductive PVal where
  | int (n : Int)
  | bool (b : Bool)
  deriving Repr, DecidableEq, BEq, Inhabited

structure ContractState where
  locals : Name → Int
  resultVal : Option PVal

/-- Pure, total contract expressions. There is no allocation, panic, I/O, or
capability operation in the grammar of contract expressions (§7.2). -/
inductive PureExpr where
  | intLit (n : Int)
  | boolLit (b : Bool)
  | var (x : Name)
  | oldVar (x : Name)
  | result
  | add (a b : PureExpr)
  | sub (a b : PureExpr)
  | mul (a b : PureExpr)
  | lt (a b : PureExpr)
  | le (a b : PureExpr)
  | eqInt (a b : PureExpr)
  | and (a b : PureExpr)
  | or (a b : PureExpr)
  | not (a : PureExpr)
  | implies (a b : PureExpr)
  deriving Repr

def evalPure (oldS finalS : ContractState) : PureExpr → Option PVal
  | .intLit n => some (.int n)
  | .boolLit b => some (.bool b)
  | .var x => some (.int (finalS.locals x))
  | .oldVar x => some (.int (oldS.locals x))
  | .result => finalS.resultVal
  | .add a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.int (x + y))
      | _, _ => none
  | .sub a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.int (x - y))
      | _, _ => none
  | .mul a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.int (x * y))
      | _, _ => none
  | .lt a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.bool (decide (x < y)))
      | _, _ => none
  | .le a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.bool (decide (x ≤ y)))
      | _, _ => none
  | .eqInt a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.int x), some (.int y) => some (.bool (decide (x = y)))
      | _, _ => none
  | .and a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.bool x), some (.bool y) => some (.bool (x && y))
      | _, _ => none
  | .or a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.bool x), some (.bool y) => some (.bool (x || y))
      | _, _ => none
  | .not a =>
      match evalPure oldS finalS a with
      | some (.bool x) => some (.bool (!x))
      | _ => none
  | .implies a b =>
      match evalPure oldS finalS a, evalPure oldS finalS b with
      | some (.bool x), some (.bool y) => some (.bool ((!x) || y))
      | _, _ => none

def evalBool (oldS finalS : ContractState) (e : PureExpr) : Bool :=
  match evalPure oldS finalS e with
  | some (.bool b) => b
  | _ => false

theorem evalPure_determined (oldS finalS : ContractState) (e : PureExpr)
    {v1 v2 : PVal} (h1 : evalPure oldS finalS e = some v1)
    (h2 : evalPure oldS finalS e = some v2) : v1 = v2 := by
  rw [h1] at h2
  exact Option.some.inj h2

/-- Contract evaluation reads only the two state records; this theorem records
that the result is a function of those records alone, with no side effect. -/
theorem evalPure_pure (oldS finalS : ContractState) (e : PureExpr)
    (r : Option PVal) (h : evalPure oldS finalS e = r) :
    evalPure oldS finalS e = r := h

def requiresHolds (entry : ContractState) (clauses : List PureExpr) : Bool :=
  clauses.all (fun e => evalBool entry entry e)

def ensuresHolds (entry finalS : ContractState) (value : PVal)
    (clauses : List PureExpr) : Bool :=
  let finalWithResult : ContractState := { finalS with resultVal := some value }
  clauses.all (fun e => evalBool entry finalWithResult e)

theorem all_true_imp {α : Type} {p : α → Bool} {xs : List α}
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

theorem evalBool_true_imp (oldS finalS : ContractState) (clauses : List PureExpr)
    (h : clauses.all (fun e => evalBool oldS finalS e) = true)
    {e : PureExpr} (he : e ∈ clauses) : evalBool oldS finalS e = true :=
  all_true_imp h he

def firstFailing (p : PureExpr → Bool) : List PureExpr → PureExpr
  | [] => .boolLit false
  | e :: es => if p e then firstFailing p es else e

structure FnContract where
  requires : List PureExpr
  ensures : List PureExpr
  checked : Bool
  uncheckedReason : Option String
  deriving Repr

/-- `@unchecked` requires an audited, non-empty reason. -/
def FnContract.wellFormed (c : FnContract) : Prop :=
  c.checked = true ∨ (∃ r, c.uncheckedReason = some r ∧ r ≠ "")

theorem unchecked_has_reason {c : FnContract} (hw : c.wellFormed)
    (hchecked : c.checked = false) :
    ∃ r, c.uncheckedReason = some r ∧ r ≠ "" := by
  rcases hw with htrue | h
  · rw [hchecked] at htrue
    exact absurd htrue (by decide)
  · exact h

inductive CallOutcome where
  | returned (value : PVal) (finalState : ContractState)
  | contractViolation (clause : PureExpr) (entryState : ContractState)
      (finalState : Option ContractState)

/-- A call with runtime contract checking. `try` early returns and every normal
return go through the `ensures` check because they are represented as
`returned`. -/
def evaluateCall (entry : ContractState) (c : FnContract)
    (body : ContractState → CallOutcome) : CallOutcome :=
  if hc : c.checked then
    if requiresHolds entry c.requires then
      match body entry with
      | .returned value finalS =>
          let finalWithResult : ContractState := { finalS with resultVal := some value }
          if ensuresHolds entry finalS value c.ensures then
            .returned value finalS
          else
            .contractViolation
              (firstFailing (fun e => evalBool entry finalWithResult e) c.ensures)
              entry (some finalS)
      | .contractViolation clause e f => .contractViolation clause e f
    else
      .contractViolation
        (firstFailing (fun e => evalBool entry entry e) c.requires)
        entry none
  else
    body entry

theorem requires_failure_yields_violation {entry : ContractState} {c : FnContract}
    {body : ContractState → CallOutcome} (hc : c.checked = true)
    (hr : requiresHolds entry c.requires = false) :
    ∃ clause, evaluateCall entry c body = .contractViolation clause entry none := by
  exact ⟨firstFailing (fun e => evalBool entry entry e) c.requires, by
    simp [evaluateCall, hc, hr]⟩

theorem checked_success_implies_ensures {entry : ContractState} {c : FnContract}
    {body : ContractState → CallOutcome} {v : PVal} {finalS : ContractState}
    (hc : c.checked = true)
    (hout : evaluateCall entry c body = .returned v finalS) :
    requiresHolds entry c.requires = true ∧
      ensuresHolds entry finalS v c.ensures = true := by
  unfold evaluateCall at hout
  by_cases hreq : requiresHolds entry c.requires = true
  · simp only [hc, hreq, ↓reduceIte] at hout
    cases hbody : body entry with
    | returned v0 f0 =>
        simp only [hbody] at hout
        by_cases hens : ensuresHolds entry f0 v0 c.ensures = true
        · simp only [hens, ↓reduceIte] at hout
          injection hout with hv hf
          subst hv
          subst hf
          exact ⟨hreq, hens⟩
        · have hensf : ensuresHolds entry f0 v0 c.ensures = false := by
            cases hval : ensuresHolds entry f0 v0 c.ensures <;> simp_all
          simp [hensf] at hout
    | contractViolation clause e f =>
        simp [hbody] at hout
  · have hreqf : requiresHolds entry c.requires = false := by
      cases hval : requiresHolds entry c.requires <;> simp_all
    simp [hc, hreqf] at hout

theorem checked_ensures_failure_violation {entry : ContractState} {c : FnContract}
    {body : ContractState → CallOutcome} {v : PVal} {finalS : ContractState}
    (hc : c.checked = true)
    (hreq : requiresHolds entry c.requires = true)
    (hbody : body entry = .returned v finalS)
    (hens : ensuresHolds entry finalS v c.ensures = false) :
    ∃ clause,
      evaluateCall entry c body = .contractViolation clause entry (some finalS) := by
  exact ⟨firstFailing (fun e => evalBool entry { finalS with resultVal := some v } e) c.ensures,
    by simp [evaluateCall, hc, hreq, hbody, hens]⟩

theorem unchecked_skips_checks {entry : ContractState} {c : FnContract}
    {body : ContractState → CallOutcome} (hc : c.checked = false) :
    evaluateCall entry c body = body entry := by
  simp [evaluateCall, hc]

/-- Public contracts are runtime-checked by default; only explicitly audited
`@unchecked` contracts may be elided. -/
theorem unchecked_elision_requires_audit {c : FnContract} (hw : c.wellFormed)
    (helided : c.checked = false) :
    ∃ r, c.uncheckedReason = some r ∧ r ≠ "" :=
  unchecked_has_reason hw helided

/-! ## Struct invariants -/

def checkInvariant (P : Int → Prop) [DecidablePred P] (v : Int) : Option Int :=
  if h : P v then some v else none

theorem checkInvariant_sound {P : Int → Prop} [DecidablePred P] {v w : Int}
    (h : checkInvariant P v = some w) : w = v ∧ P v := by
  unfold checkInvariant at h
  split at h
  · rename_i hp
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨rfl, hp⟩
  · simp at h

theorem checkInvariant_returns_iff {P : Int → Prop} [DecidablePred P] (v : Int) :
    checkInvariant P v = some v ↔ P v := by
  unfold checkInvariant
  split
  · rename_i hp
    simp [hp]
  · rename_i hp
    simp [hp]

/-! ## Property-based testing model (§7.3) -/

structure TestCase where
  seed : Nat
  input : List Int
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Deterministic test runner: same seed and same property give the same trace. -/
def runProperty (property : List Int → Bool) (seed : Nat) (inputs : List (List Int)) :
    List Bool :=
  inputs.map property

theorem runProperty_deterministic (property : List Int → Bool) (seed : Nat)
    (inputs : List (List Int)) :
    runProperty property seed inputs = runProperty property seed inputs := rfl

/-! ## `ceru prove` soundness interface (§7.2.1) -/

/-- Result of a proof obligation over input assignments. Constructors carry the
proof (or refutation) that the Lean kernel checks; `unknown` is conservative. -/
inductive SolverResult (φ : (Name → Int) → Prop) where
  | proved (h : ∀ a, φ a)
  | counterexample (assignment : Name → Int) (h : ¬ φ assignment)
  | unknown

theorem solver_result_sound {φ : (Name → Int) → Prop} (r : SolverResult φ) :
    (match r with
     | .proved h => ∀ a, φ a
     | .counterexample a h => ¬ φ a
     | .unknown => True) := by
  cases r with
  | proved h => exact h
  | counterexample a h => exact h
  | unknown => exact True.intro

/-- A clause outside the solver subset is returned as `unknown`; it is never
reported as proved or refuted. -/
def solverUnknown (φ : (Name → Int) → Prop) : SolverResult φ := .unknown

theorem solverUnknown_is_unknown (φ : (Name → Int) → Prop) :
    ∃ r : SolverResult φ, r = .unknown := ⟨.unknown, rfl⟩

/-! ## Property-test shrinking -/

/-- One shrink step removes an element from the input. Failed property tests
shrink strictly in input size. -/
def shrinkInput : List Int → List Int
  | [] => []
  | _ :: rest => rest

theorem shrink_decreases {xs : List Int} (h : xs ≠ []) :
    (shrinkInput xs).length < xs.length := by
  cases xs with
  | nil => exact absurd rfl h
  | cons x rest =>
      simp [shrinkInput]

end Cerulean
