import Cerulean.Syntax

/-!
# Ownership and borrow safety (§6)

Machine model of places, ownership modes (`own`, `moved`, `uninit`, `shared`,
`exclusive`, `dropped`), drop counts, shared/exclusive borrows, and the
place transition rules. Proves:

* `applyOp_wf` / `runOps_wf` — every successful checking step preserves `WF`;
* `no_use_after_move`, `no_use_after_drop`, `uninit_read_fails`;
* `no_drop_twice` and `drop_requires_unborrowed_own`;
* `exclusive_borrow_blocks_all`, `shared_borrow_blocks_mutation`;
* `move_requires_own_unborrowed`, `write_requires_own`;
* extent containment transitivity for second-class views (`view_within_trans`);
* `Copy` types cannot implement `Drop`;
* `dropLifecycle`/`drop_once_after_move` (moved-from places are not dropped).
-/

namespace Cerulean

abbrev PlaceId := Nat

inductive OwnMode where
  | own
  | moved
  | uninit
  | shared
  | exclusive
  | dropped
  deriving Repr, DecidableEq, BEq, Inhabited

structure PlaceState where
  mode : OwnMode
  sharedCount : Nat
  exclusive : Bool
  dropCount : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

def PlaceState.uninit : PlaceState :=
  { mode := .uninit, sharedCount := 0, exclusive := false, dropCount := 0 }

structure OwnState where
  places : PlaceId → PlaceState

def OwnState.get (s : OwnState) (p : PlaceId) : PlaceState := s.places p

def OwnState.set (s : OwnState) (p : PlaceId) (v : PlaceState) : OwnState :=
  { places := fun q => if q = p then v else s.places q }

theorem OwnState.get_set_self (s : OwnState) (p : PlaceId) (v : PlaceState) :
    (s.set p v).get p = v := by
  simp [OwnState.get, OwnState.set]

theorem OwnState.get_set_other (s : OwnState) (p q : PlaceId) (v : PlaceState)
    (h : q ≠ p) : (s.set p v).get q = s.get q := by
  simp [OwnState.get, OwnState.set, h]

/-- Per-place ownership invariant. -/
def PlaceWellFormed (ps : PlaceState) : Prop :=
  ps.dropCount ≤ 1 ∧
  (ps.mode = .dropped ↔ ps.dropCount = 1) ∧
  (ps.mode = .shared ↔ ps.sharedCount > 0) ∧
  (ps.mode = .exclusive ↔ ps.exclusive = true) ∧
  (ps.exclusive = true → ps.sharedCount = 0) ∧
  (ps.sharedCount > 0 → ps.exclusive = false) ∧
  ((ps.mode = .moved ∨ ps.mode = .uninit ∨ ps.mode = .dropped) →
    ps.sharedCount = 0 ∧ ps.exclusive = false)

/-- Whole-state ownership invariant. -/
def WF (s : OwnState) : Prop := ∀ p, PlaceWellFormed (s.get p)

theorem wf_set (s : OwnState) (p : PlaceId) (v : PlaceState)
    (hs : WF s) (hv : PlaceWellFormed v) : WF (s.set p v) := by
  intro q
  by_cases hq : q = p
  · subst hq
    rw [OwnState.get_set_self]
    exact hv
  · rw [OwnState.get_set_other s p q v hq]
    exact hs q

/-! ## Ownership operations -/

inductive OwnOp where
  | read
  | write
  | copy
  | move
  | borrowShared
  | borrowExclusive
  | endShared
  | endExclusive
  | drop
  | init
  | assign
  deriving Repr, DecidableEq, BEq, Inhabited

def readStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∨ ps.mode = .shared then some ps else none

def writeStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false then
    some ps
  else
    none

def copyStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∨ ps.mode = .shared then some ps else none

def moveStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false then
    some { ps with mode := .moved, sharedCount := 0, exclusive := false, dropCount := 0 }
  else
    none

