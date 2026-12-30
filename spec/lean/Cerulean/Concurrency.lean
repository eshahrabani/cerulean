import Cerulean.Syntax

/-!
# Concurrency, structured tasks, and data-race freedom (§6.7)

Models `Send`/`Sync` auto traits, closure capture checks, task access
conflicts, structured scope join, cancellation/panic conversion, detach
trust, foreign-thread trust, and the `await` borrow restriction. Proves:

* `rc_not_send`, `rc_not_sync`, `cell_not_sync`, `arc_sync_requires_send_sync`;
* `capture_checked_implies_send_or_sync`;
* `spawnTask_noRaces` / `noRaces_append` — a capture-checked task spawn
  preserves data-race freedom;
* `closeScope_requires_finished` and `closed_scope_no_running_task` — a scope
  returns only after all tasks finish, so borrowed state cannot outlive the
  scope;
* `safe_detach_disallowed` — safe code cannot detach a task;
* `await_rejects_live_borrow`;
* `panic_becomes_task_error` — task panics surface as `TaskError.Panic`;
* `sandbox_forbids_foreign_threads`.
-/

namespace Cerulean

inductive CType where
  | unit | bool | int | f32 | f64 | text | bytes
  | rawPtr (isMut : Bool)
  | rc (t : CType)
  | arc (t : CType)
  | mutex (t : CType)
  | rwlock (t : CType)
  | chan (t : CType)
  | cell (t : CType)
  | list (t : CType)
  | tuple (ts : List CType)
  | cap
  deriving Repr

def isSend : CType → Bool
  | .unit => true | .bool => true | .int => true | .f32 => true
  | .f64 => true | .text => true | .bytes => true | .cap => true
  | .rawPtr _ => false
  | .rc _ => false
  | .arc t => isSend t
  | .mutex t => isSend t
  | .rwlock t => isSend t
  | .chan t => isSend t
  | .cell t => isSend t
  | .list t => isSend t
  | .tuple ts => ts.all isSend

def isSync : CType → Bool
  | .unit => true | .bool => true | .int => true | .f32 => true
  | .f64 => true | .text => true | .bytes => true | .cap => true
  | .rawPtr _ => false
  | .rc _ => false
  | .arc t => isSend t && isSync t
  | .mutex t => isSend t
  | .rwlock t => isSend t && isSync t
  | .chan t => isSend t
  | .cell _ => false
  | .list t => isSend t && isSync t
  | .tuple ts => ts.all (fun t => isSend t && isSync t)

theorem rc_not_send : isSend (.rc .unit) = false := by simp [isSend]
theorem rc_not_sync : isSync (.rc .unit) = false := by simp [isSync]
theorem cell_not_sync : isSync (.cell .unit) = false := by simp [isSync]
theorem rawPtr_not_send : isSend (.rawPtr true) = false := by simp [isSend]

theorem arc_sync_requires_send_sync {t : CType}
    (h : isSync (.arc t) = true) : isSend t = true ∧ isSync t = true := by
  simp only [isSync, Bool.and_eq_true] at h
  exact h

theorem primitive_send_sync : isSend .int = true ∧ isSync .int = true := by
  constructor <;> simp [isSend, isSync]

inductive CaptureKind where
  | byValue
  | sharedBorrow
  deriving Repr, DecidableEq, BEq, Inhabited

structure Capture where
  kind : CaptureKind
  ty : CType
  deriving Repr

def captureAllowed (c : Capture) : Bool :=
  match c.kind with
  | .byValue => isSend c.ty
  | .sharedBorrow => isSync c.ty

theorem capture_checked_implies_send_or_sync {c : Capture}
    (h : captureAllowed c = true) :
    (c.kind = .byValue ∧ isSend c.ty = true) ∨
      (c.kind = .sharedBorrow ∧ isSync c.ty = true) := by
  rcases c with ⟨kind, ty⟩
  cases kind with
  | byValue =>
      simp [captureAllowed] at h
      exact Or.inl ⟨rfl, h⟩
  | sharedBorrow =>
      simp [captureAllowed] at h
      exact Or.inr ⟨rfl, h⟩

/-! ## Access conflict and data-race freedom -/

inductive AccessKind where
  | read
  | write
  deriving Repr, DecidableEq, BEq, Inhabited

structure Access where
  place : Nat
  kind : AccessKind
  taskId : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

