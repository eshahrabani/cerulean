import Cerulean.Syntax

/-!
# Effects, resource analyses, and ambient exceptions (§7.4, §8.6)

Formalizes effect sets and annotations (`@pure`, `@no_alloc`, `@no_panic`),
the call-graph effect analysis, and the ambient exceptions list. Proves:

* `pure_subset_empty` and `pure_field_false` — `@pure` functions have no
  allocation, panic, I/O, capability, unsafe, or mutable-global effects;
* `noAlloc_forbids_alloc` and `noPanic_forbids_panic`;
* `traceEffects_subset` — every dynamic trace of annotated/reachable calls has
  effects contained in the declared bound;
* `pure_no_cap`, `pure_no_unsafe`, `pure_no_io`;
* `ambient_no_capability` — the ambient exceptions (stdout/stderr, alloc, panic)
  do not include capabilities, unsafe, or mutable globals.
-/

namespace Cerulean

inductive EffectField where
  | alloc
  | panic
  | io
  | cap
  | unsafeOp
  | mutableGlobal
  deriving Repr, DecidableEq, BEq, Inhabited

structure EffectSet where
  alloc : Bool
  panic : Bool
  io : Bool
  cap : Bool
  unsafeOp : Bool
  mutableGlobal : Bool
  deriving Repr, DecidableEq, BEq, Inhabited

def EffectSet.empty : EffectSet :=
  { alloc := false, panic := false, io := false, cap := false,
    unsafeOp := false, mutableGlobal := false }

def EffectSet.get (e : EffectSet) : EffectField → Bool
  | .alloc => e.alloc
  | .panic => e.panic
  | .io => e.io
  | .cap => e.cap
  | .unsafeOp => e.unsafeOp
  | .mutableGlobal => e.mutableGlobal

def EffectSet.union (a b : EffectSet) : EffectSet :=
  { alloc := a.alloc || b.alloc
    panic := a.panic || b.panic
    io := a.io || b.io
    cap := a.cap || b.cap
    unsafeOp := a.unsafeOp || b.unsafeOp
    mutableGlobal := a.mutableGlobal || b.mutableGlobal }

/-- `a` is contained in `b`: every effect of `a` is permitted by `b`. -/
def EffectSet.subset (a b : EffectSet) : Prop :=
  ∀ f, a.get f = true → b.get f = true

theorem subset_refl (a : EffectSet) : EffectSet.subset a a := by
  intro f hf
  exact hf

theorem subset_trans {a b c : EffectSet} (hab : EffectSet.subset a b)
    (hbc : EffectSet.subset b c) : EffectSet.subset a c := by
  intro f hf
  exact hbc f (hab f hf)

theorem subset_empty (a : EffectSet) : EffectSet.subset EffectSet.empty a := by
  intro f hf
  cases f <;> simp [EffectSet.get, EffectSet.empty] at hf

theorem union_get (a b : EffectSet) (f : EffectField) :
    (EffectSet.union a b).get f = (a.get f || b.get f) := by
  cases f <;> rfl

theorem union_subset {a b c : EffectSet} (ha : EffectSet.subset a c)
    (hb : EffectSet.subset b c) : EffectSet.subset (EffectSet.union a b) c := by
  intro f hf
  rw [union_get] at hf
  simp only [Bool.or_eq_true] at hf
  rcases hf with h | h
  · exact ha f h
  · exact hb f h

theorem subset_union_left (a b : EffectSet) :
    EffectSet.subset a (EffectSet.union a b) := by
  intro f hf
  rw [union_get]
  simp [hf]

theorem subset_union_right (a b : EffectSet) :
    EffectSet.subset b (EffectSet.union a b) := by
  intro f hf
  rw [union_get]
  simp [hf]

/-! ## Annotations and their effect bounds -/

inductive EffectAnnotation where
  | pure
  | noAlloc
  | noPanic
  deriving Repr, DecidableEq, BEq, Inhabited

def allowedBound : EffectAnnotation → EffectSet
  | .pure => EffectSet.empty
  | .noAlloc =>
      { alloc := false, panic := true, io := true, cap := true,
        unsafeOp := true, mutableGlobal := true }
  | .noPanic =>
      { alloc := true, panic := false, io := true, cap := true,
        unsafeOp := true, mutableGlobal := true }

theorem empty_get_false (f : EffectField) : EffectSet.empty.get f = false := by
  cases f <;> rfl

theorem pure_field_false {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) (f : EffectField) :
    e.get f = false := by
  cases hb : e.get f with
  | false => rfl
  | true =>
      have htrue := h f hb
      have hbound : (allowedBound .pure).get f = false := empty_get_false f
      rw [hbound] at htrue
      exact Bool.noConfusion htrue

theorem pure_subset_empty_eq {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e = EffectSet.empty := by
  cases e with
  | mk alloc panic io cap unsafeOp mutableGlobal =>
      have ha := pure_field_false h .alloc
      have hp := pure_field_false h .panic
      have hi := pure_field_false h .io
      have hc := pure_field_false h .cap
      have hu := pure_field_false h .unsafeOp
      have hm := pure_field_false h .mutableGlobal
      simp [EffectSet.get] at ha hp hi hc hu hm
      simp [EffectSet.empty, ha, hp, hi, hc, hu, hm]

theorem bound_forbids {a : EffectAnnotation} {f : EffectField}
    (hbound : (allowedBound a).get f = false) {e : EffectSet}
    (h : EffectSet.subset e (allowedBound a)) : e.get f = false := by
  cases hb : e.get f with
  | false => rfl
  | true =>
      have htrue := h f hb
      rw [hbound] at htrue
      exact Bool.noConfusion htrue

theorem noAlloc_bound_alloc : (allowedBound .noAlloc).get .alloc = false := rfl

theorem noPanic_bound_panic : (allowedBound .noPanic).get .panic = false := rfl

theorem noAlloc_forbids_alloc {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .noAlloc)) : e.alloc = false := by
  have := bound_forbids noAlloc_bound_alloc h
  simpa [EffectSet.get] using this

