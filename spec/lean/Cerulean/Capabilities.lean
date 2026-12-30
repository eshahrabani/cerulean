import Cerulean.Syntax

/-!
# Capabilities, attenuation, policy, and authority confinement (§8)

Formalizes capability authority as a kind, a finite permission set, and an
optional budget; attenuation as restriction; the capability typing judgment for
the safe capability calculus; and policy/sandbox grants. Proves:

* `attenuate_le_parent` — attenuation never widens authority;
* `authLe_trans` — refinement is transitive, so composition cannot widen;
* `capTyped_uses_mem` — every capability use in a well-typed expression is in
  its capability context;
* `no_authority_without_caps` — a function with no capability parameters cannot
  perform any capability operation;
* `capsBundle_complete` — the runtime `Caps` bundle contains every capability;
* `runtimeGrant_subset`, `runtimeGrant_not_denied`, `denied_cap_not_granted`;
* `sandbox_allows_iff` — sandboxed foreign imports are only granted when both
  declared and not policy-denied;
* `deny_foreign_blocks` — policy denial of foreign modules rejects them.
-/

namespace Cerulean

/-- A single resource permission (the scope of Fs/Net/Env/Proc/Gpu/Spawn). -/
structure Atom where
  resource : String
  privilege : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Capability authority: kind, scoped permission atoms, optional numeric
budget (Spawn concurrency limit, Gpu memory budget). -/
structure CapAuth where
  kind : CapKind
  perms : List Atom
  budget : Option Nat
  deriving Repr, DecidableEq, BEq, Inhabited

/-- `a` conveys no more budget than `b`. -/
def budgetLe : Option Nat → Option Nat → Prop
  | _, none => True
  | none, some _ => False
  | some a, some b => a ≤ b

/-- `a` is no wider in authority than `b`. -/
def AuthLe (a b : CapAuth) : Prop :=
  a.kind = b.kind ∧
  (∀ x ∈ a.perms, x ∈ b.perms) ∧
  budgetLe a.budget b.budget

def memAtom (a : Atom) : List Atom → Bool
  | [] => false
  | x :: xs => if x = a then true else memAtom a xs

theorem memAtom_iff (a : Atom) (xs : List Atom) :
    memAtom a xs = true ↔ a ∈ xs := by
  induction xs with
  | nil => simp [memAtom]
  | cons x rest ih =>
      by_cases h : a = x
      · subst h
        simp [memAtom]
      · have hx : x ≠ a := fun hh => h hh.symm
        simp [memAtom, hx, h, ih]

def memKind (c : CapKind) : List CapKind → Bool
  | [] => false
  | x :: xs => if x = c then true else memKind c xs

theorem memKind_iff (c : CapKind) (xs : List CapKind) :
    memKind c xs = true ↔ c ∈ xs := by
  induction xs with
  | nil => simp [memKind]
  | cons x rest ih =>
      by_cases h : c = x
      · subst h
        simp [memKind]
      · have hx : x ≠ c := fun hh => h hh.symm
        simp [memKind, hx, h, ih]

theorem memKind_false_iff (c : CapKind) (xs : List CapKind) :
    memKind c xs = false ↔ c ∉ xs := by
  constructor
  · intro hf hmem
    have ht := (memKind_iff c xs).mpr hmem
    rw [hf] at ht
    exact Bool.noConfusion ht
  · intro hnot
    cases h : memKind c xs with
    | false => rfl
    | true => exact absurd ((memKind_iff c xs).mp h) hnot

def filterPerms (req : List Atom) (parent : List Atom) : List Atom :=
  parent.filter (fun a => memAtom a req)

def minBudget (parent req : Option Nat) : Option Nat :=
  match parent, req with
  | none, r => r
  | some p, none => some p
  | some p, some r => some (Nat.min p r)

/-- Attenuate a parent capability to a requested permission set and budget. -/
def attenuate (parent : CapAuth) (reqPerms : List Atom) (reqBudget : Option Nat) :
    CapAuth :=
  { kind := parent.kind
    perms := filterPerms reqPerms parent.perms
    budget := minBudget parent.budget reqBudget }