def Conflict (a b : Access) : Prop :=
  a.taskId ≠ b.taskId ∧ a.place = b.place ∧
    (a.kind = .write ∨ b.kind = .write)

def conflictBool (a b : Access) : Bool :=
  decide (a.taskId ≠ b.taskId) && decide (a.place = b.place) &&
    (decide (a.kind = .write) || decide (b.kind = .write))

theorem conflictBool_iff (a b : Access) :
    conflictBool a b = true ↔ Conflict a b := by
  unfold conflictBool Conflict
  simp only [Bool.and_eq_true, Bool.or_eq_true, decide_eq_true_eq]
  constructor
  · intro h
    rcases h with ⟨⟨hneq, hplace⟩, hwrite⟩
    exact ⟨hneq, hplace, hwrite⟩
  · intro h
    rcases h with ⟨hneq, hplace, hwrite⟩
    exact ⟨⟨hneq, hplace⟩, hwrite⟩

theorem Conflict.symm {a b : Access} (h : Conflict a b) : Conflict b a := by
  rcases h with ⟨hneq, hplace, hwrite⟩
  refine ⟨Ne.symm hneq, hplace.symm, ?_⟩
  rcases hwrite with h | h
  · exact Or.inr h
  · exact Or.inl h

def NoRaces (acs : List Access) : Prop :=
  ∀ a ∈ acs, ∀ b ∈ acs, ¬ Conflict a b

def noConflicts (new existing : List Access) : Bool :=
  new.all (fun a => existing.all (fun b => !conflictBool a b))

theorem all_true_imp' {α : Type} {p : α → Bool} {xs : List α}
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

theorem noConflicts_true_imp {new existing : List Access}
    (h : noConflicts new existing = true) :
    ∀ a ∈ new, ∀ b ∈ existing, ¬ Conflict a b := by
  intro a ha b hb hc
  have h1 : (existing.all (fun b => !conflictBool a b)) = true :=
    all_true_imp' h ha
  have h2 : (!conflictBool a b) = true := all_true_imp' h1 hb
  have h3 : conflictBool a b = true := (conflictBool_iff a b).2 hc
  rw [h3] at h2
  exact Bool.noConfusion h2

theorem noRaces_append {xs ys : List Access}
    (hx : NoRaces xs) (hy : NoRaces ys)
    (hxy : ∀ a ∈ xs, ∀ b ∈ ys, ¬ Conflict a b) :
    NoRaces (xs ++ ys) := by
  intro a ha b hb hconf
  simp only [List.mem_append] at ha hb
  rcases ha with ha | ha
  · rcases hb with hb | hb
    · exact hx a ha b hb hconf
    · exact hxy a ha b hb hconf
  · rcases hb with hb | hb
    · exact hxy b hb a ha (Conflict.symm hconf)
    · exact hy a ha b hb hconf

def spawnTask (new existing : List Access) : Option (List Access) :=
  if noConflicts new existing then some (new ++ existing) else none

theorem spawnTask_noRaces {new existing out : List Access}
    (hnew : NoRaces new) (hexisting : NoRaces existing)
    (hspawn : spawnTask new existing = some out) : NoRaces out := by
  unfold spawnTask at hspawn
  split at hspawn
  · rename_i hok
    simp only [Option.some.injEq] at hspawn
    subst hspawn
    exact noRaces_append hnew hexisting (noConflicts_true_imp hok)
  · simp at hspawn

theorem spawnTask_rejects_conflict {new existing : List Access} {a b : Access}
    (ha : a ∈ new) (hb : b ∈ existing) (hc : Conflict a b) :
    spawnTask new existing = none := by
  unfold spawnTask
  have hcf : conflictBool a b = true := (conflictBool_iff a b).2 hc
  have hnot : noConflicts new existing = false := by
    unfold noConflicts
    cases hval : new.all (fun a => existing.all (fun b => !conflictBool a b))
    · rfl
    · exfalso
      have h1 : (existing.all (fun b => !conflictBool a b)) = true :=
        all_true_imp' hval ha
      have h2 : (!conflictBool a b) = true := all_true_imp' h1 hb
      rw [hcf] at h2
      exact Bool.noConfusion h2
  simp [hnot]

/-! ## Task states and structured scopes -/

inductive TaskStatus where
  | spawned
  | running
  | joined
  | cancelled
  | panicked
  deriving Repr, DecidableEq, BEq, Inhabited

