namespace Cerulean

/-- Declared build inputs. Every field participates in content-addressed keys. -/
structure DeclaredInputs where
  sourceDigest : Nat
  lockfileDigest : Nat
  toolchainVersion : Nat
  targetTriple : Nat
  runtimeProfile : Nat
  abiManifest : Nat
  fastMath : Bool
  profile : Nat
  policy : Nat
  deriving DecidableEq, Repr

/-- Ambient state that a non-deterministic build might inspect. -/
structure AmbientState where
  network : List Nat
  clock : Nat
  rng : Nat
  env : List (String × String)
  locale : String
  hostname : String
  cwd : String
  deriving Repr

structure BuildOutput where
  artifactDigest : Nat
  diagnostics : List String
  manifest : List (String × Nat)
  deriving DecidableEq, Repr

def mix (h x : Nat) : Nat := (h * 16777619 + x) % 4294967296

def declaredWords (i : DeclaredInputs) : List Nat :=
  [ i.sourceDigest
  , i.lockfileDigest
  , i.toolchainVersion
  , i.targetTriple
  , i.runtimeProfile
  , i.abiManifest
  , if i.fastMath then 1 else 0
  , i.profile
  , i.policy ]

/-- Content-addressed query key: a pure function of declared inputs only. -/
def contentKey (i : DeclaredInputs) : Nat :=
  (declaredWords i).foldl mix 2166136261

/-- The reference build pipeline is a pure function of declared inputs. -/
def referenceBuild (i : DeclaredInputs) : BuildOutput :=
  { artifactDigest := contentKey i
  , diagnostics := []
  , manifest :=
      [ ("content_key", contentKey i)
      , ("fast_math", if i.fastMath then 1 else 0)
      , ("policy", i.policy) ] }

/-- The reference pipeline takes ambient state as an explicit parameter and ignores it. -/
def runBuild (_ambient : AmbientState) (i : DeclaredInputs) : BuildOutput :=
  referenceBuild i

/-- T6 — build determinism: identical declared inputs yield identical outputs,
and ambient state never influences outputs or content-addressed keys. -/
theorem T6_build_determinism :
    (∀ (a1 a2 : AmbientState) (i : DeclaredInputs), runBuild a1 i = runBuild a2 i) ∧
    (∀ (a1 a2 : AmbientState) (i : DeclaredInputs), runBuild a1 i = referenceBuild i) ∧
    (∀ (a : AmbientState) (i1 i2 : DeclaredInputs),
      i1 = i2 → runBuild a i1 = runBuild a i2) ∧
    (∀ (i : DeclaredInputs), (referenceBuild i).artifactDigest = contentKey i) := by
  refine ⟨?_, ?_, ?_, ?_⟩
  · intro a1 a2 i; rfl
  · intro a1 a2 i; rfl
  · intro a i1 i2 h
    subst h
    rfl
  · intro i; rfl

end Cerulean