theorem noPanic_forbids_panic {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .noPanic)) : e.panic = false := by
  have := bound_forbids noPanic_bound_panic h
  simpa [EffectSet.get] using this

theorem pure_no_alloc {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.alloc = false := by
  simpa [EffectSet.get] using pure_field_false h .alloc

theorem pure_no_panic {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.panic = false := by
  simpa [EffectSet.get] using pure_field_false h .panic

theorem pure_no_io {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.io = false := by
  simpa [EffectSet.get] using pure_field_false h .io

theorem pure_no_cap {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.cap = false := by
  simpa [EffectSet.get] using pure_field_false h .cap

theorem pure_no_unsafe {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.unsafeOp = false := by
  simpa [EffectSet.get] using pure_field_false h .unsafeOp

theorem pure_no_mutable_global {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.mutableGlobal = false := by
  simpa [EffectSet.get] using pure_field_false h .mutableGlobal

/-! ## Call-graph effect analysis -/

structure FuncInfo where
  name : Name
  direct : EffectSet
  callees : List Name
  annotation : Option EffectAnnotation
  deriving Repr

/-- Reachable call path in a program's function table. -/
inductive CallPath (funcs : List FuncInfo) : Name → FuncInfo → Prop where
  | here {f : FuncInfo} : f ∈ funcs → CallPath funcs f.name f
  | edge {f g : FuncInfo} {h : FuncInfo} :
      f ∈ funcs → g.name ∈ f.callees → CallPath funcs g.name h →
      CallPath funcs f.name h

def EffectsWithin (funcs : List FuncInfo) (root : Name) (bound : EffectSet) : Prop :=
  ∀ f, CallPath funcs root f → EffectSet.subset f.direct bound

def traceEffects : List FuncInfo → EffectSet
  | [] => EffectSet.empty
  | f :: rest => EffectSet.union f.direct (traceEffects rest)

theorem traceEffects_subset {funcs : List FuncInfo} {root : Name} {bound : EffectSet}
    {trace : List FuncInfo} (hbound : EffectsWithin funcs root bound)
    (htrace : ∀ f ∈ trace, CallPath funcs root f) :
    EffectSet.subset (traceEffects trace) bound := by
  induction trace with
  | nil =>
      exact subset_empty bound
  | cons f rest ih =>
      refine union_subset ?_ (ih ?_)
      · exact hbound f (htrace f (by simp))
      · intro g hg
        exact htrace g (by simp [hg])

/-- Every directly reachable function under a `@no_alloc` analysis performs no
allocation. -/
theorem reachable_no_alloc {funcs : List FuncInfo} {root : Name} {f : FuncInfo}
    (h : EffectsWithin funcs root (allowedBound .noAlloc))
    (p : CallPath funcs root f) : f.direct.alloc = false :=
  noAlloc_forbids_alloc (h f p)

/-- Every directly reachable function under a `@no_panic` analysis does not
panic. -/
theorem reachable_no_panic {funcs : List FuncInfo} {root : Name} {f : FuncInfo}
    (h : EffectsWithin funcs root (allowedBound .noPanic))
    (p : CallPath funcs root f) : f.direct.panic = false :=
  noPanic_forbids_panic (h f p)

/-- Combined dynamic trace under `@pure` has no capabilities, no unsafe, no I/O,
no allocation, and no panic. -/
theorem trace_pure_no_capability {funcs : List FuncInfo} {root : Name}
    {trace : List FuncInfo}
    (hbound : EffectsWithin funcs root (allowedBound .pure))
    (htrace : ∀ f ∈ trace, CallPath funcs root f) :
    (traceEffects trace).cap = false ∧ (traceEffects trace).alloc = false ∧
    (traceEffects trace).panic = false ∧ (traceEffects trace).io = false := by
  have hsub := traceEffects_subset hbound htrace
  exact ⟨pure_no_cap hsub, pure_no_alloc hsub, pure_no_panic hsub, pure_no_io hsub⟩

/-! ## Ambient exceptions (§8.6) -/

def ambientEffects : EffectSet :=
  { alloc := true, panic := true, io := true, cap := false,
    unsafeOp := false, mutableGlobal := false }

theorem ambient_no_capability : ambientEffects.cap = false := rfl
theorem ambient_no_unsafe : ambientEffects.unsafeOp = false := rfl
theorem ambient_no_mutable_global : ambientEffects.mutableGlobal = false := rfl
theorem ambient_has_alloc : ambientEffects.alloc = true := rfl
theorem ambient_has_panic : ambientEffects.panic = true := rfl

/-- Ambient exceptions are not permitted inside `@pure` code. -/
theorem pure_excludes_ambient {e : EffectSet}
    (h : EffectSet.subset e (allowedBound .pure)) : e.io = false ∧ e.alloc = false ∧
    e.panic = false :=
  ⟨pure_no_io h, pure_no_alloc h, pure_no_panic h⟩

end Cerulean
