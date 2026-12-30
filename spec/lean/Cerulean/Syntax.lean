import Cerulean.Basics

/-!
# Cerulean surface syntax

Complete abstract syntax for the normative grammar (`spec/grammar.ebnf`) and the
declarations of chapters 04–11 and 16–18: modules, imports, manifest and
lockfile records, functions, structs, enums, interfaces, impls, aliases,
constants, statics, foreign/intrinsic/asm blocks, tests, properties, contracts,
attributes, all statement and expression forms, patterns, and types.
-/

namespace Cerulean

/-! ## Common leaf syntax -/

inductive Visibility where
  | priv
  | pub
  deriving Repr, DecidableEq, BEq, Inhabited

inductive ParamMode where
  | shared
  | inout
  | take
  deriving Repr, DecidableEq, BEq, Inhabited

inductive IntWidth where
  | i8 | i16 | i32 | i64
  | u8 | u16 | u32 | u64
  | isize | usize
  deriving Repr, DecidableEq, BEq, Inhabited

inductive FloatWidth where
  | f32 | f64
  deriving Repr, DecidableEq, BEq, Inhabited

inductive CapKind where
  | fs | net | proc | env | clock | rng | spawn | args | stdin | gpu
  deriving Repr, DecidableEq, BEq, Inhabited

inductive DeriveTrait where
  | eq | ord | hash | clone | debug | default | copy
  deriving Repr, DecidableEq, BEq, Inhabited

inductive AttrArg where
  | flag (key : Name)
  | value (key : Name) (value : String)
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Closed set of attributes (§4.9); unknown attributes are rejected. -/
inductive Attribute where
  | cfg (args : List AttrArg)
  | reprC
  | derive (traits : List DeriveTrait)
  | noAlloc
  | noPanic
  | pure
  | fastmath
  | unchecked (reason : String)
  | inline
  | cold
  | deprecated (message : String)
  | mustUse
  | allow (code : String) (reason : String)
  deriving Repr, DecidableEq, BEq, Inhabited

inductive BinaryOp where
  | or | and
  | eq | ne
  | lt | le | gt | ge
  | bitor | bitxor | bitand | shl | shr
  | add | sub | mul | div | rem
  | coalesce
  deriving Repr, DecidableEq, BEq, Inhabited

inductive UnaryOp where
  | not | neg | deref | borrow
  deriving Repr, DecidableEq, BEq, Inhabited

inductive AssignOp where
  | assign | addAssign | subAssign | mulAssign | divAssign | remAssign
  | andAssign | orAssign | xorAssign | shlAssign | shrAssign
  deriving Repr, DecidableEq, BEq, Inhabited

inductive CastKind where
  | lossless
  | checked
  | unchecked
  deriving Repr, DecidableEq, BEq, Inhabited

inductive Literal where
  | bool (b : Bool)
  | int (width : Option IntWidth) (value : Int)
  | float (width : Option FloatWidth) (text : String)
  | char (c : Char)
  | text (s : String)
  | bytes (bs : List UInt8)
  | rawString (s : String)
  deriving Repr, DecidableEq, BEq, Inhabited

/-! ## Types and patterns -/

inductive Ty where
  | tuple (ts : List Ty)
  | array (elem : Ty) (len : Option Nat)
  | fn (params : List Ty) (ret : Ty)
  | externFn (abi : String) (params : List Ty) (ret : Ty)
  | dynIface (name : Name)
  | rawPtr (isMut : Bool) (pointee : Ty)
  | unknown
  | never
  | path (name : Name) (args : List Ty)
  | optionalTy (inner : Ty)
  deriving Repr

instance : Inhabited Ty := ⟨Ty.unknown⟩

