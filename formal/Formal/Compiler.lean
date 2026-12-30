import Formal.Sound

namespace Cerulean

/-- A checked, structurally safe CoreSafe program together with its
verification certificate. -/
structure CheckedTarget where
  prog : Program
  checked : Program.Checked prog
  safe : Program.Safe prog

/-- Safety invariant guaranteed for translated targets: documented outcomes
only, with typing, ownership/drop, and capability invariants preserved. -/
def BackendSafety (p : Program) : Prop :=
  ∀ (fuel : Nat) (initAuthority : CapScope),
    let res := evalProgram fuel p initAuthority
    match res with
    | .val st rv =>
        StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
          CapLogBounded initAuthority st.capLog ∧ st.frames = [] ∧
          rv.val.ty = Ty.unit ∧ rv.val.WellFormed ∧
          rv.val.CapBounded initAuthority ∧
          (∀ t : Ty, rv.val.ty ≠ Ty.view t)
    | .panic st =>
        StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
          CapLogBounded initAuthority st.capLog ∧ st.frames = []
    | .abort st =>
        StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
          CapLogBounded initAuthority st.capLog ∧ st.frames = []
    | .noFuel st =>
        StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
          CapLogBounded initAuthority st.capLog
    | .fault _ => False

theorem checked_backend_safety {p : Program} (h : Program.Checked p) :
    BackendSafety p := by
  intro fuel initAuthority
  have hres := evalProgram_checked h fuel initAuthority
  generalize hresEq : evalProgram fuel p initAuthority = res at hres ⊢
  cases res with
  | val st rv =>
      rcases hres with ⟨hgood, hframes, hty, hwf, hcap⟩
      exact ⟨hgood, hgood.ownershipSafe, hgood.2, hframes, hty, hwf, hcap,
        TVal.wellFormed_not_view hwf⟩
  | panic st =>
      rcases hres with ⟨hgood, hframes⟩
      exact ⟨hgood, hgood.ownershipSafe, hgood.2, hframes⟩
  | abort st =>
      rcases hres with ⟨hgood, hframes⟩
      exact ⟨hgood, hgood.ownershipSafe, hgood.2, hframes⟩
  | noFuel st => exact ⟨hres, hres.ownershipSafe, hres.2⟩
  | fault st => cases hres

/-- Fuel-bounded executable structural check for trust-free expressions. -/
def exprNoTrustBool : Nat → Expr → Bool
  | 0, _ => false
  | n + 1, e =>
      match e with
      | .lit _ => true
      | .place _ => true
      | .panicE => true
      | .abortE => true
      | .capsGet _ _ => true
      | .unop _ e => exprNoTrustBool n e
      | .binop _ a b => exprNoTrustBool n a && exprNoTrustBool n b
      | .letE _ _ _ init body =>
          (match init with | none => true | some e => exprNoTrustBool n e) &&
            exprNoTrustBool n body
      | .assign _ e => exprNoTrustBool n e
      | .seq a b => exprNoTrustBool n a && exprNoTrustBool n b
      | .ifE c t e =>
          exprNoTrustBool n c && exprNoTrustBool n t && exprNoTrustBool n e
      | .matchE scrut arms =>
          exprNoTrustBool n scrut && arms.all (fun arm => exprNoTrustBool n arm.2)
      | .whileE cond body => exprNoTrustBool n cond && exprNoTrustBool n body
      | .call _ args => args.all (fun a => exprNoTrustBool n a.2)
      | .prod fields => fields.all (fun f => exprNoTrustBool n f.2)
      | .variant _ _ args => args.all (exprNoTrustBool n)
      | .attenuate e _ => exprNoTrustBool n e
      | .capOp _ _ args => args.all (exprNoTrustBool n)
      | .unsafeE _ => false
      | .foreignCall _ _ => false
      | .intrinsicCall _ _ => false
      | .asmBlock _ _ => false

theorem exprNoTrustBool_sound : ∀ (n : Nat) (e : Expr),
    exprNoTrustBool n e = true → e.NoTrust := by
  intro n
  induction n with
  | zero =>
      intro e h
      simp [exprNoTrustBool] at h
  | succ n ih =>
      intro e h
      cases e with
      | lit l => exact .lit l
      | place p => exact .place p
      | unop op e1 =>
          exact .unop (ih e1 (by simpa [exprNoTrustBool] using h))
      | binop op a b =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          exact .binop (ih a h.1) (ih b h.2)
      | letE x mutable ty init body =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          cases init with
          | none =>
              exact .letE (fun e he => by simp at he) (ih body h.2)
          | some e0 =>
              simp only [exprNoTrustBool] at h
              exact .letE
                (fun e he => by
                  simp only [Option.some.injEq] at he
                  subst he
                  exact ih e0 h.1)
                (ih body h.2)
      | assign p e1 =>
          exact .assign (ih e1 (by simpa [exprNoTrustBool] using h))
      | seq a b =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          exact .seq (ih a h.1) (ih b h.2)
      | ifE c t f =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          rcases h with ⟨⟨hc, ht⟩, hf⟩
          exact .ifE (ih c hc) (ih t ht) (ih f hf)
      | matchE scrut arms =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          exact .matchE (ih scrut h.1)
            (fun arm hmem => ih arm.2 (List.all_eq_true.mp h.2 arm hmem))
      | whileE cond body =>
          simp only [exprNoTrustBool, Bool.and_eq_true] at h
          exact .whileE (ih cond h.1) (ih body h.2)
      | call f args =>
          simp only [exprNoTrustBool] at h
          exact .call (fun a ha => ih a.2 (List.all_eq_true.mp h a ha))
      | prod fields =>
          simp only [exprNoTrustBool] at h
          exact .prod (fun f hf => ih f.2 (List.all_eq_true.mp h f hf))
      | variant ty tag args =>
          simp only [exprNoTrustBool] at h
          exact .variant (fun a ha => ih a (List.all_eq_true.mp h a ha))
      | panicE => exact .panic
      | abortE => exact .abort
      | attenuate e1 allowed =>
          exact .attenuate (ih e1 (by simpa [exprNoTrustBool] using h))
      | capsGet r c => exact .capsGet r c
      | capOp c op args =>
          simp only [exprNoTrustBool] at h
          exact .capOp (fun a ha => ih a (List.all_eq_true.mp h a ha))
      | unsafeE e1 => simp [exprNoTrustBool] at h
      | foreignCall name args => simp [exprNoTrustBool] at h
      | intrinsicCall name args => simp [exprNoTrustBool] at h
      | asmBlock name args => simp [exprNoTrustBool] at h