def taskFinished : TaskStatus → Bool
  | .joined => true
  | .cancelled => true
  | .panicked => true
  | _ => false

structure Task where
  id : Nat
  status : TaskStatus
  borrowScope : Option Nat
  deriving Repr, DecidableEq, BEq, Inhabited

def allTasksFinished (ts : List Task) : Bool :=
  ts.all (fun t => taskFinished t.status)

structure ScopeState where
  scopeId : Nat
  tasks : List Task
  closed : Bool
  deriving Repr

def closeScope (s : ScopeState) : Option ScopeState :=
  if allTasksFinished s.tasks then some { s with closed := true } else none

theorem closeScope_requires_finished {s s' : ScopeState}
    (h : closeScope s = some s') : s'.closed = true ∧ allTasksFinished s'.tasks = true := by
  unfold closeScope at h
  split at h
  · rename_i hall
    simp only [Option.some.injEq] at h
    subst h
    exact ⟨rfl, hall⟩
  · simp at h

theorem closeScope_running_rejected {s s' : ScopeState} {t : Task}
    (hclose : closeScope s = some s') (ht : t ∈ s'.tasks)
    (hrun : t.status = .running) : False := by
  have h1 := (closeScope_requires_finished hclose).2
  simp only [allTasksFinished] at h1
  have h2 : taskFinished t.status = true := all_true_imp' h1 ht
  rw [hrun] at h2
  exact Bool.noConfusion h2

theorem closed_scope_no_running_task {s s' : ScopeState} {t : Task}
    (hclose : closeScope s = some s') (ht : t ∈ s'.tasks)
    (hrun : t.status = .running) : False :=
  closeScope_running_rejected hclose ht hrun

/-- A task borrowing from scope `sc` cannot remain running once that scope is
closed; therefore its borrow cannot outlive the scope. -/
theorem closed_scope_no_live_borrow {s s' : ScopeState} {t : Task}
    (hclose : closeScope s = some s') (ht : t ∈ s'.tasks)
    (hborrow : t.borrowScope = some s.scopeId)
    (hstatus : t.status = .spawned ∨ t.status = .running) : False := by
  rcases hstatus with hs | hs
  · have h1 := (closeScope_requires_finished hclose).2
    simp only [allTasksFinished] at h1
    have h2 : taskFinished t.status = true := all_true_imp' h1 ht
    rw [hs] at h2
    exact Bool.noConfusion h2
  · exact closed_scope_no_running_task hclose ht hs

/-- Safe code cannot detach a task; detach requires the unsafe trust boundary. -/
def detachAllowed (trust : Bool) : Bool :=
  trust

theorem safe_detach_disallowed : detachAllowed false = false := rfl

/-- Await may not cross a live borrow (`v0.1`). -/
def awaitAllowed (liveBorrow : Bool) : Bool := !liveBorrow

theorem await_rejects_live_borrow : awaitAllowed true = false := rfl

/-- Cancellation is cooperative; sibling scopes cancel on error. -/
def taskStatusAfterCancel (t : Task) : TaskStatus :=
  match t.status with
  | .running => .cancelled
  | .joined => .joined
  | .panicked => .panicked
  | other => other

theorem cancel_running_is_cancelled (t : Task) (h : t.status = .running) :
    taskStatusAfterCancel t = .cancelled := by
  simp [taskStatusAfterCancel, h]

/-- A panic in a task becomes `TaskError.Panic` at `join`, never undefined
behavior. -/
inductive TaskJoinResult where
  | ok (value : Nat)
  | taskErrorPanic
  | taskErrorCancelled
  deriving Repr

def joinOutcome (panicked : Bool) : TaskJoinResult :=
  if panicked then .taskErrorPanic else .ok 0

theorem panic_becomes_task_error : joinOutcome true = .taskErrorPanic := rfl

/-- Sandboxed foreign modules may not create foreign threads; only
`trust = "native"` permits them (§6.7.2, §10.10). -/
def foreignThreadAllowed (trust : TrustMode) : Bool :=
  match trust with
  | .native => true
  | .sandbox => false

theorem sandbox_forbids_foreign_threads : foreignThreadAllowed .sandbox = false := rfl
theorem native_allows_foreign_threads : foreignThreadAllowed .native = true := rfl

end Cerulean