mutual
  /-- Expressions. The grammar is a production reference; parser rules in §4.6.1
  decide statement versus expression contexts. -/
  inductive Expr where
    | literal (lit : Literal)
    | selfRef
    | path (name : Name)
    | unit
    | tuple (es : List Expr)
    | arrayLit (es : List Expr)
    | fstring (parts : List FStringPart)
    | ifExpr (cond : Expr) (thenBlock : Block) (elseBranch : Option Expr)
    | matchExpr (takeScrutinee : Bool) (scrutinee : Expr) (arms : List MatchArm)
    | blockExpr (body : Block)
    | unsafeExpr (reason : String) (body : Block)
    | asmExpr (template : String) (operands : List AsmOperand)
    | closureExpr (isMove : Bool) (params : List ClosureParam) (body : Expr)
    | call (callee : Expr) (args : List CallArg)
    | index (aggregate : Expr) (idx : Expr)
    | field (receiver : Expr) (name : Name)
    | optField (receiver : Expr) (name : Name)
    | structLit (path : Name) (fields : List (Name × Expr))
    | unary (op : UnaryOp) (e : Expr)
    | binary (op : BinaryOp) (lhs rhs : Expr)
    | cast (e : Expr) (kind : CastKind) (ty : Ty)
    | isTest (e : Expr) (ty : Ty)
    | tryExpr (e : Expr)
    | awaitExpr (e : Expr)
    | rangeExpr (lo : Expr) (hi : Expr) (inclusive : Bool)
    deriving Repr

  inductive AsmOperand where
    | input (reg : String) (e : Expr)
    | output (reg : String) (name : Name) (ty : Ty)
    | inout (reg : String) (name : Name) (ty : Ty)
    | const (e : Expr)
    | sym (path : Name)
    | clobber (reg : String)
    | options (opts : List Name)
    deriving Repr

  inductive MatchArm where
    | mk (pat : Pattern) (guard : Option Expr) (body : Expr)
    deriving Repr

  inductive FStringPart where
    | text (s : String)
    | hole (e : Expr)
    deriving Repr

  inductive ClosureParam where
    | mk (name : Name) (ty : Option Ty)
    deriving Repr

  inductive CallArg where
    | mk (mode : Option ParamMode) (e : Expr)
    deriving Repr

  /-- Statements (§4.5). Block-like constructs are expressions and appear as
  expression statements; a block expression is also allowed as a statement. -/
  inductive Stmt where
    | letStmt (pat : Pattern) (ty : Option Ty) (init : Option Expr)
    | varStmt (name : Name) (ty : Option Ty) (init : Option Expr)
    | whileStmt (cond : Expr) (body : Block)
    | forStmt (pat : Pattern) (mode : Option ParamMode) (iter : Expr) (body : Block)
    | loopStmt (body : Block)
    | returnStmt (value : Option Expr)
    | breakStmt
    | continueStmt
    | assumeStmt (e : Expr)
    | assignStmt (lhs : Expr) (op : AssignOp) (rhs : Expr)
    | exprStmt (e : Expr)
    deriving Repr

  inductive Block where
    | mk (stmts : List Stmt) (tail : Option Expr)
    deriving Repr

  /-- Patterns: wildcard, literal, range, tuple, path with named or positional
  subpatterns (including §5.8 type patterns). -/
  inductive Pattern where
    | wildcard
    | lit (l : Literal)
    | rangePat (lo : Literal) (hi : Literal) (inclusive : Bool)
    | tuplePat (ps : List Pattern)
    | pathPat (path : Name) (named : Option (List FieldPattern)) (positional : Option (List Pattern))
    deriving Repr

  inductive FieldPattern where
    | mk (name : Name) (pat : Option Pattern)
    deriving Repr
end

/-! ## Declarations -/

inductive Receiver where
  | implicit (mode : Option ParamMode) -- None = shared `self`
  deriving Repr, DecidableEq, BEq, Inhabited

inductive Param where
  | mk (name : Name) (mode : ParamMode) (ty : Ty)
  deriving Repr

inductive ContractClause where
  | requires (e : Expr)
  | ensures (e : Expr)
  deriving Repr

inductive TypeParam where
  | mk (name : Name) (bounds : List Name)
  deriving Repr, DecidableEq, BEq, Inhabited

structure FnSig where
  name : Name
  typeParams : List TypeParam
  receiver : Option Receiver
  params : List Param
  ret : Option Ty
  contracts : List ContractClause
  visibility : Visibility
  isAsync : Bool
  isUnsafe : Bool
  attrs : List Attribute
  deriving Repr

structure FnDecl where
  sig : FnSig
  body : Block
  deriving Repr

structure FieldDecl where
  visibility : Visibility
  name : Name
  ty : Ty
  deriving Repr

structure StructDecl where
  name : Name
  typeParams : List TypeParam
  fields : List FieldDecl
  invariant : Option Expr
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

inductive VariantFields where
  | named (fields : List FieldDecl)
  | positional (types : List Ty)
  deriving Repr

