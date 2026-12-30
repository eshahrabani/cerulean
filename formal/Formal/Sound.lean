import Formal.Eval

namespace Cerulean

theorem listPairBeq_eq {α : Type} {eq : α → α → Bool}
    (hsound : ∀ a b, eq a b = true → a = b) :
    ∀ (l1 l2 : List α), listPairBeq eq l1 l2 = true → l1 = l2 := by
  intro l1
  induction l1 with
  | nil =>
      intro l2 h
      cases l2 with
      | nil => rfl
      | cons _ _ => simp [listPairBeq] at h
  | cons a as ih =>
      intro l2 h
      cases l2 with
      | nil => simp [listPairBeq] at h
      | cons b bs =>
          simp only [listPairBeq, Bool.and_eq_true] at h
          rcases h with ⟨h1, h2⟩
          rw [hsound a b h1, ih bs h2]

theorem tyBeqF_sound : ∀ (n : Nat) (a b : Ty),
    tyBeqF n a b = true → a = b := by
  intro n
  induction n with
  | zero =>
      intro a b h
      simp [tyBeqF] at h
  | succ n ih =>
      intro a b h
      cases a <;> cases b <;> simp [tyBeqF] at h ⊢
      · exact h
      · exact h
      · have hs : ∀ f g : Name × Ty,
            (f.1 == g.1 && tyBeqF n f.2 g.2) = true → f = g := by
          intro f g hfg
          rcases f with ⟨nf, tf⟩
          rcases g with ⟨ng, tg⟩
          simp only [Bool.and_eq_true, beq_iff_eq] at hfg
          rcases hfg with ⟨hn, ht⟩
          subst hn
          rw [ih tf tg ht]
        have := listPairBeq_eq hs _ _ h
        rw [this]
      · have hinner : ∀ (ts us : List Ty),
            listPairBeq (tyBeqF n) ts us = true → ts = us :=
          listPairBeq_eq (ih)
        have hs : ∀ v w : Name × List Ty,
            (v.1 == w.1 && listPairBeq (tyBeqF n) v.2 w.2) = true → v = w := by
          intro v w hvw
          rcases v with ⟨nv, pv⟩
          rcases w with ⟨nw, pw⟩
          simp only [Bool.and_eq_true, beq_iff_eq] at hvw
          rcases hvw with ⟨hn, hp⟩
          subst hn
          rw [hinner pv pw hp]
        have := listPairBeq_eq hs _ _ h
        rw [this]
      · rw [ih _ _ h]
      · rcases h with ⟨h1, h2⟩
        rw [ih _ _ h1, ih _ _ h2]
        simp
      · rw [ih _ _ h]

theorem typesBeqF_sound (n : Nat) {ts us : List Ty}
    (h : typesBeqF n ts us = true) : ts = us :=
  listPairBeq_eq (tyBeqF_sound n) ts us h

theorem localInfoBeqF_sound (n : Nat) {a b : LocalInfo}
    (h : localInfoBeqF n a b = true) : a = b := by
  unfold localInfoBeqF at h
  simp only [Bool.and_eq_true] at h
  rcases h with ⟨⟨⟨⟨⟨ht, hp⟩, hm⟩, hmut⟩, hsb⟩, heb⟩
  have ht' := tyBeqF_sound n a.ty b.ty ht
  have hmatchP : a.perm = b.perm := by
    cases ha : a.perm <;> cases hb : b.perm <;> simp [ha, hb] at hp ⊢
  have hmatchM : a.mode = b.mode := by
    cases ha : a.mode <;> cases hb : b.mode <;> simp [ha, hb] at hm ⊢
  have hmut' := of_decide_eq_true hmut
  have hsb' := of_decide_eq_true hsb
  have heb' := of_decide_eq_true heb
  cases a
  cases b
  simp_all

theorem ctxBeqF_sound (n : Nat) {c1 c2 : Ctx}
    (h : ctxBeqF n c1 c2 = true) : c1 = c2 := by
  have hs : ∀ a b : Name × LocalInfo,
      (if a.1 = b.1 then localInfoBeqF n a.2 b.2 else false) = true → a = b := by
    intro a b hab
    rcases a with ⟨na, ia⟩
    rcases b with ⟨nb, ib⟩
    by_cases hn : na = nb
    · subst hn
      simp only [if_true] at hab
      rw [localInfoBeqF_sound n hab]
    · simp [hn] at hab
  exact listPairBeq_eq hs c1 c2 h

theorem lookupName_map {α β : Type} (f : α → β) (l : List (Name × α)) (n : Name) :
    (lookupName l n).map f =
      lookupName (l.map (fun p => (p.1, f p.2))) n := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      simp only [List.map, lookupName]
      by_cases h : m = n
      · simp [h]
      · simp [h, ih]

theorem map_info_insert (l : List (Name × Binding)) (n : Name) (b : Binding) :
    (insertName l n b).map (fun p => (p.1, p.2.info)) =
      insertName (l.map (fun p => (p.1, p.2.info))) n b.info := by
  simp [insertName, List.map]

theorem map_info_remove (l : List (Name × Binding)) (n : Name) :
    (removeName l n).map (fun p => (p.1, p.2.info)) =
      removeName (l.map (fun p => (p.1, p.2.info))) n := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, b⟩
      simp only [removeName, List.map]
      by_cases h : m = n
      · simp [h, ih]
      · simp [h, ih]

theorem map_info_update (l : List (Name × Binding)) (n : Name)
    (h : LocalInfo → LocalInfo) :
    (updateName l n (fun b => { b with info := h b.info })).map
        (fun p => (p.1, p.2.info)) =
      updateName (l.map (fun p => (p.1, p.2.info))) n h := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, b⟩
      simp only [updateName, List.map]
      by_cases hm : m = n
      · simp [hm]
      · simp [hm, ih]

theorem map_info_set_const (l : List (Name × Binding)) (n : Name) (b : Binding) :
    (updateName l n (fun _ => b)).map (fun p => (p.1, p.2.info)) =
      updateName (l.map (fun p => (p.1, p.2.info))) n (fun _ => b.info) := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, b0⟩
      simp only [updateName, List.map]
      by_cases hm : m = n
      · simp [hm]
      · simp [hm, ih]

theorem lookupName_none_iff {α : Type} (l : List (Name × α)) (n : Name) :
    lookupName l n = none ↔ ∀ e ∈ l, e.1 ≠ n := by
  induction l with
  | nil => simp [lookupName]
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      simp only [lookupName]
      by_cases h : m = n
      · simp [h]
      · simp only [h, ite_false, ih, List.mem_cons]
        constructor
        · intro H x hx
          rcases hx with rfl | hx
          · exact h
          · exact H x hx
        · intro H x hx
          exact H x (Or.inr hx)

theorem lookupName_some_mem {α : Type} {l : List (Name × α)} {n : Name} {v : α}
    (h : lookupName l n = some v) : (n, v) ∈ l := by
  induction l with
  | nil => simp [lookupName] at h
  | cons e rest ih =>
      rcases e with ⟨m, w⟩
      simp only [lookupName] at h
      by_cases hm : m = n
      · subst hm
        simp at h
        subst h
        simp
      · simp only [hm, ite_false] at h
        exact List.mem_cons_of_mem _ (ih h)

theorem all_map_info {α β : Type} (f : α → β) (l : List (Name × α)) (m : Name) :
    (l.map (fun p => (p.1, f p.2))).all (fun e => decide (e.1 ≠ m)) =
      l.all (fun e => decide (e.1 ≠ m)) := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨k, v⟩
      simp only [List.map_cons, List.all_cons]
      rw [ih]

theorem namesUnique_map {α β : Type} (f : α → β) (l : List (Name × α)) :
    namesUnique (l.map (fun p => (p.1, f p.2))) = namesUnique l := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      simp only [namesUnique, List.map]
      rw [all_map_info f rest m, ih]

theorem all_ne_remove {α : Type} (l : List (Name × α)) (n m : Name)
    (h : l.all (fun e => decide (e.1 ≠ m)) = true) :
    (removeName l n).all (fun e => decide (e.1 ≠ m)) = true := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨k, v⟩
      simp only [List.all_cons, Bool.and_eq_true] at h
      rcases h with ⟨hk, hr⟩
      simp only [removeName]
      by_cases hkn : k = n
      · rw [if_pos hkn]
        exact ih hr
      · rw [if_neg hkn]
        simp only [List.all_cons, Bool.and_eq_true]
        exact ⟨hk, ih hr⟩

theorem all_ne_update {α : Type} (l : List (Name × α)) (n : Name) (f : α → α) (m : Name)
    (h : l.all (fun e => decide (e.1 ≠ m)) = true) :
    (updateName l n f).all (fun e => decide (e.1 ≠ m)) = true := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨k, v⟩
      simp only [List.all_cons, Bool.and_eq_true] at h
      rcases h with ⟨hk, hr⟩
      simp only [updateName]
      by_cases hkn : k = n
      · rw [if_pos hkn]
        simp only [List.all_cons, Bool.and_eq_true]
        exact ⟨hk, hr⟩
      · rw [if_neg hkn]
        simp only [List.all_cons, Bool.and_eq_true]
        exact ⟨hk, ih hr⟩

theorem namesUnique_insert {α : Type} (l : List (Name × α)) (n : Name) (v : α)
    (huniq : namesUnique l = true) (hnone : lookupName l n = none) :
    namesUnique (insertName l n v) = true := by
  unfold insertName
  rw [namesUnique_cons]
  constructor
  · rw [List.all_eq_true]
    intro e he
    have hne := (lookupName_none_iff l n).mp hnone e he
    exact decide_eq_true hne
  · exact huniq

theorem namesUnique_remove {α : Type} (l : List (Name × α)) (n : Name)
    (h : namesUnique l = true) : namesUnique (removeName l n) = true := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      rw [namesUnique_cons] at h
      rcases h with ⟨hm, hrest⟩
      simp only [removeName]
      by_cases hmn : m = n
      · rw [if_pos hmn]
        exact ih hrest
      · rw [if_neg hmn]
        rw [namesUnique_cons]
        constructor
        · exact all_ne_remove rest n m hm
        · exact ih hrest

theorem namesUnique_update {α : Type} (l : List (Name × α)) (n : Name) (f : α → α)
    (h : namesUnique l = true) : namesUnique (updateName l n f) = true := by
  induction l with
  | nil => rfl
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      rw [namesUnique_cons] at h
      rcases h with ⟨hm, hrest⟩
      simp only [updateName]
      by_cases hmn : m = n
      · rw [if_pos hmn]
        rw [namesUnique_cons]
        exact ⟨hm, hrest⟩
      · rw [if_neg hmn]
        rw [namesUnique_cons]
        constructor
        · exact all_ne_update rest n f m hm
        · exact ih hrest

theorem Ty.pathType_prod_cons (fs : List (Name × Ty)) (n : Name) (ns : List Name) :
    (Ty.prod fs).pathType (n :: ns) =
      (match Ty.prodField? fs n with
       | some t => t.pathType ns
       | none => none) := by
  simp only [Ty.pathType]
  rfl

theorem Ty.pathType_prod_single (fs : List (Name × Ty)) (n : Name) :
    (Ty.prod fs).pathType [n] = lookupName fs n := by
  rw [Ty.pathType_prod_cons]
  change (match Ty.prodField? fs n with
          | some t => some t
          | none => none) = lookupName fs n
  have h : Ty.prodField? fs n = lookupName fs n := rfl
  rw [h]
  cases lookupName fs n <;> rfl

theorem Ty.pathType_cons (t : Ty) (n : Name) (ns : List Name) :
    t.pathType (n :: ns) =
      (t.pathType [n]).bind (fun t' => t'.pathType ns) := by
  cases t with
  | prod fs =>
      rw [Ty.pathType_prod_cons, Ty.pathType_prod_single]
      have hpf : Ty.prodField? fs n = lookupName fs n := rfl
      rw [hpf]
      cases lookupName fs n <;> rfl
  | unit => simp [Ty.pathType]
  | bool => simp [Ty.pathType]
  | int w => simp [Ty.pathType]
  | f32 => simp [Ty.pathType]
  | f64 => simp [Ty.pathType]
  | text => simp [Ty.pathType]
  | caps => simp [Ty.pathType]
  | cap c => simp [Ty.pathType]
  | sum vs => simp [Ty.pathType]
  | option t => simp [Ty.pathType]
  | result t e => simp [Ty.pathType]
  | view t => simp [Ty.pathType]

theorem TVal.field?_spec {v : TVal} (hv : v.WellFormed) {n : Name} {w : TVal}
    (h : v.field? n = some w) :
    w.WellFormed ∧ v.ty.pathType [n] = some w.ty := by
  cases v with
  | prod ty fs =>
      simp only [TVal.field?] at h
      cases hv with
      | prod hty hwf =>
          constructor
          · exact hwf (n, w) (lookupName_some_mem h)
          · change ty.pathType [n] = some w.ty
            rw [hty]
            have hmap := lookupName_map (fun x : TVal => x.ty) fs n
            rw [h] at hmap
            rw [show (Ty.prod (fs.map (fun f => (f.1, f.2.ty)))).pathType [n] =
                lookupName (fs.map (fun f => (f.1, f.2.ty))) n from
              Ty.pathType_prod_single _ n]
            exact hmap.symm
  | unit => simp [TVal.field?] at h
  | bool b => simp [TVal.field?] at h
  | int w v => simp [TVal.field?] at h
  | f32 bits => simp [TVal.field?] at h
  | f64 bits => simp [TVal.field?] at h
  | text s => simp [TVal.field?] at h
  | caps a => simp [TVal.field?] at h
  | cap c s => simp [TVal.field?] at h
  | variant ty tag args => simp [TVal.field?] at h

theorem TVal.getPath_wellFormed {v : TVal} (hv : v.WellFormed) :
    ∀ (p : List Name) (sub : TVal), v.getPath p = some sub →
      sub.WellFormed ∧ v.ty.pathType p = some sub.ty := by
  intro p
  induction p generalizing v with
  | nil =>
      intro sub h
      simp only [TVal.getPath, Option.some.injEq] at h
      subst h
      exact ⟨hv, rfl⟩
  | cons n ns ih =>
      intro sub h
      simp only [TVal.getPath] at h
      cases hf : v.field? n with
      | none => simp [hf] at h
      | some w =>
          simp only [hf] at h
          have hspec := TVal.field?_spec hv hf
          have hrec := ih hspec.1 sub h
          constructor
          · exact hrec.1
          · rw [Ty.pathType_cons, hspec.2]
            simpa using hrec.2

theorem TVal.CapBounded.field? {init : CapScope} {v : TVal}
    (h : v.CapBounded init) {n : Name} {w : TVal} (hf : v.field? n = some w) :
    w.CapBounded init := by
  cases h with
  | unit => simp [TVal.field?] at hf
  | bool _ => simp [TVal.field?] at hf
  | int _ _ => simp [TVal.field?] at hf
  | f32 _ => simp [TVal.field?] at hf
  | f64 _ => simp [TVal.field?] at hf
  | text _ => simp [TVal.field?] at hf
  | caps _ _ => simp [TVal.field?] at hf
  | cap _ _ => simp [TVal.field?] at hf
  | prod hchildren =>
      simp only [TVal.field?] at hf
      exact hchildren (n, w) (lookupName_some_mem hf)
  | variant _ => simp [TVal.field?] at hf

theorem TVal.CapBounded.getPath {init : CapScope} {v : TVal}
    (h : v.CapBounded init) :
    ∀ (p : List Name) (sub : TVal), v.getPath p = some sub → sub.CapBounded init := by
  intro p
  induction p generalizing v with
  | nil =>
      intro sub hg
      simp only [TVal.getPath, Option.some.injEq] at hg
      subst hg
      exact h
  | cons n ns ih =>
      intro sub hg
      simp only [TVal.getPath] at hg
      cases hf : v.field? n with
      | none => simp [hf] at hg
      | some w =>
          simp only [hf] at hg
          exact ih (TVal.CapBounded.field? h hf) sub hg

theorem mem_of_mem_removeName {α : Type} {p : Name × α} {l : List (Name × α)} {n : Name}
    (h : p ∈ removeName l n) : p ∈ l := by
  induction l with
  | nil => simp [removeName] at h
  | cons e rest ih =>
      rcases e with ⟨m, v⟩
      rcases p with ⟨pn, pv⟩
      simp only [removeName] at h
      by_cases hmn : m = n
      · rw [if_pos hmn] at h
        simp only [List.mem_cons]
        exact Or.inr (ih h)
      · rw [if_neg hmn] at h
        simp only [List.mem_cons] at h ⊢
        rcases h with heq | h
        · rw [heq]
          simp
        · exact Or.inr (ih h)

def FrameCtxEq (ctx : Ctx) (bindings : List (Name × Binding)) : Prop :=
  bindings.map (fun p => (p.1, p.2.info)) = ctx