theorem filterPerms_subset (req parent : List Atom) :
    ∀ x ∈ filterPerms req parent, x ∈ parent := by
  intro x hx
  unfold filterPerms at hx
  exact (List.mem_filter.mp hx).1

theorem minBudget_le (p r : Option Nat) : budgetLe (minBudget p r) p := by
  cases p with
  | none =>
      cases r <;> exact trivial
  | some pv =>
      cases r with
      | none => exact Nat.le_refl pv
      | some rv => exact Nat.min_le_left pv rv

theorem attenuate_kind (parent : CapAuth) (perms : List Atom) (budget : Option Nat) :
    (attenuate parent perms budget).kind = parent.kind := rfl

theorem attenuate_le_parent (parent : CapAuth) (reqPerms : List Atom)
    (reqBudget : Option Nat) :
    AuthLe (attenuate parent reqPerms reqBudget) parent := by
  refine ⟨rfl, ?_, ?_⟩
  · intro x hx
    simp only [attenuate] at hx
    exact filterPerms_subset reqPerms parent.perms x hx
  · simp only [attenuate]
    exact minBudget_le parent.budget reqBudget

theorem budgetLe_trans {a b c : Option Nat} (hab : budgetLe a b) (hbc : budgetLe b c) :
    budgetLe a c := by
  cases a <;> cases b <;> cases c <;> simp [budgetLe] at * <;> omega

theorem authLe_refl (a : CapAuth) : AuthLe a a := by
  exact ⟨rfl, fun _ hx => hx, by cases a.budget <;> simp [budgetLe]⟩

theorem authLe_trans {a b c : CapAuth} (hab : AuthLe a b) (hbc : AuthLe b c) :
    AuthLe a c := by
  rcases hab with ⟨hk1, hp1, hb1⟩
  rcases hbc with ⟨hk2, hp2, hb2⟩
  refine ⟨hk1.trans hk2, ?_, budgetLe_trans hb1 hb2⟩
  intro x hx
  exact hp2 x (hp1 x hx)

theorem attenuate_chain_no_widen (p : CapAuth) (perms : List Atom) (budget : Option Nat)
    (perms2 : List Atom) (budget2 : Option Nat) :
    AuthLe (attenuate (attenuate p perms budget) perms2 budget2) p := by
  have h1 := attenuate_le_parent p perms budget
  have h2 := attenuate_le_parent (attenuate p perms budget) perms2 budget2
  exact authLe_trans h2 h1

/-! ## Capability calculus and authority confinement -/

/-- Capability-aware expression fragment: uses, attenuation, capability
parameters, sequencing, branching, and calls with capability requirements. -/
inductive CapExpr where
  | done
  | use (c : CapKind)
  | derive (parent : CapKind) (perms : List Atom) (budget : Option Nat) (body : CapExpr)
  | bind (c : CapKind) (body : CapExpr)
  | seq (a b : CapExpr)
  | branch (a b : CapExpr)
  | call (required : List CapKind) (body : CapExpr)
  deriving Repr

/-- Free capability requirements of a `CapExpr`. -/
inductive UsesCap : CapExpr → CapKind → Prop where
  | use (c : CapKind) : UsesCap (.use c) c
  | deriveParent (parent : CapKind) (perms : List Atom) (budget : Option Nat)
      (body : CapExpr) : UsesCap (.derive parent perms budget body) parent
  | deriveBody {parent : CapKind} {perms : List Atom} {budget : Option Nat}
      {body : CapExpr} {c : CapKind} :
      UsesCap body c → UsesCap (.derive parent perms budget body) c
  | bindBody {c : CapKind} {body : CapExpr} {x : CapKind} :
      x ≠ c → UsesCap body x → UsesCap (.bind c body) x
  | seqLeft {a b : CapExpr} {c : CapKind} :
      UsesCap a c → UsesCap (.seq a b) c
  | seqRight {a b : CapExpr} {c : CapKind} :
      UsesCap b c → UsesCap (.seq a b) c
  | branchLeft {a b : CapExpr} {c : CapKind} :
      UsesCap a c → UsesCap (.branch a b) c
  | branchRight {a b : CapExpr} {c : CapKind} :
      UsesCap b c → UsesCap (.branch a b) c
  | callReq {reqs : List CapKind} {body : CapExpr} {c : CapKind} :
      c ∈ reqs → UsesCap (.call reqs body) c
  | callBody {reqs : List CapKind} {body : CapExpr} {c : CapKind} :
      UsesCap body c → UsesCap (.call reqs body) c