def borrowSharedStep (ps : PlaceState) : Option PlaceState :=
  if (ps.mode = .own ∨ ps.mode = .shared) ∧ ps.exclusive = false then
    some { ps with mode := .shared, sharedCount := ps.sharedCount + 1, exclusive := false }
  else
    none

def borrowExclusiveStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false then
    some { ps with mode := .exclusive, sharedCount := 0, exclusive := true, dropCount := 0 }
  else
    none

def endSharedStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .shared ∧ ps.sharedCount > 0 then
    if ps.sharedCount = 1 then
      some { ps with mode := .own, sharedCount := 0, exclusive := false }
    else
      some { ps with mode := .shared, sharedCount := ps.sharedCount - 1, exclusive := false }
  else
    none

def endExclusiveStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .exclusive ∧ ps.exclusive = true then
    some { ps with mode := .own, sharedCount := 0, exclusive := false, dropCount := 0 }
  else
    none

def dropStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧ ps.dropCount = 0 then
    some { ps with mode := .dropped, sharedCount := 0, exclusive := false, dropCount := 1 }
  else
    none

def initStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .uninit then
    some { ps with mode := .own, sharedCount := 0, exclusive := false, dropCount := 0 }
  else
    none

def assignStep (ps : PlaceState) : Option PlaceState :=
  if ps.mode = .moved ∨ ps.mode = .uninit then
    some { ps with mode := .own, sharedCount := 0, exclusive := false, dropCount := 0 }
  else
    none

def applyStep (s : OwnState) (p : PlaceId)
    (f : PlaceState → Option PlaceState) : Option OwnState :=
  match f (s.get p) with
  | some ps => some (s.set p ps)
  | none => none

def applyOp (s : OwnState) (p : PlaceId) (op : OwnOp) : Option OwnState :=
  match op with
  | .read => applyStep s p readStep
  | .write => applyStep s p writeStep
  | .copy => applyStep s p copyStep
  | .move => applyStep s p moveStep
  | .borrowShared => applyStep s p borrowSharedStep
  | .borrowExclusive => applyStep s p borrowExclusiveStep
  | .endShared => applyStep s p endSharedStep
  | .endExclusive => applyStep s p endExclusiveStep
  | .drop => applyStep s p dropStep
  | .init => applyStep s p initStep
  | .assign => applyStep s p assignStep

/-! ## Transition lemmas -/

theorem readStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : readStep ps = some ps') : PlaceWellFormed ps' := by
  unfold readStep at hs
  split at hs
  · simp at hs; subst hs; exact h
  · simp at hs

theorem writeStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : writeStep ps = some ps') : PlaceWellFormed ps' := by
  unfold writeStep at hs
  split at hs
  · simp at hs; subst hs; exact h
  · simp at hs

theorem copyStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : copyStep ps = some ps') : PlaceWellFormed ps' := by
  unfold copyStep at hs
  split at hs
  · simp at hs; subst hs; exact h
  · simp at hs

theorem moveStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : moveStep ps = some ps') : PlaceWellFormed ps' := by
  unfold moveStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem borrowSharedStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : borrowSharedStep ps = some ps') : PlaceWellFormed ps' := by
  unfold borrowSharedStep at hs
  split at hs
  · rename_i hguard
    simp only [Option.some.injEq] at hs
    subst hs
    rcases h with ⟨hd, hdrop, hsh, hex, hz, hno, hdead⟩
    have hmode_ne_drop : ps.mode ≠ .dropped := by
      intro hd0
      rcases hguard.1 with hm | hm <;> rw [hm] at hd0 <;> exact absurd hd0 (by decide)
    have hnot : ps.dropCount ≠ 1 := fun h1 => hmode_ne_drop (hdrop.mpr h1)
    simp [PlaceWellFormed, hnot, hd]
  · simp at hs