structure VariantDecl where
  name : Name
  fields : VariantFields
  deriving Repr

structure EnumDecl where
  name : Name
  typeParams : List TypeParam
  variants : List VariantDecl
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

structure InterfaceDecl where
  name : Name
  typeParams : List TypeParam
  methods : List (List Attribute × FnSig)
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

structure ImplDecl where
  target : Ty
  iface : Option Ty
  methods : List (List Attribute × Visibility × FnDecl)
  attrs : List Attribute
  deriving Repr

structure TypeAlias where
  name : Name
  ty : Ty
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

structure ConstDecl where
  name : Name
  ty : Ty
  value : Expr
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

structure StaticDecl where
  name : Name
  mutable : Bool
  ty : Ty
  value : Expr
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

inductive ForeignLang where
  | c | cpp | rust | asm
  deriving Repr, DecidableEq, BEq, Inhabited

inductive CodeBlock where
  | mk (lang : ForeignLang) (source : String)
  deriving Repr, DecidableEq, BEq, Inhabited

inductive ForeignItem where
  | include (path : String)
  | link (library : String)
  | decl (sig : FnSig)
  | code (block : CodeBlock)
  deriving Repr

structure ForeignBlock where
  kind : String -- "c", "c++", "rust", "asm", or "intrinsic"
  name : Name
  items : List ForeignItem
  visibility : Visibility
  attrs : List Attribute
  deriving Repr

structure TestDecl where
  name : String
  body : Block
  attrs : List Attribute
  deriving Repr

structure PropertyDecl where
  name : String
  params : List Param
  body : Block
  attrs : List Attribute
  deriving Repr

inductive Item where
  | importDecl (path : List Name)
  | fnDecl (decl : FnDecl)
  | structDecl (decl : StructDecl)
  | enumDecl (decl : EnumDecl)
  | interfaceDecl (decl : InterfaceDecl)
  | implDecl (decl : ImplDecl)
  | typeAlias (decl : TypeAlias)
  | constDecl (decl : ConstDecl)
  | staticDecl (decl : StaticDecl)
  | foreignBlock (decl : ForeignBlock)
  | testDecl (decl : TestDecl)
  | propertyDecl (decl : PropertyDecl)
  deriving Repr

structure ModuleDecl where
  path : List Name
  items : List Item
  moduleAttrs : List Attribute
  deriving Repr

/-- A source file is one module (§9.1). `expectedPath` is the file path relative
to `src/`; it must equal `module.path` for a well-formed program. -/
structure SourceModule where
  expectedPath : List Name
  decl : ModuleDecl
  source : String
  deriving Repr

structure Program where
  modules : List SourceModule
  deriving Repr

/-! ## Manifest, lockfile, policy, and build inputs (§9) -/

structure Dependency where
  name : Name
  version : String
  hash : String
  source : Option String
  deriving Repr, DecidableEq, BEq, Inhabited

inductive TrustMode where
  | sandbox
  | native
  deriving Repr, DecidableEq, BEq, Inhabited

inductive RuntimeProfile where
  | freestanding
  | host
  deriving Repr, DecidableEq, BEq, Inhabited

inductive ForeignManifestLang where
  | c | cpp | rust | asm | abi
  deriving Repr, DecidableEq, BEq, Inhabited

structure SymbolDecl where
  name : Name
  version : Option String
  deriving Repr, DecidableEq, BEq, Inhabited

structure ForeignManifest where
  name : Name
  lang : ForeignManifestLang
  sources : List String
  headers : List String
  includePaths : List String
  link : List String
  dynamic : Bool
  optional : Bool
  soname : Option String
  abi : Option String
  runtime : Option RuntimeProfile
  trust : TrustMode
  symbols : List SymbolDecl
  target : Option String
  deriving Repr, DecidableEq, BEq, Inhabited

structure Policy where
  deny : List CapKind
  requireLeastAuthority : Bool
  denyForeign : Bool
  deriving Repr, DecidableEq, BEq, Inhabited

structure ProfileConfig where
  opt : Nat
  contracts : String
  debug : Bool
  deriving Repr, DecidableEq, BEq, Inhabited

structure Manifest where
  name : Name
  version : String
  edition : String
  license : Option String
  dependencies : List Dependency
  foreignModules : List ForeignManifest
  policy : Policy
  releaseProfile : ProfileConfig
  features : List String
  deriving Repr