/-- Capability typing: `CapTyped K e` means `e` may use only capabilities in
`K` (or capabilities bound by its own function parameters). -/
inductive CapTyped : List CapKind → CapExpr → Prop where
  | done : CapTyped K .done
  | use {c : CapKind} : c ∈ K → CapTyped K (.use c)
  | derive {parent : CapKind} {perms : List Atom} {budget : Option Nat}
      {body : CapExpr} :
      parent ∈ K → CapTyped K body → CapTyped K (.derive parent perms budget body)
  | bind {c : CapKind} {body : CapExpr} :
      CapTyped (c :: K) body → CapTyped K (.bind c body)
  | seq {a b : CapExpr} :
      CapTyped K a → CapTyped K b → CapTyped K (.seq a b)
  | branch {a b : CapExpr} :
      CapTyped K a → CapTyped K b → CapTyped K (.branch a b)
  | call {reqs : List CapKind} {body : CapExpr} :
      (∀ r ∈ reqs, r ∈ K) → CapTyped K body → CapTyped K (.call reqs body)

theorem capTyped_uses_mem {K : List CapKind} {e : CapExpr} {c : CapKind}
    (hu : UsesCap e c) (ht : CapTyped K e) : c ∈ K := by
  induction hu generalizing K with
  | use x =>
      cases ht with
      | use hmem => exact hmem
  | deriveParent parent perms budget body =>
      cases ht with
      | derive hmem _ => exact hmem
  | deriveBody _ ih =>
      cases ht with
      | derive _ hbody => exact ih hbody
  | bindBody hne _ ih =>
      cases ht with
      | bind hbody =>
          have hx : _ ∈ _ :: K := ih hbody
          simp only [List.mem_cons] at hx
          rcases hx with hEq | hIn
          · exact absurd hEq hne
          · exact hIn
  | seqLeft _ ih =>
      cases ht with
      | seq ha _ => exact ih ha
  | seqRight _ ih =>
      cases ht with
      | seq _ hb => exact ih hb
  | branchLeft _ ih =>
      cases ht with
      | branch ha _ => exact ih ha
  | branchRight _ ih =>
      cases ht with
      | branch _ hb => exact ih hb
  | callReq hmem =>
      cases ht with
      | call hreq _ => exact hreq _ hmem
  | callBody _ ih =>
      cases ht with
      | call _ hbody => exact ih hbody

/-- The runtime `Caps` bundle grants all capability kinds. -/
def capsBundle : List CapKind :=
  [.fs, .net, .proc, .env, .clock, .rng, .spawn, .args, .stdin, .gpu]

theorem capsBundle_complete (c : CapKind) : c ∈ capsBundle := by
  cases c <;> simp [capsBundle]

/-- A function whose capability context is empty cannot use any capability. -/
theorem no_authority_without_caps {e : CapExpr} {c : CapKind}
    (ht : CapTyped [] e) : ¬ UsesCap e c := by
  intro hu
  have hmem := capTyped_uses_mem hu ht
  simp at hmem

/-! ## Tokens and runtime attenuation -/

structure CapToken where
  tokenId : Nat
  auth : CapAuth
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Runtime attenuation returns a token of the same kind with restricted
permissions and budget. -/
def attenuateToken (parent : CapToken) (reqPerms : List Atom) (reqBudget : Option Nat) :
    CapToken :=
  { tokenId := parent.tokenId
    auth := attenuate parent.auth reqPerms reqBudget }

theorem attenuateToken_le (parent : CapToken) (perms : List Atom) (budget : Option Nat) :
    AuthLe (attenuateToken parent perms budget).auth parent.auth := by
  exact attenuate_le_parent parent.auth perms budget