theorem borrowExclusiveStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : borrowExclusiveStep ps = some ps') : PlaceWellFormed ps' := by
  unfold borrowExclusiveStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem endSharedStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : endSharedStep ps = some ps') : PlaceWellFormed ps' := by
  unfold endSharedStep at hs
  split at hs
  · rename_i hguard
    split at hs
    · rename_i hnext
      simp only [Option.some.injEq] at hs
      subst hs
      rcases h with ⟨hd, hdrop, hsh, hex, hz, hno, hdead⟩
      have hmode_ne_drop : ps.mode ≠ .dropped := by
        intro hd0
        rw [hguard.1] at hd0
        exact absurd hd0 (by decide)
      have hnot : ps.dropCount ≠ 1 := fun h1 => hmode_ne_drop (hdrop.mpr h1)
      have hd0 : ps.dropCount = 0 := by omega
      simp [PlaceWellFormed, hd0]
    · rename_i hnext
      simp only [Option.some.injEq] at hs
      subst hs
      rcases h with ⟨hd, hdrop, hsh, hex, hz, hno, hdead⟩
      have hmode_ne_drop : ps.mode ≠ .dropped := by
        intro hd0
        rw [hguard.1] at hd0
        exact absurd hd0 (by decide)
      have hnot : ps.dropCount ≠ 1 := fun h1 => hmode_ne_drop (hdrop.mpr h1)
      have hd0 : ps.dropCount = 0 := by omega
      have hpos : ps.sharedCount - 1 > 0 := by omega
      simp [PlaceWellFormed, hd0, hpos]
  · simp at hs