theorem FrameCtxEq.lookup {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (n : Name) :
    (lookupName bindings n).map Binding.info = lookupName ctx n := by
  rw [lookupName_map (fun b : Binding => b.info) bindings n, h]

theorem FrameCtxEq.lookup_some {ctx} {bindings} (h : FrameCtxEq ctx bindings)
    {n : Name} {b : Binding} (hb : lookupName bindings n = some b) :
    lookupName ctx n = some b.info := by
  have := FrameCtxEq.lookup h n
  rw [hb] at this
  simpa using this.symm

theorem FrameCtxEq.lookup_ctx_some {ctx} {bindings} (h : FrameCtxEq ctx bindings)
    {n : Name} {i : LocalInfo} (hi : lookupName ctx n = some i) :
    ∃ b : Binding, lookupName bindings n = some b ∧ b.info = i := by
  have := FrameCtxEq.lookup h n
  rw [hi] at this
  cases hb : lookupName bindings n with
  | none => simp [hb] at this
  | some b =>
      simp [hb] at this
      exact ⟨b, rfl, this⟩

theorem FrameCtxEq.lookup_none {ctx} {bindings} (h : FrameCtxEq ctx bindings)
    {n : Name} : lookupName bindings n = none ↔ lookupName ctx n = none := by
  have := FrameCtxEq.lookup h n
  cases hb : lookupName bindings n <;> cases hc : lookupName ctx n <;>
    simp [hb, hc] at this ⊢

theorem FrameCtxEq.insert {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (n : Name) (i : LocalInfo) (b : Binding)
    (hinfo : b.info = i) :
    FrameCtxEq (insertName ctx n i) (insertName bindings n b) := by
  unfold FrameCtxEq at h ⊢
  rw [map_info_insert, h, hinfo]

theorem FrameCtxEq.remove {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (n : Name) :
    FrameCtxEq (removeName ctx n) (removeName bindings n) := by
  unfold FrameCtxEq at h ⊢
  rw [map_info_remove, h]

theorem FrameCtxEq.setBinding {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (n : Name) (b : Binding) :
    FrameCtxEq (updateName ctx n (fun _ => b.info))
      (updateName bindings n (fun _ => b)) := by
  unfold FrameCtxEq at h ⊢
  rw [map_info_set_const, h]

theorem FrameCtxEq.updateInfo {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (n : Name) (hi : LocalInfo → LocalInfo) :
    FrameCtxEq (updateName ctx n hi)
      (updateName bindings n (fun b => { b with info := hi b.info })) := by
  unfold FrameCtxEq at h ⊢
  rw [map_info_update, h]

theorem FrameCtxEq.namesUnique {ctx : Ctx} {bindings : List (Name × Binding)}
    (h : FrameCtxEq ctx bindings) (hc : namesUnique ctx = true) :
    namesUnique bindings = true := by
  have hm := namesUnique_map (fun b : Binding => b.info) bindings
  rw [h] at hm
  rw [← hm]
  exact hc

/-- A binding's runtime value agrees with its static information. -/
def BindingOK (init : CapScope) (b : Binding) : Prop :=
  match b.info.mode with
  | .own =>
      ∃ v : TVal,
        b.value = some v ∧ v.ty = b.info.ty ∧ v.WellFormed ∧ v.CapBounded init
  | _ => b.value = none

def FrameOK (init : CapScope) (fr : Frame) : Prop :=
  namesUnique fr.bindings = true ∧
  ∀ p ∈ fr.bindings, BindingOK init p.2

def CapLogEntryBounded (init : CapScope) (e : CapType × Name × List Name) : Prop :=
  match e with
  | (kind, _, scope) => ∀ x, x ∈ scope → x ∈ init.scopeOf kind

def CapLogBounded (init : CapScope) (log : List (CapType × Name × List Name)) : Prop :=
  ∀ e ∈ log, CapLogEntryBounded init e

def StateGood (init : CapScope) (st : State) : Prop :=
  (∀ fr ∈ st.frames, FrameOK init fr) ∧ CapLogBounded init st.capLog

theorem CapLogBounded.cons {init : CapScope} {kind : CapType} {op : Name}
    {scope : List Name} {log : List (CapType × Name × List Name)}
    (hlog : CapLogBounded init log)
    (he : ∀ x, x ∈ scope → x ∈ init.scopeOf kind) :
    CapLogBounded init ((kind, op, scope) :: log) := by
  intro e hmem
  simp only [List.mem_cons] at hmem
  rcases hmem with rfl | hmem
  · exact he
  · exact hlog e hmem

theorem BindingOK.own {init : CapScope} {b : Binding} (h : BindingOK init b)
    (hmode : b.info.mode = Mode.own) :
    ∃ v : TVal,
      b.value = some v ∧ v.ty = b.info.ty ∧ v.WellFormed ∧ v.CapBounded init := by
  unfold BindingOK at h
  rw [hmode] at h
  exact h

theorem BindingOK.nonOwn {init : CapScope} {b : Binding} (h : BindingOK init b)
    (hmode : b.info.mode ≠ Mode.own) : b.value = none := by
  unfold BindingOK at h
  cases hm : b.info.mode <;> simp [hm] at h ⊢
  · exact absurd hm hmode
  · exact h
  · exact h
  · exact h

theorem BindingOK.ofOwn {init : CapScope} {b : Binding} {v : TVal}
    (hmode : b.info.mode = Mode.own) (hval : b.value = some v)
    (hty : v.ty = b.info.ty) (hwf : v.WellFormed) (hcap : v.CapBounded init) :
    BindingOK init b := by
  unfold BindingOK
  rw [hmode]
  exact ⟨v, hval, hty, hwf, hcap⟩

theorem BindingOK.ofNonOwn {init : CapScope} {b : Binding}
    (hmode : b.info.mode ≠ Mode.own) (hval : b.value = none) :
    BindingOK init b := by
  unfold BindingOK
  cases hm : b.info.mode <;> simp [hm] at hval ⊢
  · exact absurd hm hmode
  · exact hval
  · exact hval
  · exact hval

theorem BindingOK.congr {init : CapScope} {b b' : Binding} (h : BindingOK init b)
    (hmode : b'.info.mode = b.info.mode) (hty : b'.info.ty = b.info.ty)
    (hval : b'.value = b.value) : BindingOK init b' := by
  unfold BindingOK at h ⊢
  rw [hmode, hty, hval]
  exact h

theorem frameOK_updateName_aux {init : CapScope} :
    ∀ (bs : List (Name × Binding)),
      namesUnique bs = true →
      (∀ p ∈ bs, BindingOK init p.2) →
      ∀ (n : Name) (f : Binding → Binding),
        (∀ b, BindingOK init b → BindingOK init (f b)) →
        namesUnique (updateName bs n f) = true ∧
        ∀ p ∈ updateName bs n f, BindingOK init p.2 := by
  intro bs huniq hok n f hf
  induction bs with
  | nil =>
      constructor
      · rfl
      · intro p hp
        simp [updateName] at hp
  | cons e rest ih =>
      rcases e with ⟨m, b⟩
      rw [namesUnique_cons] at huniq
      rcases huniq with ⟨hall, hrest⟩
      have hb : BindingOK init b := hok (m, b) (by simp)
      have hrestok : ∀ p ∈ rest, BindingOK init p.2 := by
        intro p hp
        exact hok p (by simp [hp])
      simp only [updateName]
      by_cases hm : m = n
      · rw [if_pos hm]
        constructor
        · rw [namesUnique_cons]
          exact ⟨hall, hrest⟩
        · intro p hp
          simp only [List.mem_cons] at hp
          rcases hp with heq | hp
          · rw [heq]
            exact hf b hb
          · exact hrestok p hp
      · rw [if_neg hm]
        have hih := ih hrest hrestok
        constructor
        · rw [namesUnique_cons]
          constructor
          · exact all_ne_update rest n f m hall
          · exact hih.1
        · intro p hp
          simp only [List.mem_cons] at hp
          rcases hp with heq | hp
          · rw [heq]
            exact hb
          · exact hih.2 p hp

theorem frameOK_insert_aux {init : CapScope} :
    ∀ (bs : List (Name × Binding)) (n : Name) (b : Binding),
      namesUnique bs = true →
      (∀ p ∈ bs, BindingOK init p.2) →
      lookupName bs n = none →
      BindingOK init b →
      namesUnique (insertName bs n b) = true ∧
      ∀ p ∈ insertName bs n b, BindingOK init p.2 := by
  intro bs n b huniq hok hnone hb
  constructor
  · unfold insertName
    exact namesUnique_insert bs n b huniq hnone
  · intro p hp
    unfold insertName at hp
    simp only [List.mem_cons] at hp
    rcases hp with heq | hp
    · rw [heq]; exact hb
    · exact hok p hp

theorem frameOK_remove_aux {init : CapScope} :
    ∀ (bs : List (Name × Binding)) (n : Name),
      namesUnique bs = true →
      (∀ p ∈ bs, BindingOK init p.2) →
      namesUnique (removeName bs n) = true ∧
      ∀ p ∈ removeName bs n, BindingOK init p.2 := by
  intro bs n huniq hok
  constructor
  · exact namesUnique_remove bs n huniq
  · intro p hp
    exact hok p (mem_of_mem_removeName hp)

theorem FrameOK.updateName {init : CapScope} {fr : Frame} (hf : FrameOK init fr)
    (n : Name) (f : Binding → Binding)
    (hpres : ∀ b, BindingOK init b → BindingOK init (f b)) :
    FrameOK init { fr with bindings := updateName fr.bindings n f } := by
  rcases hf with ⟨huniq, hok⟩
  exact frameOK_updateName_aux fr.bindings huniq hok n f hpres

theorem FrameOK.insertName {init : CapScope} {fr : Frame} (hf : FrameOK init fr)
    (n : Name) (b : Binding) (hnone : lookupName fr.bindings n = none)
    (hb : BindingOK init b) :
    FrameOK init { fr with bindings := insertName fr.bindings n b } := by
  rcases hf with ⟨huniq, hok⟩
  exact frameOK_insert_aux fr.bindings n b huniq hok hnone hb

theorem FrameOK.removeName {init : CapScope} {fr : Frame} (hf : FrameOK init fr)
    (n : Name) :
    FrameOK init { fr with bindings := removeName fr.bindings n } := by
  rcases hf with ⟨huniq, hok⟩
  exact frameOK_remove_aux fr.bindings n huniq hok

theorem StateGood.push {init : CapScope} {st : State} {fr : Frame}
    (hg : StateGood init st) (hf : FrameOK init fr) :
    StateGood init { st with frames := fr :: st.frames } := by
  constructor
  · intro fr0 hmem
    simp only [List.mem_cons] at hmem
    rcases hmem with rfl | hmem
    · exact hf
    · exact hg.1 fr0 hmem
  · exact hg.2

theorem StateGood.popFrameT {init : CapScope} {st : State} (hg : StateGood init st) :
    StateGood init st.popFrameT := by
  cases hfr : st.frames with
  | nil =>
      have hpop : st.popFrameT = st := by simp [State.popFrameT, hfr]
      rw [hpop]
      exact hg
  | cons fr rest =>
      have hpop : st.popFrameT = { st with frames := rest } := by
        simp [State.popFrameT, hfr]
      rw [hpop]
      constructor
      · intro fr0 hmem
        have hmemst : fr0 ∈ st.frames := by
          rw [hfr]
          exact List.mem_cons_of_mem fr hmem
        exact hg.1 fr0 hmemst
      · exact hg.2

theorem StateGood.updateBindingT {init : CapScope} {st : State} (hg : StateGood init st)
    (n : Name) (f : Binding → Binding)
    (hpres : ∀ b, BindingOK init b → BindingOK init (f b)) :
    StateGood init (st.updateBindingT n f) := by
  cases hfr : st.frames with
  | nil =>
      simp only [State.updateBindingT, hfr]
      exact hg
  | cons fr rest =>
      have hfrOK : FrameOK init fr := hg.1 fr (by simp [hfr])
      have hnew := FrameOK.updateName hfrOK n f hpres
      simp only [State.updateBindingT, hfr]
      constructor
      · intro fr0 hmem
        simp only [List.mem_cons] at hmem
        rcases hmem with rfl | hmem
        · exact hnew
        · exact hg.1 fr0 (by simp [hfr, hmem])
      · exact hg.2

theorem StateGood.setBindingT {init : CapScope} {st : State} (hg : StateGood init st)
    (n : Name) (b : Binding) (hb : BindingOK init b) :
    StateGood init (st.setBindingT n b) := by
  unfold State.setBindingT
  exact StateGood.updateBindingT hg n (fun _ => b) (fun _ _ => hb)

theorem StateGood.insertBindingT {init : CapScope} {st : State} (hg : StateGood init st)
    (n : Name) (b : Binding) (hnone : lookupName (match st.frames with | [] => [] | fr :: _ => fr.bindings) n = none)
    (hb : BindingOK init b) :
    StateGood init (st.insertBindingT n b) := by
  cases hfr : st.frames with
  | nil =>
      simp only [State.insertBindingT, hfr]
      exact hg
  | cons fr rest =>
      simp only [hfr] at hnone
      have hfrOK : FrameOK init fr := hg.1 fr (by simp [hfr])
      have hnew := FrameOK.insertName hfrOK n b hnone hb
      simp only [State.insertBindingT, hfr]
      constructor
      · intro fr0 hmem
        simp only [List.mem_cons] at hmem
        rcases hmem with rfl | hmem
        · exact hnew
        · exact hg.1 fr0 (by simp [hfr, hmem])
      · exact hg.2

theorem StateGood.removeBindingT {init : CapScope} {st : State} (hg : StateGood init st)
    (n : Name) :
    StateGood init (st.removeBindingT n) := by
  cases hfr : st.frames with
  | nil =>
      simp only [State.removeBindingT, hfr]
      exact hg
  | cons fr rest =>
      have hfrOK : FrameOK init fr := hg.1 fr (by simp [hfr])
      have hnew := FrameOK.removeName hfrOK n
      simp only [State.removeBindingT, hfr]
      constructor
      · intro fr0 hmem
        simp only [List.mem_cons] at hmem
        rcases hmem with rfl | hmem
        · exact hnew
        · exact hg.1 fr0 (by simp [hfr, hmem])
      · exact hg.2

theorem StateGood.lookupBinding_ok {init : CapScope} {st : State} {n : Name} {b : Binding}
    (hg : StateGood init st) (h : st.lookupBinding n = some b) : BindingOK init b := by
  cases hfr : st.frames with
  | nil => simp [State.lookupBinding, hfr] at h
  | cons fr rest =>
      have hok : FrameOK init fr := hg.1 fr (by simp [hfr])
      simp only [State.lookupBinding, hfr] at h
      exact hok.2 (n, b) (lookupName_some_mem h)

theorem StateGood.head_namesUnique {init : CapScope} {st : State} {fr : Frame} {rest : List Frame}
    (hg : StateGood init st) (hfr : st.frames = fr :: rest) :
    namesUnique fr.bindings = true :=
  (hg.1 fr (by simp [hfr])).1

theorem StateGood.addSharedBorrowT {init : CapScope} {st : State} {root : Name}
    (hg : StateGood init st) :
    StateGood init (st.addSharedBorrowT root) := by
  unfold State.addSharedBorrowT
  cases hlb : st.lookupBinding root with
  | none => simp [hlb]; exact hg
  | some b =>
      simp only [hlb]
      by_cases hcond : (decide (b.info.mode = Mode.own) && !b.info.exclusiveBorrowed) = true
      · rw [if_pos hcond]
        have hb : BindingOK init b := StateGood.lookupBinding_ok hg hlb
        have hb' : BindingOK init
            { b with info := { b.info with sharedBorrows := b.info.sharedBorrows + 1 } } :=
          BindingOK.congr hb rfl rfl rfl
        exact StateGood.setBindingT hg root _ hb'
      · rw [if_neg hcond]
        exact hg

theorem StateGood.addExclusiveBorrowT {init : CapScope} {st : State} {root : Name}
    (hg : StateGood init st) :
    StateGood init (st.addExclusiveBorrowT root) := by
  unfold State.addExclusiveBorrowT
  cases hlb : st.lookupBinding root with
  | none => simp [hlb]; exact hg
  | some b =>
      simp only [hlb]
      by_cases hcond :
          (decide (b.info.mode = Mode.own) && b.info.mutable &&
           (decide (b.info.perm = Perm.owned) || decide (b.info.perm = Perm.exclusive)) &&
           decide (b.info.sharedBorrows = 0) && !b.info.exclusiveBorrowed) = true
      · rw [if_pos hcond]
        have hb : BindingOK init b := StateGood.lookupBinding_ok hg hlb
        have hb' : BindingOK init
            { b with info := { b.info with exclusiveBorrowed := true } } :=
          BindingOK.congr hb rfl rfl rfl
        exact StateGood.setBindingT hg root _ hb'
      · rw [if_neg hcond]
        exact hg

theorem StateGood.releaseOneSharedT {init : CapScope} {st : State} {root : Name}
    (hg : StateGood init st) :
    StateGood init (st.releaseOneSharedT root) := by
  unfold State.releaseOneSharedT
  cases hlb : st.lookupBinding root with
  | none => simp [hlb]; exact hg
  | some b =>
      simp only [hlb]
      by_cases hzero : b.info.sharedBorrows = 0
      · rw [if_pos hzero]; exact hg
      · rw [if_neg hzero]
        have hb : BindingOK init b := StateGood.lookupBinding_ok hg hlb
        have hb' : BindingOK init
            { b with info := { b.info with sharedBorrows := b.info.sharedBorrows - 1 } } :=
          BindingOK.congr hb rfl rfl rfl
        exact StateGood.setBindingT hg root _ hb'

theorem releasePendingStep_good {init : CapScope} {st : State} {root : Name}
    {k : BorrowKind} (hg : StateGood init st) :
    StateGood init
      (match st.lookupBinding root with
       | none => st
       | some b =>
           match k with
           | .shared =>
               if b.info.sharedBorrows = 0 then st
               else
                 st.setBindingT root
                   { b with info := { b.info with sharedBorrows := b.info.sharedBorrows - 1 } }
           | .exclusive =>
               if b.info.exclusiveBorrowed then
                 st.setBindingT root
                   { b with info := { b.info with exclusiveBorrowed := false } }
               else st) := by
  cases hlb : st.lookupBinding root with
  | none => simp [hlb]; exact hg
  | some b =>
      simp only [hlb]
      cases k with
      | shared =>
          by_cases hzero : b.info.sharedBorrows = 0
          · rw [if_pos hzero]; exact hg
          · rw [if_neg hzero]
            have hb : BindingOK init b := StateGood.lookupBinding_ok hg hlb
            have hb' : BindingOK init
                { b with info := { b.info with sharedBorrows := b.info.sharedBorrows - 1 } } :=
              BindingOK.congr hb rfl rfl rfl
            exact StateGood.setBindingT hg root _ hb'
      | exclusive =>
          by_cases hex : b.info.exclusiveBorrowed = true
          · rw [if_pos hex]
            have hb : BindingOK init b := StateGood.lookupBinding_ok hg hlb
            have hb' : BindingOK init
                { b with info := { b.info with exclusiveBorrowed := false } } :=
              BindingOK.congr hb rfl rfl rfl
            exact StateGood.setBindingT hg root _ hb'
          · rw [if_neg hex]; exact hg

theorem StateGood.releasePendingT {init : CapScope} :
    ∀ (st : State) (pending : Pending), StateGood init st →
      StateGood init (st.releasePendingT pending) := by
  intro st pending
  induction pending generalizing st with
  | nil => intro hg; exact hg
  | cons e rest ih =>
      rcases e with ⟨root, k⟩
      intro hg
      simp only [State.releasePendingT]
      exact ih _ (releasePendingStep_good hg)

def BacksOK (init : CapScope) (st : State) (backs : List (Name × TVal)) : Prop :=
  ∀ p ∈ backs,
    match st.lookupBinding p.1 with
    | some b => b.info.mode = Mode.own ∧ p.2.ty = b.info.ty ∧
        p.2.WellFormed ∧ p.2.CapBounded init
    | none => True

theorem setBindingT_lookup_same {st : State} {root : Name} {b : Binding} {v : TVal}
    (hlb : st.lookupBinding root = some b) :
    (st.setBindingT root { b with value := some v }).lookupBinding root =
      some { b with value := some v } := by
  cases hfr : st.frames with
  | nil => simp [State.lookupBinding, hfr] at hlb
  | cons fr rest =>
      simp only [State.lookupBinding, hfr] at hlb
      simp only [State.setBindingT, State.lookupBinding, hfr]
      exact lookupName_update_same fr.bindings root
        (fun _ => { b with value := some v }) b hlb

theorem setBindingT_lookup_ne {st : State} {root : Name} {b : Binding} {v : TVal}
    {n : Name} (hlb : st.lookupBinding root = some b) (hne : n ≠ root) :
    (st.setBindingT root { b with value := some v }).lookupBinding n =
      st.lookupBinding n := by
  cases hfr : st.frames with
  | nil => simp [State.lookupBinding, hfr] at hlb
  | cons fr rest =>
      simp only [State.lookupBinding, hfr] at hlb
      simp only [State.setBindingT, State.lookupBinding, hfr]
      exact lookupName_update_ne fr.bindings root n
        (fun _ => { b with value := some v }) hne

theorem BacksOK.setValue {init : CapScope} {st : State} {root : Name}
    {b : Binding} {v : TVal} {backs : List (Name × TVal)}
    (h : BacksOK init st backs) (hlb : st.lookupBinding root = some b) :
    BacksOK init (st.setBindingT root { b with value := some v }) backs := by
  intro p hp
  have h1 := h p hp
  by_cases hpr : p.1 = root
  · subst hpr
    rw [setBindingT_lookup_same hlb]
    rw [hlb] at h1
    exact h1
  · rw [setBindingT_lookup_ne hlb hpr]
    exact h1

theorem StateGood.applyBacksT_good {init : CapScope} :
    ∀ (st : State) (backs : List (Name × TVal)),
      StateGood init st → BacksOK init st backs →
      StateGood init (applyBacksT st backs) := by
  intro st backs
  induction backs generalizing st with
  | nil => intro hg _; exact hg
  | cons p rest ih =>
      rcases p with ⟨root, v⟩
      intro hg hbacks
      have hstepEq : applyBacksT st ((root, v) :: rest) =
          (match st.lookupBinding root with
           | none => applyBacksT st rest
           | some b => applyBacksT (st.setBindingT root { b with value := some v }) rest) := by
        cases hlb : st.lookupBinding root <;> simp [applyBacksT, hlb]
      rw [hstepEq]
      cases hlb : st.lookupBinding root with
      | none =>
          simp only [hlb]
          exact ih st hg (fun p hp => hbacks p (by simp [hp]))
      | some b =>
          simp only [hlb]
          have hhead0 := hbacks (root, v) (by simp)
          have hhead : b.info.mode = Mode.own ∧ v.ty = b.info.ty ∧
              v.WellFormed ∧ v.CapBounded init := by
            simpa [hlb] using hhead0
          rcases hhead with ⟨hmode, hty, hwf, hcap⟩
          have hbnew : BindingOK init { b with value := some v } := by
            apply BindingOK.ofOwn
            · exact hmode
            · rfl
            · exact hty
            · exact hwf
            · exact hcap
          have hstep := StateGood.setBindingT hg root { b with value := some v } hbnew
          exact ih (st.setBindingT root { b with value := some v }) hstep
            (BacksOK.setValue (fun p hp => hbacks p (by simp [hp])) hlb)

def RValOK (init : CapScope) (rv : RVal) (T : Ty) : Prop :=
  rv.val.ty = T ∧ rv.val.WellFormed ∧ rv.val.CapBounded init

inductive RValsOK (init : CapScope) : List RVal → List Ty → Prop
  | nil : RValsOK init [] []
  | cons {rv : RVal} {t : Ty} {rvs : List RVal} {ts : List Ty} :
      RValOK init rv t → RValsOK init rvs ts → RValsOK init (rv :: rvs) (t :: ts)

inductive EvalSpec (init : CapScope) (T : Ty) (ctx' : Ctx) (rest : List Frame) : ERes → Prop
  | val {st : State} {rv : RVal} {fr' : Frame} :
      StateGood init st → RValOK init rv T →
      st.frames = fr' :: rest → FrameCtxEq ctx' fr'.bindings →
      EvalSpec init T ctx' rest (.val st rv)
  | panic {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest → EvalSpec init T ctx' rest (.panic st)
  | abort {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest → EvalSpec init T ctx' rest (.abort st)
  | noFuel {st : State} :
      StateGood init st → EvalSpec init T ctx' rest (.noFuel st)

inductive EListSpec (init : CapScope) (Ts : List Ty) (ctx' : Ctx) (rest : List Frame) :
    EListRes → Prop
  | ok {st : State} {vals : List RVal} {fr' : Frame} :
      StateGood init st → RValsOK init vals Ts →
      st.frames = fr' :: rest → FrameCtxEq ctx' fr'.bindings →
      EListSpec init Ts ctx' rest (.ok st vals)
  | panic {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest → EListSpec init Ts ctx' rest (.failed (.panic st))
  | abort {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest → EListSpec init Ts ctx' rest (.failed (.abort st))
  | noFuel {st : State} :
      StateGood init st → EListSpec init Ts ctx' rest (.failed (.noFuel st))

inductive ArgsSpec (init : CapScope) (bindingsIn : List (Name × Binding))
    (params : List Param) (ctxP : Ctx) (pendingP : Pending) (rest : List Frame) :
    ArgsRes → Prop
  | ok {st : State} {bindingsOut : List (Name × Binding)} {pendingOut : Pending} {fr' : Frame} :
      StateGood init st →
      st.frames = fr' :: rest →
      FrameCtxEq ctxP fr'.bindings →
      pendingOut = pendingP →
      bindingsOut.map (fun p => (p.1, p.2.info)) =
        bindingsIn.map (fun p => (p.1, p.2.info)) ++
          params.map (fun p => (p.name, paramInfo p)) →
      (∀ p ∈ bindingsOut, BindingOK init p.2) →
      ArgsSpec init bindingsIn params ctxP pendingP rest (.ok st bindingsOut pendingOut)
  | panic {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest →
      ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.panic st))
  | abort {st : State} {fr' : Frame} :
      StateGood init st → st.frames = fr' :: rest →
      ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.abort st))
  | noFuel {st : State} :
      StateGood init st → ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.noFuel st))

structure FunctionSpec (funcs : List (Name × FunDef)) (fd : FunDef) : Prop where
  paramsUnique : namesUnique (fd.sig.params.map (fun p => (p.name, p))) = true
  evals : ∃ (ckBody : Nat) (Tbody : Ty) (ctxBody : Ctx),
    checkExpr funcs ckBody fd.sig.isUnsafe
      (fd.sig.params.map (fun p => (p.name, paramInfo p))) fd.body = .ok (Tbody, ctxBody) ∧
    tyBeqF ckBody Tbody fd.sig.ret = true

def FuncsGood (funcs : List (Name × FunDef)) : Prop :=
  ∀ f fd, (f, fd) ∈ funcs → FunctionSpec funcs fd

theorem all_ne_map_paramInfo (ps : List Param) (n : Name) :
    (ps.map (fun p => (p.name, paramInfo p))).all (fun q => decide (q.1 ≠ n)) =
      (ps.map (fun p => (p.name, p))).all (fun q => decide (q.1 ≠ n)) := by
  induction ps with
  | nil => rfl
  | cons p ps ih =>
      simp only [List.map_cons, List.all_cons]
      rw [ih]

theorem namesUnique_paramInfo (params : List Param) :
    namesUnique (params.map (fun p => (p.name, paramInfo p))) =
      namesUnique (params.map (fun p => (p.name, p))) := by
  induction params with
  | nil => rfl
  | cons p ps ih =>
      simp only [List.map_cons, namesUnique]
      rw [all_ne_map_paramInfo ps p.name, ih]

theorem FunctionSpec.paramsInfoUnique {funcs : List (Name × FunDef)} {fd : FunDef}
    (h : FunctionSpec funcs fd) :
    namesUnique (fd.sig.params.map (fun p => (p.name, paramInfo p))) = true := by
  rw [namesUnique_paramInfo]
  exact h.paramsUnique

def ExprSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (e : Expr) (T : Ty) (ctx' : Ctx) (init : CapScope)
    (st : State) (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExpr funcs ck u ctx e = .ok (T, ctx') →
    EvalSpec init T ctx' rest (evalExpr prog n st e)

def ExprListSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (es : List Expr) (Ts : List Ty) (ctx' : Ctx) (init : CapScope)
    (st : State) (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExprList funcs ck u ctx es = .ok (Ts, ctx') →
    EListSpec init Ts ctx' rest (evalExprList prog n st es)

def MatchArmsSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (scrutTy : Ty) (arms : List (Pattern × Expr))
    (acc : Option (Ty × Ctx)) (T : Ty) (ctx' : Ctx) (init : CapScope)
    (st : State) (fr : Frame) (rest : List Frame) (rv : RVal),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    rv.val.ty = scrutTy →
    rv.val.WellFormed →
    rv.val.CapBounded init →
    checkMatchArms funcs ck u ctx scrutTy arms acc = .ok (T, ctx') →
    (match acc with | some a => a = (T, ctx') | none => True) →
    EvalSpec init T ctx' rest (evalMatchArms prog n st rv arms)

def CallArgsSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (pendingS pendingR : Pending) (params : List Param)
    (args : List (ParamMode × Expr)) (ctxP : Ctx) (pendingP : Pending)
    (init : CapScope) (st : State) (bindingsIn : List (Name × Binding))
    (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    pendingR = pendingS →
    (∀ p ∈ bindingsIn, BindingOK init p.2) →
    checkCallArgs funcs ck u ctx pendingS params args = .ok (ctxP, pendingP) →
    ArgsSpec init bindingsIn params ctxP pendingP rest
      (evalCallArgs prog n st bindingsIn pendingR params args)

inductive BindMatch (init : CapScope) :
    List (Name × TVal) → List (Name × Ty) → Prop
  | nil : BindMatch init [] []
  | cons {x : Name} {v : TVal} {T : Ty} {bs : List (Name × TVal)}
      {binds : List (Name × Ty)} :
      v.ty = T → v.WellFormed → v.CapBounded init →
      BindMatch init bs binds → BindMatch init ((x, v) :: bs) ((x, T) :: binds)

theorem BindMatch.append {init : CapScope} {bs1 : List (Name × TVal)}
    {binds1 : List (Name × Ty)} {bs2 : List (Name × TVal)} {binds2 : List (Name × Ty)}
    (h1 : BindMatch init bs1 binds1) (h2 : BindMatch init bs2 binds2) :
    BindMatch init (bs1 ++ bs2) (binds1 ++ binds2) := by
  induction h1 with
  | nil => simpa using h2
  | cons hv hwf hcap _ ih =>
      simp only [List.cons_append]
      exact BindMatch.cons hv hwf hcap ih

theorem variant_args_types_match {ty : Ty} {tag : Name} {args : List TVal}
    {payloads : List Ty}
    (hwf : (TVal.variant ty tag args).WellFormed)
    (hp : variantPayload? ty tag = some payloads) :
    TVal.TypesMatch args payloads := by
  cases hwf with
  | variantOptionNone =>
      simp [variantPayload?] at hp
      rw [hp]
      exact TVal.TypesMatch.nil
  | variantOptionSome ha hty =>
      simp [variantPayload?] at hp
      rw [← hp]
      exact TVal.TypesMatch.cons hty TVal.TypesMatch.nil
  | variantResultOk ha hty =>
      simp [variantPayload?] at hp
      rw [← hp]
      exact TVal.TypesMatch.cons hty TVal.TypesMatch.nil
  | variantResultErr ha hty =>
      simp [variantPayload?] at hp
      rw [← hp]
      exact TVal.TypesMatch.cons hty TVal.TypesMatch.nil
  | variantSum hlook htypes hall =>
      simp [variantPayload?] at hp
      rw [hlook] at hp
      injection hp with hpl
      subst hpl
      exact htypes

theorem TVal.variant_args_wellFormed {ty : Ty} {tag : Name} {args : List TVal}
    (h : (TVal.variant ty tag args).WellFormed) :
    ∀ a, a ∈ args → a.WellFormed := by
  cases h with
  | variantOptionNone =>
      intro a ha
      simp at ha
  | variantOptionSome hw hty =>
      intro a ha
      simp only [List.mem_singleton] at ha
      subst ha
      exact hw
  | variantResultOk hw hty =>
      intro a ha
      simp only [List.mem_singleton] at ha
      subst ha
      exact hw
  | variantResultErr hw hty =>
      intro a ha
      simp only [List.mem_singleton] at ha
      subst ha
      exact hw
  | variantSum hlook htypes hwf =>
      exact hwf

theorem TVal.variant_args_capBounded {init : CapScope} {ty : Ty} {tag : Name}
    {args : List TVal} (h : (TVal.variant ty tag args).CapBounded init) :
    ∀ a, a ∈ args → a.CapBounded init := by
  cases h with
  | variant hcap => exact hcap

theorem checkPattern_match_sound_aux :
    ∀ k : Nat,
      (∀ (T : Ty) (pat : Pattern) (binds : List (Name × Ty)),
        checkPattern k T pat = .ok binds →
        ∀ (m : Nat) (v : TVal) (init : CapScope),
          v.ty = T → v.WellFormed → v.CapBounded init →
          ∀ (bs : List (Name × TVal)),
            matchPattern m pat v = .matched bs → BindMatch init bs binds) ∧
      (∀ (Ts : List Ty) (pats : List Pattern) (binds : List (Name × Ty)),
        checkPatterns k Ts pats = .ok binds →
        ∀ (m : Nat) (vs : List TVal) (init : CapScope),
          TVal.TypesMatch vs Ts →
          (∀ v, v ∈ vs → v.WellFormed) →
          (∀ v, v ∈ vs → v.CapBounded init) →
          ∀ (bs : List (Name × TVal)),
            matchPatterns m pats vs = .matched bs → BindMatch init bs binds) := by
  intro k
  induction k with
  | zero =>
      constructor
      · intro T pat binds h
        simp [checkPattern] at h
      · intro Ts pats binds h
        simp [checkPatterns] at h
  | succ k ih =>
      rcases ih with ⟨ihp, ihps⟩
      constructor
      · intro T pat binds h m v init hvty hwf hcap bs hm
        cases pat with
        | wild =>
            simp only [checkPattern] at h
            cases h
            cases m with
            | zero => simp [matchPattern] at hm
            | succ m' =>
                simp only [matchPattern] at hm
                cases hm
                exact BindMatch.nil
        | bind x =>
            simp only [checkPattern] at h
            cases h
            cases m with
            | zero => simp [matchPattern] at hm
            | succ m' =>
                simp only [matchPattern] at hm
                cases hm
                exact BindMatch.cons hvty hwf hcap BindMatch.nil
        | variant tag pats =>
            simp only [checkPattern] at h
            cases hp : variantPayload? T tag with
            | none => simp [hp] at h
            | some payloads =>
                simp only [hp] at h
                cases m with
                | zero => simp [matchPattern] at hm
                | succ m' =>
                    cases v with
                    | unit => simp [matchPattern] at hm
                    | bool _ => simp [matchPattern] at hm
                    | int _ _ => simp [matchPattern] at hm
                    | f32 _ => simp [matchPattern] at hm
                    | f64 _ => simp [matchPattern] at hm
                    | text _ => simp [matchPattern] at hm
                    | caps _ => simp [matchPattern] at hm
                    | cap _ _ => simp [matchPattern] at hm
                    | prod _ _ => simp [matchPattern] at hm
                    | variant ty' tag' args =>
                        simp only [matchPattern] at hm
                        cases hbeq : (tag == tag') with
                        | false => simp [hbeq] at hm
                        | true =>
                            simp only [hbeq] at hm
                            have htag : tag = tag' := beq_iff_eq.mp hbeq
                            have hty' : ty' = T := hvty
                            rw [← htag] at hwf hcap
                            rw [hty'] at hwf hcap
                            have htypes : TVal.TypesMatch args payloads :=
                              variant_args_types_match hwf hp
                            have hargsWF : ∀ a, a ∈ args → a.WellFormed :=
                              TVal.variant_args_wellFormed hwf
                            have hargsCap : ∀ a, a ∈ args → a.CapBounded init :=
                              TVal.variant_args_capBounded hcap
                            exact ihps payloads pats binds h m' args init
                              htypes hargsWF hargsCap bs hm
      · intro Ts pats binds h m vs init htypes hwf hcap bs hm
        cases Ts with
        | nil =>
            cases pats with
            | nil =>
                simp only [checkPatterns] at h
                cases h
                cases htypes
                cases m with
                | zero => simp [matchPatterns] at hm
                | succ m' =>
                    simp only [matchPatterns] at hm
                    cases hm
                    exact BindMatch.nil
            | cons p ps => simp [checkPatterns] at h
        | cons t ts =>
            cases pats with
            | nil => simp [checkPatterns] at h
            | cons p ps =>
                simp only [checkPatterns] at h
                cases hcp : checkPattern k t p with
                | error err => simp [hcp] at h
                | ok bs1 =>
                    simp only [hcp] at h
                    cases hcps : checkPatterns k ts ps with
                    | error err => simp [hcps] at h
                    | ok bs2 =>
                        simp only [hcps] at h
                        cases h
                        cases htypes with
                        | cons hvty htypes' =>
                            rename_i v vs'
                            cases m with
                            | zero => simp [matchPatterns] at hm
                            | succ m' =>
                                simp only [matchPatterns] at hm
                                cases hmp : matchPattern m' p v with
                                | noMatch => simp [hmp] at hm
                                | noFuel => simp [hmp] at hm
                                | matched bs1r =>
                                    simp only [hmp] at hm
                                    cases hmps : matchPatterns m' ps vs' with
                                    | noMatch => simp [hmps] at hm
                                    | noFuel => simp [hmps] at hm
                                    | matched bs2r =>
                                        simp only [hmps] at hm
                                        cases hm
                                        have h1 := ihp t p bs1 hcp m' v init
                                          hvty (hwf v (by simp)) (hcap v (by simp))
                                          bs1r hmp
                                        have h2 := ihps ts ps bs2 hcps m' vs' init
                                          htypes' (fun a ha => hwf a (by simp [ha]))
                                          (fun a ha => hcap a (by simp [ha]))
                                          bs2r hmps
                                        exact BindMatch.append h1 h2

def ownedLocalInfo (T : Ty) : LocalInfo :=
  { ty := T
  , perm := .owned
  , mode := .own
  , mutable := false
  , sharedBorrows := 0
  , exclusiveBorrowed := false }

def matchBinding (v : TVal) : Binding :=
  { info := ownedLocalInfo v.ty, value := some v }

theorem lookupName_insert {α : Type} (l : List (Name × α)) (n : Name) (v : α)
    (m : Name) :
    lookupName (insertName l n v) m =
      if n = m then some v else lookupName l m := by
  rfl

theorem namesUnique_cons_true {α : Type} {n : Name} {v : α}
    {rest : List (Name × α)}
    (h : namesUnique ((n, v) :: rest) = true) :
    rest.all (fun p => p.1 != n) = true ∧ namesUnique rest = true := by
  unfold namesUnique at h
  exact (Bool.and_eq_true _ _).mp h

theorem addOwnedBindings_cons (ctx : Ctx) (x : Name) (T : Ty) (binds : List (Name × Ty)) :
    addOwnedBindings ctx ((x, T) :: binds) =
      addOwnedBindings (insertName ctx x (ownedLocalInfo T)) binds := by
  rfl

theorem addOwnedBindings_nil (ctx : Ctx) :
    addOwnedBindings ctx [] = ctx := by
  rfl

theorem addMatchBindings_cons (st : State) (x : Name) (v : TVal)
    (bs : List (Name × TVal)) :
    addMatchBindings st ((x, v) :: bs) =
      addMatchBindings (st.insertBindingT x (matchBinding v)) bs := by
  rfl

theorem addMatchBindings_frameCtxEq {init : CapScope} :
    ∀ (bs : List (Name × TVal)) (binds : List (Name × Ty))
      (ctx : Ctx) (st : State) (fr : Frame) (rest : List Frame),
      BindMatch init bs binds →
      st.frames = fr :: rest →
      FrameCtxEq ctx fr.bindings →
      ∃ fr', (addMatchBindings st bs).frames = fr' :: rest ∧
        FrameCtxEq (addOwnedBindings ctx binds) fr'.bindings := by
  intro bs binds ctx st fr rest hbind
  induction hbind generalizing ctx st fr rest with
  | nil =>
      intro hfr hctx
      refine ⟨fr, ?_, ?_⟩
      · simp only [addMatchBindings, hfr]
      · simpa [addOwnedBindings] using hctx
  | cons hvty hwf hcap htail ih =>
      rename_i x v T bs' binds'
      intro hfr hctx
      rw [addMatchBindings_cons, addOwnedBindings_cons]
      have hfr' : (st.insertBindingT x (matchBinding v)).frames =
          { fr with bindings := insertName fr.bindings x (matchBinding v) } :: rest := by
        simp [State.insertBindingT, hfr]
      have hctx' : FrameCtxEq (insertName ctx x (ownedLocalInfo T))
          (insertName fr.bindings x (matchBinding v)) := by
        apply FrameCtxEq.insert hctx
        simp [matchBinding, ownedLocalInfo, hvty]
      exact ih (insertName ctx x (ownedLocalInfo T))
        (st.insertBindingT x (matchBinding v))
        { fr with bindings := insertName fr.bindings x (matchBinding v) }
        rest hfr' hctx'

theorem addMatchBindings_stateGood {init : CapScope} :
    ∀ (bs : List (Name × TVal)) (binds : List (Name × Ty))
      (ctx : Ctx) (st : State) (fr : Frame) (rest : List Frame),
      BindMatch init bs binds →
      namesUnique binds = true →
      (∀ p ∈ binds, lookupName ctx p.1 = none) →
      StateGood init st →
      st.frames = fr :: rest →
      FrameCtxEq ctx fr.bindings →
      StateGood init (addMatchBindings st bs) := by
  intro bs binds ctx st fr rest hbind
  induction hbind generalizing ctx st fr rest with
  | nil =>
      intro hnames hlook hg hfr hctx
      simpa [addMatchBindings] using hg
  | cons hvty hwf hcap htail ih =>
      rename_i x v T bs' binds'
      intro hnames hlook hg hfr hctx
      rw [addMatchBindings_cons]
      have hnu := namesUnique_cons_true hnames
      have hallne := hnu.1
      have hnuRest := hnu.2
      have hxnone : lookupName ctx x = none := hlook (x, T) (by simp)
      have hfr_xnone : lookupName fr.bindings x = none :=
        (FrameCtxEq.lookup_none hctx).mpr hxnone
      have hb : BindingOK init (matchBinding v) := by
        apply BindingOK.ofOwn
        · rfl
        · rfl
        · simp [matchBinding, ownedLocalInfo, hvty]
        · exact hwf
        · exact hcap
      have hg1 : StateGood init (st.insertBindingT x (matchBinding v)) :=
        StateGood.insertBindingT hg x (matchBinding v) (by simpa [hfr] using hfr_xnone) hb
      have hfr' : (st.insertBindingT x (matchBinding v)).frames =
          { fr with bindings := insertName fr.bindings x (matchBinding v) } :: rest := by
        simp [State.insertBindingT, hfr]
      have hctx' : FrameCtxEq (insertName ctx x (ownedLocalInfo T))
          (insertName fr.bindings x (matchBinding v)) := by
        apply FrameCtxEq.insert hctx
        simp [matchBinding, ownedLocalInfo, hvty]
      have hlookRest : ∀ p ∈ binds', lookupName (insertName ctx x (ownedLocalInfo T)) p.1 = none := by
        intro p hp
        have hpne : p.1 ≠ x := by
          have hall := (List.all_eq_true.mp hallne) p hp
          exact bne_iff_ne.mp hall
        have hxy : x ≠ p.1 := fun h => hpne h.symm
        rw [lookupName_insert]
        rw [if_neg hxy]
        exact hlook p (by simp [hp])
      exact ih (insertName ctx x (ownedLocalInfo T))
        (st.insertBindingT x (matchBinding v))
        { fr with bindings := insertName fr.bindings x (matchBinding v) }
        rest hnuRest hlookRest hg1 hfr' hctx'

def removeBindNames : Ctx → List (Name × Ty) → Ctx
  | ctx, [] => ctx
  | ctx, (x, _) :: rest => removeBindNames (removeName ctx x) rest

theorem cleanupBindings_eq_removeBindNames :
    ∀ (ctx : Ctx) (binds : List (Name × Ty)) (ctxOut : Ctx),
      cleanupBindings ctx binds = .ok ctxOut →
      removeBindNames ctx binds = ctxOut := by
  intro ctx binds
  induction binds generalizing ctx with
  | nil =>
      intro ctxOut h
      simp only [cleanupBindings] at h
      cases h
      rfl
  | cons p rest ih =>
      rcases p with ⟨x, T⟩
      intro ctxOut h
      simp only [cleanupBindings] at h
      cases hl : lookupName ctx x with
      | none => simp [hl] at h
      | some li =>
          simp only [hl] at h
          by_cases hborrow : (li.sharedBorrows == 0 && !li.exclusiveBorrowed) = true
          · rw [if_pos hborrow] at h
            exact ih (removeName ctx x) ctxOut h
          · rw [if_neg hborrow] at h
            simp at h

theorem cleanupMatchBindingsT_stateGood {init : CapScope} :
    ∀ (bs : List (Name × TVal)) (st : State),
      StateGood init st → StateGood init (cleanupMatchBindingsT st bs) := by
  intro bs
  induction bs with
  | nil => intro st hg; exact hg
  | cons p rest ih =>
      rcases p with ⟨x, v⟩
      intro st hg
      simp only [cleanupMatchBindingsT]
      exact ih (st.removeBindingT x) (StateGood.removeBindingT hg x)

theorem cleanupMatchBindingsT_frameCtxEq {init : CapScope} :
    ∀ (bs : List (Name × TVal)) (binds : List (Name × Ty))
      (ctx : Ctx) (st : State) (fr : Frame) (rest : List Frame),
      BindMatch init bs binds →
      st.frames = fr :: rest →
      FrameCtxEq ctx fr.bindings →
      ∃ fr', (cleanupMatchBindingsT st bs).frames = fr' :: rest ∧
        FrameCtxEq (removeBindNames ctx binds) fr'.bindings := by
  intro bs binds ctx st fr rest hbind
  induction hbind generalizing ctx st fr rest with
  | nil =>
      intro hfr hctx
      refine ⟨fr, ?_, ?_⟩
      · simpa [cleanupMatchBindingsT] using hfr
      · simpa [removeBindNames] using hctx
  | cons hvty hwf hcap htail ih =>
      rename_i x v T bs' binds'
      intro hfr hctx
      simp only [cleanupMatchBindingsT]
      have hfrR : (st.removeBindingT x).frames =
          { fr with bindings := removeName fr.bindings x } :: rest := by
        simp [State.removeBindingT, hfr]
      have hctxR : FrameCtxEq (removeName ctx x)
          (removeName fr.bindings x) := FrameCtxEq.remove hctx x
      exact ih (removeName ctx x) (st.removeBindingT x)
        { fr with bindings := removeName fr.bindings x } rest hfrR hctxR

theorem checkExprList_length :
    ∀ (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool) (ctx : Ctx)
      (es : List Expr) (Ts : List Ty) (ctx' : Ctx),
      checkExprList funcs ck u ctx es = .ok (Ts, ctx') →
      es.length = Ts.length := by
  intro funcs ck
  induction ck with
  | zero =>
      intro u ctx es Ts ctx' h
      simp [checkExprList] at h
  | succ k ih =>
      intro u ctx es Ts ctx' h
      cases es with
      | nil =>
          simp only [checkExprList] at h
          cases h
          rfl
      | cons e es =>
          simp only [checkExprList] at h
          cases hc : checkExpr funcs k u ctx e with
          | error err => simp [hc] at h
          | ok res =>
              rcases res with ⟨T, ctx1⟩
              simp only [hc] at h
              cases hcs : checkExprList funcs k u ctx1 es with
              | error err => simp [hcs] at h
              | ok res2 =>
                  rcases res2 with ⟨Ts0, ctx2⟩
                  simp only [hcs] at h
                  injection h with hpair
                  injection hpair with hTs hctx
                  subst hTs
                  simp [ih u ctx1 es Ts0 ctx2 hcs]

theorem RValsOK.length_eq {init : CapScope} :
    ∀ (vals : List RVal) (Ts : List Ty), RValsOK init vals Ts →
      vals.length = Ts.length := by
  intro vals Ts h
  induction h with
  | nil => rfl
  | cons hrv hrest ih => simp [ih]

theorem RValsOK.typesMatch {init : CapScope} :
    ∀ (vals : List RVal) (Ts : List Ty), RValsOK init vals Ts →
      TVal.TypesMatch (vals.map (fun rv => rv.val)) Ts := by
  intro vals Ts h
  induction h with
  | nil => exact TVal.TypesMatch.nil
  | cons hrv hrest ih =>
      exact TVal.TypesMatch.cons hrv.1 ih

theorem RValsOK.elem {init : CapScope} :
    ∀ (vals : List RVal) (Ts : List Ty) (h : RValsOK init vals Ts)
      (rv : RVal), rv ∈ vals →
      rv.val.WellFormed ∧ rv.val.CapBounded init := by
  intro vals Ts h
  induction h with
  | nil =>
      intro rv hr
      simp at hr
  | cons hrv hrest ih =>
      intro rv hr
      simp only [List.mem_cons] at hr
      rcases hr with rfl | hr
      · exact ⟨hrv.2.1, hrv.2.2⟩
      · exact ih rv hr

theorem RValsOK.fieldVals_spec {init : CapScope} :
    ∀ (vals : List RVal) (Ts : List Ty), RValsOK init vals Ts →
      ∀ (fields : List (Name × Expr)),
        Ts.length = fields.length →
        (fieldVals fields vals).map (fun f => (f.1, f.2.ty)) =
          (fields.zip Ts).map (fun p => (p.1.1, p.2)) ∧
        (∀ f ∈ fieldVals fields vals, f.2.WellFormed ∧ f.2.CapBounded init) := by
  intro vals Ts hv
  induction hv with
  | nil =>
      intro fields hlen
      cases fields with
      | nil => simp [fieldVals]
      | cons f fs => simp at hlen
  | cons hrv hrest ih =>
      rename_i rv t rvs ts
      intro fields hlen
      cases fields with
      | nil => simp at hlen
      | cons f fs =>
          simp only [List.length_cons] at hlen
          have hlen' : ts.length = fs.length := by omega
          have hzip : fieldVals (f :: fs) (rv :: rvs) =
              (f.1, rv.val) :: fieldVals fs rvs := by
            simp [fieldVals]
          rw [hzip]
          constructor
          · have ih1 := (ih fs hlen').1
            simp only [List.map_cons]
            rw [hrv.1]
            simp only [List.zip_cons_cons, List.map_cons]
            rw [ih1]
          · intro x hx
            simp only [List.mem_cons] at hx
            rcases hx with hxeq | hxmem
            · rw [hxeq]
              exact ⟨hrv.2.1, hrv.2.2⟩
            · exact (ih fs hlen').2 x hxmem

theorem checkMatchArms_some_result :
    ∀ (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool) (ctx : Ctx)
      (scrutTy : Ty) (arms : List (Pattern × Expr)) (acc : Option (Ty × Ctx))
      (T : Ty) (ctx' : Ctx),
      checkMatchArms funcs ck u ctx scrutTy arms acc = .ok (T, ctx') →
      ∀ (T0 : Ty) (C0 : Ctx), acc = some (T0, C0) → T = T0 ∧ ctx' = C0 := by
  intro funcs ck
  induction ck with
  | zero =>
      intro u ctx scrutTy arms acc T ctx' h T0 C0 hacc
      simp [checkMatchArms] at h
  | succ k ih =>
      intro u ctx scrutTy arms acc T ctx' h T0 C0 hacc
      cases arms with
      | nil =>
          simp only [checkMatchArms] at h
          rw [hacc] at h
          simp only at h
          injection h with hpair
          injection hpair with hT hctx
          exact ⟨hT.symm, hctx.symm⟩
      | cons arm rest =>
          rcases arm with ⟨pat, body⟩
          simp only [checkMatchArms] at h
          cases hp : checkPattern k scrutTy pat with
          | error err => simp [hp] at h
          | ok binds =>
              simp only [hp] at h
              by_cases hfresh :
                  (namesUnique binds && binds.all (fun b => (lookupName ctx b.1).isNone)) = true
              · rw [if_pos hfresh] at h
                cases hbody : checkExpr funcs k u (addOwnedBindings ctx binds) body with
                | error err => simp [hbody] at h
                | ok res =>
                    rcases res with ⟨Tb, ctxExt⟩
                    simp only [hbody] at h
                    cases hcl : cleanupBindings ctxExt binds with
                    | error err => simp [hcl] at h
                    | ok ctxOut =>
                        simp only [hcl] at h
                        rw [hacc] at h
                        simp only at h
                        by_cases hcond :
                            (tyBeqF (k + 1) Tb T0 && ctxBeqF (k + 1) ctxOut C0) = true
                        · rw [if_pos hcond] at h
                          exact ih u ctx scrutTy rest (some (T0, C0)) T ctx' h T0 C0 rfl
                        · rw [if_neg hcond] at h
                          simp at h
              · rw [if_neg hfresh] at h
                simp at h

theorem checkMatchArms_cons_inv {funcs : List (Name × FunDef)} {k : Nat} {u : Bool}
    {ctx : Ctx} {scrutTy : Ty} {pat : Pattern} {body : Expr}
    {rest : List (Pattern × Expr)} {acc : Option (Ty × Ctx)} {T : Ty} {ctx' : Ctx}
    (h : checkMatchArms funcs (k + 1) u ctx scrutTy ((pat, body) :: rest) acc =
      .ok (T, ctx')) :
    ∃ (binds : List (Name × Ty)) (Tb : Ty) (ctxExt ctxOut : Ctx),
      checkPattern k scrutTy pat = .ok binds ∧
      namesUnique binds = true ∧
      binds.all (fun b => (lookupName ctx b.1).isNone) = true ∧
      checkExpr funcs k u (addOwnedBindings ctx binds) body = .ok (Tb, ctxExt) ∧
      cleanupBindings ctxExt binds = .ok ctxOut ∧
      (match acc with
       | none =>
           checkMatchArms funcs k u ctx scrutTy rest (some (Tb, ctxOut)) = .ok (T, ctx') ∧
           T = Tb ∧ ctx' = ctxOut
       | some (T0, C0) =>
           tyBeqF (k + 1) Tb T0 = true ∧ ctxBeqF (k + 1) ctxOut C0 = true ∧
           checkMatchArms funcs k u ctx scrutTy rest acc = .ok (T, ctx') ∧
           T = T0 ∧ ctx' = C0) := by
  simp only [checkMatchArms] at h
  cases hp : checkPattern k scrutTy pat with
  | error err => simp [hp] at h
  | ok binds =>
      simp only [hp] at h
      by_cases hfresh :
          (namesUnique binds && binds.all (fun b => (lookupName ctx b.1).isNone)) = true
      · rw [if_pos hfresh] at h
        have hsplit := (Bool.and_eq_true _ _).mp hfresh
        have hnames : namesUnique binds = true := hsplit.1
        have hall : binds.all (fun b => (lookupName ctx b.1).isNone) = true := hsplit.2
        cases hbody : checkExpr funcs k u (addOwnedBindings ctx binds) body with
        | error err => simp [hbody] at h
        | ok res =>
            rcases res with ⟨Tb, ctxExt⟩
            simp only [hbody] at h
            cases hcl : cleanupBindings ctxExt binds with
            | error err => simp [hcl] at h
            | ok ctxOut =>
                simp only [hcl] at h
                refine ⟨binds, Tb, ctxExt, ctxOut, rfl, hnames, hall, hbody, hcl, ?_⟩
                cases acc with
                | none =>
                    simp only at h
                    simp only
                    have hres := h
                    have hpart := checkMatchArms_some_result funcs k u ctx scrutTy rest
                      (some (Tb, ctxOut)) T ctx' hres Tb ctxOut rfl
                    exact ⟨hres, hpart.1, hpart.2⟩
                | some r =>
                    rcases r with ⟨T0, C0⟩
                    simp only at h
                    by_cases hcond :
                        (tyBeqF (k + 1) Tb T0 && ctxBeqF (k + 1) ctxOut C0) = true
                    · rw [if_pos hcond] at h
                      have hc := (Bool.and_eq_true _ _).mp hcond
                      have hpart := checkMatchArms_some_result funcs k u ctx scrutTy rest
                        (some (T0, C0)) T ctx' h T0 C0 rfl
                      exact ⟨hc.1, hc.2, h, hpart.1, hpart.2⟩
                    · rw [if_neg hcond] at h
                      simp at h
      · rw [if_neg hfresh] at h
        simp at h

theorem EvalSpec.val_inv {init : CapScope} {T : Ty} {ctx' : Ctx} {rest : List Frame}
    {st : State} {rv : RVal}
    (h : EvalSpec init T ctx' rest (.val st rv)) :
    ∃ fr', StateGood init st ∧ RValOK init rv T ∧ st.frames = fr' :: rest ∧
      FrameCtxEq ctx' fr'.bindings := by
  cases h with
  | val hg hrv hfr hcx => exact ⟨_, hg, hrv, hfr, hcx⟩

theorem EvalSpec.panic_inv {init : CapScope} {T : Ty} {ctx' : Ctx} {rest : List Frame}
    {st : State} (h : EvalSpec init T ctx' rest (.panic st)) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | panic hg hfr => exact ⟨_, hg, hfr⟩

theorem EvalSpec.abort_inv {init : CapScope} {T : Ty} {ctx' : Ctx} {rest : List Frame}
    {st : State} (h : EvalSpec init T ctx' rest (.abort st)) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | abort hg hfr => exact ⟨_, hg, hfr⟩

theorem EvalSpec.noFuel_inv {init : CapScope} {T : Ty} {ctx' : Ctx} {rest : List Frame}
    {st : State} (h : EvalSpec init T ctx' rest (.noFuel st)) :
    StateGood init st := by
  cases h with
  | noFuel hg => exact hg

theorem EListSpec.ok_inv {init : CapScope} {Ts : List Ty} {ctx' : Ctx}
    {rest : List Frame} {st : State} {vals : List RVal}
    (h : EListSpec init Ts ctx' rest (.ok st vals)) :
    ∃ fr', StateGood init st ∧ RValsOK init vals Ts ∧ st.frames = fr' :: rest ∧
      FrameCtxEq ctx' fr'.bindings := by
  cases h with
  | ok hg hrv hfr hcx => exact ⟨_, hg, hrv, hfr, hcx⟩

theorem EListSpec.panic_inv {init : CapScope} {Ts : List Ty} {ctx' : Ctx}
    {rest : List Frame} {st : State}
    (h : EListSpec init Ts ctx' rest (.failed (.panic st))) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | panic hg hfr => exact ⟨_, hg, hfr⟩

theorem EListSpec.abort_inv {init : CapScope} {Ts : List Ty} {ctx' : Ctx}
    {rest : List Frame} {st : State}
    (h : EListSpec init Ts ctx' rest (.failed (.abort st))) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | abort hg hfr => exact ⟨_, hg, hfr⟩

theorem EListSpec.noFuel_inv {init : CapScope} {Ts : List Ty} {ctx' : Ctx}
    {rest : List Frame} {st : State}
    (h : EListSpec init Ts ctx' rest (.failed (.noFuel st))) :
    StateGood init st := by
  cases h with
  | noFuel hg => exact hg

theorem updateName_congr_lookup {α : Type} (l : List (Name × α)) (n : Name)
    (f g : α → α)
    (h : ∀ v, lookupName l n = some v → f v = g v) :
    updateName l n f = updateName l n g := by
  induction l with
  | nil => rfl
  | cons p rest ih =>
      rcases p with ⟨m, v⟩
      simp only [updateName]
      by_cases hm : m = n
      · subst hm
        rw [if_pos rfl, if_pos rfl]
        have hl : lookupName ((m, v) :: rest) m = some v := by
          simp [lookupName]
        rw [h v hl]
      · rw [if_neg hm, if_neg hm]
        have hl : lookupName ((m, v) :: rest) n = lookupName rest n := by
          simp [lookupName, hm]
        have hrest : ∀ w, lookupName rest n = some w → f w = g w := by
          intro w hw
          apply h w
          rw [hl]
          exact hw
        rw [ih hrest]

theorem TVal.getPath_exists_good {init : CapScope} :
    ∀ (v : TVal) (p : List Name) (t : Ty),
      v.WellFormed → v.CapBounded init → v.ty.pathType p = some t →
      ∃ sub : TVal, v.getPath p = some sub ∧ sub.ty = t ∧ sub.WellFormed ∧
        sub.CapBounded init := by
  intro v p
  induction p generalizing v with
  | nil =>
      intro t hwf hcap hpt
      have hty : v.ty = t := by
        simpa [Ty.pathType] using hpt
      exact ⟨v, rfl, hty, hwf, hcap⟩
  | cons n ns ih =>
      intro t hwf hcap hpt
      cases v with
      | unit => simp [TVal.ty, Ty.pathType] at hpt
      | bool b => simp [TVal.ty, Ty.pathType] at hpt
      | int w x => simp [TVal.ty, Ty.pathType] at hpt
      | f32 bits => simp [TVal.ty, Ty.pathType] at hpt
      | f64 bits => simp [TVal.ty, Ty.pathType] at hpt
      | text s => simp [TVal.ty, Ty.pathType] at hpt
      | caps a => simp [TVal.ty, Ty.pathType] at hpt
      | cap c s => simp [TVal.ty, Ty.pathType] at hpt
      | variant ty tag args =>
          cases hwf <;> simp [TVal.ty, Ty.pathType] at hpt
      | prod ty fs =>
          cases hwf with
          | prod hty hchildren =>
              cases hcap with
              | prod hcapchildren =>
                  change ty.pathType (n :: ns) = some t at hpt
                  rw [hty, Ty.pathType_prod_cons] at hpt
                  have hmap := lookupName_map (fun x : TVal => x.ty) fs n
                  change (match lookupName (fs.map (fun f => (f.1, f.2.ty))) n with
                          | some t' => t'.pathType ns
                          | none => none) = some t at hpt
                  rw [← hmap] at hpt
                  cases hl : lookupName fs n with
                  | none => simp [hl] at hpt
                  | some w =>
                      simp only [hl, Option.map_some] at hpt
                      have hmem : (n, w) ∈ fs := lookupName_some_mem hl
                      have hwWF : w.WellFormed := hchildren (n, w) hmem
                      have hwCap : w.CapBounded init := hcapchildren (n, w) hmem
                      rcases ih w t hwWF hwCap hpt with
                        ⟨sub, hget, hsubty, hsubWF, hsubCap⟩
                      refine ⟨sub, ?_, hsubty, hsubWF, hsubCap⟩
                      simp only [TVal.getPath]
                      change (match lookupName fs n with
                              | some w' => w'.getPath ns
                              | none => none) = some sub
                      rw [hl]
                      simp [hget]

theorem addSharedBorrowT_frames_ctx {ctx : Ctx} {st : State} {fr : Frame}
    {rest : List Frame} {root : Name} {info : LocalInfo} {b : Binding}
    (hctx : FrameCtxEq ctx fr.bindings) (hframes : st.frames = fr :: rest)
    (hlookup : lookupName ctx root = some info)
    (hb : lookupName fr.bindings root = some b) (hbinfo : b.info = info)
    (hmode : info.mode = Mode.own) (hexcl : info.exclusiveBorrowed = false) :
    let ctx1 := updateName ctx root
      (fun i => { i with sharedBorrows := i.sharedBorrows + 1 })
    ∃ fr1, st.addSharedBorrowT root = { st with frames := fr1 :: rest } ∧
      FrameCtxEq ctx1 fr1.bindings := by
  intro ctx1
  let newB : Binding :=
    { b with info := { b.info with sharedBorrows := b.info.sharedBorrows + 1 } }
  have hlb : st.lookupBinding root = some b := by
    simp only [State.lookupBinding, hframes]
    exact hb
  have hmodeb : b.info.mode = Mode.own := by rw [hbinfo]; exact hmode
  have hexclb : b.info.exclusiveBorrowed = false := by rw [hbinfo]; exact hexcl
  have hrt : st.addSharedBorrowT root = st.setBindingT root newB := by
    unfold State.addSharedBorrowT
    simp only [hlb]
    have hcond : (decide (b.info.mode = Mode.own) &&
        !b.info.exclusiveBorrowed) = true := by
      simp [hmodeb, hexclb]
    rw [if_pos hcond]
  have hframe : (st.setBindingT root newB).frames =
      { fr with bindings := updateName fr.bindings root (fun _ => newB) } :: rest := by
    simp [State.setBindingT, hframes]
  refine ⟨{ fr with bindings := updateName fr.bindings root (fun _ => newB) }, ?_, ?_⟩
  · rw [hrt]
    simp only [State.setBindingT, hframes]
  · have hbase := FrameCtxEq.updateInfo hctx root
      (fun i => { i with sharedBorrows := i.sharedBorrows + 1 })
    -- hbase is on updateName bindings with function mapping old binding info
    have hcongr : updateName fr.bindings root
        (fun b0 => { b0 with info := { b0.info with
          sharedBorrows := b0.info.sharedBorrows + 1 } }) =
        updateName fr.bindings root (fun _ => newB) := by
      apply updateName_congr_lookup
      intro v hv
      have hvb : v = b := by
        have := hv.symm.trans hb
        exact Option.some.inj this
      subst hvb
      rfl
    simpa [hcongr] using hbase

theorem addExclusiveBorrowT_frames_ctx {ctx : Ctx} {st : State} {fr : Frame}
    {rest : List Frame} {root : Name} {info : LocalInfo} {b : Binding}
    (hctx : FrameCtxEq ctx fr.bindings) (hframes : st.frames = fr :: rest)
    (hlookup : lookupName ctx root = some info)
    (hb : lookupName fr.bindings root = some b) (hbinfo : b.info = info)
    (hmode : info.mode = Mode.own) (hmut : info.mutable = true)
    (hperm : (decide (info.perm = Perm.owned) ||
      decide (info.perm = Perm.exclusive)) = true)
    (hzero : info.sharedBorrows = 0)
    (hexcl : info.exclusiveBorrowed = false) :
    let ctx1 := updateName ctx root
      (fun i => { i with exclusiveBorrowed := true })
    ∃ fr1, st.addExclusiveBorrowT root = { st with frames := fr1 :: rest } ∧
      FrameCtxEq ctx1 fr1.bindings := by
  intro ctx1
  let newB : Binding :=
    { b with info := { b.info with exclusiveBorrowed := true } }
  have hlb : st.lookupBinding root = some b := by
    simp only [State.lookupBinding, hframes]
    exact hb
  have hmodeb : b.info.mode = Mode.own := by rw [hbinfo]; exact hmode
  have hmutb : b.info.mutable = true := by rw [hbinfo]; exact hmut
  have hpermb : (decide (b.info.perm = Perm.owned) ||
      decide (b.info.perm = Perm.exclusive)) = true := by rw [hbinfo]; exact hperm
  have hzerob : b.info.sharedBorrows = 0 := by rw [hbinfo]; exact hzero
  have hexclb : b.info.exclusiveBorrowed = false := by rw [hbinfo]; exact hexcl
  have hrt : st.addExclusiveBorrowT root = st.setBindingT root newB := by
    unfold State.addExclusiveBorrowT
    simp only [hlb]
    have hcond : (decide (b.info.mode = Mode.own) && b.info.mutable &&
        (decide (b.info.perm = Perm.owned) ||
         decide (b.info.perm = Perm.exclusive)) &&
        decide (b.info.sharedBorrows = 0) &&
        !b.info.exclusiveBorrowed) = true := by
      simp [hmodeb, hmutb, hpermb, hzerob, hexclb]
    rw [if_pos hcond]
  have hframe : (st.setBindingT root newB).frames =
      { fr with bindings := updateName fr.bindings root (fun _ => newB) } :: rest := by
    simp [State.setBindingT, hframes]
  refine ⟨{ fr with bindings := updateName fr.bindings root (fun _ => newB) }, ?_, ?_⟩
  · rw [hrt]
    simp only [State.setBindingT, hframes]
  · have hbase := FrameCtxEq.updateInfo hctx root
      (fun i => { i with exclusiveBorrowed := true })
    have hcongr : updateName fr.bindings root
        (fun b0 => { b0 with info := { b0.info with exclusiveBorrowed := true } }) =
        updateName fr.bindings root (fun _ => newB) := by
      apply updateName_congr_lookup
      intro v hv
      have hvb : v = b := by
        have := hv.symm.trans hb
        exact Option.some.inj this
      subst hvb
      rfl
    simpa [hcongr] using hbase

theorem State.setBindingT_frames {st : State} {fr : Frame} {rest : List Frame}
    {root : Name} {b : Binding} (h : st.frames = fr :: rest) :
    ∃ fr', (st.setBindingT root b).frames = fr' :: rest := by
  refine ⟨{ fr with bindings := updateName fr.bindings root (fun _ => b) }, ?_⟩
  simp [State.setBindingT, h]

theorem releasePendingT_frames :
    ∀ (st : State) (pending : Pending) (fr : Frame) (rest : List Frame),
      st.frames = fr :: rest →
      ∃ fr', (st.releasePendingT pending).frames = fr' :: rest := by
  intro st pending
  induction pending generalizing st with
  | nil =>
      intro fr rest h
      exact ⟨fr, by simpa [State.releasePendingT] using h⟩
  | cons e pendingRest ih =>
      rcases e with ⟨root, k⟩
      intro fr rest h
      simp only [State.releasePendingT]
      let st1 : State :=
        match st.lookupBinding root with
        | none => st
        | some b =>
            match k with
            | .shared =>
                if b.info.sharedBorrows = 0 then st
                else
                  st.setBindingT root
                    { b with info :=
                        { b.info with sharedBorrows := b.info.sharedBorrows - 1 } }
            | .exclusive =>
                if b.info.exclusiveBorrowed then
                  st.setBindingT root
                    { b with info := { b.info with exclusiveBorrowed := false } }
                else st
      have hst1 : ∃ fr1, st1.frames = fr1 :: rest := by
        dsimp only [st1]
        split
        · exact ⟨fr, by simp [h]⟩
        · split
          · split
            · exact ⟨fr, by simp [h]⟩
            · exact State.setBindingT_frames h
          · split
            · exact State.setBindingT_frames h
            · exact ⟨fr, by simp [h]⟩
      rcases hst1 with ⟨fr1, hfr1⟩
      exact ih st1 fr1 rest hfr1

theorem ArgsSpec.ok_inv {init : CapScope} {bindingsIn : List (Name × Binding)}
    {params : List Param} {ctxP : Ctx} {pendingP : Pending} {rest : List Frame}
    {st : State} {bindingsOut : List (Name × Binding)} {pendingOut : Pending}
    (h : ArgsSpec init bindingsIn params ctxP pendingP rest (.ok st bindingsOut pendingOut)) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest ∧
      FrameCtxEq ctxP fr'.bindings ∧ pendingOut = pendingP ∧
      bindingsOut.map (fun p => (p.1, p.2.info)) =
        bindingsIn.map (fun p => (p.1, p.2.info)) ++
          params.map (fun p => (p.name, paramInfo p)) ∧
      (∀ p ∈ bindingsOut, BindingOK init p.2) := by
  cases h with
  | ok hg hfr hctx hpend hmap hbind =>
      exact ⟨_, hg, hfr, hctx, hpend, hmap, hbind⟩

theorem ArgsSpec.panic_inv {init : CapScope} {bindingsIn : List (Name × Binding)}
    {params : List Param} {ctxP : Ctx} {pendingP : Pending} {rest : List Frame}
    {st : State}
    (h : ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.panic st))) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | panic hg hfr => exact ⟨_, hg, hfr⟩

theorem ArgsSpec.abort_inv {init : CapScope} {bindingsIn : List (Name × Binding)}
    {params : List Param} {ctxP : Ctx} {pendingP : Pending} {rest : List Frame}
    {st : State}
    (h : ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.abort st))) :
    ∃ fr', StateGood init st ∧ st.frames = fr' :: rest := by
  cases h with
  | abort hg hfr => exact ⟨_, hg, hfr⟩

theorem ArgsSpec.noFuel_inv {init : CapScope} {bindingsIn : List (Name × Binding)}
    {params : List Param} {ctxP : Ctx} {pendingP : Pending} {rest : List Frame}
    {st : State}
    (h : ArgsSpec init bindingsIn params ctxP pendingP rest (.failed (.noFuel st))) :
    StateGood init st := by
  cases h with
  | noFuel hg => exact hg

theorem TVal.eq_unit_of_wellFormed {v : TVal} (hwf : v.WellFormed)
    (hty : v.ty = Ty.unit) : v = TVal.unit := by
  cases hwf with
  | unit => rfl
  | _ => simp_all [TVal.ty]

theorem TVal.bool_of_wellFormed {v : TVal} (hwf : v.WellFormed)
    (hty : v.ty = Ty.bool) : ∃ b : Bool, v = TVal.bool b := by
  cases hwf with
  | bool b => exact ⟨b, rfl⟩
  | _ => simp_all [TVal.ty]

theorem TVal.int_of_wellFormed {v : TVal} {w : IntWidth} (hwf : v.WellFormed)
    (hty : v.ty = Ty.int w) : ∃ x : Int, v = TVal.int w x := by
  cases hwf with
  | int w0 x =>
      simp [TVal.ty] at hty
      rw [hty]
      exact ⟨x, rfl⟩
  | _ => simp_all [TVal.ty]

theorem TVal.f32_of_wellFormed {v : TVal} (hwf : v.WellFormed)
    (hty : v.ty = Ty.f32) : ∃ bits : Nat, v = TVal.f32 bits := by
  cases hwf with
  | f32 bits => exact ⟨bits, rfl⟩
  | _ => simp_all [TVal.ty]

theorem TVal.f64_of_wellFormed {v : TVal} (hwf : v.WellFormed)
    (hty : v.ty = Ty.f64) : ∃ bits : Nat, v = TVal.f64 bits := by
  cases hwf with
  | f64 bits => exact ⟨bits, rfl⟩
  | _ => simp_all [TVal.ty]

theorem evalUnopVal_sound {init : CapScope} {op : UnOp} {v wv : TVal}
    {T0 R : Ty}
    (hres : unopResult op T0 = some R)
    (hv : RValOK init { val := v } T0)
    (hw : evalUnopVal op v = some wv) :
    RValOK init { val := wv } R := by
  rcases hv with ⟨hty, hwf, hcap⟩
  cases op with
  | neg =>
      cases T0 <;> simp [unopResult, Ty.isNumeric] at hres
      · rename_i w
        rcases TVal.int_of_wellFormed hwf hty with ⟨x, rfl⟩
        simp [evalUnopVal] at hw
        subst wv
        subst R
        exact ⟨rfl, TVal.WellFormed.int w (-x), TVal.CapBounded.int w (-x)⟩
      · rcases TVal.f32_of_wellFormed hwf hty with ⟨bits, rfl⟩
        simp [evalUnopVal] at hw
        subst wv
        subst R
        exact ⟨rfl, TVal.WellFormed.f32 _, TVal.CapBounded.f32 _⟩
      · rcases TVal.f64_of_wellFormed hwf hty with ⟨bits, rfl⟩
        simp [evalUnopVal] at hw
        subst wv
        subst R
        exact ⟨rfl, TVal.WellFormed.f64 _, TVal.CapBounded.f64 _⟩
  | not =>
      cases T0 <;> simp [unopResult] at hres
      rcases TVal.bool_of_wellFormed hwf hty with ⟨b, rfl⟩
      simp [evalUnopVal] at hw
      subst wv
      subst R
      exact ⟨rfl, TVal.WellFormed.bool (!b), TVal.CapBounded.bool (!b)⟩

theorem binop_arith_sound {init : CapScope} {op : BinOp} {a b v : TVal}
    {Ta Tb R : Ty} {fuel : Nat}
    (hop : op = .add ∨ op = .sub ∨ op = .mul ∨ op = .div ∨ op = .rem)
    (hres : binopResult fuel op Ta Tb = some R)
    (ha : RValOK init { val := a } Ta)
    (hb : RValOK init { val := b } Tb)
    (hv : evalBinopVals op a b = some v) :
    RValOK init { val := v } R := by
  rcases ha with ⟨haty, hawf, hacap⟩
  rcases hb with ⟨hbty, hbwf, hbcap⟩
  rcases hop with h | h | h | h | h
  all_goals
    simp only [binopResult, h] at hres
    rw [h] at hv
    by_cases hc : (tyBeqF fuel Ta Tb && Ta.isNumeric) = true
    · rw [if_pos hc] at hres
      have hc' := hc
      simp only [Bool.and_eq_true] at hc'
      have htyb : tyBeqF fuel Ta Tb = true := hc'.1
      have hnum : Ta.isNumeric = true := hc'.2
      have hteq : Ta = Tb := tyBeqF_sound fuel Ta Tb htyb
      have hbty' : b.ty = Ta := by rw [hbty, ← hteq]
      have hR : Ta = R := Option.some.inj hres
      subst R
      cases Ta <;> simp [Ty.isNumeric] at hnum
      · rename_i w
        rcases TVal.int_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.int_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        cases hbi : intBinop op x y with
        | none =>
            rw [h] at hbi
            simp [evalBinopVals, hbi] at hv
        | some r0 =>
            rw [h] at hbi
            simp [evalBinopVals, hbi] at hv
            subst v
            exact ⟨rfl, TVal.WellFormed.int w r0, TVal.CapBounded.int w r0⟩
      · rcases TVal.f32_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.f32_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        simp [evalBinopVals] at hv <;> (
          rw [← hv]
          exact ⟨rfl, TVal.WellFormed.f32 _, TVal.CapBounded.f32 _⟩)
      · rcases TVal.f64_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.f64_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        simp [evalBinopVals] at hv <;> (
          rw [← hv]
          exact ⟨rfl, TVal.WellFormed.f64 _, TVal.CapBounded.f64 _⟩)
    · rw [if_neg hc] at hres
      simp at hres

theorem binop_eqne_sound {init : CapScope} {op : BinOp} {a b v : TVal}
    {Ta Tb R : Ty} {fuel : Nat}
    (hop : op = .eq ∨ op = .ne)
    (hres : binopResult fuel op Ta Tb = some R)
    (ha : RValOK init { val := a } Ta)
    (hb : RValOK init { val := b } Tb)
    (hv : evalBinopVals op a b = some v) :
    RValOK init { val := v } R := by
  rcases ha with ⟨haty, hawf, hacap⟩
  rcases hb with ⟨hbty, hbwf, hbcap⟩
  rcases hop with h | h
  all_goals
    simp only [binopResult, h] at hres
    rw [h] at hv
    by_cases hc : (tyBeqF fuel Ta Tb && Ta.isCopy) = true
    · rw [if_pos hc] at hres
      have hc' := hc
      simp only [Bool.and_eq_true] at hc'
      have htyb : tyBeqF fuel Ta Tb = true := hc'.1
      have hcopy : Ta.isCopy = true := hc'.2
      have hteq : Ta = Tb := tyBeqF_sound fuel Ta Tb htyb
      have hbty' : b.ty = Ta := by rw [hbty, ← hteq]
      have hR : Ty.bool = R := Option.some.inj hres
      subst R
      cases Ta <;> simp [Ty.isCopy] at hcopy
      · rcases TVal.eq_unit_of_wellFormed hawf haty with rfl
        have hbtyU : b.ty = Ty.unit := by rw [hbty']
        rcases TVal.eq_unit_of_wellFormed hbwf hbtyU with rfl
        simp [evalBinopVals] at hv
        subst v
        exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩
      · rcases TVal.bool_of_wellFormed hawf haty with ⟨x, rfl⟩
        have hbtyB : b.ty = Ty.bool := by rw [hbty']
        rcases TVal.bool_of_wellFormed hbwf hbtyB with ⟨y, rfl⟩
        simp [evalBinopVals] at hv
        subst v
        exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩
      · rename_i w
        rcases TVal.int_of_wellFormed hawf haty with ⟨x, rfl⟩
        have hbtyI : b.ty = Ty.int w := by rw [hbty']
        rcases TVal.int_of_wellFormed hbwf hbtyI with ⟨y, rfl⟩
        simp [evalBinopVals] at hv
        subst v
        exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩
      · rcases TVal.f32_of_wellFormed hawf haty with ⟨x, rfl⟩
        have hbtyF : b.ty = Ty.f32 := by rw [hbty']
        rcases TVal.f32_of_wellFormed hbwf hbtyF with ⟨y, rfl⟩
        cases hcmp : evalFloatCmp op f32Fmt x y with
        | none =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
        | some r0 =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
      · rcases TVal.f64_of_wellFormed hawf haty with ⟨x, rfl⟩
        have hbtyF : b.ty = Ty.f64 := by rw [hbty']
        rcases TVal.f64_of_wellFormed hbwf hbtyF with ⟨y, rfl⟩
        cases hcmp : evalFloatCmp op f64Fmt x y with
        | none =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
        | some r0 =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
    · rw [if_neg hc] at hres
      simp at hres

theorem binop_ord_sound {init : CapScope} {op : BinOp} {a b v : TVal}
    {Ta Tb R : Ty} {fuel : Nat}
    (hop : op = .lt ∨ op = .le ∨ op = .gt ∨ op = .ge)
    (hres : binopResult fuel op Ta Tb = some R)
    (ha : RValOK init { val := a } Ta)
    (hb : RValOK init { val := b } Tb)
    (hv : evalBinopVals op a b = some v) :
    RValOK init { val := v } R := by
  rcases ha with ⟨haty, hawf, hacap⟩
  rcases hb with ⟨hbty, hbwf, hbcap⟩
  rcases hop with h | h | h | h
  all_goals
    simp only [binopResult, h] at hres
    rw [h] at hv
    by_cases hc : (tyBeqF fuel Ta Tb && Ta.isNumeric) = true
    · rw [if_pos hc] at hres
      have hc' := hc
      simp only [Bool.and_eq_true] at hc'
      have htyb : tyBeqF fuel Ta Tb = true := hc'.1
      have hnum : Ta.isNumeric = true := hc'.2
      have hteq : Ta = Tb := tyBeqF_sound fuel Ta Tb htyb
      have hbty' : b.ty = Ta := by rw [hbty, ← hteq]
      have hR : Ty.bool = R := Option.some.inj hres
      subst R
      cases Ta <;> simp [Ty.isNumeric] at hnum
      · rename_i w
        rcases TVal.int_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.int_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        simp [evalBinopVals] at hv
        subst v
        exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩
      · rcases TVal.f32_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.f32_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        cases hcmp : evalFloatCmp op f32Fmt x y with
        | none =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
        | some r0 =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
      · rcases TVal.f64_of_wellFormed hawf haty with ⟨x, rfl⟩
        rcases TVal.f64_of_wellFormed hbwf hbty' with ⟨y, rfl⟩
        cases hcmp : evalFloatCmp op f64Fmt x y with
        | none =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
        | some r0 =>
            rw [h] at hcmp
            simp [evalBinopVals, hcmp] at hv <;> (
              subst v
              exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩)
    · rw [if_neg hc] at hres
      simp at hres

theorem binop_andor_sound {init : CapScope} {op : BinOp} {a b v : TVal}
    {Ta Tb R : Ty} {fuel : Nat}
    (hop : op = .and ∨ op = .or)
    (hres : binopResult fuel op Ta Tb = some R)
    (ha : RValOK init { val := a } Ta)
    (hb : RValOK init { val := b } Tb)
    (hv : evalBinopVals op a b = some v) :
    RValOK init { val := v } R := by
  rcases ha with ⟨haty, hawf, hacap⟩
  rcases hb with ⟨hbty, hbwf, hbcap⟩
  rcases hop with h | h
  all_goals
    simp only [binopResult, h] at hres
    rw [h] at hv
    cases Ta with
    | bool =>
        cases Tb with
        | bool =>
            simp only [binopResult] at hres
            have hR : Ty.bool = R := Option.some.inj hres
            subst R
            have hbtyB : b.ty = Ty.bool := hbty
            rcases TVal.bool_of_wellFormed hawf haty with ⟨x, rfl⟩
            rcases TVal.bool_of_wellFormed hbwf hbtyB with ⟨y, rfl⟩
            simp [evalBinopVals] at hv
            subst v
            exact ⟨rfl, TVal.WellFormed.bool _, TVal.CapBounded.bool _⟩
        | _ => simp [binopResult] at hres
    | _ => simp [binopResult] at hres

theorem evalBinopVals_sound {init : CapScope} {op : BinOp} {a b v : TVal}
    {Ta Tb R : Ty} {fuel : Nat}
    (hres : binopResult fuel op Ta Tb = some R)
    (ha : RValOK init { val := a } Ta)
    (hb : RValOK init { val := b } Tb)
    (hv : evalBinopVals op a b = some v) :
    RValOK init { val := v } R := by
  cases op with
  | add => exact binop_arith_sound (Or.inl rfl) hres ha hb hv
  | sub => exact binop_arith_sound (Or.inr (Or.inl rfl)) hres ha hb hv
  | mul => exact binop_arith_sound (Or.inr (Or.inr (Or.inl rfl))) hres ha hb hv
  | div => exact binop_arith_sound (Or.inr (Or.inr (Or.inr (Or.inl rfl)))) hres ha hb hv
  | rem => exact binop_arith_sound (Or.inr (Or.inr (Or.inr (Or.inr rfl)))) hres ha hb hv
  | eq => exact binop_eqne_sound (Or.inl rfl) hres ha hb hv
  | ne => exact binop_eqne_sound (Or.inr rfl) hres ha hb hv
  | lt => exact binop_ord_sound (Or.inl rfl) hres ha hb hv
  | le => exact binop_ord_sound (Or.inr (Or.inl rfl)) hres ha hb hv
  | gt => exact binop_ord_sound (Or.inr (Or.inr (Or.inl rfl))) hres ha hb hv
  | ge => exact binop_ord_sound (Or.inr (Or.inr (Or.inr rfl))) hres ha hb hv
  | and => exact binop_andor_sound (Or.inl rfl) hres ha hb hv
  | or => exact binop_andor_sound (Or.inr rfl) hres ha hb hv

theorem FrameCtxEq.setBinding_updateInfo {ctx : Ctx}
    {bindings : List (Name × Binding)} {root : Name} {info : LocalInfo}
    {b : Binding} {newB : Binding} {f : LocalInfo → LocalInfo}
    (hctx : FrameCtxEq ctx bindings)
    (hlk : lookupName ctx root = some info)
    (hb : lookupName bindings root = some b)
    (hnew : newB.info = f b.info) :
    FrameCtxEq (updateName ctx root f)
      (updateName bindings root (fun _ => newB)) := by
  have hbinfo : b.info = info := by
    have h := FrameCtxEq.lookup hctx root
    rw [hb] at h
    rw [hlk] at h
    simp only [Option.map_some, Option.some.injEq] at h
    exact h
  have hfun : updateName ctx root f =
      updateName ctx root (fun _ => newB.info) := by
    apply updateName_congr_lookup
    intro v hv
    have hv' : v = info := Option.some.inj (hv.symm.trans hlk)
    subst hv'
    rw [hbinfo] at hnew
    exact hnew.symm
  rw [hfun]
  exact FrameCtxEq.setBinding hctx root newB

theorem namesUnique_of_map_info {bindings : List (Name × Binding)}
    {params : List Param}
    (hmap : bindings.map (fun p => (p.1, p.2.info)) =
      params.map (fun p => (p.name, paramInfo p)))
    (hparams : namesUnique (params.map (fun p => (p.name, paramInfo p))) = true) :
    namesUnique bindings = true := by
  have hm := namesUnique_map (fun b : Binding => b.info) bindings
  rw [hmap] at hm
  rw [← hm]
  exact hparams

theorem State.popFrameT_frames {st : State} {fr : Frame} {rest : List Frame}
    (h : st.frames = fr :: rest) :
    st.popFrameT.frames = rest := by
  simp [State.popFrameT, h]

theorem TVal.cap_of_wellFormed {v : TVal} {kind : CapType} (hwf : v.WellFormed)
    (hty : v.ty = Ty.cap kind) :
    ∃ scope : List Name, v = TVal.cap kind scope := by
  cases hwf with
  | cap c s =>
      simp [TVal.ty] at hty
      rw [hty]
      exact ⟨s, rfl⟩
  | _ => simp_all [TVal.ty]

theorem TVal.cap_scope_bounded {init : CapScope} {kind : CapType} {scope : List Name}
    (h : (TVal.cap kind scope).CapBounded init) :
    ∀ x, x ∈ scope → x ∈ init.scopeOf kind := by
  cases h with
  | cap k s hsub => exact hsub

theorem StateGood.addCapLog {init : CapScope} {st : State}
    {entry : CapType × Name × List Name}
    (hg : StateGood init st) (he : CapLogEntryBounded init entry) :
    StateGood init { st with capLog := entry :: st.capLog } := by
  constructor
  · exact hg.1
  · exact CapLogBounded.cons hg.2 he

theorem releaseOneSharedT_frames {st : State} {fr : Frame} {rest : List Frame}
    {root : Name} (h : st.frames = fr :: rest) :
    ∃ fr', (st.releaseOneSharedT root).frames = fr' :: rest := by
  unfold State.releaseOneSharedT
  cases hlk : st.lookupBinding root with
  | none =>
      simp only [hlk]
      exact ⟨fr, h⟩
  | some b =>
      simp only [hlk]
      by_cases hz : b.info.sharedBorrows = 0
      · rw [if_pos hz]
        exact ⟨fr, h⟩
      · rw [if_neg hz]
        let newB : Binding :=
          { b with info := { b.info with sharedBorrows := b.info.sharedBorrows - 1 } }
        refine ⟨{ fr with bindings := updateName fr.bindings root (fun _ => newB) }, ?_⟩
        simp [State.setBindingT, h, newB]

theorem releaseBorrows_single_shared {ctx : Ctx} {root : Name} {ctxOut : Ctx}
    (h : releaseBorrows ctx [(root, BorrowKind.shared)] = .ok ctxOut) :
    ∃ li : LocalInfo, lookupName ctx root = some li ∧ li.sharedBorrows ≠ 0 ∧
      ctxOut = updateName ctx root
        (fun i => { i with sharedBorrows := i.sharedBorrows - 1 }) := by
  simp only [releaseBorrows] at h
  cases hl : lookupName ctx root with
  | none => simp [hl] at h
  | some li =>
      simp only [hl] at h
      by_cases hz : li.sharedBorrows = 0
      · rw [if_pos hz] at h
        simp at h
      · rw [if_neg hz] at h
        injection h with hEq
        exact ⟨li, rfl, hz, hEq.symm⟩

theorem State.releasePendingT_frameCtxEq :
    ∀ (st : State) (pending : Pending) (fr : Frame) (rest : List Frame)
      (ctx ctxOut : Ctx),
      st.frames = fr :: rest →
      FrameCtxEq ctx fr.bindings →
      releaseBorrows ctx pending = .ok ctxOut →
      ∃ fr', (st.releasePendingT pending).frames = fr' :: rest ∧
        FrameCtxEq ctxOut fr'.bindings := by
  intro st pending
  induction pending generalizing st with
  | nil =>
      intro fr rest ctx ctxOut hfr hctx hrel
      simp only [releaseBorrows] at hrel
      cases hrel
      exact ⟨fr, by simpa [State.releasePendingT] using hfr, hctx⟩
  | cons e pendingRest ih =>
      rcases e with ⟨root, k⟩
      intro fr rest ctx ctxOut hfr hctx hrel
      simp only [releaseBorrows] at hrel
      cases hl : lookupName ctx root with
      | none => simp [hl] at hrel
      | some li =>
          simp only [hl] at hrel
          obtain ⟨b, hb, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hl
          have hstlook : st.lookupBinding root = some b := by
            simp only [State.lookupBinding, hfr]
            exact hb
          cases k with
          | shared =>
              by_cases hz : li.sharedBorrows = 0
              · rw [if_pos hz] at hrel
                simp at hrel
              · rw [if_neg hz] at hrel
                have hz' : li.sharedBorrows ≠ 0 := hz
                have hzb : b.info.sharedBorrows ≠ 0 := by
                  rw [hbinfo]; exact hz'
                let f : LocalInfo → LocalInfo :=
                  fun i => { i with sharedBorrows := i.sharedBorrows - 1 }
                let newB : Binding := { b with info := f b.info }
                let fr1 : Frame := { fr with bindings := updateName fr.bindings root (fun _ => newB) }
                have hstep : st.releasePendingT ((root, BorrowKind.shared) :: pendingRest) =
                    (st.setBindingT root newB).releasePendingT pendingRest := by
                  simp only [State.releasePendingT, hstlook]
                  have hcond : b.info.sharedBorrows = 0 ↔ False := by
                    constructor
                    · intro h0; exact hzb h0
                    · intro hf; cases hf
                  rw [if_neg (by intro h0; exact hzb h0)]
                have hfr1 : (st.setBindingT root newB).frames = fr1 :: rest := by
                  simp [State.setBindingT, hfr, fr1]
                have hctx1 : FrameCtxEq (updateName ctx root f) fr1.bindings := by
                  apply FrameCtxEq.setBinding_updateInfo hctx hl hb
                  rfl
                rw [hstep]
                exact ih (st.setBindingT root newB) fr1 rest
                  (updateName ctx root f) ctxOut hfr1 hctx1 hrel
          | exclusive =>
              by_cases hcond : (!li.exclusiveBorrowed) = true
              · rw [if_pos hcond] at hrel
                simp at hrel
              · rw [if_neg hcond] at hrel
                have hliExcl : li.exclusiveBorrowed = true := by
                  cases h : li.exclusiveBorrowed <;> simp_all
                have hbExcl : b.info.exclusiveBorrowed = true := by
                  rw [hbinfo]; exact hliExcl
                let f : LocalInfo → LocalInfo :=
                  fun i => { i with exclusiveBorrowed := false }
                let newB : Binding := { b with info := f b.info }
                let fr1 : Frame := { fr with bindings := updateName fr.bindings root (fun _ => newB) }
                have hstep : st.releasePendingT ((root, BorrowKind.exclusive) :: pendingRest) =
                    (st.setBindingT root newB).releasePendingT pendingRest := by
                  simp only [State.releasePendingT, hstlook]
                  rw [if_pos hbExcl]
                have hfr1 : (st.setBindingT root newB).frames = fr1 :: rest := by
                  simp [State.setBindingT, hfr, fr1]
                have hctx1 : FrameCtxEq (updateName ctx root f) fr1.bindings := by
                  apply FrameCtxEq.setBinding_updateInfo hctx hl hb
                  rfl
                rw [hstep]
                exact ih (st.setBindingT root newB) fr1 rest
                  (updateName ctx root f) ctxOut hfr1 hctx1 hrel

def LetBodySound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (x : Name) (body : Expr) (T : Ty) (ctxExt : Ctx)
    (init : CapScope) (st : State) (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExpr funcs ck u ctx body = .ok (T, ctxExt) →
    EvalSpec init T (removeName ctxExt x) rest (evalLetBody prog n st x body)

def CapOpSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (croot : Place) (op : Name) (args : List Expr)
    (T : Ty) (ctx' : Ctx) (init : CapScope) (st : State)
    (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExpr funcs ck u ctx (.capOp croot op args) = .ok (T, ctx') →
    EvalSpec init T ctx' rest (evalCapOp prog n st croot op args)

def TrustSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (name : Name) (args : List Expr)
    (Ts : List Ty) (ctx2 : Ctx) (init : CapScope) (st : State)
    (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExprList funcs ck u ctx args = .ok (Ts, ctx2) →
    EvalSpec init .unit ctx2 rest (evalTrust prog n st name args)

def CallSound (n : Nat) : Prop :=
  ∀ (prog : Program) (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool)
    (ctx : Ctx) (f : Name) (args : List (ParamMode × Expr))
    (T : Ty) (ctx' : Ctx) (init : CapScope) (st : State)
    (fr : Frame) (rest : List Frame),
    prog.funcs = funcs →
    FuncsGood funcs →
    StateGood init st →
    st.frames = fr :: rest →
    FrameCtxEq ctx fr.bindings →
    checkExpr funcs ck u ctx (.call f args) = .ok (T, ctx') →
    EvalSpec init T ctx' rest (evalCall prog n st f args)

structure SoundAt (n : Nat) : Prop where
  expr : ExprSound n
  exprList : ExprListSound n
  matchArms : MatchArmsSound n
  callArgs : CallArgsSound n
  letBody : LetBodySound n
  capOp : CapOpSound n
  trust : TrustSound n
  call : CallSound n

theorem cleanupMatchBindingsT_frames :
    ∀ (bs : List (Name × TVal)) (st : State) (fr : Frame) (rest : List Frame),
      st.frames = fr :: rest →
      ∃ fr', (cleanupMatchBindingsT st bs).frames = fr' :: rest := by
  intro bs
  induction bs with
  | nil =>
      intro st fr rest h
      exact ⟨fr, by simpa [cleanupMatchBindingsT] using h⟩
  | cons p restb ih =>
      rcases p with ⟨x, v⟩
      intro st fr rest h
      simp only [cleanupMatchBindingsT]
      have hfr : (st.removeBindingT x).frames =
          { fr with bindings := removeName fr.bindings x } :: rest := by
        simp [State.removeBindingT, h]
      exact ih (st.removeBindingT x)
        { fr with bindings := removeName fr.bindings x } rest hfr

theorem checkMatchArms_arm_facts {funcs : List (Name × FunDef)} {k : Nat} {u : Bool}
    {ctx : Ctx} {scrutTy : Ty} {pat : Pattern} {body : Expr}
    {rest : List (Pattern × Expr)} {acc : Option (Ty × Ctx)} {T : Ty} {ctx' : Ctx}
    (hacc : match acc with | some a => a = (T, ctx') | none => True)
    (hcheck : checkMatchArms funcs (k + 1) u ctx scrutTy ((pat, body) :: rest) acc =
      .ok (T, ctx')) :
    ∃ (binds : List (Name × Ty)) (Tb : Ty) (ctxExt ctxOut : Ctx)
      (acc2 : Option (Ty × Ctx)),
      checkPattern k scrutTy pat = .ok binds ∧
      namesUnique binds = true ∧
      binds.all (fun b => (lookupName ctx b.1).isNone) = true ∧
      checkExpr funcs k u (addOwnedBindings ctx binds) body = .ok (Tb, ctxExt) ∧
      cleanupBindings ctxExt binds = .ok ctxOut ∧
      Tb = T ∧ ctxOut = ctx' ∧
      checkMatchArms funcs k u ctx scrutTy rest acc2 = .ok (T, ctx') ∧
      (match acc2 with | some a => a = (T, ctx') | none => True) := by
  rcases checkMatchArms_cons_inv hcheck with
    ⟨binds, Tb, ctxExt, ctxOut, hpat, hnames, hall, hbody, hcl, hcase⟩
  cases acc with
  | none =>
      rcases hcase with ⟨hrest, hT, hC⟩
      refine ⟨binds, Tb, ctxExt, ctxOut, some (Tb, ctxOut), hpat, hnames, hall,
        hbody, hcl, hT.symm, hC.symm, hrest, ?_⟩
      simp only
      simp only [hT, hC]
  | some r =>
      rcases r with ⟨T0, C0⟩
      have hpairac := hacc
      simp only at hpairac
      have hT0 : T0 = T := congrArg Prod.fst hpairac
      have hC0 : C0 = ctx' := congrArg Prod.snd hpairac
      rcases hcase with ⟨hty, hctxb, hrest, hT, hC⟩
      have hTbT : Tb = T := by
        have h1 := tyBeqF_sound (k + 1) Tb T0 hty
        rw [h1, hT0]
      have hCtxOut : ctxOut = ctx' := by
        have h1 := ctxBeqF_sound (k + 1) hctxb
        rw [h1, hC0]
      refine ⟨binds, Tb, ctxExt, ctxOut, some (T0, C0), hpat, hnames, hall,
        hbody, hcl, hTbT, hCtxOut, hrest, ?_⟩
      exact hpairac

theorem matchArmsSound_succ {n : Nat} (ih : SoundAt n) : MatchArmsSound (n + 1) := by
  intro prog funcs ck u ctx scrutTy arms acc T ctx' init st fr rest rv
    hfuncs hg hgood hframes hctx hrvty hrvwf hrvcap hcheck hacc
  cases ck with
  | zero =>
      simp [checkMatchArms] at hcheck
  | succ ck' =>
      cases arms with
      | nil =>
          change EvalSpec init T ctx' rest (.panic st)
          exact EvalSpec.panic hgood hframes
      | cons arm restArms =>
          rcases arm with ⟨pat, body⟩
          rcases checkMatchArms_arm_facts hacc hcheck with
            ⟨binds, Tb, ctxExt, ctxOut, acc2, hpat, hnames, hall, hbody, hcl,
              hTbT, hCtxOut, hcheckRest, hacc2⟩
          simp only [evalMatchArms]
          generalize hmpr : matchPattern (n + 1) pat rv.val = mpr at ⊢
          cases mpr with
          | noFuel =>
              change EvalSpec init T ctx' rest (.noFuel st)
              exact EvalSpec.noFuel hgood
          | noMatch =>
              simp only
              exact ih.matchArms prog funcs ck' u ctx scrutTy restArms acc2 T ctx'
                init st fr rest rv hfuncs hg hgood hframes hctx hrvty hrvwf hrvcap
                hcheckRest hacc2
          | matched bs =>
              simp only
              have hbm : BindMatch init bs binds :=
                (checkPattern_match_sound_aux ck').1 scrutTy pat binds hpat (n + 1)
                  rv.val init hrvty hrvwf hrvcap bs hmpr
              have hframe := addMatchBindings_frameCtxEq bs binds ctx st fr rest
                hbm hframes hctx
              rcases hframe with ⟨fr1, hfr1, hctx1⟩
              have hlookNone : ∀ p ∈ binds, lookupName ctx p.1 = none := by
                intro p hp
                have hb := (List.all_eq_true.mp hall) p hp
                exact Option.isNone_iff_eq_none.mp hb
              have hg1 := addMatchBindings_stateGood bs binds ctx st fr rest
                hbm hnames hlookNone hgood hframes hctx
              have hbodyEval := ih.expr prog funcs ck' u (addOwnedBindings ctx binds)
                body Tb ctxExt init (addMatchBindings st bs) fr1 rest hfuncs hg hg1
                hfr1 hctx1 hbody
              generalize hbodyRes : evalExpr prog n (addMatchBindings st bs) body = bodyRes
                at hbodyEval ⊢
              cases bodyRes with
              | val st2 rvBody =>
                  simp only
                  have hinv := EvalSpec.val_inv hbodyEval
                  rcases hinv with ⟨fr2, hg2, hrvBody, hfr2, hcx2⟩
                  have hcleanGood := cleanupMatchBindingsT_stateGood bs st2 hg2
                  have hcleanFrame := cleanupMatchBindingsT_frameCtxEq bs binds ctxExt
                    st2 fr2 rest hbm hfr2 hcx2
                  rcases hcleanFrame with ⟨fr3, hfr3, hcx3⟩
                  rw [cleanupBindings_eq_removeBindNames ctxExt binds ctxOut hcl, hCtxOut] at hcx3
                  change EvalSpec init T ctx' rest
                    (.val (cleanupMatchBindingsT st2 bs) rvBody)
                  apply EvalSpec.val hcleanGood
                  · rw [← hTbT]
                    exact hrvBody
                  · exact hfr3
                  · exact hcx3
              | panic st2 =>
                  simp only
                  have hinv := EvalSpec.panic_inv hbodyEval
                  rcases hinv with ⟨fr2, hg2, hfr2⟩
                  have hcleanGood := cleanupMatchBindingsT_stateGood bs st2 hg2
                  rcases cleanupMatchBindingsT_frames bs st2 fr2 rest hfr2 with
                    ⟨fr3, hfr3⟩
                  change EvalSpec init T ctx' rest
                    (.panic (cleanupMatchBindingsT st2 bs))
                  exact EvalSpec.panic hcleanGood hfr3
              | abort st2 =>
                  simp only
                  have hinv := EvalSpec.abort_inv hbodyEval
                  rcases hinv with ⟨fr2, hg2, hfr2⟩
                  have hcleanGood := cleanupMatchBindingsT_stateGood bs st2 hg2
                  rcases cleanupMatchBindingsT_frames bs st2 fr2 rest hfr2 with
                    ⟨fr3, hfr3⟩
                  change EvalSpec init T ctx' rest
                    (.abort (cleanupMatchBindingsT st2 bs))
                  exact EvalSpec.abort hcleanGood hfr3
              | noFuel st2 =>
                  simp only
                  have hg2 := EvalSpec.noFuel_inv hbodyEval
                  change EvalSpec init T ctx' rest (.noFuel st2)
                  exact EvalSpec.noFuel hg2
              | fault st2 => cases hbodyEval

theorem callArgsSound_succ {n : Nat} (ih : SoundAt n) : CallArgsSound (n + 1) := by
  intro prog funcs ck u ctx pendingS pendingR params args ctxP pendingP init st
    bindingsIn fr rest hfuncs hg hgood hframes hctx hpend hbindOK hcheck
  cases ck with
  | zero =>
      simp [checkCallArgs] at hcheck
  | succ ck' =>
      cases params with
      | nil =>
          cases args with
          | nil =>
              simp only [checkCallArgs] at hcheck
              injection hcheck with hpair
              injection hpair with hCtx hPend
              subst hCtx
              subst hPend
              change ArgsSpec init bindingsIn [] ctx pendingS rest
                (.ok st bindingsIn pendingR)
              exact ArgsSpec.ok hgood hframes hctx hpend (by simp) hbindOK
          | cons arg restArgs =>
              simp [checkCallArgs] at hcheck
      | cons p ps =>
          cases args with
          | nil =>
              simp [checkCallArgs] at hcheck
          | cons arg restArgs =>
              rcases arg with ⟨m, e⟩
              rcases p with ⟨pname, pty, pmode⟩
              cases m with
              | shared =>
                  cases pmode with
                  | shared =>
                      cases e with
                      | place pl =>
                          simp only [checkCallArgs] at hcheck
                          cases hlk : lookupName ctx pl.root with
                          | none => simp [hlk] at hcheck
                          | some info =>
                              simp only [hlk] at hcheck
                              cases hpt : Ty.pathType info.ty pl.path with
                              | none => simp [hpt] at hcheck
                              | some t =>
                                  simp only [hpt] at hcheck
                                  by_cases hcond :
                                      (tyBeqF (ck' + 1) t pty &&
                                        decide (info.mode = Mode.own) &&
                                        !info.exclusiveBorrowed) = true
                                  · rw [if_pos hcond] at hcheck
                                    have hcond' := hcond
                                    simp only [Bool.and_eq_true] at hcond'
                                    rcases hcond' with ⟨⟨htyh, hmodeh⟩, hexclh⟩
                                    have hteq : t = pty :=
                                      tyBeqF_sound (ck' + 1) t pty htyh
                                    have hmode : info.mode = Mode.own :=
                                      of_decide_eq_true hmodeh
                                    have hexcl : info.exclusiveBorrowed = false := by
                                      simpa using hexclh
                                    obtain ⟨b, hb, hbinfo⟩ :=
                                      FrameCtxEq.lookup_ctx_some hctx hlk
                                    have hlb : st.lookupBinding pl.root = some b := by
                                      simp only [State.lookupBinding, hframes]
                                      exact hb
                                    have hpr : st.resolvePlace pl =
                                        some { root := pl.root, binding := b,
                                               path := pl.path, ty := t } := by
                                      simp only [State.resolvePlace, hlb, hbinfo, hpt]
                                    have hbOK := StateGood.lookupBinding_ok hgood hlb
                                    have hmodeb : b.info.mode = Mode.own := by
                                      rw [hbinfo]; exact hmode
                                    rcases BindingOK.own hbOK hmodeb with
                                      ⟨v, hval, hvty, hwf, hcap⟩
                                    have hvtyInfo : v.ty = info.ty := by
                                      rw [hvty, hbinfo]
                                    have hptv : v.ty.pathType pl.path = some t := by
                                      rw [hvtyInfo]; exact hpt
                                    rcases TVal.getPath_exists_good v pl.path t hwf hcap hptv with
                                      ⟨sub, hget, hsubty, hsubwf, hsubcap⟩
                                    let pr : PlaceRef :=
                                      { root := pl.root, binding := b, path := pl.path, ty := t }
                                    have hpr' : st.resolvePlace pl = some pr := hpr
                                    have hread : st.readPlace pr = some sub := by
                                      simp [State.readPlace, pr, hval, hget]
                                    have hexclb : b.info.exclusiveBorrowed = false := by
                                      rw [hbinfo]; exact hexcl
                                    have hrtcond :
                                        (decide (b.info.mode = Mode.own) &&
                                          !b.info.exclusiveBorrowed) = true := by
                                      simp [hmodeb, hexclb]
                                    let subj : Binding :=
                                      { info :=
                                          { ty := pty, perm := .shared, mode := .own
                                          , mutable := false, sharedBorrows := 0
                                          , exclusiveBorrowed := false }
                                      , value := some sub }
                                    rcases addSharedBorrowT_frames_ctx hctx hframes hlk hb hbinfo
                                        hmode hexcl with ⟨fr1, hst1eq, hctx1⟩
                                    have hg1 : StateGood init (st.addSharedBorrowT pl.root) :=
                                      StateGood.addSharedBorrowT hgood
                                    have hfr1 : (st.addSharedBorrowT pl.root).frames = fr1 :: rest := by
                                      rw [hst1eq]
                                    have htySub : sub.ty = pty := by
                                      rw [hsubty, hteq]
                                    have hsubjOK : BindingOK init subj := by
                                      apply BindingOK.ofOwn
                                      · rfl
                                      · rfl
                                      · simpa [subj] using htySub
                                      · exact hsubwf
                                      · exact hsubcap
                                    have hbindOK' : ∀ q ∈ bindingsIn ++ [(pname, subj)],
                                        BindingOK init q.2 := by
                                      intro q hq
                                      simp only [List.mem_append, List.mem_singleton] at hq
                                      rcases hq with hqin | hqeq
                                      · exact hbindOK q hqin
                                      · rw [hqeq]; exact hsubjOK
                                    have hpend' : ((pl.root, BorrowKind.shared) :: pendingR) =
                                        ((pl.root, BorrowKind.shared) :: pendingS) := by
                                      rw [hpend]
                                    have hrec := ih.callArgs prog funcs ck' u
                                      (updateName ctx pl.root
                                        (fun i => { i with sharedBorrows := i.sharedBorrows + 1 }))
                                      ((pl.root, BorrowKind.shared) :: pendingS)
                                      ((pl.root, BorrowKind.shared) :: pendingR)
                                      ps restArgs ctxP pendingP init
                                      (st.addSharedBorrowT pl.root)
                                      (bindingsIn ++ [(pname, subj)]) fr1 rest
                                      hfuncs hg hg1 hfr1 hctx1 hpend' hbindOK' hcheck
                                    have hrun : evalCallArgs prog (n + 1) st bindingsIn pendingR
                                        ({ name := pname, ty := pty, mode := ParamMode.shared } :: ps)
                                        ((ParamMode.shared, Expr.place pl) :: restArgs) =
                                        evalCallArgs prog n (st.addSharedBorrowT pl.root)
                                          (bindingsIn ++ [(pname, subj)])
                                          ((pl.root, BorrowKind.shared) :: pendingR) ps restArgs := by
                                      simp [evalCallArgs, hpr, hrtcond, hread, pr, subj]
                                    rw [hrun]
                                    generalize hrecRes :
                                      evalCallArgs prog n (st.addSharedBorrowT pl.root)
                                        (bindingsIn ++ [(pname, subj)])
                                        ((pl.root, BorrowKind.shared) :: pendingR) ps restArgs = recRes
                                      at hrec ⊢
                                    cases recRes with
                                    | ok stOut bOut pOut =>
                                        have hinv := ArgsSpec.ok_inv hrec
                                        rcases hinv with
                                          ⟨frO, hgO, hfrO, hfO, hpO, hmapO, hbindO⟩
                                        refine ArgsSpec.ok hgO hfrO hfO hpO ?_ hbindO
                                        rw [hmapO]
                                        simp only [List.map_append, List.map_cons, List.map_nil,
                                          List.append_assoc, List.singleton_append, List.append_nil, subj, paramInfo,
                                          paramPerm]
                                    | failed f =>
                                        cases f with
                                        | val sts rvs => cases hrec
                                        | panic sts =>
                                            have hinv := ArgsSpec.panic_inv hrec
                                            rcases hinv with ⟨frO, hgO, hfrO⟩
                                            exact ArgsSpec.panic hgO hfrO
                                        | abort sts =>
                                            have hinv := ArgsSpec.abort_inv hrec
                                            rcases hinv with ⟨frO, hgO, hfrO⟩
                                            exact ArgsSpec.abort hgO hfrO
                                        | noFuel sts =>
                                            have hgO := ArgsSpec.noFuel_inv hrec
                                            exact ArgsSpec.noFuel hgO
                                        | fault sts => cases hrec
                                  · rw [if_neg hcond] at hcheck
                                    simp at hcheck
                      | _ => simp [checkCallArgs] at hcheck
                  | inout => simp [checkCallArgs] at hcheck
                  | take => simp [checkCallArgs] at hcheck
              | inout =>
                  cases pmode with
                  | shared => simp [checkCallArgs] at hcheck
                  | inout =>
                      cases e with
                      | place pl =>
                          simp only [checkCallArgs] at hcheck
                          by_cases hpath : (!pl.path.isEmpty) = true
                          · rw [if_pos hpath] at hcheck
                            simp at hcheck
                          · rw [if_neg hpath] at hcheck
                            have hpathFalse : (!pl.path.isEmpty) = false := by
                              cases hb : pl.path.isEmpty <;> simp_all
                            have hpathEmpty : pl.path = [] :=
                              List.isEmpty_iff.mp (by simpa using hpathFalse)
                            cases hlk : lookupName ctx pl.root with
                            | none => simp [hlk] at hcheck
                            | some info =>
                                simp only [hlk] at hcheck
                                by_cases hcond :
                                    (tyBeqF (ck' + 1) info.ty pty &&
                                      decide (info.mode = Mode.own) &&
                                      info.mutable &&
                                      (decide (info.perm = Perm.owned) ||
                                       decide (info.perm = Perm.exclusive)) &&
                                      (info.sharedBorrows == 0) &&
                                      !info.exclusiveBorrowed) = true
                                · rw [if_pos hcond] at hcheck
                                  have hcond' := hcond
                                  simp only [Bool.and_eq_true] at hcond'
                                  rcases hcond' with
                                    ⟨⟨⟨⟨⟨htyh, hmodeh⟩, hmut⟩, hpermb⟩, hzeroh⟩, hexclh⟩
                                  have hteq : info.ty = pty :=
                                    tyBeqF_sound (ck' + 1) info.ty pty htyh
                                  have hmode : info.mode = Mode.own :=
                                    of_decide_eq_true hmodeh
                                  have hzero : info.sharedBorrows = 0 :=
                                    beq_iff_eq.mp hzeroh
                                  have hexcl : info.exclusiveBorrowed = false := by
                                    simpa using hexclh
                                  obtain ⟨b, hb, hbinfo⟩ :=
                                    FrameCtxEq.lookup_ctx_some hctx hlk
                                  have hlb : st.lookupBinding pl.root = some b := by
                                    simp only [State.lookupBinding, hframes]
                                    exact hb
                                  have hptInfo : Ty.pathType info.ty pl.path = some info.ty := by
                                    rw [hpathEmpty]; rfl
                                  have hpr : st.resolvePlace pl =
                                      some { root := pl.root, binding := b,
                                             path := pl.path, ty := info.ty } := by
                                    simp only [State.resolvePlace, hlb, hbinfo, hptInfo]
                                  have hbOK := StateGood.lookupBinding_ok hgood hlb
                                  have hmodeb : b.info.mode = Mode.own := by
                                    rw [hbinfo]; exact hmode
                                  rcases BindingOK.own hbOK hmodeb with
                                    ⟨v, hval, hvty, hwf, hcap⟩
                                  have hmutb : b.info.mutable = true := by
                                    rw [hbinfo]; exact hmut
                                  have hpermbB :
                                      (decide (b.info.perm = Perm.owned) ||
                                       decide (b.info.perm = Perm.exclusive)) = true := by
                                    rw [hbinfo]; exact hpermb
                                  have hzerob : b.info.sharedBorrows = 0 := by
                                    rw [hbinfo]; exact hzero
                                  have hexclb : b.info.exclusiveBorrowed = false := by
                                    rw [hbinfo]; exact hexcl
                                  have hrtcond :
                                      (decide (b.info.mode = Mode.own) && b.info.mutable &&
                                        (decide (b.info.perm = Perm.owned) ||
                                         decide (b.info.perm = Perm.exclusive)) &&
                                        decide (b.info.sharedBorrows = 0) &&
                                        !b.info.exclusiveBorrowed) = true := by
                                    simp [hmodeb, hmutb, hpermbB, hzerob, hexclb]
                                  let subj : Binding :=
                                    { info :=
                                        { ty := pty, perm := .exclusive, mode := .own
                                        , mutable := true, sharedBorrows := 0
                                        , exclusiveBorrowed := false }
                                    , value := some v }
                                  rcases addExclusiveBorrowT_frames_ctx hctx hframes hlk hb hbinfo
                                      hmode hmut hpermb hzero hexcl with
                                    ⟨fr1, hst1eq, hctx1⟩
                                  have hg1 : StateGood init (st.addExclusiveBorrowT pl.root) :=
                                    StateGood.addExclusiveBorrowT hgood
                                  have hfr1 : (st.addExclusiveBorrowT pl.root).frames = fr1 :: rest := by
                                    rw [hst1eq]
                                  have htySub : v.ty = pty := by
                                    rw [hvty, hbinfo, hteq]
                                  have hsubjOK : BindingOK init subj := by
                                    apply BindingOK.ofOwn
                                    · rfl
                                    · rfl
                                    · simpa [subj] using htySub
                                    · exact hwf
                                    · exact hcap
                                  have hbindOK' : ∀ q ∈ bindingsIn ++ [(pname, subj)],
                                      BindingOK init q.2 := by
                                    intro q hq
                                    simp only [List.mem_append, List.mem_singleton] at hq
                                    rcases hq with hqin | hqeq
                                    · exact hbindOK q hqin
                                    · rw [hqeq]; exact hsubjOK
                                  have hpend' : ((pl.root, BorrowKind.exclusive) :: pendingR) =
                                      ((pl.root, BorrowKind.exclusive) :: pendingS) := by
                                    rw [hpend]
                                  have hrec := ih.callArgs prog funcs ck' u
                                    (updateName ctx pl.root
                                      (fun i => { i with exclusiveBorrowed := true }))
                                    ((pl.root, BorrowKind.exclusive) :: pendingS)
                                    ((pl.root, BorrowKind.exclusive) :: pendingR)
                                    ps restArgs ctxP pendingP init
                                    (st.addExclusiveBorrowT pl.root)
                                    (bindingsIn ++ [(pname, subj)]) fr1 rest
                                    hfuncs hg hg1 hfr1 hctx1 hpend' hbindOK' hcheck
                                  have hrun : evalCallArgs prog (n + 1) st bindingsIn pendingR
                                      ({ name := pname, ty := pty, mode := ParamMode.inout } :: ps)
                                      ((ParamMode.inout, Expr.place pl) :: restArgs) =
                                      evalCallArgs prog n (st.addExclusiveBorrowT pl.root)
                                        (bindingsIn ++ [(pname, subj)])
                                        ((pl.root, BorrowKind.exclusive) :: pendingR) ps restArgs := by
                                    simp [evalCallArgs, hpathFalse, hpr, hrtcond, hval, subj]
                                  rw [hrun]
                                  generalize hrecRes :
                                    evalCallArgs prog n (st.addExclusiveBorrowT pl.root)
                                      (bindingsIn ++ [(pname, subj)])
                                      ((pl.root, BorrowKind.exclusive) :: pendingR) ps restArgs = recRes
                                    at hrec ⊢
                                  cases recRes with
                                  | ok stOut bOut pOut =>
                                      have hinv := ArgsSpec.ok_inv hrec
                                      rcases hinv with
                                        ⟨frO, hgO, hfrO, hfO, hpO, hmapO, hbindO⟩
                                      refine ArgsSpec.ok hgO hfrO hfO hpO ?_ hbindO
                                      rw [hmapO]
                                      simp only [List.map_append, List.map_cons, List.map_nil,
                                        List.append_assoc, List.singleton_append, List.append_nil, subj, paramInfo,
                                        paramPerm]
                                  | failed f =>
                                      cases f with
                                      | val sts rvs => cases hrec
                                      | panic sts =>
                                          have hinv := ArgsSpec.panic_inv hrec
                                          rcases hinv with ⟨frO, hgO, hfrO⟩
                                          exact ArgsSpec.panic hgO hfrO
                                      | abort sts =>
                                          have hinv := ArgsSpec.abort_inv hrec
                                          rcases hinv with ⟨frO, hgO, hfrO⟩
                                          exact ArgsSpec.abort hgO hfrO
                                      | noFuel sts =>
                                          have hgO := ArgsSpec.noFuel_inv hrec
                                          exact ArgsSpec.noFuel hgO
                                      | fault sts => cases hrec
                                · rw [if_neg hcond] at hcheck
                                  simp at hcheck
                      | _ => simp [checkCallArgs] at hcheck
                  | take => simp [checkCallArgs] at hcheck
              | take =>
                  cases pmode with
                  | shared => simp [checkCallArgs] at hcheck
                  | inout => simp [checkCallArgs] at hcheck
                  | take =>
                      simp only [checkCallArgs] at hcheck
                      cases hce : checkExpr funcs ck' u ctx e with
                      | error err => simp [hce] at hcheck
                      | ok res =>
                          rcases res with ⟨Te, ctx1⟩
                          simp only [hce] at hcheck
                          by_cases hty : tyBeqF (ck' + 1) Te pty = true
                          · rw [if_pos hty] at hcheck
                            have hsp := ih.expr prog funcs ck' u ctx e Te ctx1 init st fr rest
                              hfuncs hg hgood hframes hctx hce
                            simp only [evalCallArgs]
                            generalize hresE : evalExpr prog n st e = evalRes at hsp ⊢
                            cases evalRes with
                            | val st1 rv =>
                                simp only
                                have hinv := EvalSpec.val_inv hsp
                                rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                                let subj : Binding :=
                                  { info :=
                                      { ty := pty, perm := .owned, mode := .own
                                      , mutable := false, sharedBorrows := 0
                                      , exclusiveBorrowed := false }
                                  , value := some rv.val }
                                have htySub : rv.val.ty = pty := by
                                  rw [hrv.1, tyBeqF_sound (ck' + 1) Te pty hty]
                                have hsubjOK : BindingOK init subj := by
                                  apply BindingOK.ofOwn
                                  · rfl
                                  · rfl
                                  · simpa [subj] using htySub
                                  · exact hrv.2.1
                                  · exact hrv.2.2
                                have hbindOK' : ∀ q ∈ bindingsIn ++ [(pname, subj)],
                                    BindingOK init q.2 := by
                                  intro q hq
                                  simp only [List.mem_append, List.mem_singleton] at hq
                                  rcases hq with hqin | hqeq
                                  · exact hbindOK q hqin
                                  · rw [hqeq]; exact hsubjOK
                                have hrec := ih.callArgs prog funcs ck' u ctx1
                                  pendingS pendingR ps restArgs ctxP pendingP init st1
                                  (bindingsIn ++ [(pname, subj)]) fr1 rest
                                  hfuncs hg hg1 hfr1 hcx1 hpend hbindOK' hcheck
                                generalize hrecRes :
                                  evalCallArgs prog n st1 (bindingsIn ++ [(pname, subj)])
                                    pendingR ps restArgs = recRes at hrec ⊢
                                cases recRes with
                                | ok stOut bOut pOut =>
                                    have hinv2 := ArgsSpec.ok_inv hrec
                                    rcases hinv2 with
                                      ⟨frO, hgO, hfrO, hfO, hpO, hmapO, hbindO⟩
                                    refine ArgsSpec.ok hgO hfrO hfO hpO ?_ hbindO
                                    rw [hmapO]
                                    simp only [List.map_append, List.map_cons, List.map_nil,
                                      List.append_assoc, List.singleton_append, List.append_nil, subj, paramInfo,
                                      paramPerm]
                                | failed f =>
                                    cases f with
                                    | val sts rvs => cases hrec
                                    | panic sts =>
                                        have hinv2 := ArgsSpec.panic_inv hrec
                                        rcases hinv2 with ⟨frO, hgO, hfrO⟩
                                        exact ArgsSpec.panic hgO hfrO
                                    | abort sts =>
                                        have hinv2 := ArgsSpec.abort_inv hrec
                                        rcases hinv2 with ⟨frO, hgO, hfrO⟩
                                        exact ArgsSpec.abort hgO hfrO
                                    | noFuel sts =>
                                        have hgO := ArgsSpec.noFuel_inv hrec
                                        exact ArgsSpec.noFuel hgO
                                    | fault sts => cases hrec
                            | panic st1 =>
                                simp only
                                have hinv := EvalSpec.panic_inv hsp
                                rcases hinv with ⟨fr1, hg1, hfr1⟩
                                have hrelGood := StateGood.releasePendingT st1 pendingR hg1
                                rcases releasePendingT_frames st1 pendingR fr1 rest hfr1 with
                                  ⟨frO, hfrO⟩
                                change ArgsSpec init bindingsIn
                                  ({ name := pname, ty := pty, mode := ParamMode.take } :: ps)
                                  ctxP pendingP rest
                                  (.failed (.panic (st1.releasePendingT pendingR)))
                                exact ArgsSpec.panic hrelGood hfrO
                            | abort st1 =>
                                simp only
                                have hinv := EvalSpec.abort_inv hsp
                                rcases hinv with ⟨fr1, hg1, hfr1⟩
                                have hrelGood := StateGood.releasePendingT st1 pendingR hg1
                                rcases releasePendingT_frames st1 pendingR fr1 rest hfr1 with
                                  ⟨frO, hfrO⟩
                                change ArgsSpec init bindingsIn
                                  ({ name := pname, ty := pty, mode := ParamMode.take } :: ps)
                                  ctxP pendingP rest
                                  (.failed (.abort (st1.releasePendingT pendingR)))
                                exact ArgsSpec.abort hrelGood hfrO
                            | noFuel st1 =>
                                simp only
                                have hg1 := EvalSpec.noFuel_inv hsp
                                change ArgsSpec init bindingsIn
                                  ({ name := pname, ty := pty, mode := ParamMode.take } :: ps)
                                  ctxP pendingP rest (.failed (.noFuel st1))
                                exact ArgsSpec.noFuel hg1
                            | fault st1 => cases hsp
                          · rw [if_neg hty] at hcheck
                            simp at hcheck

theorem StateGood.setUnsafeEvents {init : CapScope} {st : State} {evs : List Name}
    (hg : StateGood init st) :
    StateGood init { st with unsafeEvents := evs } := by
  rcases hg with ⟨hfr, hcap⟩
  exact ⟨hfr, hcap⟩

theorem letBodySound_succ {n : Nat} (ih : SoundAt n) : LetBodySound (n + 1) := by
  intro prog funcs ck u ctx x body T ctxExt init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  have hsp := ih.expr prog funcs ck u ctx body T ctxExt init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  simp only [evalLetBody]
  generalize hr : evalExpr prog n st body = res at hsp ⊢
  cases res with
  | val st1 rv =>
      simp only
      have hinv := EvalSpec.val_inv hsp
      rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
      have hfrR : (st1.removeBindingT x).frames =
          { fr1 with bindings := removeName fr1.bindings x } :: rest := by
        simp [State.removeBindingT, hfr1]
      change EvalSpec init T (removeName ctxExt x) rest
        (.val (st1.removeBindingT x) rv)
      exact EvalSpec.val (StateGood.removeBindingT hg1 x) hrv hfrR
        (FrameCtxEq.remove hcx1 x)
  | panic st1 =>
      simp only
      have hinv := EvalSpec.panic_inv hsp
      rcases hinv with ⟨fr1, hg1, hfr1⟩
      have hfrR : (st1.removeBindingT x).frames =
          { fr1 with bindings := removeName fr1.bindings x } :: rest := by
        simp [State.removeBindingT, hfr1]
      change EvalSpec init T (removeName ctxExt x) rest
        (.panic (st1.removeBindingT x))
      exact EvalSpec.panic (StateGood.removeBindingT hg1 x) hfrR
  | abort st1 =>
      simp only
      have hinv := EvalSpec.abort_inv hsp
      rcases hinv with ⟨fr1, hg1, hfr1⟩
      have hfrR : (st1.removeBindingT x).frames =
          { fr1 with bindings := removeName fr1.bindings x } :: rest := by
        simp [State.removeBindingT, hfr1]
      change EvalSpec init T (removeName ctxExt x) rest
        (.abort (st1.removeBindingT x))
      exact EvalSpec.abort (StateGood.removeBindingT hg1 x) hfrR
  | noFuel st1 =>
      simp only
      have hg1 := EvalSpec.noFuel_inv hsp
      change EvalSpec init T (removeName ctxExt x) rest (.noFuel st1)
      exact EvalSpec.noFuel hg1
  | fault st1 => cases hsp

theorem evalTrust_sound_from_list {n : Nat} (ih : SoundAt n)
    {prog : Program} {funcs : List (Name × FunDef)} {ck : Nat} {u : Bool}
    {ctx : Ctx} {name : Name} {args : List Expr} {Ts : List Ty} {ctx2 : Ctx}
    {init : CapScope} {st : State} {fr : Frame} {rest : List Frame}
    (hfuncs : prog.funcs = funcs) (hg : FuncsGood funcs)
    (hgood : StateGood init st) (hframes : st.frames = fr :: rest)
    (hctx : FrameCtxEq ctx fr.bindings)
    (hlist : checkExprList funcs ck u ctx args = .ok (Ts, ctx2)) :
    EvalSpec init .unit ctx2 rest (evalTrust prog (n + 1) st name args) := by
  have hgood0 : StateGood init { st with unsafeEvents := name :: st.unsafeEvents } :=
    StateGood.setUnsafeEvents hgood
  have hframes0 : ({ st with unsafeEvents := name :: st.unsafeEvents } : State).frames =
      fr :: rest := by simpa using hframes
  have hls := ih.exprList prog funcs ck u ctx args Ts ctx2 init
    { st with unsafeEvents := name :: st.unsafeEvents } fr rest
    hfuncs hg hgood0 hframes0 hctx hlist
  simp only [evalTrust]
  generalize hl :
    evalExprList prog n { st with unsafeEvents := name :: st.unsafeEvents } args = res
    at hls ⊢
  cases res with
  | ok st1 vals =>
      simp only
      have hinv := EListSpec.ok_inv hls
      rcases hinv with ⟨fr1, hg1, hrvls, hfr1, hcx1⟩
      change EvalSpec init .unit ctx2 rest (.val st1 { val := .unit })
      exact EvalSpec.val hg1
        ⟨rfl, TVal.WellFormed.unit, TVal.CapBounded.unit⟩ hfr1 hcx1
  | failed f =>
      cases f with
      | val st1 rv => cases hls
      | panic st1 =>
          simp only
          have hinv := EListSpec.panic_inv hls
          rcases hinv with ⟨fr1, hg1, hfr1⟩
          change EvalSpec init .unit ctx2 rest (.panic st1)
          exact EvalSpec.panic hg1 hfr1
      | abort st1 =>
          simp only
          have hinv := EListSpec.abort_inv hls
          rcases hinv with ⟨fr1, hg1, hfr1⟩
          change EvalSpec init .unit ctx2 rest (.abort st1)
          exact EvalSpec.abort hg1 hfr1
      | noFuel st1 =>
          simp only
          have hg1 := EListSpec.noFuel_inv hls
          change EvalSpec init .unit ctx2 rest (.noFuel st1)
          exact EvalSpec.noFuel hg1
      | fault st1 => cases hls

theorem trustSound_succ {n : Nat} (ih : SoundAt n) : TrustSound (n + 1) := by
  intro prog funcs ck u ctx name args Ts ctx2 init st fr rest
    hfuncs hg hgood hframes hctx hlist
  exact evalTrust_sound_from_list ih hfuncs hg hgood hframes hctx hlist

theorem releaseOneSharedT_frameCtxEq {st : State} {fr : Frame} {rest : List Frame}
    {ctx : Ctx} {ctxOut : Ctx} {root : Name}
    (hfr : st.frames = fr :: rest)
    (hctx : FrameCtxEq ctx fr.bindings)
    (hrel : releaseBorrows ctx [(root, BorrowKind.shared)] = .ok ctxOut) :
    ∃ fr', (st.releaseOneSharedT root).frames = fr' :: rest ∧
      FrameCtxEq ctxOut fr'.bindings := by
  rcases releaseBorrows_single_shared hrel with ⟨li, hlk, hliNe, hctxOut⟩
  obtain ⟨b, hb, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hlk
  have hstlook : st.lookupBinding root = some b := by
    simp only [State.lookupBinding, hfr]
    exact hb
  have hnz : b.info.sharedBorrows ≠ 0 := by
    rw [hbinfo]; exact hliNe
  let f : LocalInfo → LocalInfo :=
    fun i => { i with sharedBorrows := i.sharedBorrows - 1 }
  let newB : Binding := { b with info := f b.info }
  let fr1 : Frame := { fr with bindings := updateName fr.bindings root (fun _ => newB) }
  have hstep : st.releaseOneSharedT root = st.setBindingT root newB := by
    unfold State.releaseOneSharedT
    simp only [hstlook]
    rw [if_neg (by intro h0; exact hnz h0)]
  have hfr1 : (st.setBindingT root newB).frames = fr1 :: rest := by
    simp [State.setBindingT, hfr, fr1]
  have hctxBase := FrameCtxEq.setBinding_updateInfo hctx hlk hb (by rfl : newB.info = f b.info)
  refine ⟨fr1, ?_, ?_⟩
  · rw [hstep]
    exact hfr1
  · rw [hctxOut]
    simpa [fr1, f] using hctxBase

theorem capOpSound_succ {n : Nat} (ih : SoundAt n) : CapOpSound (n + 1) := by
  intro prog funcs ck u ctx croot op args T ctx' init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  cases ck with
  | zero =>
      simp [checkExpr] at hcheck
  | succ ck' =>
      simp only [checkExpr] at hcheck
      by_cases hpath : (!croot.path.isEmpty) = true
      · rw [if_pos hpath] at hcheck
        simp at hcheck
      · rw [if_neg hpath] at hcheck
        have hpathFalse : (!croot.path.isEmpty) = false := by
          cases h : croot.path.isEmpty <;> simp_all
        cases hlk : lookupName ctx croot.root with
        | none => simp [hlk] at hcheck
        | some info =>
            simp only [hlk] at hcheck
            cases htyinfo : info.ty with
            | cap kind =>
                simp only [htyinfo] at hcheck
                by_cases hcond :
                    (decide (info.mode = Mode.own) && !info.exclusiveBorrowed &&
                      kind.ops.contains op) = true
                · rw [if_pos hcond] at hcheck
                  have hcond' := hcond
                  simp only [Bool.and_eq_true] at hcond'
                  rcases hcond' with ⟨⟨hmodeh, hexclh⟩, hoph⟩
                  have hmode : info.mode = Mode.own := of_decide_eq_true hmodeh
                  have hexcl : info.exclusiveBorrowed = false := by simpa using hexclh
                  have hmem : op ∈ kind.ops := List.contains_iff.mp hoph
                  cases hce : checkExprList funcs ck' u
                      (updateName ctx croot.root
                        (fun i => { i with sharedBorrows := i.sharedBorrows + 1 })) args with
                  | error err => simp [hce] at hcheck
                  | ok resArg =>
                      rcases resArg with ⟨Ts, ctx2⟩
                      simp only [hce] at hcheck
                      cases hrel : releaseBorrows ctx2 [(croot.root, BorrowKind.shared)] with
                      | error err => simp [hrel] at hcheck
                      | ok ctxOut =>
                          simp only [hrel] at hcheck
                          injection hcheck with hpair
                          injection hpair with hT hCtx
                          subst hT
                          subst hCtx
                          obtain ⟨b, hb, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hlk
                          have hstlook : st.lookupBinding croot.root = some b := by
                            simp only [State.lookupBinding, hframes]
                            exact hb
                          have hbOK := StateGood.lookupBinding_ok hgood hstlook
                          have hmodeb : b.info.mode = Mode.own := by
                            rw [hbinfo]; exact hmode
                          have hexclb : b.info.exclusiveBorrowed = false := by
                            rw [hbinfo]; exact hexcl
                          rcases BindingOK.own hbOK hmodeb with
                            ⟨v, hval, hvty, hwf, hcapv⟩
                          have hvcapTy : v.ty = Ty.cap kind := by
                            rw [hvty, hbinfo, htyinfo]
                          rcases TVal.cap_of_wellFormed hwf hvcapTy with ⟨scope, hvscope⟩
                          subst v
                          have hscopeBounded : ∀ x, x ∈ scope → x ∈ init.scopeOf kind :=
                            TVal.cap_scope_bounded hcapv
                          rcases addSharedBorrowT_frames_ctx hctx hframes hlk hb hbinfo
                              hmode hexcl with ⟨fr1, hst1eq, hctx1⟩
                          have hg1 : StateGood init (st.addSharedBorrowT croot.root) :=
                            StateGood.addSharedBorrowT hgood
                          have hfr1 : (st.addSharedBorrowT croot.root).frames = fr1 :: rest := by
                            rw [hst1eq]
                          have hls := ih.exprList prog funcs ck' u
                            (updateName ctx croot.root
                              (fun i => { i with sharedBorrows := i.sharedBorrows + 1 }))
                            args Ts ctx2 init (st.addSharedBorrowT croot.root)
                            fr1 rest hfuncs hg hg1 hfr1 hctx1 hce
                          simp [evalCapOp, hpathFalse, hstlook, hbinfo, htyinfo,
                            hmode, hexcl, hmem, hval]
                          generalize hl :
                            evalExprList prog n (st.addSharedBorrowT croot.root) args = res
                            at hls ⊢
                          cases res with
                          | ok st2 vals =>
                              simp only
                              have hinv := EListSpec.ok_inv hls
                              rcases hinv with ⟨fr2, hg2, hrvls, hfr2, hcx2⟩
                              rcases releaseOneSharedT_frameCtxEq hfr2 hcx2 hrel with
                                ⟨fr3, hfr3, hcx3⟩
                              have hgs2 : StateGood init (st2.releaseOneSharedT croot.root) :=
                                StateGood.releaseOneSharedT hg2
                              have hentry : CapLogEntryBounded init (kind, op, scope) := by
                                unfold CapLogEntryBounded
                                exact hscopeBounded
                              have hgsFinal : StateGood init
                                  { st2.releaseOneSharedT croot.root with
                                    capLog := (kind, op, scope) ::
                                      (st2.releaseOneSharedT croot.root).capLog } :=
                                StateGood.addCapLog hgs2 hentry
                              have hfrFinal :
                                  ({ st2.releaseOneSharedT croot.root with
                                     capLog := (kind, op, scope) ::
                                       (st2.releaseOneSharedT croot.root).capLog }).frames =
                                    fr3 :: rest := by
                                simpa using hfr3
                              change EvalSpec init .unit ctxOut rest
                                (.val { st2.releaseOneSharedT croot.root with
                                    capLog := (kind, op, scope) ::
                                      (st2.releaseOneSharedT croot.root).capLog }
                                  { val := .unit })
                              exact EvalSpec.val hgsFinal
                                ⟨rfl, TVal.WellFormed.unit, TVal.CapBounded.unit⟩
                                hfrFinal hcx3
                          | failed f =>
                              cases f with
                              | val st2 rv => cases hls
                              | panic st2 =>
                                  simp only
                                  have hinv := EListSpec.panic_inv hls
                                  rcases hinv with ⟨fr2, hg2, hfr2⟩
                                  have hgs2 : StateGood init (st2.releaseOneSharedT croot.root) :=
                                    StateGood.releaseOneSharedT hg2
                                  rcases releaseOneSharedT_frames (root := croot.root) hfr2 with
                                    ⟨fr3, hfr3⟩
                                  change EvalSpec init .unit ctxOut rest
                                    (.panic (st2.releaseOneSharedT croot.root))
                                  exact EvalSpec.panic hgs2 hfr3
                              | abort st2 =>
                                  simp only
                                  have hinv := EListSpec.abort_inv hls
                                  rcases hinv with ⟨fr2, hg2, hfr2⟩
                                  have hgs2 : StateGood init (st2.releaseOneSharedT croot.root) :=
                                    StateGood.releaseOneSharedT hg2
                                  rcases releaseOneSharedT_frames (root := croot.root) hfr2 with
                                    ⟨fr3, hfr3⟩
                                  change EvalSpec init .unit ctxOut rest
                                    (.abort (st2.releaseOneSharedT croot.root))
                                  exact EvalSpec.abort hgs2 hfr3
                              | noFuel st2 =>
                                  simp only
                                  have hg2 := EListSpec.noFuel_inv hls
                                  have hgs2 : StateGood init (st2.releaseOneSharedT croot.root) :=
                                    StateGood.releaseOneSharedT hg2
                                  change EvalSpec init .unit ctxOut rest
                                    (.noFuel (st2.releaseOneSharedT croot.root))
                                  exact EvalSpec.noFuel hgs2
                              | fault st2 => cases hls
                · rw [if_neg hcond] at hcheck
                  simp at hcheck
            | _ => simp [htyinfo] at hcheck

theorem callSound_succ {n : Nat} (ih : SoundAt n) : CallSound (n + 1) := by
  intro prog funcs ck u ctx f args T ctx' init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  cases ck with
  | zero =>
      simp [checkExpr] at hcheck
  | succ ck' =>
      simp only [checkExpr] at hcheck
      cases hfind : lookupName funcs f with
      | none => simp [hfind] at hcheck
      | some fd =>
          simp only [hfind] at hcheck
          by_cases hunsafe : (fd.sig.isUnsafe && !u) = true
          · rw [if_pos hunsafe] at hcheck
            simp at hcheck
          · rw [if_neg hunsafe] at hcheck
            cases hargs : checkCallArgs funcs ck' u ctx [] fd.sig.params args with
            | error err => simp [hargs] at hcheck
            | ok resArg =>
                rcases resArg with ⟨ctxP, pending⟩
                simp only [hargs] at hcheck
                cases hrel : releaseBorrows ctxP pending with
                | error err => simp [hrel] at hcheck
                | ok ctxOut =>
                    simp only [hrel] at hcheck
                    injection hcheck with hpair
                    injection hpair with hT hCtx
                    subst hT
                    subst hCtx
                    have hargsSpec := ih.callArgs prog funcs ck' u ctx [] [] fd.sig.params
                      args ctxP pending init st [] fr rest hfuncs hg hgood hframes hctx
                      rfl (by intro p hp; simp at hp) hargs
                    have hfindProg : lookupName prog.funcs f = some fd := by
                      rw [hfuncs]; exact hfind
                    simp only [evalCall, hfindProg]
                    generalize hcallRes :
                      evalCallArgs prog n st [] [] fd.sig.params args = callRes
                      at hargsSpec ⊢
                    cases callRes with
                    | ok stArgs bindingsOut pendingOut =>
                        simp only
                        have hinv := ArgsSpec.ok_inv hargsSpec
                        rcases hinv with
                          ⟨frA, hgA, hfrA, hctxA, hpendOut, hmap, hbindOut⟩
                        have hmap' : bindingsOut.map (fun p => (p.1, p.2.info)) =
                            fd.sig.params.map (fun p => (p.name, paramInfo p)) := by
                          simpa using hmap
                        have hmem : (f, fd) ∈ funcs := lookupName_some_mem hfind
                        have hspec := hg f fd hmem
                        rcases hspec.evals with
                          ⟨ckBody, Tbody, ctxBody, hbodyCheck, hretEq⟩
                        have hbindUnique := namesUnique_of_map_info hmap' hspec.paramsInfoUnique
                        let calleeFr : Frame := { func := f, bindings := bindingsOut }
                        have hcalleeOK : FrameOK init calleeFr :=
                          ⟨hbindUnique, by intro p hp; exact hbindOut p hp⟩
                        let ctxParams : Ctx :=
                          fd.sig.params.map (fun p => (p.name, paramInfo p))
                        have hctxParams : FrameCtxEq ctxParams bindingsOut := by
                          unfold FrameCtxEq ctxParams
                          exact hmap'
                        let stPush : State :=
                          { stArgs with frames := calleeFr :: stArgs.frames }
                        have hgPush : StateGood init stPush :=
                          StateGood.push hgA hcalleeOK
                        have hframesPush : stPush.frames = calleeFr :: (frA :: rest) := by
                          simp [stPush, hfrA]
                        have hbodyEval := ih.expr prog funcs ckBody fd.sig.isUnsafe
                          ctxParams fd.body Tbody ctxBody init stPush calleeFr (frA :: rest)
                          hfuncs hg hgPush hframesPush hctxParams hbodyCheck
                        generalize hbodyRes : evalExpr prog n stPush fd.body = bodyRes
                          at hbodyEval ⊢
                        cases bodyRes with
                        | val stBody rv =>
                            simp only
                            have hinvBody := EvalSpec.val_inv hbodyEval
                            rcases hinvBody with ⟨frB, hgB, hrv, hfrB, hcxB⟩
                            have hfrCaller : stBody.popFrameT.frames = frA :: rest := by
                              apply State.popFrameT_frames (fr := frB) (rest := frA :: rest)
                              exact hfrB
                            have hgCaller := StateGood.popFrameT hgB
                            have hrel' : releaseBorrows ctxP pendingOut = .ok ctxOut := by
                              rw [hpendOut]
                              exact hrel
                            rcases State.releasePendingT_frameCtxEq
                              stBody.popFrameT pendingOut frA rest ctxP ctxOut
                              hfrCaller hctxA hrel' with ⟨frF, hfrF, hcxF⟩
                            have hgRel := StateGood.releasePendingT stBody.popFrameT
                              pendingOut hgCaller
                            have hrvRet : RValOK init rv fd.sig.ret := by
                              rcases hrv with ⟨hty, hwf, hcap⟩
                              have hteq : Tbody = fd.sig.ret :=
                                tyBeqF_sound ckBody Tbody fd.sig.ret hretEq
                              exact ⟨by rw [hty, hteq], hwf, hcap⟩
                            change EvalSpec init fd.sig.ret ctxOut rest
                              (.val ((stBody.popFrameT).releasePendingT pendingOut) rv)
                            exact EvalSpec.val hgRel hrvRet hfrF hcxF
                        | panic stBody =>
                            simp only
                            have hinvBody := EvalSpec.panic_inv hbodyEval
                            rcases hinvBody with ⟨frB, hgB, hfrB⟩
                            have hfrCaller : stBody.popFrameT.frames = frA :: rest := by
                              apply State.popFrameT_frames (fr := frB) (rest := frA :: rest)
                              exact hfrB
                            have hgCaller := StateGood.popFrameT hgB
                            have hgRel := StateGood.releasePendingT stBody.popFrameT
                              pendingOut hgCaller
                            rcases releasePendingT_frames (st := stBody.popFrameT)
                                (pending := pendingOut) (fr := frA) (rest := rest)
                                hfrCaller with ⟨frF, hfrF⟩
                            change EvalSpec init fd.sig.ret ctxOut rest
                              (.panic ((stBody.popFrameT).releasePendingT pendingOut))
                            exact EvalSpec.panic hgRel hfrF
                        | abort stBody =>
                            simp only
                            have hinvBody := EvalSpec.abort_inv hbodyEval
                            rcases hinvBody with ⟨frB, hgB, hfrB⟩
                            have hfrCaller : stBody.popFrameT.frames = frA :: rest := by
                              apply State.popFrameT_frames (fr := frB) (rest := frA :: rest)
                              exact hfrB
                            have hgCaller := StateGood.popFrameT hgB
                            have hgRel := StateGood.releasePendingT stBody.popFrameT
                              pendingOut hgCaller
                            rcases releasePendingT_frames (st := stBody.popFrameT)
                                (pending := pendingOut) (fr := frA) (rest := rest)
                                hfrCaller with ⟨frF, hfrF⟩
                            change EvalSpec init fd.sig.ret ctxOut rest
                              (.abort ((stBody.popFrameT).releasePendingT pendingOut))
                            exact EvalSpec.abort hgRel hfrF
                        | noFuel stBody =>
                            simp only
                            have hgB := EvalSpec.noFuel_inv hbodyEval
                            change EvalSpec init fd.sig.ret ctxOut rest (.noFuel stBody)
                            exact EvalSpec.noFuel hgB
                        | fault stBody => cases hbodyEval
                    | failed fcall =>
                        cases fcall with
                        | val stA rv => cases hargsSpec
                        | panic stA =>
                            simp only
                            have hinv := ArgsSpec.panic_inv hargsSpec
                            rcases hinv with ⟨frA, hgA, hfrA⟩
                            change EvalSpec init fd.sig.ret ctxOut rest (.panic stA)
                            exact EvalSpec.panic hgA hfrA
                        | abort stA =>
                            simp only
                            have hinv := ArgsSpec.abort_inv hargsSpec
                            rcases hinv with ⟨frA, hgA, hfrA⟩
                            change EvalSpec init fd.sig.ret ctxOut rest (.abort stA)
                            exact EvalSpec.abort hgA hfrA
                        | noFuel stA =>
                            simp only
                            have hgA := ArgsSpec.noFuel_inv hargsSpec
                            change EvalSpec init fd.sig.ret ctxOut rest (.noFuel stA)
                            exact EvalSpec.noFuel hgA
                        | fault stA => cases hargsSpec

theorem EvalSpec.cast {init : CapScope} {T T' : Ty} {ctx ctx' : Ctx}
    {rest : List Frame} {res : ERes}
    (h : EvalSpec init T ctx rest res) (hT : T = T') (hC : ctx = ctx') :
    EvalSpec init T' ctx' rest res := by
  cases hT
  cases hC
  exact h

theorem checkLetBody_ok :
    ∀ (funcs : List (Name × FunDef)) (ck : Nat) (u : Bool) (ctx : Ctx)
      (x : Name) (li : LocalInfo) (body : Expr) (T : Ty) (ctxOut : Ctx),
      checkLetBody funcs ck u ctx x li body = .ok (T, ctxOut) →
      ∃ (k : Nat) (T0 : Ty) (ctx1 : Ctx),
        checkExpr funcs k u (insertName ctx x li) body = .ok (T0, ctx1) ∧
        T = T0 ∧ ctxOut = removeName ctx1 x := by
  intro funcs ck u ctx x li body T ctxOut h
  cases ck with
  | zero => simp [checkLetBody] at h
  | succ k =>
      simp only [checkLetBody] at h
      cases hce : checkExpr funcs k u (insertName ctx x li) body with
      | error err => simp [hce] at h
      | ok res =>
          rcases res with ⟨T0, ctx1⟩
          simp only [hce] at h
          cases hlk : lookupName ctx1 x with
          | none => simp [hlk] at h
          | some li2 =>
              simp only [hlk] at h
              by_cases hb : (li2.sharedBorrows == 0 && !li2.exclusiveBorrowed) = true
              · rw [if_pos hb] at h
                injection h with hpair
                injection hpair with hT hC
                exact ⟨k, T0, ctx1, hce, hT.symm, hC.symm⟩
              · rw [if_neg hb] at h
                simp at h

theorem TVal.caps_of_wellFormed {v : TVal} (hwf : v.WellFormed)
    (hty : v.ty = Ty.caps) : ∃ authority : CapScope, v = TVal.caps authority := by
  cases hwf with
  | caps a => exact ⟨a, rfl⟩
  | _ => simp_all [TVal.ty]

theorem TVal.variant_wellFormed_of_payload {ty : Ty} {tag : Name}
    {payloads : List Ty} {args : List TVal}
    (hp : variantPayload? ty tag = some payloads)
    (htypes : TVal.TypesMatch args payloads)
    (hwf : ∀ a, a ∈ args → a.WellFormed) :
    (TVal.variant ty tag args).WellFormed := by
  cases ty with
  | option t =>
      simp only [variantPayload?] at hp
      by_cases hNone : (tag == "None") = true
      · rw [if_pos hNone] at hp
        have htag : tag = "None" := beq_iff_eq.mp hNone
        have hpay : payloads = [] := (Option.some.inj hp).symm
        subst hpay
        cases htypes
        rw [htag]
        exact TVal.WellFormed.variantOptionNone
      · rw [if_neg hNone] at hp
        by_cases hSome : (tag == "Some") = true
        · rw [if_pos hSome] at hp
          have htag : tag = "Some" := beq_iff_eq.mp hSome
          have hpay : payloads = [t] := (Option.some.inj hp).symm
          subst hpay
          cases htypes with
          | cons hty htail =>
              cases htail
              rw [htag]
              exact TVal.WellFormed.variantOptionSome (hwf _ (by simp)) hty
        · rw [if_neg hSome] at hp
          simp at hp
  | result t e =>
      simp only [variantPayload?] at hp
      by_cases hOk : (tag == "Ok") = true
      · rw [if_pos hOk] at hp
        have htag : tag = "Ok" := beq_iff_eq.mp hOk
        have hpay : payloads = [t] := (Option.some.inj hp).symm
        subst hpay
        cases htypes with
        | cons hty htail =>
            cases htail
            rw [htag]
            exact TVal.WellFormed.variantResultOk (hwf _ (by simp)) hty
      · rw [if_neg hOk] at hp
        by_cases hErr : (tag == "Err") = true
        · rw [if_pos hErr] at hp
          have htag : tag = "Err" := beq_iff_eq.mp hErr
          have hpay : payloads = [e] := (Option.some.inj hp).symm
          subst hpay
          cases htypes with
          | cons hty htail =>
              cases htail
              rw [htag]
              exact TVal.WellFormed.variantResultErr (hwf _ (by simp)) hty
        · rw [if_neg hErr] at hp
          simp at hp
  | sum vs =>
      simp only [variantPayload?] at hp
      exact TVal.WellFormed.variantSum hp htypes hwf
  | _ => simp [variantPayload?] at hp

theorem TVal.caps_bounded {init : CapScope} {auth : CapScope}
    (h : (TVal.caps auth).CapBounded init) : auth.BoundedBy init := by
  cases h with
  | caps a hb => exact hb

theorem exprSound_succ {n : Nat} (ih : SoundAt n) : ExprSound (n + 1) := by
  intro prog funcs ck u ctx e T ctx' init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  cases ck with
  | zero =>
      simp [checkExpr] at hcheck
  | succ ck' =>
      cases e with
      | lit l =>
          cases l with
          | unit =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init .unit ctx rest (.val st { val := .unit })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.unit, TVal.CapBounded.unit⟩ hframes hctx
          | bool b =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init .bool ctx rest (.val st { val := .bool b })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.bool b, TVal.CapBounded.bool b⟩ hframes hctx
          | int w v =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init (.int w) ctx rest (.val st { val := .int w v })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.int w v, TVal.CapBounded.int w v⟩ hframes hctx
          | f32 bits =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init .f32 ctx rest (.val st { val := .f32 bits })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.f32 bits, TVal.CapBounded.f32 bits⟩ hframes hctx
          | f64 bits =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init .f64 ctx rest (.val st { val := .f64 bits })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.f64 bits, TVal.CapBounded.f64 bits⟩ hframes hctx
          | text s =>
              simp only [checkExpr] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              change EvalSpec init .text ctx rest (.val st { val := .text s })
              exact EvalSpec.val hgood
                ⟨rfl, TVal.WellFormed.text s, TVal.CapBounded.text s⟩ hframes hctx
      | place p =>
          simp only [checkExpr] at hcheck
          simp only [checkPlaceRead] at hcheck
          cases hlk : lookupName ctx p.root with
          | none => simp [hlk] at hcheck
          | some info =>
              simp only [hlk] at hcheck
              cases hpt : Ty.pathType info.ty p.path with
              | none => simp [hpt] at hcheck
              | some t =>
                  simp only [hpt] at hcheck
                  obtain ⟨b, hb, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hlk
                  have hstlook : st.lookupBinding p.root = some b := by
                    simp only [State.lookupBinding, hframes]
                    exact hb
                  have hbOK := StateGood.lookupBinding_ok hgood hstlook
                  have hpr : st.resolvePlace p =
                      some { root := p.root, binding := b, path := p.path, ty := t } := by
                    simp only [State.resolvePlace, hstlook, hbinfo, hpt]
                  by_cases hcopy : t.isCopy = true
                  · rw [if_pos hcopy] at hcheck
                    by_cases hcond :
                        (decide (info.mode = Mode.own) && !info.exclusiveBorrowed) = true
                    · rw [if_pos hcond] at hcheck
                      injection hcheck with hpair
                      injection hpair with hT hC
                      subst hT; subst hC
                      have hcond' := hcond
                      simp only [Bool.and_eq_true] at hcond'
                      rcases hcond' with ⟨hmodeh, hexclh⟩
                      have hmode : info.mode = Mode.own := of_decide_eq_true hmodeh
                      have hexcl : info.exclusiveBorrowed = false := by simpa using hexclh
                      have hmodeb : b.info.mode = Mode.own := by rw [hbinfo]; exact hmode
                      have hexclb : b.info.exclusiveBorrowed = false := by
                        rw [hbinfo]; exact hexcl
                      rcases BindingOK.own hbOK hmodeb with
                        ⟨v, hval, hvty, hwf, hcap⟩
                      have hvtyInfo : v.ty = info.ty := by rw [hvty, hbinfo]
                      have hptv : v.ty.pathType p.path = some t := by
                        rw [hvtyInfo]; exact hpt
                      rcases TVal.getPath_exists_good v p.path t hwf hcap hptv with
                        ⟨sub, hget, hsubty, hsubwf, hsubcap⟩
                      have hread :
                          st.readPlace { root := p.root, binding := b, path := p.path, ty := t } =
                            some sub := by
                        simp [State.readPlace, hval, hget]
                      simp [evalExpr, hpr, hcopy, hmodeb, hexclb, hread]
                      change EvalSpec init t ctx rest (.val st { val := sub })
                      exact EvalSpec.val hgood ⟨hsubty, hsubwf, hsubcap⟩ hframes hctx
                    · rw [if_neg hcond] at hcheck
                      simp at hcheck
                  · have hcopyFalse : t.isCopy = false := by
                      cases h : t.isCopy <;> simp_all
                    rw [if_neg hcopy] at hcheck
                    by_cases hcond :
                        (p.path.isEmpty && decide (info.perm = Perm.owned) &&
                          decide (info.mode = Mode.own) &&
                          (info.sharedBorrows == 0) &&
                          !info.exclusiveBorrowed) = true
                    · rw [if_pos hcond] at hcheck
                      injection hcheck with hpair
                      injection hpair with hT hC
                      subst hT; subst hC
                      have hcond' := hcond
                      simp only [Bool.and_eq_true] at hcond'
                      rcases hcond' with ⟨⟨⟨⟨hpathh, hpermh⟩, hmodeh⟩, hsharedh⟩, hexclh⟩
                      have hzero : info.sharedBorrows = 0 := beq_iff_eq.mp hsharedh
                      have hmode : info.mode = Mode.own := of_decide_eq_true hmodeh
                      have hexcl : info.exclusiveBorrowed = false := by
                        simpa using hexclh
                      have hpathEmpty : p.path = [] := List.isEmpty_iff.mp hpathh
                      have hInfoT : info.ty = t := by
                        rw [hpathEmpty] at hpt
                        simpa [Ty.pathType] using hpt
                      have hmodeb : b.info.mode = Mode.own := by rw [hbinfo]; exact hmode
                      rcases BindingOK.own hbOK hmodeb with
                        ⟨v, hval, hvty, hwf, hcap⟩
                      have hvtyt : v.ty = t := by rw [hvty, hbinfo, hInfoT]
                      let newB : Binding :=
                        { b with info := { b.info with mode := Mode.moved }, value := none }
                      have hbnew : BindingOK init newB := by
                        apply BindingOK.ofNonOwn
                        · simp [newB]
                        · rfl
                      have hgNew := StateGood.setBindingT hgood p.root newB hbnew
                      let fr1 : Frame :=
                        { fr with bindings := updateName fr.bindings p.root (fun _ => newB) }
                      have hfr1 : (st.setBindingT p.root newB).frames = fr1 :: rest := by
                        simp [State.setBindingT, hframes, fr1]
                      have hctxNew :
                          FrameCtxEq
                            (updateName ctx p.root (fun _ => { info with mode := Mode.moved }))
                            fr1.bindings := by
                        have hbase := FrameCtxEq.setBinding hctx p.root newB
                        simpa [newB, hbinfo, fr1] using hbase
                      have hcondRT :
                          (p.path.isEmpty && decide (b.info.perm = Perm.owned) &&
                            decide (b.info.mode = Mode.own) &&
                            decide (b.info.sharedBorrows = 0) &&
                            !b.info.exclusiveBorrowed) = true := by
                        simp [hbinfo, hpathh, hpermh, hmode, hzero, hexcl]
                      simp [evalExpr, hpr, hcopyFalse, hcondRT, hval]
                      change EvalSpec init t
                        (updateName ctx p.root (fun _ => { info with mode := Mode.moved }))
                        rest (.val (st.setBindingT p.root newB) { val := v })
                      exact EvalSpec.val hgNew ⟨hvtyt, hwf, hcap⟩ hfr1 hctxNew
                    · rw [if_neg hcond] at hcheck
                      simp at hcheck
      | unop op e1 =>
          simp only [checkExpr] at hcheck
          cases hce : checkExpr funcs ck' u ctx e1 with
          | error err => simp [hce] at hcheck
          | ok res =>
              rcases res with ⟨Te, ctx1⟩
              simp only [hce] at hcheck
              cases huop : unopResult op Te with
              | none => simp [huop] at hcheck
              | some R =>
                  simp only [huop] at hcheck
                  injection hcheck with hpair
                  injection hpair with hT hC
                  subst hT; subst hC
                  have hsp := ih.expr prog funcs ck' u ctx e1 Te ctx1 init st fr rest
                    hfuncs hg hgood hframes hctx hce
                  simp only [evalExpr]
                  generalize hresE : evalExpr prog n st e1 = resE at hsp ⊢
                  cases resE with
                  | val st1 rv =>
                      simp only
                      have hinv := EvalSpec.val_inv hsp
                      rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                      cases hvu : evalUnopVal op rv.val with
                      | none =>
                          simp only [hvu]
                          change EvalSpec init R ctx1 rest (.panic st1)
                          exact EvalSpec.panic hg1 hfr1
                      | some v =>
                          simp only [hvu]
                          have hvOK := evalUnopVal_sound huop hrv hvu
                          change EvalSpec init R ctx1 rest (.val st1 { val := v })
                          exact EvalSpec.val hg1 hvOK hfr1 hcx1
                  | panic st1 =>
                      simp only
                      have hinv := EvalSpec.panic_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EvalSpec init R ctx1 rest (.panic st1)
                      exact EvalSpec.panic hg1 hfr1
                  | abort st1 =>
                      simp only
                      have hinv := EvalSpec.abort_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EvalSpec init R ctx1 rest (.abort st1)
                      exact EvalSpec.abort hg1 hfr1
                  | noFuel st1 =>
                      simp only
                      have hg1 := EvalSpec.noFuel_inv hsp
                      change EvalSpec init R ctx1 rest (.noFuel st1)
                      exact EvalSpec.noFuel hg1
                  | fault st1 => cases hsp
      | binop op a b =>
          simp only [checkExpr] at hcheck
          cases hca : checkExpr funcs ck' u ctx a with
          | error err => simp [hca] at hcheck
          | ok resa =>
              rcases resa with ⟨Ta, ctx1⟩
              simp only [hca] at hcheck
              cases hcb : checkExpr funcs ck' u ctx1 b with
              | error err => simp [hcb] at hcheck
              | ok resb =>
                  rcases resb with ⟨Tb, ctx2⟩
                  simp only [hcb] at hcheck
                  cases hbres : binopResult (ck' + 1) op Ta Tb with
                  | none => simp [hbres] at hcheck
                  | some R =>
                      simp only [hbres] at hcheck
                      injection hcheck with hpair
                      injection hpair with hT hC
                      subst hT; subst hC
                      have hspA := ih.expr prog funcs ck' u ctx a Ta ctx1 init st fr rest
                        hfuncs hg hgood hframes hctx hca
                      simp only [evalExpr]
                      generalize hresA : evalExpr prog n st a = resA at hspA ⊢
                      cases resA with
                      | val st1 rva =>
                          simp only
                          have hinvA := EvalSpec.val_inv hspA
                          rcases hinvA with ⟨fr1, hg1, hrva, hfr1, hcx1⟩
                          have hspB := ih.expr prog funcs ck' u ctx1 b Tb ctx2 init
                            st1 fr1 rest hfuncs hg hg1 hfr1 hcx1 hcb
                          generalize hresB : evalExpr prog n st1 b = resB at hspB ⊢
                          cases resB with
                          | val st2 rvb =>
                              simp only
                              have hinvB := EvalSpec.val_inv hspB
                              rcases hinvB with ⟨fr2, hg2, hrvb, hfr2, hcx2⟩
                              cases hbval : evalBinopVals op rva.val rvb.val with
                              | none =>
                                  simp only [hbval]
                                  change EvalSpec init R ctx2 rest (.panic st2)
                                  exact EvalSpec.panic hg2 hfr2
                              | some v =>
                                  simp only [hbval]
                                  have hvOK := evalBinopVals_sound hbres hrva hrvb hbval
                                  change EvalSpec init R ctx2 rest (.val st2 { val := v })
                                  exact EvalSpec.val hg2 hvOK hfr2 hcx2
                          | panic st2 =>
                              simp only
                              have hinvB := EvalSpec.panic_inv hspB
                              rcases hinvB with ⟨fr2, hg2, hfr2⟩
                              change EvalSpec init R ctx2 rest (.panic st2)
                              exact EvalSpec.panic hg2 hfr2
                          | abort st2 =>
                              simp only
                              have hinvB := EvalSpec.abort_inv hspB
                              rcases hinvB with ⟨fr2, hg2, hfr2⟩
                              change EvalSpec init R ctx2 rest (.abort st2)
                              exact EvalSpec.abort hg2 hfr2
                          | noFuel st2 =>
                              simp only
                              have hg2 := EvalSpec.noFuel_inv hspB
                              change EvalSpec init R ctx2 rest (.noFuel st2)
                              exact EvalSpec.noFuel hg2
                          | fault st2 => cases hspB
                      | panic st1 =>
                          simp only
                          have hinvA := EvalSpec.panic_inv hspA
                          rcases hinvA with ⟨fr1, hg1, hfr1⟩
                          change EvalSpec init R ctx2 rest (.panic st1)
                          exact EvalSpec.panic hg1 hfr1
                      | abort st1 =>
                          simp only
                          have hinvA := EvalSpec.abort_inv hspA
                          rcases hinvA with ⟨fr1, hg1, hfr1⟩
                          change EvalSpec init R ctx2 rest (.abort st1)
                          exact EvalSpec.abort hg1 hfr1
                      | noFuel st1 =>
                          simp only
                          have hg1 := EvalSpec.noFuel_inv hspA
                          change EvalSpec init R ctx2 rest (.noFuel st1)
                          exact EvalSpec.noFuel hg1
                      | fault st1 => cases hspA
      | seq a b =>
          simp only [checkExpr] at hcheck
          cases hca : checkExpr funcs ck' u ctx a with
          | error err => simp [hca] at hcheck
          | ok resa =>
              rcases resa with ⟨Ta, ctx1⟩
              simp only [hca] at hcheck
              have hspA := ih.expr prog funcs ck' u ctx a Ta ctx1 init st fr rest
                hfuncs hg hgood hframes hctx hca
              simp only [evalExpr]
              generalize hresA : evalExpr prog n st a = resA at hspA ⊢
              cases resA with
              | val st1 rva =>
                  simp only
                  have hinvA := EvalSpec.val_inv hspA
                  rcases hinvA with ⟨fr1, hg1, hrva, hfr1, hcx1⟩
                  have hspB := ih.expr prog funcs ck' u ctx1 b T ctx' init st1 fr1 rest
                    hfuncs hg hg1 hfr1 hcx1 hcheck
                  exact hspB
              | panic st1 =>
                  simp only
                  have hinvA := EvalSpec.panic_inv hspA
                  rcases hinvA with ⟨fr1, hg1, hfr1⟩
                  change EvalSpec init T ctx' rest (.panic st1)
                  exact EvalSpec.panic hg1 hfr1
              | abort st1 =>
                  simp only
                  have hinvA := EvalSpec.abort_inv hspA
                  rcases hinvA with ⟨fr1, hg1, hfr1⟩
                  change EvalSpec init T ctx' rest (.abort st1)
                  exact EvalSpec.abort hg1 hfr1
              | noFuel st1 =>
                  simp only
                  have hg1 := EvalSpec.noFuel_inv hspA
                  change EvalSpec init T ctx' rest (.noFuel st1)
                  exact EvalSpec.noFuel hg1
              | fault st1 => cases hspA
      | letE x mutable tyOpt initOpt body =>
          simp only [checkExpr] at hcheck
          by_cases hfresh : (lookupName ctx x).isSome = true
          · rw [if_pos hfresh] at hcheck
            simp at hcheck
          · rw [if_neg hfresh] at hcheck
            have hxnone : lookupName ctx x = none := by
              cases hx : lookupName ctx x with
              | none => rfl
              | some li => exfalso; apply hfresh; simp [hx]
            cases initOpt with
            | none =>
                cases tyOpt with
                | none => simp at hcheck
                | some T0 =>
                    simp only at hcheck
                    let li : LocalInfo :=
                      { ty := T0, perm := .owned, mode := .uninit
                      , mutable := mutable, sharedBorrows := 0
                      , exclusiveBorrowed := false }
                    rcases checkLetBody_ok funcs ck' u ctx x li body T ctx' hcheck with
                      ⟨kb, Tbody, ctxBody, hbody, hT, hC⟩
                    subst hT; subst hC
                    let bNew : Binding := { info := li, value := none }
                    let st1 : State := st.insertBindingT x bNew
                    let fr1 : Frame :=
                      { fr with bindings := insertName fr.bindings x bNew }
                    have hnone : lookupName (match st.frames with
                        | [] => [] | f :: _ => f.bindings) x = none := by
                      rw [hframes]
                      exact (FrameCtxEq.lookup_none hctx).mpr hxnone
                    have hbOK : BindingOK init bNew := by
                      apply BindingOK.ofNonOwn
                      · simp [bNew, li]
                      · rfl
                    have hg1 := StateGood.insertBindingT hgood x bNew hnone hbOK
                    have hfr1 : st1.frames = fr1 :: rest := by
                      simp [st1, State.insertBindingT, hframes, fr1]
                    have hctx1 : FrameCtxEq (insertName ctx x li) fr1.bindings := by
                      apply FrameCtxEq.insert hctx x li bNew
                      simp [bNew]
                    have hsp := ih.letBody prog funcs kb u (insertName ctx x li) x body
                      T ctxBody init st1 fr1 rest hfuncs hg hg1 hfr1 hctx1 hbody
                    simp only [evalExpr]
                    change EvalSpec init T (removeName ctxBody x) rest
                      (evalLetBody prog n st1 x body)
                    exact hsp
            | some e1 =>
                cases tyOpt with
                | none =>
                    cases hce : checkExpr funcs ck' u ctx e1 with
                    | error err => simp [hce] at hcheck
                    | ok res =>
                        rcases res with ⟨Te, ctx1⟩
                        simp only [hce] at hcheck
                        by_cases hnoneCond : ((lookupName ctx1 x).isNone) = true
                        · rw [if_pos hnoneCond] at hcheck
                          have hx1none : lookupName ctx1 x = none :=
                            Option.isNone_iff_eq_none.mp hnoneCond
                          let li : LocalInfo :=
                            { ty := Te, perm := .owned, mode := .own
                            , mutable := mutable, sharedBorrows := 0
                            , exclusiveBorrowed := false }
                          rcases checkLetBody_ok funcs ck' u ctx1 x li body T ctx' hcheck with
                            ⟨kb, Tbody, ctxBody, hbody, hT, hC⟩
                          subst hT; subst hC
                          have hspRHS := ih.expr prog funcs ck' u ctx e1 Te ctx1 init
                            st fr rest hfuncs hg hgood hframes hctx hce
                          simp only [evalExpr]
                          generalize hres : evalExpr prog n st e1 = res at hspRHS ⊢
                          cases res with
                          | val st1 rv =>
                              simp only
                              have hinv := EvalSpec.val_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                              have hrvTy : rv.val.ty = Te := hrv.1
                              let infoNew : LocalInfo :=
                                { ty := rv.val.ty, perm := .owned, mode := .own
                                , mutable := mutable, sharedBorrows := 0
                                , exclusiveBorrowed := false }
                              let bNew : Binding := { info := infoNew, value := some rv.val }
                              have hinfoEq : bNew.info = li := by
                                simp [bNew, infoNew, li, hrvTy]
                              have hbOK : BindingOK init bNew := by
                                apply BindingOK.ofOwn
                                · rfl
                                · rfl
                                · rfl
                                · exact hrv.2.1
                                · exact hrv.2.2
                              have hnone : lookupName (match st1.frames with
                                  | [] => [] | f :: _ => f.bindings) x = none := by
                                rw [hfr1]
                                exact (FrameCtxEq.lookup_none hcx1).mpr hx1none
                              have hg2 := StateGood.insertBindingT hg1 x bNew hnone hbOK
                              let fr2 : Frame :=
                                { fr1 with bindings := insertName fr1.bindings x bNew }
                              have hfr2 : (st1.insertBindingT x bNew).frames = fr2 :: rest := by
                                simp [State.insertBindingT, hfr1, fr2]
                              have hctx2 :
                                  FrameCtxEq (insertName ctx1 x li) fr2.bindings := by
                                apply FrameCtxEq.insert hcx1 x li bNew hinfoEq
                              have hspBody := ih.letBody prog funcs kb u
                                (insertName ctx1 x li) x body T ctxBody init
                                (st1.insertBindingT x bNew) fr2 rest
                                hfuncs hg hg2 hfr2 hctx2 hbody
                              change EvalSpec init T (removeName ctxBody x) rest
                                (evalLetBody prog n (st1.insertBindingT x bNew) x body)
                              exact hspBody
                          | panic st1 =>
                              simp only
                              have hinv := EvalSpec.panic_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hfr1⟩
                              exact EvalSpec.panic hg1 hfr1
                          | abort st1 =>
                              simp only
                              have hinv := EvalSpec.abort_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hfr1⟩
                              exact EvalSpec.abort hg1 hfr1
                          | noFuel st1 =>
                              simp only
                              have hg1 := EvalSpec.noFuel_inv hspRHS
                              exact EvalSpec.noFuel hg1
                          | fault st1 => cases hspRHS
                        · rw [if_neg hnoneCond] at hcheck
                          simp at hcheck
                | some T0 =>
                    cases hce : checkExpr funcs ck' u ctx e1 with
                    | error err => simp [hce] at hcheck
                    | ok res =>
                        rcases res with ⟨Te, ctx1⟩
                        simp only [hce] at hcheck
                        by_cases hcond :
                            (tyBeqF (ck' + 1) Te T0 &&
                              (lookupName ctx1 x).isNone) = true
                        · rw [if_pos hcond] at hcheck
                          have hcond' := hcond
                          simp only [Bool.and_eq_true] at hcond'
                          rcases hcond' with ⟨htyh, hnoneC⟩
                          have hTeq : Te = T0 := tyBeqF_sound (ck' + 1) Te T0 htyh
                          have hx1none : lookupName ctx1 x = none :=
                            Option.isNone_iff_eq_none.mp hnoneC
                          let li : LocalInfo :=
                            { ty := T0, perm := .owned, mode := .own
                            , mutable := mutable, sharedBorrows := 0
                            , exclusiveBorrowed := false }
                          rcases checkLetBody_ok funcs ck' u ctx1 x li body T ctx' hcheck with
                            ⟨kb, Tbody, ctxBody, hbody, hT, hC⟩
                          subst hT; subst hC
                          have hspRHS := ih.expr prog funcs ck' u ctx e1 Te ctx1 init
                            st fr rest hfuncs hg hgood hframes hctx hce
                          simp only [evalExpr]
                          generalize hres : evalExpr prog n st e1 = res at hspRHS ⊢
                          cases res with
                          | val st1 rv =>
                              simp only
                              have hinv := EvalSpec.val_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                              have hrvTy : rv.val.ty = T0 := by rw [hrv.1, hTeq]
                              let bNew : Binding :=
                                { info := { ty := T0, perm := .owned, mode := .own
                                          , mutable := mutable, sharedBorrows := 0
                                          , exclusiveBorrowed := false }
                                , value := some rv.val }
                              have hbOK : BindingOK init bNew := by
                                apply BindingOK.ofOwn
                                · rfl
                                · rfl
                                · simpa [bNew] using hrvTy
                                · exact hrv.2.1
                                · exact hrv.2.2
                              have hnone : lookupName (match st1.frames with
                                  | [] => [] | f :: _ => f.bindings) x = none := by
                                rw [hfr1]
                                exact (FrameCtxEq.lookup_none hcx1).mpr hx1none
                              have hg2 := StateGood.insertBindingT hg1 x bNew hnone hbOK
                              let fr2 : Frame :=
                                { fr1 with bindings := insertName fr1.bindings x bNew }
                              have hfr2 : (st1.insertBindingT x bNew).frames = fr2 :: rest := by
                                simp [State.insertBindingT, hfr1, fr2]
                              have hctx2 :
                                  FrameCtxEq (insertName ctx1 x li) fr2.bindings := by
                                apply FrameCtxEq.insert hcx1 x li bNew
                                simp [bNew, li]
                              have hspBody := ih.letBody prog funcs kb u
                                (insertName ctx1 x li) x body T ctxBody init
                                (st1.insertBindingT x bNew) fr2 rest
                                hfuncs hg hg2 hfr2 hctx2 hbody
                              change EvalSpec init T (removeName ctxBody x) rest
                                (evalLetBody prog n (st1.insertBindingT x bNew) x body)
                              exact hspBody
                          | panic st1 =>
                              simp only
                              have hinv := EvalSpec.panic_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hfr1⟩
                              exact EvalSpec.panic hg1 hfr1
                          | abort st1 =>
                              simp only
                              have hinv := EvalSpec.abort_inv hspRHS
                              rcases hinv with ⟨fr1, hg1, hfr1⟩
                              exact EvalSpec.abort hg1 hfr1
                          | noFuel st1 =>
                              simp only
                              have hg1 := EvalSpec.noFuel_inv hspRHS
                              exact EvalSpec.noFuel hg1
                          | fault st1 => cases hspRHS
                        · rw [if_neg hcond] at hcheck
                          simp at hcheck
      | assign p e1 =>
          simp only [checkExpr] at hcheck
          by_cases hpath : (!p.path.isEmpty) = true
          · rw [if_pos hpath] at hcheck
            simp at hcheck
          · rw [if_neg hpath] at hcheck
            have hpathFalse : (!p.path.isEmpty) = false := by
              cases h : p.path.isEmpty <;> simp_all
            cases hlk : lookupName ctx p.root with
            | none => simp [hlk] at hcheck
            | some info =>
                simp only [hlk] at hcheck
                by_cases hcond :
                    ((decide (info.perm = Perm.owned) || decide (info.perm = Perm.exclusive)) &&
                      (info.mutable ||
                        (decide (info.perm = Perm.owned) &&
                          decide (info.mode = Mode.uninit))) &&
                      !decide (info.mode = Mode.dropped) &&
                      (info.sharedBorrows == 0) &&
                      !info.exclusiveBorrowed) = true
                · rw [if_pos hcond] at hcheck
                  have hcond' := hcond
                  simp only [Bool.and_eq_true] at hcond'
                  rcases hcond' with ⟨⟨⟨⟨hwritable, hmutOK⟩, hmodeOK⟩, hshared⟩, hexcl⟩
                  have hzero : info.sharedBorrows = 0 := beq_iff_eq.mp hshared
                  have hexclVal : info.exclusiveBorrowed = false := by
                    simpa using hexcl
                  cases hce : checkExpr funcs ck' u ctx e1 with
                  | error err => simp [hce] at hcheck
                  | ok res =>
                      rcases res with ⟨Te, ctx1⟩
                      simp only [hce] at hcheck
                      by_cases hty : tyBeqF (ck' + 1) Te info.ty = true
                      · rw [if_pos hty] at hcheck
                        injection hcheck with hpair
                        injection hpair with hT hC
                        subst hT; subst hC
                        have hTeq : Te = info.ty :=
                          tyBeqF_sound (ck' + 1) Te info.ty hty
                        obtain ⟨b0, hb0, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hlk
                        have hstlook : st.lookupBinding p.root = some b0 := by
                          simp only [State.lookupBinding, hframes]
                          exact hb0
                        have hcondRT :
                            ((decide (b0.info.perm = Perm.owned) ||
                              decide (b0.info.perm = Perm.exclusive)) &&
                              (b0.info.mutable ||
                                (decide (b0.info.perm = Perm.owned) &&
                                  decide (b0.info.mode = Mode.uninit))) &&
                              !decide (b0.info.mode = Mode.dropped) &&
                              decide (b0.info.sharedBorrows = 0) &&
                              !b0.info.exclusiveBorrowed) = true := by
                          simp [hbinfo, hwritable, hmutOK, hmodeOK, hzero, hexclVal]
                        have hsp := ih.expr prog funcs ck' u ctx e1 Te ctx1 init
                          st fr rest hfuncs hg hgood hframes hctx hce
                        simp [evalExpr, hpathFalse, hstlook, hcondRT]
                        generalize hresE : evalExpr prog n st e1 = resE at hsp ⊢
                        cases resE with
                        | val st1 rv =>
                            simp only
                            have hinv := EvalSpec.val_inv hsp
                            rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                            let newB : Binding :=
                              { info := { b0.info with mode := Mode.own }
                              , value := some rv.val }
                            have hrvTy : rv.val.ty = Te := hrv.1
                            have htyInfo : rv.val.ty = info.ty := by
                              rw [hrvTy, hTeq]
                            have hbnew : BindingOK init newB := by
                              apply BindingOK.ofOwn
                              · rfl
                              · rfl
                              · simpa [newB, hbinfo] using htyInfo
                              · exact hrv.2.1
                              · exact hrv.2.2
                            have hgNew := StateGood.setBindingT hg1 p.root newB hbnew
                            let frN : Frame :=
                              { fr1 with bindings :=
                                updateName fr1.bindings p.root (fun _ => newB) }
                            have hfrN : (st1.setBindingT p.root newB).frames = frN :: rest := by
                              simp [State.setBindingT, hfr1, frN]
                            have hctxN :
                                FrameCtxEq
                                  (updateName ctx1 p.root
                                    (fun _ => { info with mode := Mode.own }))
                                  frN.bindings := by
                              have hbase := FrameCtxEq.setBinding hcx1 p.root newB
                              simpa [newB, hbinfo, frN] using hbase
                            simp only [evalAssign]
                            change EvalSpec init .unit
                              (updateName ctx1 p.root
                                (fun _ => { info with mode := Mode.own })) rest
                              (.val (st1.setBindingT p.root newB) { val := .unit })
                            exact EvalSpec.val hgNew
                              ⟨rfl, TVal.WellFormed.unit, TVal.CapBounded.unit⟩
                              hfrN hctxN
                        | panic st1 =>
                            simp only
                            have hinv := EvalSpec.panic_inv hsp
                            rcases hinv with ⟨fr1, hg1, hfr1⟩
                            exact EvalSpec.panic hg1 hfr1
                        | abort st1 =>
                            simp only
                            have hinv := EvalSpec.abort_inv hsp
                            rcases hinv with ⟨fr1, hg1, hfr1⟩
                            exact EvalSpec.abort hg1 hfr1
                        | noFuel st1 =>
                            simp only
                            have hg1 := EvalSpec.noFuel_inv hsp
                            exact EvalSpec.noFuel hg1
                        | fault st1 => cases hsp
                      · rw [if_neg hty] at hcheck
                        simp at hcheck
                · rw [if_neg hcond] at hcheck
                  simp at hcheck
      | ifE c t f =>
          simp only [checkExpr] at hcheck
          cases hcc : checkExpr funcs ck' u ctx c with
          | error err => simp [hcc] at hcheck
          | ok resc =>
              rcases resc with ⟨Tc, ctx1⟩
              simp only [hcc] at hcheck
              cases Tc with
              | bool =>
                  cases hct : checkExpr funcs ck' u ctx1 t with
                  | error err => simp [hct] at hcheck
                  | ok rest =>
                      rcases rest with ⟨Tt, ctxT⟩
                      simp only [hct] at hcheck
                      cases hcf : checkExpr funcs ck' u ctx1 f with
                      | error err => simp [hcf] at hcheck
                      | ok resf =>
                          rcases resf with ⟨Tf, ctxF⟩
                          simp only [hcf] at hcheck
                          by_cases hcond :
                              (tyBeqF (ck' + 1) Tt Tf &&
                                ctxBeqF (ck' + 1) ctxT ctxF) = true
                          · rw [if_pos hcond] at hcheck
                            have hcond' := hcond
                            simp only [Bool.and_eq_true] at hcond'
                            rcases hcond' with ⟨htyh, hctxh⟩
                            have hTeq : Tt = Tf := tyBeqF_sound (ck' + 1) Tt Tf htyh
                            have hCeq : ctxT = ctxF := ctxBeqF_sound (ck' + 1) hctxh
                            injection hcheck with hpair
                            injection hpair with hT hC
                            subst hT; subst hC
                            have hspC := ih.expr prog funcs ck' u ctx c Ty.bool ctx1 init
                              st fr rest hfuncs hg hgood hframes hctx hcc
                            simp only [evalExpr]
                            generalize hresC : evalExpr prog n st c = resC at hspC ⊢
                            cases resC with
                            | val st1 rv =>
                                simp only
                                have hinv := EvalSpec.val_inv hspC
                                rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                                rcases rv with ⟨vval⟩
                                rcases TVal.bool_of_wellFormed hrv.2.1 hrv.1 with ⟨b, rfl⟩
                                cases b with
                                | true =>
                                    have hspT := ih.expr prog funcs ck' u ctx1 t Tt ctxT
                                      init st1 fr1 rest hfuncs hg hg1 hfr1 hcx1 hct
                                    exact hspT
                                | false =>
                                    have hspF := ih.expr prog funcs ck' u ctx1 f Tf ctxF
                                      init st1 fr1 rest hfuncs hg hg1 hfr1 hcx1 hcf
                                    exact EvalSpec.cast hspF hTeq.symm hCeq.symm
                            | panic st1 =>
                                simp only
                                have hinv := EvalSpec.panic_inv hspC
                                rcases hinv with ⟨fr1, hg1, hfr1⟩
                                exact EvalSpec.panic hg1 hfr1
                            | abort st1 =>
                                simp only
                                have hinv := EvalSpec.abort_inv hspC
                                rcases hinv with ⟨fr1, hg1, hfr1⟩
                                exact EvalSpec.abort hg1 hfr1
                            | noFuel st1 =>
                                simp only
                                have hg1 := EvalSpec.noFuel_inv hspC
                                exact EvalSpec.noFuel hg1
                            | fault st1 => cases hspC
                          · rw [if_neg hcond] at hcheck
                            simp at hcheck
              | _ => simp at hcheck
      | matchE scrut arms =>
          simp only [checkExpr] at hcheck
          cases hcs : checkExpr funcs ck' u ctx scrut with
          | error err => simp [hcs] at hcheck
          | ok res =>
              rcases res with ⟨Ts, ctx1⟩
              simp only [hcs] at hcheck
              have hsp := ih.expr prog funcs ck' u ctx scrut Ts ctx1 init st fr rest
                hfuncs hg hgood hframes hctx hcs
              simp only [evalExpr]
              generalize hresE : evalExpr prog n st scrut = resE at hsp ⊢
              cases resE with
              | val st1 rv =>
                  simp only
                  have hinv := EvalSpec.val_inv hsp
                  rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                  exact ih.matchArms prog funcs ck' u ctx1 Ts arms none T ctx' init
                    st1 fr1 rest rv hfuncs hg hg1 hfr1 hcx1 hrv.1 hrv.2.1 hrv.2.2
                    hcheck (by simp)
              | panic st1 =>
                  simp only
                  have hinv := EvalSpec.panic_inv hsp
                  rcases hinv with ⟨fr1, hg1, hfr1⟩
                  exact EvalSpec.panic hg1 hfr1
              | abort st1 =>
                  simp only
                  have hinv := EvalSpec.abort_inv hsp
                  rcases hinv with ⟨fr1, hg1, hfr1⟩
                  exact EvalSpec.abort hg1 hfr1
              | noFuel st1 =>
                  simp only
                  have hg1 := EvalSpec.noFuel_inv hsp
                  exact EvalSpec.noFuel hg1
              | fault st1 => cases hsp
      | whileE cond body =>
          have hcheckOrig := hcheck
          simp only [checkExpr] at hcheck
          cases hcc : checkExpr funcs ck' u ctx cond with
          | error err => simp [hcc] at hcheck
          | ok resc =>
              rcases resc with ⟨Tc, ctxC⟩
              simp only [hcc] at hcheck
              cases Tc with
              | bool =>
                  by_cases hctxC : ctxBeqF (ck' + 1) ctxC ctx = true
                  · rw [if_pos hctxC] at hcheck
                    cases hcb : checkExpr funcs ck' u ctx body with
                    | error err => simp [hcb] at hcheck
                    | ok resb =>
                        rcases resb with ⟨Tb, ctxB⟩
                        simp only [hcb] at hcheck
                        cases Tb with
                        | unit =>
                            by_cases hctxB : ctxBeqF (ck' + 1) ctxB ctx = true
                            · rw [if_pos hctxB] at hcheck
                              injection hcheck with hpair
                              injection hpair with hT hC
                              subst hT; subst hC
                              have hCeq : ctxC = ctx :=
                                ctxBeqF_sound (ck' + 1) hctxC
                              have hBeq : ctxB = ctx :=
                                ctxBeqF_sound (ck' + 1) hctxB
                              have hspC := ih.expr prog funcs ck' u ctx cond Ty.bool ctxC
                                init st fr rest hfuncs hg hgood hframes hctx hcc
                              simp only [evalExpr]
                              generalize hresC : evalExpr prog n st cond = resC at hspC ⊢
                              cases resC with
                              | val st1 rv =>
                                  simp only
                                  have hinv := EvalSpec.val_inv hspC
                                  rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                                  have hcx1' : FrameCtxEq ctx fr1.bindings := by
                                    rw [← hCeq]; exact hcx1
                                  rcases rv with ⟨vval⟩
                                  rcases TVal.bool_of_wellFormed hrv.2.1 hrv.1 with ⟨b, rfl⟩
                                  cases b with
                                  | true =>
                                      have hspB := ih.expr prog funcs ck' u ctx body .unit
                                        ctxB init st1 fr1 rest hfuncs hg hg1 hfr1 hcx1' hcb
                                      generalize hresB : evalExpr prog n st1 body = resB
                                        at hspB ⊢
                                      cases resB with
                                      | val st2 rvb =>
                                          simp only
                                          have hinvB := EvalSpec.val_inv hspB
                                          rcases hinvB with ⟨fr2, hg2, hrvb, hfr2, hcx2⟩
                                          have hcx2' : FrameCtxEq ctx fr2.bindings := by
                                            rw [← hBeq]; exact hcx2
                                          exact ih.expr prog funcs (ck' + 1) u ctx
                                            (.whileE cond body) .unit ctx init st2 fr2 rest
                                            hfuncs hg hg2 hfr2 hcx2' hcheckOrig
                                      | panic st2 =>
                                          simp only
                                          have hinvB := EvalSpec.panic_inv hspB
                                          rcases hinvB with ⟨fr2, hg2, hfr2⟩
                                          exact EvalSpec.panic hg2 hfr2
                                      | abort st2 =>
                                          simp only
                                          have hinvB := EvalSpec.abort_inv hspB
                                          rcases hinvB with ⟨fr2, hg2, hfr2⟩
                                          exact EvalSpec.abort hg2 hfr2
                                      | noFuel st2 =>
                                          simp only
                                          have hg2 := EvalSpec.noFuel_inv hspB
                                          exact EvalSpec.noFuel hg2
                                      | fault st2 => cases hspB
                                  | false =>
                                      change EvalSpec init .unit ctx rest
                                        (.val st1 { val := .unit })
                                      exact EvalSpec.val hg1
                                        ⟨rfl, TVal.WellFormed.unit, TVal.CapBounded.unit⟩
                                        hfr1 hcx1'
                              | panic st1 =>
                                  simp only
                                  have hinv := EvalSpec.panic_inv hspC
                                  rcases hinv with ⟨fr1, hg1, hfr1⟩
                                  exact EvalSpec.panic hg1 hfr1
                              | abort st1 =>
                                  simp only
                                  have hinv := EvalSpec.abort_inv hspC
                                  rcases hinv with ⟨fr1, hg1, hfr1⟩
                                  exact EvalSpec.abort hg1 hfr1
                              | noFuel st1 =>
                                  simp only
                                  have hg1 := EvalSpec.noFuel_inv hspC
                                  exact EvalSpec.noFuel hg1
                              | fault st1 => cases hspC
                            · rw [if_neg hctxB] at hcheck
                              simp at hcheck
                        | _ => simp at hcheck
                  · rw [if_neg hctxC] at hcheck
                    simp at hcheck
              | _ => simp at hcheck
      | call f args =>
          change EvalSpec init T ctx' rest (evalCall prog n st f args)
          exact ih.call prog funcs (ck' + 1) u ctx f args T ctx' init st fr rest
            hfuncs hg hgood hframes hctx hcheck
      | prod fields =>
          simp only [checkExpr] at hcheck
          cases hcl : checkExprList funcs ck' u ctx (fields.map (fun f => f.2)) with
          | error err => simp [hcl] at hcheck
          | ok res =>
              rcases res with ⟨Ts, ctx2⟩
              simp only [hcl] at hcheck
              injection hcheck with hpair
              injection hpair with hT hC
              subst hT; subst hC
              have hlen : Ts.length = fields.length := by
                have hL := checkExprList_length funcs ck' u ctx
                  (fields.map (fun f => f.2)) Ts ctx2 hcl
                simp only [List.length_map] at hL
                exact hL.symm
              have hsp := ih.exprList prog funcs ck' u ctx
                (fields.map (fun f => f.2)) Ts ctx2 init st fr rest
                hfuncs hg hgood hframes hctx hcl
              simp only [evalExpr]
              generalize hresE :
                evalExprList prog n st (fields.map (fun f => f.2)) = resE at hsp ⊢
              cases resE with
              | ok st1 vals =>
                  simp only
                  have hinv := EListSpec.ok_inv hsp
                  rcases hinv with ⟨fr1, hg1, hrvls, hfr1, hcx1⟩
                  have hvspec := RValsOK.fieldVals_spec vals Ts hrvls fields hlen
                  rcases hvspec with ⟨hvmap, hfwcap⟩
                  let all := fieldVals fields vals
                  let ty := Ty.prod (all.map (fun f => (f.1, f.2.ty)))
                  change EvalSpec init (.prod ((fields.zip Ts).map (fun p => (p.1.1, p.2))))
                    ctx2 rest (.val st1 { val := .prod ty all })
                  refine EvalSpec.val hg1 ⟨?_, ?_, ?_⟩ hfr1 hcx1
                  · change Ty.prod (all.map (fun f => (f.1, f.2.ty))) =
                      Ty.prod ((fields.zip Ts).map (fun p => (p.1.1, p.2)))
                    rw [hvmap]
                  · apply TVal.WellFormed.prod
                    · rfl
                    · intro f hf
                      exact (hfwcap f hf).1
                  · apply TVal.CapBounded.prod
                    intro f hf
                    exact (hfwcap f hf).2
              | failed f =>
                  cases f with
                  | val st1 rv => cases hsp
                  | panic st1 =>
                      simp only
                      have hinv := EListSpec.panic_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      exact EvalSpec.panic hg1 hfr1
                  | abort st1 =>
                      simp only
                      have hinv := EListSpec.abort_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      exact EvalSpec.abort hg1 hfr1
                  | noFuel st1 =>
                      simp only
                      have hg1 := EListSpec.noFuel_inv hsp
                      exact EvalSpec.noFuel hg1
                  | fault st1 => cases hsp
      | variant ty tag args =>
          simp only [checkExpr] at hcheck
          cases hp : variantPayload? ty tag with
          | none => simp [hp] at hcheck
          | some payloads =>
              simp only [hp] at hcheck
              cases hcl : checkExprList funcs ck' u ctx args with
              | error err => simp [hcl] at hcheck
              | ok res =>
                  rcases res with ⟨Ts, ctx2⟩
                  simp only [hcl] at hcheck
                  by_cases htypesBeq : typesBeqF (ck' + 1) Ts payloads = true
                  · rw [if_pos htypesBeq] at hcheck
                    injection hcheck with hpair
                    injection hpair with hT hC
                    subst hT; subst hC
                    have hTspay : Ts = payloads :=
                      typesBeqF_sound (ck' + 1) htypesBeq
                    have hsp := ih.exprList prog funcs ck' u ctx args Ts ctx2 init st fr rest
                      hfuncs hg hgood hframes hctx hcl
                    simp only [evalExpr]
                    generalize hresE : evalExprList prog n st args = resE at hsp ⊢
                    cases resE with
                    | ok st1 vals =>
                        simp only
                        have hinv := EListSpec.ok_inv hsp
                        rcases hinv with ⟨fr1, hg1, hrvls, hfr1, hcx1⟩
                        have htypes := RValsOK.typesMatch vals Ts hrvls
                        have htypesPay :
                            TVal.TypesMatch (vals.map (fun rv => rv.val)) payloads := by
                          rw [← hTspay]
                          exact htypes
                        have hargsWF :
                            ∀ a, a ∈ vals.map (fun rv => rv.val) → a.WellFormed := by
                          intro a ha
                          rcases List.mem_map.mp ha with ⟨rv, hrvmem, rfl⟩
                          exact (RValsOK.elem vals Ts hrvls rv hrvmem).1
                        have hargsCap :
                            ∀ a, a ∈ vals.map (fun rv => rv.val) → a.CapBounded init := by
                          intro a ha
                          rcases List.mem_map.mp ha with ⟨rv, hrvmem, rfl⟩
                          exact (RValsOK.elem vals Ts hrvls rv hrvmem).2
                        have hvarWF :=
                          TVal.variant_wellFormed_of_payload hp htypesPay hargsWF
                        change EvalSpec init ty ctx2 rest
                          (.val st1 { val := .variant ty tag (vals.map (fun rv => rv.val)) })
                        exact EvalSpec.val hg1
                          ⟨rfl, hvarWF, TVal.CapBounded.variant hargsCap⟩ hfr1 hcx1
                    | failed f =>
                        cases f with
                        | val st1 rv => cases hsp
                        | panic st1 =>
                            simp only
                            have hinv := EListSpec.panic_inv hsp
                            rcases hinv with ⟨fr1, hg1, hfr1⟩
                            exact EvalSpec.panic hg1 hfr1
                        | abort st1 =>
                            simp only
                            have hinv := EListSpec.abort_inv hsp
                            rcases hinv with ⟨fr1, hg1, hfr1⟩
                            exact EvalSpec.abort hg1 hfr1
                        | noFuel st1 =>
                            simp only
                            have hg1 := EListSpec.noFuel_inv hsp
                            exact EvalSpec.noFuel hg1
                        | fault st1 => cases hsp
                  · rw [if_neg htypesBeq] at hcheck
                    simp at hcheck
      | panicE =>
          simp only [checkExpr] at hcheck
          injection hcheck with hpair
          injection hpair with hT hC
          subst hT; subst hC
          change EvalSpec init .unit ctx rest (.panic st)
          exact EvalSpec.panic hgood hframes
      | abortE =>
          simp only [checkExpr] at hcheck
          injection hcheck with hpair
          injection hpair with hT hC
          subst hT; subst hC
          change EvalSpec init .unit ctx rest (.abort st)
          exact EvalSpec.abort hgood hframes
      | attenuate e1 allowed =>
          simp only [checkExpr] at hcheck
          cases hce : checkExpr funcs ck' u ctx e1 with
          | error err => simp [hce] at hcheck
          | ok res =>
              rcases res with ⟨Te, ctx1⟩
              simp only [hce] at hcheck
              cases Te with
              | cap kind =>
                  simp only at hcheck
                  injection hcheck with hpair
                  injection hpair with hT hC
                  subst hT; subst hC
                  have hsp := ih.expr prog funcs ck' u ctx e1 (.cap kind) ctx1 init st fr rest
                    hfuncs hg hgood hframes hctx hce
                  simp only [evalExpr]
                  generalize hresE : evalExpr prog n st e1 = resE at hsp ⊢
                  cases resE with
                  | val st1 rv =>
                      simp only
                      have hinv := EvalSpec.val_inv hsp
                      rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                      rcases rv with ⟨vval⟩
                      have hvty : vval.ty = Ty.cap kind := hrv.1
                      rcases TVal.cap_of_wellFormed hrv.2.1 hvty with ⟨scope, rfl⟩
                      have hscopeBounded : ∀ x, x ∈ scope → x ∈ init.scopeOf kind :=
                        TVal.cap_scope_bounded hrv.2.2
                      have hfilt : ∀ x, x ∈ scope.filter (fun x => allowed.contains x) →
                          x ∈ init.scopeOf kind := by
                        intro x hx
                        exact hscopeBounded x (List.mem_filter.mp hx).1
                      simp only
                      change EvalSpec init (.cap kind) ctx1 rest
                        (.val st1 { val := .cap kind (scope.filter (fun x => allowed.contains x)) })
                      exact EvalSpec.val hg1
                        ⟨rfl, TVal.WellFormed.cap kind _,
                          TVal.CapBounded.cap kind
                            (scope.filter (fun x => allowed.contains x)) hfilt⟩ hfr1 hcx1
                  | panic st1 =>
                      simp only
                      have hinv := EvalSpec.panic_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EvalSpec init (.cap kind) ctx1 rest (.panic st1)
                      exact EvalSpec.panic hg1 hfr1
                  | abort st1 =>
                      simp only
                      have hinv := EvalSpec.abort_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EvalSpec init (.cap kind) ctx1 rest (.abort st1)
                      exact EvalSpec.abort hg1 hfr1
                  | noFuel st1 =>
                      simp only
                      have hg1 := EvalSpec.noFuel_inv hsp
                      change EvalSpec init (.cap kind) ctx1 rest (.noFuel st1)
                      exact EvalSpec.noFuel hg1
                  | fault st1 => cases hsp
              | _ => simp at hcheck
      | capsGet root c =>
          simp only [checkExpr] at hcheck
          by_cases hpath : (!root.path.isEmpty) = true
          · rw [if_pos hpath] at hcheck
            simp at hcheck
          · rw [if_neg hpath] at hcheck
            have hpathFalse : (!root.path.isEmpty) = false := by
              cases h : root.path.isEmpty <;> simp_all
            cases hlk : lookupName ctx root.root with
            | none => simp [hlk] at hcheck
            | some info =>
                simp only [hlk] at hcheck
                cases htyinfo : info.ty with
                | caps =>
                    simp only [htyinfo] at hcheck
                    by_cases hcond :
                        (decide (info.mode = Mode.own) && !info.exclusiveBorrowed) = true
                    · rw [if_pos hcond] at hcheck
                      injection hcheck with hpair
                      injection hpair with hT hC
                      subst hT; subst hC
                      have hcond' := hcond
                      simp only [Bool.and_eq_true] at hcond'
                      rcases hcond' with ⟨hmodeh, hexclh⟩
                      have hmode : info.mode = Mode.own := of_decide_eq_true hmodeh
                      have hexcl : info.exclusiveBorrowed = false := by
                        simpa using hexclh
                      obtain ⟨b, hb, hbinfo⟩ := FrameCtxEq.lookup_ctx_some hctx hlk
                      have hstlook : st.lookupBinding root.root = some b := by
                        simp only [State.lookupBinding, hframes]
                        exact hb
                      have hbOK := StateGood.lookupBinding_ok hgood hstlook
                      have hmodeb : b.info.mode = Mode.own := by rw [hbinfo]; exact hmode
                      have hexclb : b.info.exclusiveBorrowed = false := by
                        rw [hbinfo]; exact hexcl
                      rcases BindingOK.own hbOK hmodeb with
                        ⟨v, hval, hvty, hwf, hcapv⟩
                      have hvtyCaps : v.ty = Ty.caps := by
                        rw [hvty, hbinfo, htyinfo]
                      rcases TVal.caps_of_wellFormed hwf hvtyCaps with ⟨authority, rfl⟩
                      have hbound : authority.BoundedBy init := TVal.caps_bounded hcapv
                      simp [evalExpr, hpathFalse, hstlook, hbinfo, htyinfo,
                        hmode, hexcl, hval]
                      change EvalSpec init (.cap c) ctx rest
                        (.val st { val := .cap c (authority.scopeOf c) })
                      refine EvalSpec.val hgood ⟨rfl, TVal.WellFormed.cap c _, ?_⟩ hframes hctx
                      exact TVal.CapBounded.cap c (authority.scopeOf c)
                        (fun x hx => hbound c x hx)
                    · rw [if_neg hcond] at hcheck
                      simp at hcheck
                | _ => simp [htyinfo] at hcheck
      | capOp croot op args =>
          change EvalSpec init T ctx' rest (evalCapOp prog n st croot op args)
          exact ih.capOp prog funcs (ck' + 1) u ctx croot op args T ctx' init st fr rest
            hfuncs hg hgood hframes hctx hcheck
      | unsafeE e1 =>
          simp only [checkExpr] at hcheck
          have hgood0 : StateGood init { st with unsafeEvents := "unsafe" :: st.unsafeEvents } :=
            StateGood.setUnsafeEvents hgood
          have hframes0 : ({ st with unsafeEvents := "unsafe" :: st.unsafeEvents } : State).frames =
              fr :: rest := by simpa using hframes
          have hctx0 : FrameCtxEq ctx fr.bindings := hctx
          have hsp := ih.expr prog funcs ck' true ctx e1 T ctx' init
            { st with unsafeEvents := "unsafe" :: st.unsafeEvents } fr rest
            hfuncs hg hgood0 hframes0 hctx0 hcheck
          simp only [evalExpr]
          exact hsp
      | foreignCall name args =>
          simp only [checkExpr] at hcheck
          by_cases hu : u = true
          · rw [if_pos hu] at hcheck
            cases hce : checkExprList funcs ck' u ctx args with
            | error err => simp [hce] at hcheck
            | ok res =>
                rcases res with ⟨Ts, ctx2⟩
                simp only [hce] at hcheck
                injection hcheck with hpair
                injection hpair with hT hC
                subst hT; subst hC
                exact ih.trust prog funcs ck' u ctx name args Ts ctx2 init st fr rest hfuncs hg hgood hframes hctx hce
          · rw [if_neg hu] at hcheck
            simp at hcheck
      | intrinsicCall name args =>
          simp only [checkExpr] at hcheck
          by_cases hu : u = true
          · rw [if_pos hu] at hcheck
            cases hce : checkExprList funcs ck' u ctx args with
            | error err => simp [hce] at hcheck
            | ok res =>
                rcases res with ⟨Ts, ctx2⟩
                simp only [hce] at hcheck
                injection hcheck with hpair
                injection hpair with hT hC
                subst hT; subst hC
                exact ih.trust prog funcs ck' u ctx name args Ts ctx2 init st fr rest hfuncs hg hgood hframes hctx hce
          · rw [if_neg hu] at hcheck
            simp at hcheck
      | asmBlock name args =>
          simp only [checkExpr] at hcheck
          by_cases hu : u = true
          · rw [if_pos hu] at hcheck
            cases hce : checkExprList funcs ck' u ctx args with
            | error err => simp [hce] at hcheck
            | ok res =>
                rcases res with ⟨Ts, ctx2⟩
                simp only [hce] at hcheck
                injection hcheck with hpair
                injection hpair with hT hC
                subst hT; subst hC
                exact ih.trust prog funcs ck' u ctx name args Ts ctx2 init st fr rest hfuncs hg hgood hframes hctx hce
          · rw [if_neg hu] at hcheck
            simp at hcheck

theorem exprListSound_succ {n : Nat} (ih : SoundAt n) : ExprListSound (n + 1) := by
  intro prog funcs ck u ctx es Ts ctx' init st fr rest
    hfuncs hg hgood hframes hctx hcheck
  cases ck with
  | zero =>
      simp [checkExprList] at hcheck
  | succ ck' =>
      cases es with
      | nil =>
          simp only [checkExprList] at hcheck
          injection hcheck with hpair
          injection hpair with hTs hCtx
          subst hTs
          subst hCtx
          change EListSpec init [] ctx rest (.ok st [])
          exact EListSpec.ok hgood RValsOK.nil hframes hctx
      | cons e es =>
          simp only [checkExprList] at hcheck
          cases hc : checkExpr funcs ck' u ctx e with
          | error err => simp [hc] at hcheck
          | ok res =>
              rcases res with ⟨T, ctx1⟩
              simp only [hc] at hcheck
              cases hcl : checkExprList funcs ck' u ctx1 es with
              | error err => simp [hcl] at hcheck
              | ok res2 =>
                  rcases res2 with ⟨Ts0, ctx2⟩
                  simp only [hcl] at hcheck
                  injection hcheck with hpair
                  injection hpair with hTs hCtx
                  subst hTs
                  subst hCtx
                  have hsp := ih.expr prog funcs ck' u ctx e T ctx1 init st fr rest
                    hfuncs hg hgood hframes hctx hc
                  simp only [evalExprList]
                  generalize hr : evalExpr prog n st e = res at hsp ⊢
                  cases res with
                  | val st1 rval =>
                      simp only
                      have hinv := EvalSpec.val_inv hsp
                      rcases hinv with ⟨fr1, hg1, hrv, hfr1, hcx1⟩
                      have hls := ih.exprList prog funcs ck' u ctx1 es Ts0 ctx2 init
                        st1 fr1 rest hfuncs hg hg1 hfr1 hcx1 hcl
                      generalize hl : evalExprList prog n st1 es = res2 at hls ⊢
                      cases res2 with
                      | ok st2 vals =>
                          simp only
                          have hinv2 := EListSpec.ok_inv hls
                          rcases hinv2 with ⟨fr2, hg2, hrvls, hfr2, hcx2⟩
                          change EListSpec init (T :: Ts0) ctx2 rest
                            (.ok st2 (rval :: vals))
                          exact EListSpec.ok hg2 (RValsOK.cons hrv hrvls) hfr2 hcx2
                      | failed f =>
                          cases f with
                          | val st2 rv2 => cases hls
                          | panic st2 =>
                              simp only
                              have hinv2 := EListSpec.panic_inv hls
                              rcases hinv2 with ⟨fr2, hg2, hfr2⟩
                              change EListSpec init (T :: Ts0) ctx2 rest
                                (.failed (.panic st2))
                              exact EListSpec.panic hg2 hfr2
                          | abort st2 =>
                              simp only
                              have hinv2 := EListSpec.abort_inv hls
                              rcases hinv2 with ⟨fr2, hg2, hfr2⟩
                              change EListSpec init (T :: Ts0) ctx2 rest
                                (.failed (.abort st2))
                              exact EListSpec.abort hg2 hfr2
                          | noFuel st2 =>
                              simp only
                              have hg2 := EListSpec.noFuel_inv hls
                              change EListSpec init (T :: Ts0) ctx2 rest
                                (.failed (.noFuel st2))
                              exact EListSpec.noFuel hg2
                          | fault st2 => cases hls
                  | panic st1 =>
                      have hinv := EvalSpec.panic_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EListSpec init (T :: Ts0) ctx2 rest
                        (.failed (.panic st1))
                      exact EListSpec.panic hg1 hfr1
                  | abort st1 =>
                      have hinv := EvalSpec.abort_inv hsp
                      rcases hinv with ⟨fr1, hg1, hfr1⟩
                      change EListSpec init (T :: Ts0) ctx2 rest
                        (.failed (.abort st1))
                      exact EListSpec.abort hg1 hfr1
                  | noFuel st1 =>
                      have hg1 := EvalSpec.noFuel_inv hsp
                      change EListSpec init (T :: Ts0) ctx2 rest
                        (.failed (.noFuel st1))
                      exact EListSpec.noFuel hg1
                  | fault st1 => cases hsp

theorem soundAt_zero : SoundAt 0 := by
  refine ⟨?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · intro prog funcs ck u ctx e T ctx' init st fr rest hfuncs hg hgood hframes hctx hcheck
    simp only [evalExpr]
    exact EvalSpec.noFuel hgood
  · intro prog funcs ck u ctx es Ts ctx' init st fr rest hfuncs hg hgood hframes hctx hcheck
    simp only [evalExprList]
    exact EListSpec.noFuel hgood
  · intro prog funcs ck u ctx scrutTy arms acc T ctx' init st fr rest rv
      hfuncs hg hgood hframes hctx h1 h2 h3 hcheck hacc
    simp only [evalMatchArms]
    exact EvalSpec.noFuel hgood
  · intro prog funcs ck u ctx pendingS pendingR params args ctxP pendingP init st bindingsIn fr rest
      hfuncs hg hgood hframes hctx hpend hbind hcheck
    simp only [evalCallArgs]
    exact ArgsSpec.noFuel hgood
  · intro prog funcs ck u ctx x body T ctxExt init st fr rest hfuncs hg hgood hframes hctx hcheck
    simp only [evalLetBody]
    exact EvalSpec.noFuel hgood
  · intro prog funcs ck u ctx croot op args T ctx' init st fr rest hfuncs hg hgood hframes hctx hcheck
    simp only [evalCapOp]
    exact EvalSpec.noFuel hgood
  · intro prog funcs ck u ctx name args Ts ctx2 init st fr rest hfuncs hg hgood hframes hctx hlist
    simp only [evalTrust]
    exact EvalSpec.noFuel hgood
  · intro prog funcs ck u ctx f args T ctx' init st fr rest hfuncs hg hgood hframes hctx hcheck
    simp only [evalCall]
    exact EvalSpec.noFuel hgood

theorem soundAt_succ {n : Nat} (ih : SoundAt n) : SoundAt (n + 1) :=
  ⟨exprSound_succ ih, exprListSound_succ ih, matchArmsSound_succ ih,
    callArgsSound_succ ih, letBodySound_succ ih, capOpSound_succ ih,
    trustSound_succ ih, callSound_succ ih⟩

theorem soundAt_all : ∀ n : Nat, SoundAt n
  | 0 => soundAt_zero
  | n + 1 => soundAt_succ (soundAt_all n)

theorem checkFunction_spec {funcs : List (Name × FunDef)} {ck : Nat} {fd : FunDef}
    (h : checkFunction funcs ck fd = .ok ()) : FunctionSpec funcs fd := by
  unfold checkFunction at h
  by_cases hbad : (!namesUnique (fd.sig.params.map (fun p => (p.name, p)))) = true
  · rw [if_pos hbad] at h
    simp at h
  · rw [if_neg hbad] at h
    have hnames : namesUnique (fd.sig.params.map (fun p => (p.name, p))) = true := by
      cases hb : namesUnique (fd.sig.params.map (fun p => (p.name, p))) <;> simp_all
    cases hce : checkExpr funcs ck fd.sig.isUnsafe
        (fd.sig.params.map (fun p => (p.name, paramInfo p))) fd.body with
    | error err => simp [hce] at h
    | ok res =>
        rcases res with ⟨Tbody, ctxOut⟩
        simp only [hce] at h
        by_cases hty : tyBeqF ck Tbody fd.sig.ret = true
        · exact ⟨hnames, ck, Tbody, ctxOut, hce, hty⟩
        · rw [if_neg hty] at h
          simp at h

theorem checkAllFuncs_spec {funcs : List (Name × FunDef)} {ck : Nat} :
    ∀ (l : List (Name × FunDef)),
      checkAllFuncs funcs ck l = .ok () →
      ∀ f fd, (f, fd) ∈ l → FunctionSpec funcs fd := by
  intro l
  induction l with
  | nil =>
      intro h f fd hmem
      simp at hmem
  | cons e rest ih =>
      rcases e with ⟨fn, fd0⟩
      intro h f fd hmem
      simp only [checkAllFuncs] at h
      cases hcf : checkFunction funcs ck fd0 with
      | error err => simp [hcf] at h
      | ok u =>
          cases u
          simp only [hcf] at h
          simp only [List.mem_cons] at hmem
          rcases hmem with hmem | hmem
          · cases hmem
            exact checkFunction_spec hcf
          · exact ih h f fd hmem

theorem checkProgram_funcsGood {fuel : Nat} {p : Program}
    (h : checkProgram fuel p = .ok ()) : FuncsGood p.funcs := by
  unfold checkProgram at h
  by_cases hnu : (!namesUnique p.funcs) = true
  · rw [if_pos hnu] at h
    simp at h
  · rw [if_neg hnu] at h
    cases hlook : lookupName p.funcs p.entry with
    | none => simp [hlook] at h
    | some ep =>
        simp only [hlook] at h
        by_cases hE : entryOK ep = true
        · rw [if_pos hE] at h
          cases hac : checkAllFuncs p.funcs fuel p.funcs with
          | error err => simp [hac] at h
          | ok u =>
              cases u
              simp only [hac] at h
              exact checkAllFuncs_spec (funcs := p.funcs) (ck := fuel)
                (l := p.funcs) hac
        · rw [if_neg hE] at h
          simp at h

theorem checkProgram_entry_exists {fuel : Nat} {p : Program}
    (h : checkProgram fuel p = .ok ()) :
    ∃ ep : FunDef, lookupName p.funcs p.entry = some ep := by
  unfold checkProgram at h
  by_cases hnu : (!namesUnique p.funcs) = true
  · rw [if_pos hnu] at h
    simp at h
  · rw [if_neg hnu] at h
    cases hlook : lookupName p.funcs p.entry with
    | none => simp [hlook] at h
    | some ep => exact ⟨ep, rfl⟩

theorem checkProgram_entry_shape {fuel : Nat} {p : Program} {ep : FunDef}
    (h : checkProgram fuel p = .ok ())
    (hlook : lookupName p.funcs p.entry = some ep) :
    ep.sig.isUnsafe = false ∧
      ∃ p0 : Param, ep.sig.params = [p0] ∧ p0.mode = .take ∧
        p0.ty = .caps ∧ ep.sig.ret = .unit := by
  unfold checkProgram at h
  by_cases hnu : (!namesUnique p.funcs) = true
  · rw [if_pos hnu] at h
    simp at h
  · rw [if_neg hnu] at h
    simp only [hlook] at h
    have hEntry : entryOK ep = true := by
      by_cases hE : entryOK ep = true
      · exact hE
      · rw [if_neg hE] at h
        simp at h
    unfold entryOK at hEntry
    have hparts := (Bool.and_eq_true _ _).mp hEntry
    have hunsafeBool : (!ep.sig.isUnsafe) = true := hparts.1
    have hshape :
        (match ep.sig.params with
         | [p0] =>
             (match p0.mode, p0.ty, ep.sig.ret with
              | .take, .caps, .unit => true
              | _, _, _ => false)
         | _ => false) = true := hparts.2
    have hunsafe : ep.sig.isUnsafe = false := by
      cases hb : ep.sig.isUnsafe <;> simp_all
    refine ⟨hunsafe, ?_⟩
    cases hp : ep.sig.params with
    | nil =>
        rw [hp] at hshape
        simp at hshape
    | cons p0 ps =>
        cases ps with
        | cons p1 ps2 =>
            rw [hp] at hshape
            simp at hshape
        | nil =>
            rw [hp] at hshape
            rcases p0 with ⟨pn, pty, pmode⟩
            have hmode : pmode = .take := by
              cases hpm : pmode <;> simp_all [hshape]
            have hty : pty = .caps := by
              cases hpt : pty <;> simp_all [hshape, hmode]
            have hret : ep.sig.ret = .unit := by
              cases hrt : ep.sig.ret <;> simp_all [hshape, hmode, hty]
            exact ⟨⟨pn, pty, pmode⟩, rfl, hmode, hty, hret⟩

theorem evalProgram_checked {p : Program} (hcheck : Program.Checked p)
    (fuel : Nat) (initAuthority : CapScope) :
    let res := evalProgram fuel p initAuthority
    match res with
    | .val st rv =>
        StateGood initAuthority st ∧ st.frames = [] ∧
          rv.val.ty = Ty.unit ∧ rv.val.WellFormed ∧
          rv.val.CapBounded initAuthority
    | .panic st => StateGood initAuthority st ∧ st.frames = []
    | .abort st => StateGood initAuthority st ∧ st.frames = []
    | .noFuel st => StateGood initAuthority st
    | .fault _ => False := by
  rcases hcheck with ⟨n, hn⟩
  have hg : FuncsGood p.funcs := checkProgram_funcsGood hn
  rcases checkProgram_entry_exists hn with ⟨ep, hlook⟩
  rcases checkProgram_entry_shape hn hlook with ⟨hunsafe, p0, hparams, hmode, hpty, hret⟩
  have hmem : (p.entry, ep) ∈ p.funcs := lookupName_some_mem hlook
  have hspec : FunctionSpec p.funcs ep := hg p.entry ep hmem
  rcases hspec.evals with ⟨ckBody, Tbody, ctxBody, hbodyCheck, hretEq⟩
  let capsBinding : Binding :=
    { info := paramInfo p0, value := some (.caps initAuthority) }
  let headFr : Frame :=
    { func := p.entry, bindings := [(p0.name, capsBinding)] }
  let st0 : State :=
    { frames := [headFr], unsafeEvents := [], capLog := [] }
  have hnamesHead : namesUnique headFr.bindings = true := by
    simp [headFr, namesUnique]
  have hbindCaps : BindingOK initAuthority capsBinding := by
    apply BindingOK.ofOwn
    · rfl
    · rfl
    · change Ty.caps = p0.ty
      rw [hpty]
    · exact TVal.WellFormed.caps initAuthority
    · exact TVal.CapBounded.caps initAuthority (CapScope.BoundedBy.refl initAuthority)
  have hframeOK : FrameOK initAuthority headFr := by
    constructor
    · exact hnamesHead
    · intro pr hpr
      simp only [headFr, List.mem_singleton] at hpr
      subst hpr
      exact hbindCaps
  have hgood0 : StateGood initAuthority st0 := by
    constructor
    · intro fr hmemfr
      simp only [st0, List.mem_singleton] at hmemfr
      subst hmemfr
      exact hframeOK
    · intro e hmemlog
      simp [st0] at hmemlog
  have hframes0 : st0.frames = headFr :: [] := rfl
  have hctx0 : FrameCtxEq (ep.sig.params.map (fun pr => (pr.name, paramInfo pr)))
      headFr.bindings := by
    simp [FrameCtxEq, headFr, capsBinding, hparams]
  have hsp := (soundAt_all fuel).expr p p.funcs ckBody ep.sig.isUnsafe
    (ep.sig.params.map (fun pr => (pr.name, paramInfo pr))) ep.body Tbody ctxBody
    initAuthority st0 headFr [] rfl hg hgood0 hframes0 hctx0 hbodyCheck
  unfold evalProgram
  rw [hlook]
  simp only [hparams]
  generalize hres : evalExpr p fuel st0 ep.body = res at hsp ⊢
  cases res with
  | val stBody rv =>
      simp only
      have hinv := EvalSpec.val_inv hsp
      rcases hinv with ⟨frB, hgB, hrv, hfrB, hcxB⟩
      have hfrPop : stBody.popFrameT.frames = [] := by
        apply State.popFrameT_frames (fr := frB) (rest := [])
        exact hfrB
      have hgPop := StateGood.popFrameT hgB
      have hrvTy : rv.val.ty = Ty.unit := by
        rcases hrv with ⟨hty, hwf, hcap⟩
        have hteq : Tbody = ep.sig.ret :=
          tyBeqF_sound ckBody Tbody ep.sig.ret hretEq
        rw [hty, hteq, hret]
      exact ⟨hgPop, hfrPop, hrvTy, hrv.2.1, hrv.2.2⟩
  | panic stBody =>
      simp only
      have hinv := EvalSpec.panic_inv hsp
      rcases hinv with ⟨frB, hgB, hfrB⟩
      have hfrPop : stBody.popFrameT.frames = [] := by
        apply State.popFrameT_frames (fr := frB) (rest := [])
        exact hfrB
      exact ⟨StateGood.popFrameT hgB, hfrPop⟩
  | abort stBody =>
      simp only
      have hinv := EvalSpec.abort_inv hsp
      rcases hinv with ⟨frB, hgB, hfrB⟩
      have hfrPop : stBody.popFrameT.frames = [] := by
        apply State.popFrameT_frames (fr := frB) (rest := [])
        exact hfrB
      exact ⟨StateGood.popFrameT hgB, hfrPop⟩
  | noFuel stBody =>
      simp only
      have hgB := EvalSpec.noFuel_inv hsp
      exact hgB
  | fault stBody => cases hsp

theorem TVal.wellFormed_not_view {v : TVal} (h : v.WellFormed) :
    ∀ (t : Ty), v.ty ≠ Ty.view t := by
  cases h with
  | unit =>
      intro t ht
      change (Ty.unit : Ty) = Ty.view t at ht
      cases ht
  | bool b =>
      intro t ht
      change (Ty.bool : Ty) = Ty.view t at ht
      cases ht
  | int w v =>
      intro t ht
      change (Ty.int w : Ty) = Ty.view t at ht
      cases ht
  | f32 bits =>
      intro t ht
      change (Ty.f32 : Ty) = Ty.view t at ht
      cases ht
  | f64 bits =>
      intro t ht
      change (Ty.f64 : Ty) = Ty.view t at ht
      cases ht
  | text s =>
      intro t ht
      change (Ty.text : Ty) = Ty.view t at ht
      cases ht
  | caps a =>
      intro t ht
      change (Ty.caps : Ty) = Ty.view t at ht
      cases ht
  | cap c s =>
      intro t ht
      change (Ty.cap c : Ty) = Ty.view t at ht
      cases ht
  | prod hty hwf =>
      intro t ht
      rw [hty] at ht
      cases ht
  | variantOptionNone =>
      intro t ht
      change (Ty.option _ : Ty) = Ty.view t at ht
      cases ht
  | variantOptionSome hw hty =>
      intro t ht
      change (Ty.option _ : Ty) = Ty.view t at ht
      cases ht
  | variantResultOk hw hty =>
      intro t ht
      change (Ty.result _ _ : Ty) = Ty.view t at ht
      cases ht
  | variantResultErr hw hty =>
      intro t ht
      change (Ty.result _ _ : Ty) = Ty.view t at ht
      cases ht
  | variantSum hlook htypes hwf =>
      intro t ht
      change (Ty.sum _ : Ty) = Ty.view t at ht
      cases ht

theorem attenuation_scope_shrinks (scope allowed : List Name) :
    ∀ x : Name, x ∈ scope.filter (fun y => allowed.contains y) → x ∈ scope := by
  intro x hx
  exact (List.mem_filter.mp hx).1

/-- State-level ownership safety predicates exposed by T3. -/
def NoUseAfterMoveState (init : CapScope) (st : State) : Prop :=
  ∀ fr, fr ∈ st.frames → ∀ p, p ∈ fr.bindings →
    p.2.info.mode ≠ Mode.own → p.2.value = none

def OwnedValuesPresent (init : CapScope) (st : State) : Prop :=
  ∀ fr, fr ∈ st.frames → ∀ p, p ∈ fr.bindings →
    p.2.info.mode = Mode.own →
      ∃ v : TVal, p.2.value = some v ∧ v.ty = p.2.info.ty ∧
        v.WellFormed ∧ v.CapBounded init

def NoStoredViewValues (init : CapScope) (st : State) : Prop :=
  ∀ fr, fr ∈ st.frames → ∀ p, p ∈ fr.bindings → ∀ v : TVal,
    p.2.value = some v →
      v.WellFormed ∧ v.CapBounded init ∧ (∀ t : Ty, v.ty ≠ Ty.view t)

/-- A live owned slot holds exactly one value, a non-owned/dropped/moved slot
holds none, and binding names are unique: scope cleanup removes each owned slot
once and no slot can remain live after being dropped or moved. -/
def NoDoubleDropState (init : CapScope) (st : State) : Prop :=
  (∀ fr, fr ∈ st.frames → ∀ p, p ∈ fr.bindings →
    p.2.info.mode = Mode.own →
      ∃ v : TVal, p.2.value = some v ∧ v.WellFormed ∧ v.CapBounded init) ∧
  (∀ fr, fr ∈ st.frames → ∀ p, p ∈ fr.bindings →
    p.2.info.mode ≠ Mode.own → p.2.value = none) ∧
  (∀ fr, fr ∈ st.frames → namesUnique fr.bindings = true)

def OwnershipSafeState (init : CapScope) (st : State) : Prop :=
  StateGood init st ∧ NoUseAfterMoveState init st ∧
    OwnedValuesPresent init st ∧ NoDoubleDropState init st ∧
    NoStoredViewValues init st

theorem BindingOK.product {init : CapScope} {b : Binding} (h : BindingOK init b) :
    (b.info.mode = Mode.own →
      ∃ v : TVal, b.value = some v ∧ v.ty = b.info.ty ∧
        v.WellFormed ∧ v.CapBounded init) ∧
    (b.info.mode ≠ Mode.own → b.value = none) := by
  constructor
  · intro hm
    exact BindingOK.own h hm
  · intro hm
    exact BindingOK.nonOwn h hm

theorem StateGood.ownershipSafe {init : CapScope} {st : State}
    (h : StateGood init st) : OwnershipSafeState init st := by
  refine ⟨h, ?_, ?_, ?_, ?_⟩
  · intro fr hfr p hp pprop
    exact BindingOK.nonOwn ((h.1 fr hfr).2 p hp) pprop
  · intro fr hfr p hp hmode
    exact BindingOK.own ((h.1 fr hfr).2 p hp) hmode
  · refine ⟨?_, ?_, ?_⟩
    · intro fr hfr p hp hmode
      rcases BindingOK.own ((h.1 fr hfr).2 p hp) hmode with
        ⟨v, hv, hty, hwf, hcap⟩
      exact ⟨v, hv, hwf, hcap⟩
    · intro fr hfr p hp pprop
      exact BindingOK.nonOwn ((h.1 fr hfr).2 p hp) pprop
    · intro fr hfr
      exact (h.1 fr hfr).1
  · intro fr hfr p hp v hv
    have hb : BindingOK init p.2 := (h.1 fr hfr).2 p hp
    unfold BindingOK at hb
    cases hm : p.2.info.mode with
    | own =>
        rw [hm] at hb
        rcases hb with ⟨w, hw, hty, hwf, hcap⟩
        rw [hv] at hw
        injection hw with hvw
        subst hvw
        exact ⟨hwf, hcap, TVal.wellFormed_not_view hwf⟩
    | moved =>
        rw [hm] at hb
        rw [hv] at hb
        cases hb
    | uninit =>
        rw [hm] at hb
        rw [hv] at hb
        cases hb
    | dropped =>
        rw [hm] at hb
        rw [hv] at hb
        cases hb

theorem T2_type_soundness {p : Program} (hcheck : Program.Checked p)
    (fuel : Nat) (initAuthority : CapScope) :
    (∀ n : Nat, SoundAt n) ∧
    (let res := evalProgram fuel p initAuthority
     match res with
     | .val st rv =>
         rv.val.ty = Ty.unit ∧ rv.val.WellFormed ∧
           StateGood initAuthority st ∧ st.frames = []
     | .panic st => StateGood initAuthority st ∧ st.frames = []
     | .abort st => StateGood initAuthority st ∧ st.frames = []
     | .noFuel st => StateGood initAuthority st
     | .fault _ => False) := by
  constructor
  · exact soundAt_all
  · have h := evalProgram_checked hcheck fuel initAuthority
    generalize hres : evalProgram fuel p initAuthority = res at h ⊢
    cases res with
    | val st rv =>
        rcases h with ⟨hgood, hframes, hty, hwf, hcap⟩
        exact ⟨hty, hwf, hgood, hframes⟩
    | panic st =>
        rcases h with ⟨hgood, hframes⟩
        exact ⟨hgood, hframes⟩
    | abort st =>
        rcases h with ⟨hgood, hframes⟩
        exact ⟨hgood, hframes⟩
    | noFuel st => exact h
    | fault st => cases h

theorem T3_ownership_safety {p : Program} (hcheck : Program.Checked p)
    (fuel : Nat) (initAuthority : CapScope) :
    (∀ n : Nat, SoundAt n) ∧
    (let res := evalProgram fuel p initAuthority
     match res with
     | .val st rv =>
         StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
           st.frames = [] ∧ rv.val.WellFormed ∧
           rv.val.CapBounded initAuthority ∧
           (∀ t : Ty, rv.val.ty ≠ Ty.view t)
     | .panic st =>
         StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
           st.frames = []
     | .abort st =>
         StateGood initAuthority st ∧ OwnershipSafeState initAuthority st ∧
           st.frames = []
     | .noFuel st =>
         StateGood initAuthority st ∧ OwnershipSafeState initAuthority st
     | .fault _ => False) := by
  constructor
  · exact soundAt_all
  · have h := evalProgram_checked hcheck fuel initAuthority
    generalize hres : evalProgram fuel p initAuthority = res at h ⊢
    cases res with
    | val st rv =>
        rcases h with ⟨hgood, hframes, hty, hwf, hcap⟩
        exact ⟨hgood, hgood.ownershipSafe, hframes, hwf, hcap,
          TVal.wellFormed_not_view hwf⟩
    | panic st =>
        rcases h with ⟨hgood, hframes⟩
        exact ⟨hgood, hgood.ownershipSafe, hframes⟩
    | abort st =>
        rcases h with ⟨hgood, hframes⟩
        exact ⟨hgood, hgood.ownershipSafe, hframes⟩
    | noFuel st => exact ⟨h, h.ownershipSafe⟩
    | fault st => cases h

theorem T4_authority_confinement {p : Program} (hcheck : Program.Checked p)
    (fuel : Nat) (initAuthority : CapScope) :
    (∀ n : Nat, SoundAt n) ∧
    (let res := evalProgram fuel p initAuthority
     match res with
     | .val st rv =>
         rv.val.CapBounded initAuthority ∧ CapLogBounded initAuthority st.capLog ∧
           StateGood initAuthority st
     | .panic st => StateGood initAuthority st
     | .abort st => StateGood initAuthority st
     | .noFuel st => StateGood initAuthority st
     | .fault _ => False) ∧
    (∀ (scope allowed : List Name) (x : Name),
      x ∈ scope.filter (fun y => allowed.contains y) → x ∈ scope) := by
  refine ⟨soundAt_all, ?_, attenuation_scope_shrinks⟩
  have h := evalProgram_checked hcheck fuel initAuthority
  generalize hres : evalProgram fuel p initAuthority = res at h ⊢
  cases res with
  | val st rv =>
      rcases h with ⟨hgood, hframes, hty, hwf, hcap⟩
      exact ⟨hcap, hgood.2, hgood⟩
  | panic st => exact h.1
  | abort st => exact h.1
  | noFuel st => exact h
  | fault st => cases h

theorem T5_ffi_isolation :
    (∀ p : Program, Program.Safe p →
      ∀ f, f ∈ p.funcs → ¬ f.2.sig.isUnsafe ∧ f.2.body.NoTrust) ∧
    (∀ (funcs : List (Name × FunDef)) (ck : Nat) (ctx : Ctx) (name : Name)
       (args : List Expr) (T : Ty) (ctx' : Ctx),
       checkExpr funcs ck false ctx (.foreignCall name args) = .ok (T, ctx') → False) ∧
    (∀ (funcs : List (Name × FunDef)) (ck : Nat) (ctx : Ctx) (name : Name)
       (args : List Expr) (T : Ty) (ctx' : Ctx),
       checkExpr funcs ck false ctx (.intrinsicCall name args) = .ok (T, ctx') → False) ∧
    (∀ (funcs : List (Name × FunDef)) (ck : Nat) (ctx : Ctx) (name : Name)
       (args : List Expr) (T : Ty) (ctx' : Ctx),
       checkExpr funcs ck false ctx (.asmBlock name args) = .ok (T, ctx') → False) ∧
    (∀ n : Nat, TrustSound n) := by
  refine ⟨?_, ?_, ?_, ?_, ?_⟩
  · intro p hs f hf
    exact hs f hf
  · intro funcs ck ctx name args T ctx' h
    cases ck with
    | zero => simp [checkExpr] at h
    | succ k => simp [checkExpr] at h
  · intro funcs ck ctx name args T ctx' h
    cases ck with
    | zero => simp [checkExpr] at h
    | succ k => simp [checkExpr] at h
  · intro funcs ck ctx name args T ctx' h
    cases ck with
    | zero => simp [checkExpr] at h
    | succ k => simp [checkExpr] at h
  · intro n
    exact (soundAt_all n).trust

end Cerulean