theorem attenuateToken_kind (parent : CapToken) (perms : List Atom) (budget : Option Nat) :
    (attenuateToken parent perms budget).auth.kind = parent.auth.kind := rfl

/-! ## Policy and sandbox grants -/

def policyAllows (p : Policy) (needed : List CapKind) : Prop :=
  ∀ c ∈ needed, c ∉ p.deny

def runtimeGrant (p : Policy) (declared : List CapKind) : List CapKind :=
  declared.filter (fun c => !memKind c p.deny)

theorem runtimeGrant_subset (p : Policy) (declared : List CapKind) :
    ∀ c ∈ runtimeGrant p declared, c ∈ declared := by
  intro c hc
  unfold runtimeGrant at hc
  exact (List.mem_filter.mp hc).1

theorem runtimeGrant_not_denied (p : Policy) (declared : List CapKind) :
    ∀ c ∈ runtimeGrant p declared, c ∉ p.deny := by
  intro c hc
  unfold runtimeGrant at hc
  have hdec : (!memKind c p.deny) = true := (List.mem_filter.mp hc).2
  have hfalse : memKind c p.deny = false := by simpa using hdec
  exact (memKind_false_iff c p.deny).mp hfalse

theorem denied_cap_not_granted {p : Policy} {declared : List CapKind} {c : CapKind}
    (hd : c ∈ p.deny) : c ∉ runtimeGrant p declared := by
  intro hc
  exact runtimeGrant_not_denied p declared c hc hd

theorem policy_allows_grant {p : Policy} {declared needed : List CapKind}
    (h : policyAllows p needed) (hsub : ∀ c ∈ needed, c ∈ declared) :
    ∀ c ∈ needed, c ∈ runtimeGrant p declared := by
  intro c hc
  unfold runtimeGrant
  have hfalse : memKind c p.deny = false :=
    (memKind_false_iff c p.deny).mpr (h c hc)
  exact List.mem_filter.mpr ⟨hsub c hc, by simp [hfalse]⟩

def sandboxAllows (p : Policy) (declared : List CapKind) (required : CapKind) : Bool :=
  memKind required declared && !memKind required p.deny

theorem sandbox_allows_iff (p : Policy) (declared : List CapKind) (required : CapKind) :
    sandboxAllows p declared required = true ↔
      required ∈ declared ∧ required ∉ p.deny := by
  unfold sandboxAllows
  rw [Bool.and_eq_true]
  constructor
  · intro hpair
    refine ⟨(memKind_iff required declared).mp hpair.1, ?_⟩
    have hfalse : memKind required p.deny = false := by simpa using hpair.2
    exact (memKind_false_iff required p.deny).mp hfalse
  · intro hpair
    refine ⟨(memKind_iff required declared).mpr hpair.1, ?_⟩
    have hfalse : memKind required p.deny = false :=
      (memKind_false_iff required p.deny).mpr hpair.2
    simp [hfalse]

theorem sandbox_import_requires_declaration {p : Policy} {declared : List CapKind}
    {required : CapKind} (h : sandboxAllows p declared required = true) :
    required ∈ declared :=
  ((sandbox_allows_iff p declared required).mp h).1

theorem sandbox_import_requires_policy {p : Policy} {declared : List CapKind}
    {required : CapKind} (h : sandboxAllows p declared required = true) :
    required ∉ p.deny :=
  ((sandbox_allows_iff p declared required).mp h).2

/-- Whether foreign modules are allowed under a policy. -/
def foreignAllowed (p : Policy) : Bool := !p.denyForeign

theorem deny_foreign_blocks (p : Policy) (h : p.denyForeign = true) :
    foreignAllowed p = false := by
  simp [foreignAllowed, h]

/-- Tests receive deterministic fakes, not ambient authority (§8.3). -/
structure FakeWorld where
  clockNow : Int
  rngSeed : Nat
  fsFiles : List (String × String)
  netResponses : List (String × String)
  procOutputs : List (String × String)
  envVars : List (String × String)
  args : List String
  stdinLines : List String
  gpuAvailable : Bool
  gpuBudget : Option Nat
  deriving Repr

end Cerulean