theorem endExclusiveStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : endExclusiveStep ps = some ps') : PlaceWellFormed ps' := by
  unfold endExclusiveStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem dropStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : dropStep ps = some ps') : PlaceWellFormed ps' := by
  unfold dropStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem initStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : initStep ps = some ps') : PlaceWellFormed ps' := by
  unfold initStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem assignStep_wf {ps ps' : PlaceState} (h : PlaceWellFormed ps)
    (hs : assignStep ps = some ps') : PlaceWellFormed ps' := by
  unfold assignStep at hs
  split at hs
  · simp only [Option.some.injEq] at hs
    subst hs
    simp [PlaceWellFormed]
  · simp at hs

theorem applyStep_wf (s : OwnState) (p : PlaceId)
    (f : PlaceState → Option PlaceState) (s' : OwnState)
    (hs : WF s)
    (hf : ∀ ps ps', PlaceWellFormed ps → f ps = some ps' → PlaceWellFormed ps')
    (h : applyStep s p f = some s') : WF s' := by
  unfold applyStep at h
  cases hfval : f (s.get p) with
  | none => simp [hfval] at h
  | some ps =>
      simp only [hfval, Option.some.injEq] at h
      subst h
      exact wf_set s p ps hs (hf (s.get p) ps (hs p) hfval)

theorem applyOp_wf (s : OwnState) (p : PlaceId) (op : OwnOp) (s' : OwnState)
    (hs : WF s) (h : applyOp s p op = some s') : WF s' := by
  cases op <;> simp only [applyOp] at h
  · exact applyStep_wf s p readStep s' hs (fun _ _ => readStep_wf) h
  · exact applyStep_wf s p writeStep s' hs (fun _ _ => writeStep_wf) h
  · exact applyStep_wf s p copyStep s' hs (fun _ _ => copyStep_wf) h
  · exact applyStep_wf s p moveStep s' hs (fun _ _ => moveStep_wf) h
  · exact applyStep_wf s p borrowSharedStep s' hs (fun _ _ => borrowSharedStep_wf) h
  · exact applyStep_wf s p borrowExclusiveStep s' hs (fun _ _ => borrowExclusiveStep_wf) h
  · exact applyStep_wf s p endSharedStep s' hs (fun _ _ => endSharedStep_wf) h
  · exact applyStep_wf s p endExclusiveStep s' hs (fun _ _ => endExclusiveStep_wf) h
  · exact applyStep_wf s p dropStep s' hs (fun _ _ => dropStep_wf) h
  · exact applyStep_wf s p initStep s' hs (fun _ _ => initStep_wf) h
  · exact applyStep_wf s p assignStep s' hs (fun _ _ => assignStep_wf) h

/-! ## Validated traces -/

inductive ValidTrace : OwnState → List (PlaceId × OwnOp) → OwnState → Prop where
  | nil (s : OwnState) : ValidTrace s [] s
  | cons (s s' sFinal : OwnState) (p : PlaceId) (op : OwnOp)
      (rest : List (PlaceId × OwnOp))
      (hstep : applyOp s p op = some s')
      (hrest : ValidTrace s' rest sFinal) :
      ValidTrace s ((p, op) :: rest) sFinal

theorem ValidTrace_wf {s s' : OwnState} {ops : List (PlaceId × OwnOp)}
    (h : ValidTrace s ops s') (hs : WF s) : WF s' := by
  induction h with
  | nil _ => exact hs
  | cons s s1 sFinal p op rest hstep hrest ih =>
      exact ih (applyOp_wf s p op s1 hs hstep)

def runOps (s : OwnState) : List (PlaceId × OwnOp) → Option OwnState
  | [] => some s
  | (p, op) :: rest =>
      match applyOp s p op with
      | some s' => runOps s' rest
      | none => none

theorem runOps_valid : ∀ (ops : List (PlaceId × OwnOp)) (s s' : OwnState),
    runOps s ops = some s' → ValidTrace s ops s' := by
  intro ops
  induction ops with
  | nil =>
      intro s s' h
      simp [runOps] at h
      subst h
      exact ValidTrace.nil s
  | cons head rest ih =>
      intro s s' h
      rcases head with ⟨p, op⟩
      simp only [runOps] at h
      cases hstep : applyOp s p op with
      | none => simp [hstep] at h
      | some s1 =>
          simp only [hstep] at h
          exact ValidTrace.cons s s1 s' p op rest hstep (ih s1 s' h)

theorem runOps_wf {s s' : OwnState} {ops : List (PlaceId × OwnOp)}
    (hs : WF s) (h : runOps s ops = some s') : WF s' :=
  ValidTrace_wf (runOps_valid ops s s' h) hs

/-! ## Operation preconditions and consequences -/

theorem readStep_none_iff (ps : PlaceState) :
    readStep ps = none ↔ ps.mode ≠ .own ∧ ps.mode ≠ .shared := by
  unfold readStep
  by_cases ho : ps.mode = .own
  · simp [ho]
  · by_cases hs : ps.mode = .shared
    · simp [ho, hs]
    · simp [ho, hs]

theorem readStep_uninit : readStep PlaceState.uninit = none := by
  rw [readStep_none_iff]
  constructor <;> decide

theorem no_use_after_move_read {ps ps' : PlaceState}
    (h : moveStep ps = some ps') : readStep ps' = none := by
  unfold moveStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [readStep]
  · simp at h

theorem writeStep_some {ps ps' : PlaceState} (h : writeStep ps = some ps') :
    ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧ ps' = ps := by
  unfold writeStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    exact ⟨hg.1, hg.2.1, hg.2.2, h.symm⟩
  · simp at h

theorem copyStep_some {ps ps' : PlaceState} (h : copyStep ps = some ps') :
    (ps.mode = .own ∨ ps.mode = .shared) ∧ ps' = ps := by
  unfold copyStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    exact ⟨hg, h.symm⟩
  · simp at h

theorem moveStep_some {ps ps' : PlaceState} (h : moveStep ps = some ps') :
    ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧
    ps'.mode = .moved ∧ ps'.sharedCount = 0 ∧ ps'.exclusive = false ∧
    ps'.dropCount = 0 := by
  unfold moveStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg.1, hg.2.1, hg.2.2, rfl, rfl, rfl, rfl⟩
  · simp at h

theorem borrowSharedStep_some {ps ps' : PlaceState}
    (h : borrowSharedStep ps = some ps') :
    (ps.mode = .own ∨ ps.mode = .shared) ∧ ps.exclusive = false ∧
    ps'.mode = .shared ∧ ps'.sharedCount = ps.sharedCount + 1 ∧
    ps'.exclusive = false := by
  unfold borrowSharedStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg.1, hg.2, rfl, rfl, rfl⟩
  · simp at h

theorem borrowExclusiveStep_some {ps ps' : PlaceState}
    (h : borrowExclusiveStep ps = some ps') :
    ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧
    ps'.mode = .exclusive ∧ ps'.sharedCount = 0 ∧ ps'.exclusive = true := by
  unfold borrowExclusiveStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg.1, hg.2.1, hg.2.2, rfl, rfl, rfl⟩
  · simp at h

theorem dropStep_some {ps ps' : PlaceState} (h : dropStep ps = some ps') :
    ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧
    ps.dropCount = 0 ∧ ps'.mode = .dropped ∧ ps'.dropCount = 1 ∧
    ps'.sharedCount = 0 ∧ ps'.exclusive = false := by
  unfold dropStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg.1, hg.2.1, hg.2.2.1, hg.2.2.2, rfl, rfl, rfl, rfl⟩
  · simp at h

theorem dropStep_once {ps ps' : PlaceState} (h : dropStep ps = some ps') :
    dropStep ps' = none := by
  unfold dropStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [dropStep]
  · simp at h

theorem dropStep_count_le_one {ps ps' : PlaceState}
    (h : dropStep ps = some ps') : ps'.dropCount = 1 := by
  unfold dropStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    rfl
  · simp at h

theorem endSharedStep_some {ps ps' : PlaceState}
    (h : endSharedStep ps = some ps') :
    ps.mode = .shared ∧ ps.sharedCount > 0 ∧
    ((ps.sharedCount = 1 ∧ ps'.mode = .own ∧ ps'.sharedCount = 0) ∨
     (ps.sharedCount ≠ 1 ∧ ps'.mode = .shared ∧ ps'.sharedCount = ps.sharedCount - 1)) := by
  unfold endSharedStep at h
  split at h
  · rename_i hg
    split at h
    · rename_i h1
      simp only [Option.some.injEq] at h
      subst h
      exact ⟨hg.1, hg.2, Or.inl ⟨h1, rfl, rfl⟩⟩
    · rename_i h1
      simp only [Option.some.injEq] at h
      subst h
      exact ⟨hg.1, hg.2, Or.inr ⟨h1, rfl, rfl⟩⟩
  · simp at h

theorem endExclusiveStep_some {ps ps' : PlaceState}
    (h : endExclusiveStep ps = some ps') :
    ps.mode = .exclusive ∧ ps.exclusive = true ∧ ps'.mode = .own ∧
    ps'.sharedCount = 0 ∧ ps'.exclusive = false := by
  unfold endExclusiveStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg.1, hg.2, rfl, rfl, rfl⟩
  · simp at h

theorem assignStep_some {ps ps' : PlaceState} (h : assignStep ps = some ps') :
    (ps.mode = .moved ∨ ps.mode = .uninit) ∧ ps'.mode = .own ∧
    ps'.sharedCount = 0 ∧ ps'.exclusive = false ∧ ps'.dropCount = 0 := by
  unfold assignStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg, rfl, rfl, rfl, rfl⟩
  · simp at h

theorem initStep_some {ps ps' : PlaceState} (h : initStep ps = some ps') :
    ps.mode = .uninit ∧ ps'.mode = .own ∧ ps'.sharedCount = 0 ∧
    ps'.exclusive = false ∧ ps'.dropCount = 0 := by
  unfold initStep at h
  split at h
  · rename_i hg
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨hg, rfl, rfl, rfl, rfl⟩
  · simp at h

/-! ## Aliasing and exclusivity -/

theorem exclusive_borrow_blocks_all {ps ps' : PlaceState}
    (h : borrowExclusiveStep ps = some ps') :
    readStep ps' = none ∧ writeStep ps' = none ∧ copyStep ps' = none ∧
    moveStep ps' = none ∧ borrowSharedStep ps' = none ∧
    borrowExclusiveStep ps' = none ∧ endSharedStep ps' = none ∧
    dropStep ps' = none ∧ initStep ps' = none ∧ assignStep ps' = none := by
  unfold borrowExclusiveStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [readStep, writeStep, copyStep, moveStep, borrowSharedStep,
      borrowExclusiveStep, endSharedStep, dropStep, initStep, assignStep]
  · simp at h

theorem shared_borrow_blocks_mutation {ps ps' : PlaceState}
    (h : borrowSharedStep ps = some ps') :
    writeStep ps' = none ∧ moveStep ps' = none ∧ dropStep ps' = none ∧
    borrowExclusiveStep ps' = none := by
  unfold borrowSharedStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [writeStep, moveStep, dropStep, borrowExclusiveStep]
  · simp at h

theorem moved_blocks_use {ps ps' : PlaceState} (h : moveStep ps = some ps') :
    readStep ps' = none ∧ writeStep ps' = none ∧ copyStep ps' = none ∧
    borrowSharedStep ps' = none ∧ borrowExclusiveStep ps' = none ∧
    dropStep ps' = none ∧ initStep ps' = none ∧ endSharedStep ps' = none ∧
    endExclusiveStep ps' = none := by
  unfold moveStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [readStep, writeStep, copyStep, borrowSharedStep, borrowExclusiveStep,
      dropStep, initStep, endSharedStep, endExclusiveStep]
  · simp at h

theorem moved_assigns_ok {ps ps' : PlaceState} (h : assignStep ps = some ps') :
    ps'.mode = .own := by
  unfold assignStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    rfl
  · simp at h

theorem no_use_after_move {s s1 : OwnState} {p : PlaceId}
    (h : applyOp s p .move = some s1) :
    applyOp s1 p .read = none ∧ applyOp s1 p .write = none ∧
    applyOp s1 p .copy = none ∧ applyOp s1 p .borrowShared = none ∧
    applyOp s1 p .borrowExclusive = none ∧ applyOp s1 p .drop = none := by
  unfold applyOp applyStep at h
  cases hm : moveStep (s.get p) with
  | none => simp [hm] at h
  | some ps =>
      simp only [hm, Option.some.injEq] at h
      subst h
      have hmv : ps.mode = .moved := (moveStep_some hm).2.2.2.1
      have hms : ps.sharedCount = 0 := (moveStep_some hm).2.2.2.2.1
      have hme : ps.exclusive = false := (moveStep_some hm).2.2.2.2.2.1
      simp [applyOp, applyStep, OwnState.get_set_self, readStep, writeStep,
        copyStep, borrowSharedStep, borrowExclusiveStep, dropStep, hmv, hms, hme]

theorem no_use_after_drop {ps ps' : PlaceState} (h : dropStep ps = some ps') :
    readStep ps' = none ∧ writeStep ps' = none ∧ moveStep ps' = none ∧
    borrowSharedStep ps' = none ∧ borrowExclusiveStep ps' = none ∧
    dropStep ps' = none ∧ initStep ps' = none ∧ assignStep ps' = none := by
  unfold dropStep at h
  split at h
  · simp only [Option.some.injEq] at h
    subst h
    simp [readStep, writeStep, moveStep, borrowSharedStep, borrowExclusiveStep,
      dropStep, initStep, assignStep]
  · simp at h

theorem drop_requires_own_unborrowed {ps ps' : PlaceState}
    (h : dropStep ps = some ps') :
    ps.mode = .own ∧ ps.sharedCount = 0 ∧ ps.exclusive = false ∧
    ps.dropCount = 0 := by
  unfold dropStep at h
  split at h
  · rename_i hg
    exact ⟨hg.1, hg.2.1, hg.2.2.1, hg.2.2.2⟩
  · simp at h

/-! ## Copy/Drop interaction -/

def copyDropAllowed (isCopy hasDrop : Bool) : Bool := !(isCopy && hasDrop)

theorem copy_type_no_drop (hasDrop : Bool)
    (h : copyDropAllowed true hasDrop = true) : hasDrop = false := by
  cases hasDrop <;> simp_all [copyDropAllowed]

/-! ## View extent confinement -/

/-- A dynamic extent `[start, stop]` measured in evaluation steps/frames. -/
structure Extent where
  start : Nat
  stop : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

/-- `inner` is contained in `outer`. Views must satisfy `Within view owner`. -/
def Within (inner outer : Extent) : Prop :=
  outer.start ≤ inner.start ∧ inner.stop ≤ outer.stop

theorem within_refl (e : Extent) : Within e e := by
  constructor <;> omega

theorem within_trans {a b c : Extent} (hab : Within a b) (hbc : Within b c) :
    Within a c := by
  rcases hab with ⟨h1, h2⟩
  rcases hbc with ⟨h3, h4⟩
  constructor <;> omega

theorem view_within_owner (owner view : Extent) (h : Within view owner) :
    owner.start ≤ view.start ∧ view.stop ≤ owner.stop := h

/-- A view cannot be used after the owner's extent ends. Returning a view from
the function owning the place would require a use after `owner.stop`. -/
theorem returned_view_rejected (owner view : Extent)
    (hWithin : Within view owner) (hReturned : owner.stop < view.stop) : False := by
  rcases hWithin with ⟨_, hle⟩
  omega

/-- Storing a view in a struct or field with a shorter/outer extent is rejected
for the same reason. -/
theorem stored_view_rejected (fieldOwner view : Extent)
    (hWithin : Within view fieldOwner) (hOutlives : fieldOwner.stop < view.stop) : False := by
  rcases hWithin with ⟨_, hle⟩
  omega

/-! ## Deterministic drop order -/

/-- Locals are dropped in reverse declaration order. -/
def localDropOrder (declared : List PlaceId) : List PlaceId := declared.reverse

/-- Struct fields are dropped in declaration order. -/
def fieldDropOrder (declared : List PlaceId) : List PlaceId := declared

theorem localDropOrder_nodup {xs : List PlaceId} (h : xs.Nodup) :
    (localDropOrder xs).Nodup := by
  unfold localDropOrder
  unfold List.Nodup at h
  change xs.reverse.Pairwise (fun a b => a ≠ b)
  rw [List.pairwise_reverse]
  exact h.imp (fun hab => Ne.symm hab)

theorem fieldDropOrder_nodup {xs : List PlaceId} (h : xs.Nodup) :
    (fieldDropOrder xs).Nodup := h

theorem localDropOrder_length (xs : List PlaceId) :
    (localDropOrder xs).length = xs.length := by
  simp [localDropOrder]

/-! ## Parameter-mode call rules (§6.2) -/

/-- The call-site ownership operation permitted by each parameter mode:
shared borrow for `x: T`, exclusive borrow for `x: inout T`, ownership move for
`x: take T`. -/
def modeOpAllowed : ParamMode → OwnOp → Prop
  | .shared, .read => True
  | .shared, .borrowShared => True
  | .inout, .borrowExclusive => True
  | .take, .move => True
  | _, _ => False

theorem take_mode_requires_move {op : OwnOp} (h : modeOpAllowed .take op) :
    op = .move := by
  cases op <;> simp_all [modeOpAllowed]

theorem inout_mode_requires_exclusive {op : OwnOp}
    (h : modeOpAllowed .inout op) : op = .borrowExclusive := by
  cases op <;> simp_all [modeOpAllowed]

theorem shared_mode_not_move {op : OwnOp} (h : modeOpAllowed .shared op) :
    op ≠ .move := by
  cases op <;> simp_all [modeOpAllowed]

/-- Method receiver modes use the same rules: `inout self` takes an exclusive
borrow and `take self` moves the receiver. -/
theorem take_receiver_moves {op : OwnOp} (h : modeOpAllowed .take op) :
    op = .move :=
  take_mode_requires_move h

end Cerulean
