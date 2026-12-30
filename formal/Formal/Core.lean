import Formal.Basic

namespace Cerulean

/-- Permission of a local binding. -/
inductive Perm where
  | owned
  | shared
  | exclusive
  deriving DecidableEq, Repr

/-- Ownership mode of a place. -/
inductive Mode where
  | own
  | moved
  | uninit
  | dropped
  deriving DecidableEq, Repr

/-- Static information about one local binding. -/
structure LocalInfo where
  ty : Ty
  perm : Perm
  mode : Mode
  mutable : Bool
  sharedBorrows : Nat
  exclusiveBorrowed : Bool
  deriving Repr

abbrev Ctx := List (Name × LocalInfo)

/-- Insert a fresh name at the front. -/
def insertName {α : Type} (l : List (Name × α)) (n : Name) (v : α) : List (Name × α) :=
  (n, v) :: l

/-- Remove a name. -/
def removeName {α : Type} : List (Name × α) → Name → List (Name × α)
  | [], _ => []
  | (m, v) :: rest, n =>
      if m = n then removeName rest n else (m, v) :: removeName rest n

/-- Replace the value stored for a name, if present. -/
def updateName {α : Type} : List (Name × α) → Name → (α → α) → List (Name × α)
  | [], _, _ => []
  | (m, v) :: rest, n, f =>
      if m = n then (m, f v) :: rest else (m, v) :: updateName rest n f

/-- All names in a list are distinct. -/
def namesUnique {α : Type} : List (Name × α) → Bool
  | [] => true
  | (n, _) :: rest =>
      rest.all (fun e => decide (e.1 ≠ n)) && namesUnique rest

theorem lookupName_insert_same {α} (l : List (Name × α)) (n : Name) (v : α) :
    lookupName (insertName l n v) n = some v := by
  simp [lookupName, insertName]

theorem lookupName_insert_ne {α} (l : List (Name × α)) (n m : Name) (v : α)
    (h : m ≠ n) : lookupName (insertName l n v) m = lookupName l m := by
  have hnm : n ≠ m := fun h' => h h'.symm
  simp [lookupName, insertName, hnm]

theorem lookupName_remove_same {α} (l : List (Name × α)) (n : Name) :
    lookupName (removeName l n) n = none := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      by_cases h : m = n
      · subst h
        simp [removeName, lookupName, ih]
      · simp [removeName, lookupName, h, ih]

theorem lookupName_remove_ne {α} (l : List (Name × α)) (n m : Name) (h : m ≠ n) :
    lookupName (removeName l n) m = lookupName l m := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨k, v⟩
      by_cases hkn : k = n
      · have hnm : ¬ n = m := fun h' => h h'.symm
        rw [hkn]
        simp [removeName, lookupName, hnm, ih]
      · by_cases hkm : k = m
        · subst hkm
          simp [removeName, lookupName, hkn]
        · simp [removeName, lookupName, hkn, hkm, ih]

theorem lookupName_update_same {α} (l : List (Name × α)) (n : Name) (f : α → α) (v : α)
    (h : lookupName l n = some v) :
    lookupName (updateName l n f) n = some (f v) := by
  induction l with
  | nil => simp [lookupName] at h
  | cons e rest ih =>
      rcases e with ⟨m, w⟩
      by_cases hmn : m = n
      · subst hmn
        have hw : w = v := by simpa [lookupName] using h
        subst hw
        simp [updateName, lookupName]
      · have hrest : lookupName rest n = some v := by
          simpa [lookupName, hmn] using h
        simp [updateName, lookupName, hmn, ih hrest]

theorem lookupName_update_ne {α} (l : List (Name × α)) (n m : Name) (f : α → α)
    (h : m ≠ n) :
    lookupName (updateName l n f) m = lookupName l m := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨k, w⟩
      by_cases hkn : k = n
      · have hnm : ¬ n = m := fun h' => h h'.symm
        rw [hkn]
        simp [updateName, lookupName, hnm]
      · by_cases hkm : k = m
        · subst hkm
          simp [updateName, lookupName, hkn]
        · simp [updateName, lookupName, hkn, hkm, ih]