structure LockPackage where
  name : Name
  version : String
  source : String
  hash : String
  dependencies : List Name
  deriving Repr, DecidableEq, BEq, Inhabited

structure Lockfile where
  version : Nat
  packages : List LockPackage
  deriving Repr, DecidableEq, BEq, Inhabited

/-- All declared build inputs (§9.4). No ambient clock, network, randomness,
locale, hostname, or absolute path is a field. -/
structure BuildInputs where
  sourceHash : String
  manifestHash : String
  lockfileHash : String
  toolchain : String
  targetTriple : String
  runtimeProfile : RuntimeProfile
  abiManifest : String
  fastMath : Bool
  releaseProfile : String
  policy : Policy
  deriving Repr, DecidableEq, BEq, Inhabited

/-! ## Diagnostics, agent protocol, and trust documents (§11, §18) -/

structure SpanInfo where
  file : Name
  start : Nat
  end_ : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

structure FixEdit where
  file : Name
  start : Nat
  end_ : Nat
  replacement : String
  deriving Repr, DecidableEq, BEq, Inhabited

structure Fix where
  title : String
  confidence : Nat -- percent 0..100
  semanticsPreserving : Bool
  edits : List FixEdit
  deriving Repr, DecidableEq, BEq, Inhabited

inductive Severity where
  | error | warning | note
  deriving Repr, DecidableEq, BEq, Inhabited

structure Diagnostic where
  code : String
  severity : Severity
  category : String
  message : String
  primary : SpanInfo
  secondaries : List SpanInfo
  rule : String
  fixes : List Fix
  docs : String
  deriving Repr, DecidableEq, BEq, Inhabited

structure VerifyCheck where
  ok : Bool
  durationMs : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

structure VerifyReport where
  ok : Bool
  toolchain : String
  target : String
  checks : List (String × VerifyCheck)
  diagnostics : List Diagnostic
  certificate : Option String
  deriving Repr

-- The below protocol records are included so the trust protocol of Chapter 18
-- is represented in the formal model; their exact hash algorithms are modelled
-- in `Cerulean.Protocol`.

structure SymbolHashRecord where
  symbol : Name
  kind : String
  sourceHash : String
  derivedHash : String
  deriving Repr, DecidableEq, BEq, Inhabited

structure IdentityDoc where
  programHash : String
  artifactHash : String
  symbols : List SymbolHashRecord
  deriving Repr, DecidableEq, BEq, Inhabited

structure PatchEdit where
  file : String
  start : Nat
  end_ : Nat
  replacement : String
  deriving Repr, DecidableEq, BEq, Inhabited

structure PatchBase where
  programHash : String
  symbols : List SymbolHashRecord
  deriving Repr, DecidableEq, BEq, Inhabited

structure PatchDeclared where
  capabilitiesAdded : List (Name × List CapKind)
  trustAdded : List String
  obligationsChanged : List Name
  reason : Option String
  deriving Repr, DecidableEq, BEq, Inhabited

structure PatchDoc where
  base : PatchBase
  edits : List PatchEdit
  intent : Option String
  declared : PatchDeclared
  deriving Repr, DecidableEq, BEq, Inhabited

structure AttestDoc where
  toolchain : String
  target : String
  seed : Nat
  sourceHash : String
  artifactHash : String
  lockfileHash : String
  symbols : List SymbolHashRecord
  capabilityMap : List (Name × List CapKind)
  policyOk : Bool
  unsafeInventory : List String
  foreignInventory : List String
  contractResults : List String
  testResults : List String
  checks : List (String × Bool)
  ok : Bool
  attestationHash : String
  deriving Repr

/-- One of the 12 agent JSON-RPC methods (§11.9). -/
inductive RpcMethod where
  | check | verify | context | capabilities | typeAt | borrowState
  | explain | fix | impact | validNext | checkpoint | restore
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Every command in §11.2. -/
inductive CliCommand where
  | check | parse | build | emit | prove | lock | update | vendor | add | remove
  | run | test | verify | fmt | fix | doc | context | impact | explain | audit
  | caps | checkpoint | restore | diffSemantic | agent | intrinsics | doctor
  | identity | slice | patch | attest | help | version
  deriving Repr, DecidableEq, BEq, Inhabited

end Cerulean