def programSafeBool (fuel : Nat) (p : Program) : Bool :=
  p.funcs.all (fun f => !f.2.sig.isUnsafe && exprNoTrustBool fuel f.2.body)

theorem programSafeBool_sound {fuel : Nat} {p : Program}
    (h : programSafeBool fuel p = true) : Program.Safe p := by
  intro f hf
  have hall : (!f.2.sig.isUnsafe && exprNoTrustBool fuel f.2.body) = true :=
    List.all_eq_true.mp h f hf
  have hparts := (Bool.and_eq_true _ _).mp hall
  constructor
  · intro htrue
    have hb : (!f.2.sig.isUnsafe) = true := hparts.1
    rw [htrue] at hb
    simp at hb
  · exact exprNoTrustBool_sound fuel f.2.body hparts.2

/-- Executable reference compiler: runs the fuel-bounded structural safety gate
and checker, and on acceptance emits a proof-carrying checked target. -/
def compile (fuel : Nat) (p : Program) : Option CheckedTarget :=
  match hsafe : programSafeBool fuel p with
  | true =>
      match hck : checkProgram fuel p with
      | .ok () =>
          some ⟨p, ⟨fuel, hck⟩, programSafeBool_sound hsafe⟩
      | .error _ => none
  | false => none

theorem compile_preserves {fuel : Nat} {p : Program} {cp : CheckedTarget}
    (h : compile fuel p = some cp) :
    cp.prog = p ∧ Program.Checked cp.prog ∧ Program.Safe cp.prog ∧
    BackendSafety cp.prog ∧
    (∀ f, f ∈ cp.prog.funcs → ¬ f.2.sig.isUnsafe ∧ f.2.body.NoTrust) ∧
    (∀ (scope allowed : List Name) (x : Name),
      x ∈ scope.filter (fun y => allowed.contains y) → x ∈ scope) := by
  unfold compile at h
  split at h
  · rename_i hsafe
    split at h
    · rename_i hck
      simp at h
      cases h
      refine ⟨rfl, ⟨fuel, hck⟩, programSafeBool_sound hsafe,
        checked_backend_safety ⟨fuel, hck⟩, ?_, ?_⟩
      · intro f hf
        exact programSafeBool_sound hsafe f hf
      · exact attenuation_scope_shrinks
    · simp at h
  · simp at h

/-- Direct checker soundness for CoreSafe programs: checker acceptance plus
structural safety yields all target safety invariants. -/
theorem CoreSafe_checker_sound {p : Program} (hc : Program.Checked p)
    (hs : Program.Safe p) :
    BackendSafety p ∧
    (∀ f, f ∈ p.funcs → ¬ f.2.sig.isUnsafe ∧ f.2.body.NoTrust) ∧
    (∀ (scope allowed : List Name) (x : Name),
      x ∈ scope.filter (fun y => allowed.contains y) → x ∈ scope) := by
  refine ⟨checked_backend_safety hc, ?_, attenuation_scope_shrinks⟩
  intro f hf
  exact hs f hf

/-- Compiler soundness: acceptance implies CoreSafe safety (T2–T5 outcome,
typing, ownership, capability, and trust invariants) and translation preserves
those invariants.  No functional-correctness or bootstrap-binary equivalence
claim is made; foreign trust and runtime/OS behavior remain outside the model. -/
theorem CompilerSoundness (fuel : Nat) (p : Program) (cp : CheckedTarget)
    (h : compile fuel p = some cp) :
    cp.prog = p ∧ Program.Checked cp.prog ∧ Program.Safe cp.prog ∧
    BackendSafety cp.prog ∧
    (∀ f, f ∈ cp.prog.funcs → ¬ f.2.sig.isUnsafe ∧ f.2.body.NoTrust) ∧
    (∀ (scope allowed : List Name) (x : Name),
      x ∈ scope.filter (fun y => allowed.contains y) → x ∈ scope) :=
  compile_preserves h

end Cerulean