theorem namesUnique_cons {α} (n : Name) (v : α) (rest : List (Name × α)) :
    namesUnique ((n, v) :: rest) = true ↔
      rest.all (fun e => decide (e.1 ≠ n)) = true ∧ namesUnique rest = true := by
  simp [namesUnique, Bool.and_eq_true]

/-- Structural boolean equality for CoreSafe types with explicit fuel. -/
def listPairBeq {α β : Type} (eq : α → β → Bool) : List α → List β → Bool
  | [], [] => true
  | a :: as, b :: bs => eq a b && listPairBeq eq as bs
  | _, _ => false

def tyBeqF : Nat → Ty → Ty → Bool
  | 0, _, _ => false
  | _n + 1, .unit, .unit => true
  | _n + 1, .bool, .bool => true
  | _n + 1, .int w1, .int w2 => w1 == w2
  | _n + 1, .f32, .f32 => true
  | _n + 1, .f64, .f64 => true
  | _n + 1, .text, .text => true
  | _n + 1, .caps, .caps => true
  | _n + 1, .cap c1, .cap c2 => c1 == c2
  | n + 1, .prod fs, .prod gs =>
      listPairBeq (fun f g => f.1 == g.1 && tyBeqF n f.2 g.2) fs gs
  | n + 1, .sum vs, .sum ws =>
      listPairBeq (fun v w => v.1 == w.1 && listPairBeq (tyBeqF n) v.2 w.2) vs ws
  | n + 1, .option t1, .option t2 => tyBeqF n t1 t2
  | n + 1, .result t1 e1, .result t2 e2 => tyBeqF n t1 t2 && tyBeqF n e1 e2
  | n + 1, .view t1, .view t2 => tyBeqF n t1 t2
  | _, _, _ => false
termination_by n => n

/-- Capability authority map: a scope (list of authority atoms) per capability kind. -/
abbrev CapScope := List (CapType × List Name)

def lookupCap : CapScope → CapType → Option (List Name)
  | [], _ => none
  | (k, s) :: rest, c => if k = c then some s else lookupCap rest c

def CapScope.scopeOf (a : CapScope) (c : CapType) : List Name :=
  match lookupCap a c with
  | some s => s
  | none => []

def CapScope.BoundedBy (sub sup : CapScope) : Prop :=
  ∀ c x, x ∈ sub.scopeOf c → x ∈ sup.scopeOf c

theorem CapScope.BoundedBy.refl (a : CapScope) : a.BoundedBy a := by
  intro c x h; exact h

theorem CapScope.BoundedBy.trans {a b c : CapScope} (h1 : a.BoundedBy b)
    (h2 : b.BoundedBy c) : a.BoundedBy c := by
  intro k x hx
  exact h2 k x (h1 k x hx)

/-- Runtime typed values. Types are recorded so that runtime checks and the
soundness invariant can refer to them directly. -/
inductive TVal where
  | unit
  | bool (b : Bool)
  | int (w : IntWidth) (v : Int)
  | f32 (bits : Nat)
  | f64 (bits : Nat)
  | text (s : String)
  | caps (authority : CapScope)
  | cap (kind : CapType) (scope : List Name)
  | prod (ty : Ty) (fields : List (Name × TVal))
  | variant (ty : Ty) (tag : Name) (args : List TVal)
  deriving Repr

def TVal.ty : TVal → Ty
  | .unit => .unit
  | .bool _ => .bool
  | .int w _ => .int w
  | .f32 _ => .f32
  | .f64 _ => .f64
  | .text _ => .text
  | .caps _ => .caps
  | .cap c _ => .cap c
  | .prod t _ => t
  | .variant t _ _ => t

/-- Pointwise type agreement between runtime values and a list of types. -/
inductive TVal.TypesMatch : List TVal → List Ty → Prop
  | nil : TVal.TypesMatch [] []
  | cons {a as t ts} : a.ty = t → TVal.TypesMatch as ts →
      TVal.TypesMatch (a :: as) (t :: ts)

