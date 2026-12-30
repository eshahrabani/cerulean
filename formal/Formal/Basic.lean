namespace Cerulean

/-- Identifier type for CoreSafe variables, fields, functions, and variants. -/
abbrev Name := String

/-- Generic name-indexed lookup. -/
def lookupName {α : Type} : List (Name × α) → Name → Option α
  | [], _ => none
  | (m, v) :: rest, n => if m = n then some v else lookupName rest n

/-- Core capability kinds tracked by the CoreSafe model. -/
inductive CapType where
  | fs
  | net
  | proc
  | env
  | clock
  | rng
  | spawn
  | args
  | stdin
  | gpu
  deriving DecidableEq, Repr

def CapType.all : List CapType :=
  [.fs, .net, .proc, .env, .clock, .rng, .spawn, .args, .stdin, .gpu]

/-- Operations exercised by the capability checker for each capability kind. -/
def CapType.ops : CapType → List Name
  | .fs => ["read", "write", "open"]
  | .net => ["connect", "listen"]
  | .proc => ["spawn", "wait"]
  | .env => ["get", "set"]
  | .clock => ["now"]
  | .rng => ["next"]
  | .spawn => ["spawn"]
  | .args => ["get"]
  | .stdin => ["read"]
  | .gpu => ["launch"]

/-- Fixed-width integer types in the CoreSafe subset. -/
inductive IntWidth where
  | i8 | i16 | i32 | i64 | u8 | u16 | u32 | u64
  deriving DecidableEq, Repr

def IntWidth.bits : IntWidth → Nat
  | .i8 | .u8 => 8
  | .i16 | .u16 => 16
  | .i32 | .u32 => 32
  | .i64 | .u64 => 64

def IntWidth.signed : IntWidth → Bool
  | .i8 | .i16 | .i32 | .i64 => true
  | _ => false

/-- Types of the CoreSafe subset. `view` is second-class and never storable. -/
inductive Ty where
  | unit
  | bool
  | int (w : IntWidth)
  | f32
  | f64
  | text
  | caps
  | cap (c : CapType)
  | prod (fields : List (Name × Ty))
  | sum (variants : List (Name × List Ty))
  | option (t : Ty)
  | result (t e : Ty)
  | view (t : Ty)
  deriving Repr

/-- Copy types: using a place of a Copy type copies rather than moves. -/
def Ty.isCopy : Ty → Bool
  | .unit | .bool | .int _ | .f32 | .f64 => true
  | _ => false

/-- A type is storable if it contains no second-class view type. -/
inductive Ty.Storable : Ty → Prop
  | unit : Ty.unit.Storable
  | bool : Ty.bool.Storable
  | int (w) : (Ty.int w).Storable
  | f32 : Ty.f32.Storable
  | f64 : Ty.f64.Storable
  | text : Ty.text.Storable
  | caps : Ty.caps.Storable
  | cap (c) : (Ty.cap c).Storable
  | prod {fs} : (∀ f, f ∈ fs → f.2.Storable) → (Ty.prod fs).Storable
  | sum {vs} : (∀ v, v ∈ vs → ∀ t, t ∈ v.2 → t.Storable) → (Ty.sum vs).Storable
  | option {t} : t.Storable → (Ty.option t).Storable
  | result {t e} : t.Storable → e.Storable → (Ty.result t e).Storable

/-- Field lookup for product types. -/
def Ty.prodField? (fs : List (Name × Ty)) (n : Name) : Option Ty :=
  lookupName fs n

/-- Variant lookup for sum types. -/
def Ty.variantPayload? (vs : List (Name × List Ty)) (n : Name) : Option (List Ty) :=
  lookupName vs n

/-- Names of pairs are unique. -/
def List.pairNamesUnique [BEq α] : List (α × β) → Bool
  | [] => true
  | (n, _) :: rest => rest.all (fun p => p.1 != n) && List.pairNamesUnique rest

/-- Structural well-formedness of CoreSafe types: no views, unique names, storable. -/
inductive Ty.WellFormed : Ty → Prop
  | unit : Ty.unit.WellFormed
  | bool : Ty.bool.WellFormed
  | int (w) : (Ty.int w).WellFormed
  | f32 : Ty.f32.WellFormed
  | f64 : Ty.f64.WellFormed
  | text : Ty.text.WellFormed
  | caps : Ty.caps.WellFormed
  | cap (c) : (Ty.cap c).WellFormed
  | prod {fs} : List.pairNamesUnique fs = true → (∀ f, f ∈ fs → f.2.WellFormed) →
      (Ty.prod fs).WellFormed
  | sum {vs} : List.pairNamesUnique vs = true →
      (∀ v, v ∈ vs → ∀ t, t ∈ v.2 → t.WellFormed) → (Ty.sum vs).WellFormed
  | option {t} : t.WellFormed → (Ty.option t).WellFormed
  | result {t e} : t.WellFormed → e.WellFormed → (Ty.result t e).WellFormed