/-- Structural well-formedness of runtime values. -/
inductive TVal.WellFormed : TVal → Prop
  | unit : TVal.unit.WellFormed
  | bool (b) : (TVal.bool b).WellFormed
  | int (w v) : (TVal.int w v).WellFormed
  | f32 (bits) : (TVal.f32 bits).WellFormed
  | f64 (bits) : (TVal.f64 bits).WellFormed
  | text (s) : (TVal.text s).WellFormed
  | caps (a) : (TVal.caps a).WellFormed
  | cap (c s) : (TVal.cap c s).WellFormed
  | prod {ty fs} : ty = Ty.prod (fs.map (fun f => (f.1, f.2.ty))) →
      (∀ f, f ∈ fs → f.2.WellFormed) → (TVal.prod ty fs).WellFormed
  | variantOptionNone {t} :
      (TVal.variant (Ty.option t) "None" []).WellFormed
  | variantOptionSome {t a} : a.WellFormed → a.ty = t →
      (TVal.variant (Ty.option t) "Some" [a]).WellFormed
  | variantResultOk {t e a} : a.WellFormed → a.ty = t →
      (TVal.variant (Ty.result t e) "Ok" [a]).WellFormed
  | variantResultErr {t e a} : a.WellFormed → a.ty = e →
      (TVal.variant (Ty.result t e) "Err" [a]).WellFormed
  | variantSum {vs tag args pl} :
      lookupName vs tag = some pl → TVal.TypesMatch args pl →
      (∀ a, a ∈ args → a.WellFormed) →
      (TVal.variant (Ty.sum vs) tag args).WellFormed

/-- Type of a field path relative to a type. -/
def Ty.pathType : Ty → List Name → Option Ty
  | t, [] => some t
  | t, n :: ns =>
      match t with
      | .prod fs =>
          match Ty.prodField? fs n with
          | some t' => Ty.pathType t' ns
          | none => none
      | _ => none

/-- Field lookup in a runtime product value. -/
def TVal.field? : TVal → Name → Option TVal
  | .prod _ fs, n => lookupName fs n
  | _, _ => none

def TVal.getPath : TVal → List Name → Option TVal
  | v, [] => some v
  | v, n :: ns =>
      match v.field? n with
      | some w => w.getPath ns
      | none => none

/-- Capability authority confinement predicate for runtime values. -/
inductive TVal.CapBounded (init : CapScope) : TVal → Prop
  | unit : TVal.unit.CapBounded init
  | bool (b) : (TVal.bool b).CapBounded init
  | int (w v) : (TVal.int w v).CapBounded init
  | f32 (bits) : (TVal.f32 bits).CapBounded init
  | f64 (bits) : (TVal.f64 bits).CapBounded init
  | text (s) : (TVal.text s).CapBounded init
  | caps (a) : a.BoundedBy init → (TVal.caps a).CapBounded init
  | cap (k scope) : (∀ x, x ∈ scope → x ∈ init.scopeOf k) →
      (TVal.cap k scope).CapBounded init
  | prod {ty fs} : (∀ f, f ∈ fs → f.2.CapBounded init) →
      (TVal.prod ty fs).CapBounded init
  | variant {ty tag args} : (∀ a, a ∈ args → a.CapBounded init) →
      (TVal.variant ty tag args).CapBounded init

/-- Runtime binding for one local name: static ownership information plus the
owned value, if the mode is `own` (views hold call-scoped copies). -/
structure Binding where
  info : LocalInfo
  value : Option TVal
  deriving Repr

structure Frame where
  func : Name
  bindings : List (Name × Binding)
  deriving Repr

/-- Whole-machine state. -/
structure State where
  frames : List Frame
  unsafeEvents : List Name
  capLog : List (CapType × Name × List Name)
  deriving Repr

def Frame.lookup (fr : Frame) (n : Name) : Option Binding :=
  lookupName fr.bindings n

def Frame.insert (fr : Frame) (n : Name) (b : Binding) : Frame :=
  { fr with bindings := insertName fr.bindings n b }

def Frame.update (fr : Frame) (n : Name) (f : Binding → Binding) : Frame :=
  { fr with bindings := updateName fr.bindings n f }

def Frame.remove (fr : Frame) (n : Name) : Frame :=
  { fr with bindings := removeName fr.bindings n }

/-- Head-frame binding lookup. -/
def State.lookupBinding (st : State) (n : Name) : Option Binding :=
  match st.frames with
  | [] => none
  | fr :: _ => fr.lookup n

/-- Update the head frame. -/
def State.updateHead (st : State) (f : Frame → Frame) : State :=
  match st.frames with
  | [] => st
  | fr :: rest => { st with frames := f fr :: rest }

end Cerulean