/-- Literals. Float literals are bit-exact encodings in the model. -/
inductive Lit where
  | unit
  | bool (b : Bool)
  | int (w : IntWidth) (v : Int)
  | f32 (bits : Nat)
  | f64 (bits : Nat)
  | text (s : String)
  deriving DecidableEq, Repr

/-- A place is a local variable followed by a path of product fields. -/
structure Place where
  root : Name
  path : List Name
  deriving DecidableEq, Repr

def Place.isRoot (p : Place) : Bool := p.path.isEmpty

inductive UnOp where
  | neg
  | not
  deriving DecidableEq, Repr

inductive BinOp where
  | add | sub | mul | div | rem
  | eq | ne | lt | le | gt | ge
  | and | or
  deriving DecidableEq, Repr

/-- Match patterns. Variant tags encode `Some`, `None`, `Ok`, `Err`, and user sums. -/
inductive Pattern where
  | wild
  | bind (x : Name)
  | variant (tag : Name) (args : List Pattern)
  deriving Repr

/-- Function parameter passing modes. -/
inductive ParamMode where
  | shared
  | inout
  | take
  deriving DecidableEq, Repr

structure Param where
  name : Name
  ty : Ty
  mode : ParamMode
  deriving Repr

structure FunSig where
  params : List Param
  ret : Ty
  isUnsafe : Bool := false
  deriving Repr

/-- CoreSafe expressions. Call argument mode `shared`/`inout` requires a `place`
expression; the checker enforces this. -/
inductive Expr where
  | lit (l : Lit)
  | place (p : Place)
  | unop (op : UnOp) (e : Expr)
  | binop (op : BinOp) (a b : Expr)
  | letE (x : Name) (mutable : Bool) (ty : Option Ty) (init : Option Expr) (body : Expr)
  | assign (p : Place) (e : Expr)
  | seq (a b : Expr)
  | ifE (c t e : Expr)
  | matchE (scrut : Expr) (arms : List (Pattern × Expr))
  | whileE (cond body : Expr)
  | call (f : Name) (args : List (ParamMode × Expr))
  | prod (fields : List (Name × Expr))
  | variant (ty : Ty) (tag : Name) (args : List Expr)
  | panicE
  | abortE
  | attenuate (e : Expr) (allowed : List Name)
  | capsGet (root : Place) (c : CapType)
  | capOp (c : Place) (op : Name) (args : List Expr)
  | unsafeE (e : Expr)
  | foreignCall (name : Name) (args : List Expr)
  | intrinsicCall (name : Name) (args : List Expr)
  | asmBlock (name : Name) (args : List Expr)
  deriving Repr

structure FunDef where
  sig : FunSig
  body : Expr
  deriving Repr

structure Program where
  funcs : List (Name × FunDef)
  entry : Name
  deriving Repr

/-- Structural no-trust predicate: no unsafe blocks, foreign/intrinsic calls, or inline asm. -/
inductive Expr.NoTrust : Expr → Prop
  | lit (l) : (lit l).NoTrust
  | place (p) : (place p).NoTrust
  | panic : panicE.NoTrust
  | abort : abortE.NoTrust
  | capsGet (r c) : (capsGet r c).NoTrust
  | unop {op e} : e.NoTrust → (unop op e).NoTrust
  | binop {op a b} : a.NoTrust → b.NoTrust → (binop op a b).NoTrust
  | letE {x mutable ty init body} :
      (∀ e, init = some e → e.NoTrust) → body.NoTrust → (letE x mutable ty init body).NoTrust
  | assign {p e} : e.NoTrust → (assign p e).NoTrust
  | seq {a b} : a.NoTrust → b.NoTrust → (seq a b).NoTrust
  | ifE {c t e} : c.NoTrust → t.NoTrust → e.NoTrust → (ifE c t e).NoTrust
  | matchE {scrut arms} : scrut.NoTrust → (∀ arm, arm ∈ arms → arm.2.NoTrust) →
      (matchE scrut arms).NoTrust
  | whileE {cond body} : cond.NoTrust → body.NoTrust → (whileE cond body).NoTrust
  | call {f args} : (∀ a, a ∈ args → a.2.NoTrust) → (call f args).NoTrust
  | prod {fields} : (∀ f, f ∈ fields → f.2.NoTrust) → (prod fields).NoTrust
  | variant {ty tag args} : (∀ a, a ∈ args → a.NoTrust) → (variant ty tag args).NoTrust
  | attenuate {e allowed} : e.NoTrust → (attenuate e allowed).NoTrust
  | capOp {c op args} : (∀ a, a ∈ args → a.NoTrust) → (capOp c op args).NoTrust

/-- A program is structurally safe when it has no trust operations and no unsafe functions. -/
def Program.Safe (p : Program) : Prop :=
  ∀ f, f ∈ p.funcs → ¬f.2.sig.isUnsafe ∧ f.2.body.NoTrust

end Cerulean
