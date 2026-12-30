namespace Cerulean
namespace Surface

/-! # T1: parsing determinism and formatting round-trip for CoreSafe surface syntax

This file gives a small but concrete CoreSafe surface grammar with the
statement/expression disambiguation rule from spec/04 §4.6.1, a total
deterministic lexer/parser, an inductive grammar relation independent of the
parser, and a canonical formatter.  The main theorem is
`Cerulean.T1_parse_determinism`.
-/

/-! ### Tokens and lexer -/

inductive Tok where
  | ident (s : String)
  | num (n : Nat)
  | str (s : String)
  | kwLet | kwIf | kwElse | kwMatch | kwWhile | kwUnsafe | kwFn
  | kwTrue | kwFalse
  | lp | rp | lb | rb | semi | comma | assign | fatArrow | plus | star
  deriving DecidableEq, Repr

def isSpaceChar (c : Char) : Bool :=
  c = ' ' || c = '\n' || c = '\t' || c = '\r'

def isDigitChar (c : Char) : Bool :=
  c = '0' || c = '1' || c = '2' || c = '3' || c = '4' ||
  c = '5' || c = '6' || c = '7' || c = '8' || c = '9'

def isIdentStartChar (c : Char) : Bool :=
  (c = '_') || ('a' ≤ c && c ≤ 'z') || ('A' ≤ c && c ≤ 'Z')

def isIdentChar (c : Char) : Bool :=
  isIdentStartChar c || isDigitChar c

def digitVal (c : Char) : Nat :=
  if c = '0' then 0 else if c = '1' then 1 else if c = '2' then 2
  else if c = '3' then 3 else if c = '4' then 4 else if c = '5' then 5
  else if c = '6' then 6 else if c = '7' then 7 else if c = '8' then 8
  else 9

def takeWhile (p : Char → Bool) : List Char → List Char × List Char
  | [] => ([], [])
  | c :: cs =>
      if p c then
        let (pref, rest) := takeWhile p cs
        (c :: pref, rest)
      else ([], c :: cs)

def charsIdent (cs : List Char) : String :=
  String.ofList (takeWhile isIdentChar cs).1

def dropIdent (cs : List Char) : List Char :=
  (takeWhile isIdentChar cs).2

def charsNat (cs : List Char) : Nat :=
  (takeWhile isDigitChar cs).1.foldl (fun acc c => acc * 10 + digitVal c) 0

def dropNat (cs : List Char) : List Char :=
  (takeWhile isDigitChar cs).2

def keywordOrIdent (s : String) : Tok :=
  if s = "let" then Tok.kwLet
  else if s = "if" then Tok.kwIf
  else if s = "else" then Tok.kwElse
  else if s = "match" then Tok.kwMatch
  else if s = "while" then Tok.kwWhile
  else if s = "unsafe" then Tok.kwUnsafe
  else if s = "fn" then Tok.kwFn
  else if s = "true" then Tok.kwTrue
  else if s = "false" then Tok.kwFalse
  else Tok.ident s

def lexString (cs : List Char) : List Tok × List Char :=
  let rec go : List Char → List Char → List Tok × List Char
    | [], acc => ([Tok.str (String.ofList acc.reverse)], [])
    | '"' :: rest, acc => ([Tok.str (String.ofList acc.reverse)], rest)
    | c :: rest, acc => go rest (c :: acc)
  go cs []

def lexGo : Nat → List Char → List Tok
  | 0, _ => []
  | _, [] => []
  | n + 1, c :: rest =>
      if isSpaceChar c then lexGo n rest
      else if isIdentStartChar c then
        let s := charsIdent (c :: rest)
        keywordOrIdent s :: lexGo n (dropIdent (c :: rest))
      else if isDigitChar c then
        let k := charsNat (c :: rest)
        Tok.num k :: lexGo n (dropNat (c :: rest))
      else if c = '"' then
        let (toks, rest') := lexString rest
        toks ++ lexGo n rest'
      else if c = '=' then
        match rest with
        | '>' :: rest' => Tok.fatArrow :: lexGo n rest'
        | _ => Tok.assign :: lexGo n rest
      else if c = '+' then Tok.plus :: lexGo n rest
      else if c = '*' then Tok.star :: lexGo n rest
      else if c = '(' then Tok.lp :: lexGo n rest
      else if c = ')' then Tok.rp :: lexGo n rest
      else if c = '{' then Tok.lb :: lexGo n rest
      else if c = '}' then Tok.rb :: lexGo n rest
      else if c = ';' then Tok.semi :: lexGo n rest
      else if c = ',' then Tok.comma :: lexGo n rest
      else lexGo n rest

/-- Deterministic lexer over the concrete token alphabet. -/
def lex (cs : List Char) : List Tok :=
  lexGo (cs.length + 1) cs

theorem lex_deterministic (cs : List Char) (t1 t2 : List Tok)
    (h1 : lex cs = t1) (h2 : lex cs = t2) : t1 = t2 := by
  calc
    t1 = lex cs := h1.symm
    _ = t2 := h2

/-! ### Concrete CST / AST representation -/

inductive Lit where
  | num (n : Nat)
  | bool (b : Bool)
  | str (s : String)
  deriving DecidableEq, Repr

inductive BinOp where
  | add
  | mul
  deriving DecidableEq, Repr

def binOpTok : BinOp → Tok
  | .add => Tok.plus
  | .mul => Tok.star

def binOpOfTok : Tok → Option BinOp
  | Tok.plus => some .add
  | Tok.star => some .mul
  | _ => none

/-- The concrete CoreSafe concrete syntax tree.  Blocks are sequences of
statements with an optional final value expression; `block`, `ifExpr`,
`matchExpr`, and `unsafeExpr` are the block-like constructs of §4.6.1. -/
inductive Cst where
  | lit (l : Lit)
  | var (x : String)
  | binop (op : BinOp) (a b : Cst)
  | ifExpr (cond : Cst) (thenB : Cst) (elseB : Option Cst)
  | matchExpr (scrut : Cst) (arms : List Cst)
  | blockExpr (b : Cst)
  | unsafeExpr (reason : String) (b : Cst)
  | block (stmts : List Cst) (tail : Option Cst)
  | letStmt (x : String) (init : Cst)
  | whileStmt (cond : Cst) (body : Cst)
  | exprStmt (e : Cst)
  | blockStmt (b : Cst)
  | ifStmt (cond : Cst) (thenB : Cst) (elseB : Option Cst)
  | matchStmt (scrut : Cst) (arms : List Cst)
  | unsafeStmt (reason : String) (b : Cst)
  | patWild
  | patVar (x : String)
  | patLit (l : Lit)
  | arm (pat : Cst) (body : Cst)
  | fun (name : String) (body : Cst)

structure CFun where
  name : String
  body : Cst

structure CProgram where
  funcs : List CFun

/-! ### Block-like constructs and §4.6.1 helpers -/

inductive BlockLike where
  | block (b : Cst)
  | ifE (cond : Cst) (thenB : Cst) (elseB : Option Cst)
  | matchE (scrut : Cst) (arms : List Cst)
  | unsafeE (reason : String) (b : Cst)

def BlockLike.toExpr : BlockLike → Cst
  | .block b => .blockExpr b
  | .ifE c t e => .ifExpr c t e
  | .matchE s a => .matchExpr s a
  | .unsafeE r b => .unsafeExpr r b

def BlockLike.toStmt : BlockLike → Cst
  | .block b => .blockStmt b
  | .ifE c t e => .ifStmt c t e
  | .matchE s a => .matchStmt s a
  | .unsafeE r b => .unsafeStmt r b

def isBlockLikeStart : Tok → Bool
  | .kwIf | .kwMatch | .lb | .kwUnsafe => true
  | _ => false

def Cst.asBlockLike? : Cst → Option BlockLike
  | .ifExpr c t e => some (.ifE c t e)
  | .matchExpr s a => some (.matchE s a)
  | .blockExpr b => some (.block b)
  | .unsafeExpr r b => some (.unsafeE r b)
  | _ => none

def isBlockLikeExpr (e : Cst) : Bool := (e.asBlockLike?).isSome

/-! ### Canonical formatter -/

def formatLit : Lit → List Tok
  | .num n => [Tok.num n]
  | .bool true => [Tok.kwTrue]
  | .bool false => [Tok.kwFalse]
  | .str s => [Tok.str s]

mutual
def formatCst : Cst → List Tok
  | .lit l => formatLit l
  | .var x => [Tok.ident x]
  | .binop op a b =>
      Tok.lp :: (formatCst a ++ binOpTok op :: (formatCst b ++ [Tok.rp]))
  | .ifExpr c tb eb =>
      Tok.kwIf :: Tok.lp :: (formatCst c ++ Tok.rp :: (formatCst tb ++
        match eb with
        | none => []
        | some b => Tok.kwElse :: formatCst b))
  | .matchExpr s arms =>
      Tok.kwMatch :: Tok.lp :: (formatCst s ++ Tok.rp :: Tok.lb ::
        (formatList arms ++ [Tok.rb]))
  | .blockExpr b => formatCst b
  | .unsafeExpr r b => Tok.kwUnsafe :: Tok.str r :: formatCst b
  | .block stmts tail =>
      Tok.lb :: (formatList stmts ++
        (match tail with | none => [] | some e => formatCst e) ++ [Tok.rb])
  | .letStmt x e =>
      Tok.kwLet :: Tok.ident x :: Tok.assign :: (formatCst e ++ [Tok.semi])
  | .whileStmt c b =>
      Tok.kwWhile :: Tok.lp :: (formatCst c ++ Tok.rp :: formatCst b)
  | .exprStmt e =>
      if isBlockLikeExpr e then
        Tok.lp :: (formatCst e ++ [Tok.rp, Tok.semi])
      else
        formatCst e ++ [Tok.semi]
  | .blockStmt b => formatCst b
  | .ifStmt c tb eb =>
      Tok.kwIf :: Tok.lp :: (formatCst c ++ Tok.rp :: (formatCst tb ++
        match eb with
        | none => []
        | some b => Tok.kwElse :: formatCst b))
  | .matchStmt s arms =>
      Tok.kwMatch :: Tok.lp :: (formatCst s ++ Tok.rp :: Tok.lb ::
        (formatList arms ++ [Tok.rb]))
  | .unsafeStmt r b => Tok.kwUnsafe :: Tok.str r :: formatCst b
  | .patWild => [Tok.ident "_"]
  | .patVar x => [Tok.ident x]
  | .patLit l => formatLit l
  | .arm p e => formatCst p ++ Tok.fatArrow :: (formatCst e ++ [Tok.comma])
  | .fun name body => Tok.kwFn :: Tok.ident name :: Tok.lp :: Tok.rp :: formatCst body

def formatList : List Cst → List Tok
  | [] => []
  | x :: xs => formatCst x ++ formatList xs
end

def formatTail : Option Cst → List Tok
  | none => []
  | some e => formatCst e

def formatFun (f : CFun) : List Tok :=
  Tok.kwFn :: Tok.ident f.name :: Tok.lp :: Tok.rp :: formatCst f.body

def formatFuns : List CFun → List Tok
  | [] => []
  | f :: fs => formatFun f ++ formatFuns fs

def formatProgram (p : CProgram) : List Tok :=
  formatFuns p.funcs

/-! ### Parser intermediate results and grammar relation -/

inductive Mode where
  | atom
  | mul
  | chainMul (acc : Cst)
  | expr
  | chainAdd (acc : Cst)
  | pat
  | arms
  | ifNode
  | matchNode
  | blockLike
  | stmt
  | blockItems
  | block
  | funs

inductive Frag where
  | atom (e : Cst)
  | mul (e : Cst)
  | chainMul (acc e : Cst)
  | expr (e : Cst)
  | chainAdd (acc e : Cst)
  | pat (p : Cst)
  | arms (arms : List Cst)
  | ifNode (c : Cst) (tb : Cst) (eb : Option Cst)
  | matchNode (s : Cst) (arms : List Cst)
  | stmt (s : Cst)
  | blockLike (bl : BlockLike)
  | blockItems (stmts : List Cst) (tail : Option Cst)
  | block (b : Cst)
  | funs (fs : List CFun)

def fragMode : Frag → Mode
  | .atom _ => .atom
  | .mul _ => .mul
  | .chainMul acc _ => .chainMul acc
  | .expr _ => .expr
  | .chainAdd acc _ => .chainAdd acc
  | .pat _ => .pat
  | .arms _ => .arms
  | .ifNode .. => .ifNode
  | .matchNode .. => .matchNode
  | .stmt _ => .stmt
  | .blockLike _ => .blockLike
  | .blockItems .. => .blockItems
  | .block _ => .block
  | .funs _ => .funs

def modeRank : Mode → Nat
  | .atom => 2
  | .mul => 4
  | .chainMul _ => 1
  | .expr => 6
  | .chainAdd _ => 1
  | .pat => 1
  | .arms => 3
  | .ifNode => 1
  | .matchNode => 1
  | .blockLike => 4
  | .stmt => 8
  | .blockItems => 10
  | .block => 1
  | .funs => 1

def headIs (t : Tok) : List Tok → Bool
  | [] => false
  | u :: _ => decide (u = t)

/-! ### Inductive grammar relation (independent of the parser) -/

inductive G : List Tok → Frag → List Tok → Prop where
  | atom_num {n rest} :
      G (Tok.num n :: rest) (.atom (.lit (.num n))) rest
  | atom_boolT {rest} :
      G (Tok.kwTrue :: rest) (.atom (.lit (.bool true))) rest
  | atom_boolF {rest} :
      G (Tok.kwFalse :: rest) (.atom (.lit (.bool false))) rest
  | atom_str {s rest} :
      G (Tok.str s :: rest) (.atom (.lit (.str s))) rest
  | atom_var {x rest} :
      x ≠ "_" →
      G (Tok.ident x :: rest) (.atom (.var x)) rest
  | atom_paren {toks e rest} :
      G toks (.expr e) (Tok.rp :: rest) →
      G (Tok.lp :: toks) (.atom e) rest
  | atom_if {toks c tb eb rest} :
      G toks (.ifNode c tb eb) rest →
      G (Tok.kwIf :: toks) (.atom (.ifExpr c tb eb)) rest
  | atom_match {toks s arms rest} :
      G toks (.matchNode s arms) rest →
      G (Tok.kwMatch :: toks) (.atom (.matchExpr s arms)) rest
  | atom_block {toks b rest} :
      G toks (.block b) rest →
      G toks (.atom (.blockExpr b)) rest
  | atom_unsafe {toks r b rest} :
      G toks (.block b) rest →
      G (Tok.kwUnsafe :: Tok.str r :: toks) (.atom (.unsafeExpr r b)) rest
  | chainMul_done {acc toks} :
      headIs Tok.star toks = false →
      G toks (.chainMul acc acc) toks
  | chainMul_step {acc toks b rest1 e rest} :
      G toks (.atom b) rest1 →
      G rest1 (.chainMul (.binop .mul acc b) e) rest →
      G (Tok.star :: toks) (.chainMul acc e) rest
  | mul_mk {toks a rest1 e rest2} :
      G toks (.atom a) rest1 →
      G rest1 (.chainMul a e) rest2 →
      G toks (.mul e) rest2
  | chainAdd_done {acc toks} :
      headIs Tok.plus toks = false →
      G toks (.chainAdd acc acc) toks
  | chainAdd_step {acc toks b rest1 e rest} :
      G toks (.mul b) rest1 →
      G rest1 (.chainAdd (.binop .add acc b) e) rest →
      G (Tok.plus :: toks) (.chainAdd acc e) rest
  | expr_mk {toks m rest1 e rest2} :
      G toks (.mul m) rest1 →
      G rest1 (.chainAdd m e) rest2 →
      G toks (.expr e) rest2
  | pat_wild {rest} :
      G (Tok.ident "_" :: rest) (.pat .patWild) rest
  | pat_var {x rest} :
      x ≠ "_" →
      G (Tok.ident x :: rest) (.pat (.patVar x)) rest
  | pat_num {n rest} :
      G (Tok.num n :: rest) (.pat (.patLit (.num n))) rest
  | pat_boolT {rest} :
      G (Tok.kwTrue :: rest) (.pat (.patLit (.bool true))) rest
  | pat_boolF {rest} :
      G (Tok.kwFalse :: rest) (.pat (.patLit (.bool false))) rest
  | pat_str {s rest} :
      G (Tok.str s :: rest) (.pat (.patLit (.str s))) rest
  | arms_nil {rest} :
      G (Tok.rb :: rest) (.arms []) rest
  | arms_last {toks pat rest2 body rest} :
      G toks (.pat pat) (Tok.fatArrow :: rest2) →
      G rest2 (.expr body) (Tok.rb :: rest) →
      G toks (.arms [.arm pat body]) rest
  | arms_cons {toks pat rest2 body r3 arms rest} :
      G toks (.pat pat) (Tok.fatArrow :: rest2) →
      G rest2 (.expr body) (Tok.comma :: r3) →
      G r3 (.arms arms) rest →
      G toks (.arms (.arm pat body :: arms)) rest
  | ifNode_noElse {toks c r2 tb rest} :
      G toks (.expr c) (Tok.rp :: r2) →
      G r2 (.block tb) rest →
      headIs Tok.kwElse rest = false →
      G (Tok.lp :: toks) (.ifNode c tb none) rest
  | ifNode_else {toks c r2 tb r3 eb rest} :
      G toks (.expr c) (Tok.rp :: r2) →
      G r2 (.block tb) (Tok.kwElse :: r3) →
      G r3 (.block eb) rest →
      G (Tok.lp :: toks) (.ifNode c tb (some eb)) rest
  | matchNode_mk {toks s r3 arms rest} :
      G toks (.expr s) (Tok.rp :: Tok.lb :: r3) →
      G r3 (.arms arms) rest →
      G (Tok.lp :: toks) (.matchNode s arms) rest
  | stmt_let {x toks e rest} :
      G toks (.expr e) (Tok.semi :: rest) →
      G (Tok.kwLet :: Tok.ident x :: Tok.assign :: toks) (.stmt (.letStmt x e)) rest
  | stmt_while {toks c rpRest b rest} :
      G toks (.expr c) (Tok.rp :: rpRest) →
      G rpRest (.block b) rest →
      G (Tok.kwWhile :: Tok.lp :: toks) (.stmt (.whileStmt c b)) rest
  | stmt_expr {toks e rest} :
      G toks (.expr e) (Tok.semi :: rest) →
      G toks (.stmt (.exprStmt e)) rest
  | blockLike_block {toks b rest} :
      G toks (.block b) rest →
      G toks (.blockLike (.block b)) rest
  | blockLike_if {toks c tb eb rest} :
      G toks (.ifNode c tb eb) rest →
      G (Tok.kwIf :: toks) (.blockLike (.ifE c tb eb)) rest
  | blockLike_match {toks s arms rest} :
      G toks (.matchNode s arms) rest →
      G (Tok.kwMatch :: toks) (.blockLike (.matchE s arms)) rest
  | blockLike_unsafe {toks r b rest} :
      G toks (.block b) rest →
      G (Tok.kwUnsafe :: Tok.str r :: toks) (.blockLike (.unsafeE r b)) rest
  | blockItems_nil {rest} :
      G (Tok.rb :: rest) (.blockItems [] none) rest
  | blockItems_tailBlock {toks bl rest} :
      G toks (.blockLike bl) (Tok.rb :: rest) →
      G toks (.blockItems [] (some bl.toExpr)) rest
  | blockItems_stmtBlock {toks bl t r stmts tail rest} :
      G toks (.blockLike bl) (t :: r) →
      t ≠ Tok.rb →
      t ≠ Tok.semi →
      G (t :: r) (.blockItems stmts tail) rest →
      G toks (.blockItems (bl.toStmt :: stmts) tail) rest
  | blockItems_let {x toks e rest stmts tail rest'} :
      G toks (.expr e) (Tok.semi :: rest) →
      G rest (.blockItems stmts tail) rest' →
      G (Tok.kwLet :: Tok.ident x :: Tok.assign :: toks)
        (.blockItems (.letStmt x e :: stmts) tail) rest'
  | blockItems_while {toks c rpRest b rest stmts tail rest'} :
      G toks (.expr c) (Tok.rp :: rpRest) →
      G rpRest (.block b) rest →
      G rest (.blockItems stmts tail) rest' →
      G (Tok.kwWhile :: Tok.lp :: toks)
        (.blockItems (.whileStmt c b :: stmts) tail) rest'
  | blockItems_exprStmt {t ts e rest stmts tail rest'} :
      isBlockLikeStart t = false →
      G (t :: ts) (.expr e) (Tok.semi :: rest) →
      G rest (.blockItems stmts tail) rest' →
      G (t :: ts) (.blockItems (.exprStmt e :: stmts) tail) rest'
  | blockItems_tailExpr {t ts e rest} :
      isBlockLikeStart t = false →
      G (t :: ts) (.expr e) (Tok.rb :: rest) →
      G (t :: ts) (.blockItems [] (some e)) rest
  | block_mk {toks stmts tail rest} :
      G toks (.blockItems stmts tail) rest →
      G (Tok.lb :: toks) (.block (.block stmts tail)) rest
  | funs_nil :
      G [] (.funs []) []
  | funs_cons {name rest b rest1 fs rest2} :
      G rest (.block b) rest1 →
      G rest1 (.funs fs) rest2 →
      G (Tok.kwFn :: Tok.ident name :: Tok.lp :: Tok.rp :: rest)
        (.funs (⟨name, b⟩ :: fs)) rest2

/-! ### Fuel-based deterministic recursive-descent parser -/

def parse : Nat → Mode → List Tok → Option (Frag × List Tok)
  | 0, _, _ => none
  | n + 1, .atom, toks =>
      match toks with
      | Tok.num k :: rest => some (.atom (.lit (.num k)), rest)
      | Tok.str s :: rest => some (.atom (.lit (.str s)), rest)
      | Tok.kwTrue :: rest => some (.atom (.lit (.bool true)), rest)
      | Tok.kwFalse :: rest => some (.atom (.lit (.bool false)), rest)
      | Tok.ident x :: rest =>
          if x = "_" then none else some (.atom (.var x), rest)
      | Tok.lp :: rest =>
          match parse n .expr rest with
          | some (.expr e, Tok.rp :: rest') => some (.atom e, rest')
          | _ => none
      | Tok.kwIf :: rest =>
          match parse n .ifNode rest with
          | some (.ifNode c tb eb, rest') => some (.atom (.ifExpr c tb eb), rest')
          | _ => none
      | Tok.kwMatch :: rest =>
          match parse n .matchNode rest with
          | some (.matchNode s arms, rest') => some (.atom (.matchExpr s arms), rest')
          | _ => none
      | Tok.lb :: _ =>
          match parse n .block toks with
          | some (.block b, rest') => some (.atom (.blockExpr b), rest')
          | _ => none
      | Tok.kwUnsafe :: Tok.str r :: rest =>
          match parse n .block rest with
          | some (.block b, rest') => some (.atom (.unsafeExpr r b), rest')
          | _ => none
      | _ => none
  | n + 1, .chainMul acc, toks =>
      match toks with
      | Tok.star :: rest =>
          match parse n .atom rest with
          | some (.atom b, rest1) =>
              match parse n (.chainMul (.binop .mul acc b)) rest1 with
              | some (.chainMul _ e, rest2) => some (.chainMul acc e, rest2)
              | _ => none
          | _ => none
      | _ => some (.chainMul acc acc, toks)
  | n + 1, .mul, toks =>
      match parse n .atom toks with
      | some (.atom a, rest1) =>
          match parse n (.chainMul a) rest1 with
          | some (.chainMul _ e, rest2) => some (.mul e, rest2)
          | _ => none
      | _ => none
  | n + 1, .chainAdd acc, toks =>
      match toks with
      | Tok.plus :: rest =>
          match parse n .mul rest with
          | some (.mul b, rest1) =>
              match parse n (.chainAdd (.binop .add acc b)) rest1 with
              | some (.chainAdd _ e, rest2) => some (.chainAdd acc e, rest2)
              | _ => none
          | _ => none
      | _ => some (.chainAdd acc acc, toks)
  | n + 1, .expr, toks =>
      match parse n .mul toks with
      | some (.mul m, rest1) =>
          match parse n (.chainAdd m) rest1 with
          | some (.chainAdd _ e, rest2) => some (.expr e, rest2)
          | _ => none
      | _ => none
  | n + 1, .pat, toks =>
      match toks with
      | Tok.ident "_" :: rest => some (.pat .patWild, rest)
      | Tok.ident x :: rest => some (.pat (.patVar x), rest)
      | Tok.num k :: rest => some (.pat (.patLit (.num k)), rest)
      | Tok.kwTrue :: rest => some (.pat (.patLit (.bool true)), rest)
      | Tok.kwFalse :: rest => some (.pat (.patLit (.bool false)), rest)
      | Tok.str s :: rest => some (.pat (.patLit (.str s)), rest)
      | _ => none
  | n + 1, .arms, toks =>
      match toks with
      | Tok.rb :: rest => some (.arms [], rest)
      | _ =>
          match parse n .pat toks with
          | some (.pat p, Tok.fatArrow :: rest2) =>
              match parse n .expr rest2 with
              | some (.expr body, rest3) =>
                  match rest3 with
                  | Tok.rb :: rest4 => some (.arms [.arm p body], rest4)
                  | Tok.comma :: r3 =>
                      match parse n .arms r3 with
                      | some (.arms arms, rest4) => some (.arms (.arm p body :: arms), rest4)
                      | _ => none
                  | _ => none
              | _ => none
          | _ => none
  | n + 1, .ifNode, toks =>
      match toks with
      | Tok.lp :: rest =>
          match parse n .expr rest with
          | some (.expr c, Tok.rp :: r2) =>
              match parse n .block r2 with
              | some (.block tb, rest1) =>
                  match rest1 with
                  | Tok.kwElse :: r3 =>
                      match parse n .block r3 with
                      | some (.block eb, rest2) => some (.ifNode c tb (some eb), rest2)
                      | _ => none
                  | _ => some (.ifNode c tb none, rest1)
              | _ => none
          | _ => none
      | _ => none
  | n + 1, .matchNode, toks =>
      match toks with
      | Tok.lp :: rest =>
          match parse n .expr rest with
          | some (.expr s, Tok.rp :: Tok.lb :: r3) =>
              match parse n .arms r3 with
              | some (.arms arms, rest') => some (.matchNode s arms, rest')
              | _ => none
          | _ => none
      | _ => none
  | n + 1, .blockLike, toks =>
      match toks with
      | Tok.lb :: _ =>
          match parse n .block toks with
          | some (.block b, rest') => some (.blockLike (.block b), rest')
          | _ => none
      | Tok.kwIf :: rest =>
          match parse n .ifNode rest with
          | some (.ifNode c tb eb, rest') => some (.blockLike (.ifE c tb eb), rest')
          | _ => none
      | Tok.kwMatch :: rest =>
          match parse n .matchNode rest with
          | some (.matchNode s arms, rest') => some (.blockLike (.matchE s arms), rest')
          | _ => none
      | Tok.kwUnsafe :: Tok.str r :: rest =>
          match parse n .block rest with
          | some (.block b, rest') => some (.blockLike (.unsafeE r b), rest')
          | _ => none
      | _ => none
  | n + 1, .stmt, toks =>
      match toks with
      | Tok.kwLet :: Tok.ident x :: Tok.assign :: rest =>
          match parse n .expr rest with
          | some (.expr e, Tok.semi :: rest2) => some (.stmt (.letStmt x e), rest2)
          | _ => none
      | Tok.kwWhile :: Tok.lp :: rest =>
          match parse n .expr rest with
          | some (.expr c, Tok.rp :: r2) =>
              match parse n .block r2 with
              | some (.block b, rest3) => some (.stmt (.whileStmt c b), rest3)
              | _ => none
          | _ => none
      | _ =>
          match parse n .expr toks with
          | some (.expr e, Tok.semi :: rest2) => some (.stmt (.exprStmt e), rest2)
          | _ => none
  | n + 1, .blockItems, toks =>
      match toks with
      | Tok.rb :: rest => some (.blockItems [] none, rest)
      | Tok.lb :: _ => blockLikeItem n toks
      | Tok.kwIf :: _ => blockLikeItem n toks
      | Tok.kwMatch :: _ => blockLikeItem n toks
      | Tok.kwUnsafe :: _ => blockLikeItem n toks
      | Tok.kwLet :: _ =>
          match parse n .stmt toks with
          | some (.stmt s, rest) =>
              match parse n .blockItems rest with
              | some (.blockItems ss tail, rest') => some (.blockItems (s :: ss) tail, rest')
              | _ => none
          | _ => none
      | Tok.kwWhile :: _ =>
          match parse n .stmt toks with
          | some (.stmt s, rest) =>
              match parse n .blockItems rest with
              | some (.blockItems ss tail, rest') => some (.blockItems (s :: ss) tail, rest')
              | _ => none
          | _ => none
      | _ =>
          match parse n .expr toks with
          | some (.expr e, Tok.semi :: r2) =>
              match parse n .blockItems r2 with
              | some (.blockItems ss tail, rest') => some (.blockItems (.exprStmt e :: ss) tail, rest')
              | _ => none
          | some (.expr e, Tok.rb :: r2) => some (.blockItems [] (some e), r2)
          | _ => none
  | n + 1, .block, toks =>
      match toks with
      | Tok.lb :: rest =>
          match parse n .blockItems rest with
          | some (.blockItems ss tail, rest') => some (.block (.block ss tail), rest')
          | _ => none
      | _ => none
  | n + 1, .funs, toks =>
      match toks with
      | [] => some (.funs [], [])
      | Tok.kwFn :: Tok.ident name :: Tok.lp :: Tok.rp :: rest =>
          match parse n .block rest with
          | some (.block b, rest1) =>
              match parse n .funs rest1 with
              | some (.funs fs, rest2) => some (.funs (⟨name, b⟩ :: fs), rest2)
              | _ => none
          | _ => none
      | _ => none
where
  blockLikeItem (n : Nat) (toks : List Tok) : Option (Frag × List Tok) :=
    match parse n .blockLike toks with
    | some (.blockLike bl, rest) =>
        match rest with
        | Tok.rb :: rest' => some (.blockItems [] (some bl.toExpr), rest')
        | Tok.semi :: _ => none
        | _ =>
            match parse n .blockItems rest with
            | some (.blockItems ss tail, rest') => some (.blockItems (bl.toStmt :: ss) tail, rest')
            | _ => none
    | _ => none

def parseProgram (toks : List Tok) : Option CProgram :=
  match parse (64 * (toks.length + 1) + 64) .funs toks with
  | some (.funs fs, []) => some ⟨fs⟩
  | _ => none

def GProgram (toks : List Tok) (p : CProgram) : Prop :=
  G toks (.funs p.funcs) []





/-! ### Parser soundness -/

private theorem parse_sound_atom (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .atom toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .atom := by
  cases toks with
  | nil => simp [parse] at h
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case ident x =>
          rcases h with ⟨hx, hf, hr⟩
          subst hf; subst hr
          exact ⟨G.atom_var hx, rfl⟩
      case num k =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.atom_num, rfl⟩
      case str s =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.atom_str, rfl⟩
      case kwTrue =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.atom_boolT, rfl⟩
      case kwFalse =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.atom_boolF, rfl⟩
      case lp =>
          split at h
          case h_1 =>
              rename_i x e c heq
              cases h
              exact ⟨G.atom_paren (ih .expr ts (.expr e) (Tok.rp :: rest) heq).1, rfl⟩
          case h_2 => simp at h
      case lb =>
          split at h
          case h_1 =>
              rename_i x b c heq
              cases h
              exact ⟨G.atom_block (ih .block (Tok.lb :: ts) (.block b) rest heq).1, rfl⟩
          case h_2 => simp at h
      case kwIf =>
          split at h
          case h_1 =>
              rename_i x c tb eb z heq
              cases h
              exact ⟨G.atom_if (ih .ifNode ts (.ifNode c tb eb) rest heq).1, rfl⟩
          case h_2 => simp at h
      case kwMatch =>
          split at h
          case h_1 =>
              rename_i x s arms z heq
              cases h
              exact ⟨G.atom_match (ih .matchNode ts (.matchNode s arms) rest heq).1, rfl⟩
          case h_2 => simp at h
      case kwUnsafe =>
          cases ts with
          | nil => simp [parse] at h
          | cons t2 rs =>
              cases t2 <;> try simp [parse] at h
              case str reason =>
                  split at h
                  case h_1 =>
                      rename_i x b z heq
                      cases h
                      exact ⟨G.atom_unsafe (ih .block rs (.block b) rest heq).1, rfl⟩
                  case h_2 => simp at h

private theorem parse_sound_chainMul (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (acc : Cst) (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) (.chainMul acc) toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .chainMul acc := by
  cases toks with
  | nil =>
      simp [parse] at h
      rcases h with ⟨hf, hr⟩
      subst hf; subst hr
      exact ⟨G.chainMul_done (by simp [headIs]), rfl⟩
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case star =>
          split at h
          case h_1 =>
              rename_i x b rest1 heqA
              split at h
              case h_1 =>
                  rename_i y z e rest2 heqC
                  cases h
                  have hA := ih .atom ts (.atom b) rest1 heqA
                  have hC := ih (.chainMul (Cst.binop .mul acc b)) rest1
                    (.chainMul z e) rest heqC
                  have hz : z = Cst.binop .mul acc b := by
                    have hm := hC.2
                    simp only [fragMode] at hm
                    injection hm with hz
                  subst hz
                  exact ⟨G.chainMul_step hA.1 hC.1, rfl⟩
              case h_2 => simp at h
          case h_2 => simp at h
      all_goals
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.chainMul_done (by simp [headIs]), rfl⟩

private theorem parse_sound_chainAdd (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (acc : Cst) (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) (.chainAdd acc) toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .chainAdd acc := by
  cases toks with
  | nil =>
      simp [parse] at h
      rcases h with ⟨hf, hr⟩
      subst hf; subst hr
      exact ⟨G.chainAdd_done (by simp [headIs]), rfl⟩
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case plus =>
          split at h
          case h_1 =>
              rename_i x b rest1 heqA
              split at h
              case h_1 =>
                  rename_i y z e rest2 heqC
                  cases h
                  have hA := ih .mul ts (.mul b) rest1 heqA
                  have hC := ih (.chainAdd (Cst.binop .add acc b)) rest1
                    (.chainAdd z e) rest heqC
                  have hz : z = Cst.binop .add acc b := by
                    have hm := hC.2
                    simp only [fragMode] at hm
                    injection hm with hz
                  subst hz
                  exact ⟨G.chainAdd_step hA.1 hC.1, rfl⟩
              case h_2 => simp at h
          case h_2 => simp at h
      all_goals
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.chainAdd_done (by simp [headIs]), rfl⟩

private theorem parse_sound_mul (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .mul toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .mul := by
  simp [parse] at h
  split at h
  case h_1 =>
      rename_i x a rest1 heqA
      split at h
      case h_1 =>
          rename_i y z e rest2 heqC
          cases h
          have hA := ih .atom toks (.atom a) rest1 heqA
          have hC := ih (.chainMul a) rest1 (.chainMul z e) rest heqC
          have hz : z = a := by
            have hm := hC.2
            simp only [fragMode] at hm
            injection hm with hz
          subst hz
          exact ⟨G.mul_mk hA.1 hC.1, rfl⟩
      case h_2 => simp at h
  case h_2 => simp at h

private theorem parse_sound_expr (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .expr toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .expr := by
  simp [parse] at h
  split at h
  case h_1 =>
      rename_i x m rest1 heqM
      split at h
      case h_1 =>
          rename_i y z e rest2 heqC
          cases h
          have hM := ih .mul toks (.mul m) rest1 heqM
          have hC := ih (.chainAdd m) rest1 (.chainAdd z e) rest heqC
          have hz : z = m := by
            have hm := hC.2
            simp only [fragMode] at hm
            injection hm with hz
          subst hz
          exact ⟨G.expr_mk hM.1 hC.1, rfl⟩
      case h_2 => simp at h
  case h_2 => simp at h

private theorem parse_sound_pat (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .pat toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .pat := by
  cases toks with
  | nil => simp [parse] at h
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case ident x =>
          by_cases hx : x = "_"
          · subst hx
            simp [parse] at h
            rcases h with ⟨hf, hr⟩
            subst hf; subst hr
            exact ⟨G.pat_wild, rfl⟩
          · simp [parse, hx] at h
            rcases h with ⟨hf, hr⟩
            subst hf; subst hr
            exact ⟨G.pat_var hx, rfl⟩
      case num k =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.pat_num, rfl⟩
      case str s =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.pat_str, rfl⟩
      case kwTrue =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.pat_boolT, rfl⟩
      case kwFalse =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.pat_boolF, rfl⟩

private theorem parse_sound_arms (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .arms toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .arms := by
  cases htok : toks with
  | nil =>
      subst toks
      cases n <;> try simp [parse] at h
  | cons t ts =>
      rw [htok] at h
      cases t <;> try simp [parse] at h
      case rb =>
          rcases h with ⟨hf, hr⟩
          subst hf; subst hr
          exact ⟨G.arms_nil, rfl⟩
      all_goals
          split at h
          case h_1 =>
              rename_i x p rest2 heqP
              split at h
              case h_1 =>
                  rename_i y body rest3 heqE
                  cases rest3 with
                  | nil => simp at h
                  | cons u us =>
                      cases u <;> try simp [parse] at h
                      case rb =>
                          have hP := ih .pat _ (.pat p) (Tok.fatArrow :: rest2) heqP
                          have hE := ih .expr rest2 (.expr body) (Tok.rb :: us) heqE
                          rcases h with ⟨hf, hr⟩
                          subst hf; subst hr
                          exact ⟨G.arms_last hP.1 hE.1, rfl⟩
                      case comma =>
                          split at h
                          case h_1 =>
                              rename_i z arms rest4 heqArms
                              have hP := ih .pat _ (.pat p) (Tok.fatArrow :: rest2) heqP
                              have hE := ih .expr rest2 (.expr body) (Tok.comma :: us) heqE
                              have hA := ih .arms us (.arms arms) rest4 heqArms
                              cases h
                              exact ⟨G.arms_cons hP.1 hE.1 hA.1, rfl⟩
                          case h_2 => simp at h
              case h_2 => simp at h
          case h_2 => simp at h

private theorem headIs_false_of_not_cons {t : Tok} {ts : List Tok}
    (h : ∀ rest, ts = t :: rest → False) : headIs t ts = false := by
  cases ts with
  | nil => simp [headIs]
  | cons u us =>
      have hu : u ≠ t := by
        intro hEq
        subst hEq
        exact h us rfl
      simp [headIs, hu]

private theorem parse_sound_ifNode (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .ifNode toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .ifNode := by
  cases toks with
  | nil => simp [parse] at h
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case lp =>
          split at h
          case h_1 =>
              rename_i x c r2 heqC
              split at h
              case h_1 =>
                  rename_i y tb rem heqB
                  split at h
                  case h_1 =>
                      rename_i a r3
                      split at h
                      case h_1 =>
                          rename_i z eb rest2 heqE
                          cases h
                          have hC := ih .expr ts (.expr c) (Tok.rp :: r2) heqC
                          have hB := ih .block r2 (.block tb) (Tok.kwElse :: r3) heqB
                          have hE := ih .block r3 (.block eb) rest heqE
                          exact ⟨G.ifNode_else hC.1 hB.1 hE.1, rfl⟩
                      case h_2 => simp at h
                  case h_2 =>
                      rename_i a hnot
                      cases h
                      have hC := ih .expr ts (.expr c) (Tok.rp :: r2) heqC
                      have hB := ih .block r2 (.block tb) rest heqB
                      exact ⟨G.ifNode_noElse hC.1 hB.1 (headIs_false_of_not_cons hnot), rfl⟩
              case h_2 => simp at h
          case h_2 => simp at h

private theorem parse_sound_matchNode (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .matchNode toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .matchNode := by
  cases toks with
  | nil => simp [parse] at h
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case lp =>
          split at h
          case h_1 =>
              rename_i x s r3 heqE
              split at h
              case h_1 =>
                  rename_i y arms rest' heqA
                  cases h
                  have hE := ih .expr ts (.expr s) (Tok.rp :: Tok.lb :: r3) heqE
                  have hA := ih .arms r3 (.arms arms) rest heqA
                  exact ⟨G.matchNode_mk hE.1 hA.1, rfl⟩
              case h_2 => simp at h
          case h_2 => simp at h

private theorem parse_sound_blockLike (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .blockLike toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .blockLike := by
  cases toks with
  | nil => simp [parse] at h
  | cons t ts =>
      cases t <;> try simp [parse] at h
      case lb =>
          split at h
          case h_1 =>
              rename_i x b rest' heq
              cases h
              have hB := ih .block (Tok.lb :: ts) (.block b) rest heq
              exact ⟨G.blockLike_block hB.1, rfl⟩
          case h_2 => simp at h
      case kwIf =>
          split at h
          case h_1 =>
              rename_i x c tb eb rest' heq
              cases h
              have hI := ih .ifNode ts (.ifNode c tb eb) rest heq
              exact ⟨G.blockLike_if hI.1, rfl⟩
          case h_2 => simp at h
      case kwMatch =>
          split at h
          case h_1 =>
              rename_i x s arms rest' heq
              cases h
              have hM := ih .matchNode ts (.matchNode s arms) rest heq
              exact ⟨G.blockLike_match hM.1, rfl⟩
          case h_2 => simp at h
      case kwUnsafe =>
          cases ts with
          | nil => simp [parse] at h
          | cons t2 rs =>
              cases t2 <;> try simp [parse] at h
              case str reason =>
                  split at h
                  case h_1 =>
                      rename_i x b rest' heq
                      cases h
                      have hB := ih .block rs (.block b) rest heq
                      exact ⟨G.blockLike_unsafe hB.1, rfl⟩
                  case h_2 => simp at h

private theorem parse_nil_modes (fuel : Nat) :
    parse fuel .atom [] = none ∧
    parse fuel .mul [] = none ∧
    parse fuel .expr [] = none ∧
    parse fuel .pat [] = none ∧
    parse fuel .arms [] = none ∧
    parse fuel .ifNode [] = none ∧
    parse fuel .matchNode [] = none ∧
    parse fuel .blockLike [] = none ∧
    parse fuel .stmt [] = none ∧
    parse fuel .blockItems [] = none ∧
    parse fuel .block [] = none := by
  induction fuel with
  | zero => simp [parse]
  | succ n ih =>
      rcases ih with ⟨h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11⟩
      simp [parse, h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11]

private theorem parse_sound_stmt (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .stmt toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .stmt := by
  unfold parse at h
  split at h
  case h_1 =>
      rename_i _ x restInner
      split at h
      case h_1 =>
          rename_i _ e rest2 heqE
          cases h
          have hE := ih .expr restInner (.expr e) (Tok.semi :: rest) heqE
          exact ⟨G.stmt_let hE.1, rfl⟩
      case h_2 => simp at h
  case h_2 =>
      rename_i _ restInner
      split at h
      case h_1 =>
          rename_i _ c r2 heqC
          split at h
          case h_1 =>
              rename_i _ b rest3 heqB
              cases h
              have hC := ih .expr restInner (.expr c) (Tok.rp :: r2) heqC
              have hB := ih .block r2 (.block b) rest heqB
              exact ⟨G.stmt_while hC.1 hB.1, rfl⟩
          case h_2 => simp at h
      case h_2 => simp at h
  case h_3 =>
      split at h
      case h_1 =>
          rename_i _ e rest2 heqE
          cases h
          have hE := ih .expr toks (.expr e) (Tok.semi :: rest) heqE
          exact ⟨G.stmt_expr hE.1, rfl⟩
      case h_2 => simp at h

def isExprStart : Tok → Bool
  | .ident _ | .num _ | .str _ | .kwTrue | .kwFalse | .lp
  | .kwIf | .kwMatch | .lb | .kwUnsafe => true
  | _ => false

private theorem G_block_head {toks b rest} (h : G toks (.block b) rest) :
    ∃ r, toks = Tok.lb :: r := by
  cases h with
  | block_mk _ => exact ⟨_, rfl⟩

private theorem G_expr_head {toks e rest} (h : G toks (.expr e) rest) :
    ∃ t ts, toks = t :: ts ∧ isExprStart t = true := by
  cases h with
  | expr_mk hM _ =>
      cases hM with
      | mul_mk hA _ =>
          cases hA with
          | atom_num => exact ⟨_, _, rfl, rfl⟩
          | atom_boolT => exact ⟨_, _, rfl, rfl⟩
          | atom_boolF => exact ⟨_, _, rfl, rfl⟩
          | atom_str => exact ⟨_, _, rfl, rfl⟩
          | atom_var _ => exact ⟨_, _, rfl, rfl⟩
          | atom_paren _ => exact ⟨_, _, rfl, rfl⟩
          | atom_if _ => exact ⟨_, _, rfl, rfl⟩
          | atom_match _ => exact ⟨_, _, rfl, rfl⟩
          | atom_block hB =>
              obtain ⟨r, hr⟩ := G_block_head hB
              exact ⟨Tok.lb, r, hr, rfl⟩
          | atom_unsafe _ => exact ⟨_, _, rfl, rfl⟩

private theorem exprStart_not_blockItemsBranches {t : Tok}
    (hs : isExprStart t = true) (hb : isBlockLikeStart t = false) :
    t ≠ Tok.rb ∧ t ≠ Tok.kwLet ∧ t ≠ Tok.kwWhile := by
  cases t <;> simp [isExprStart, isBlockLikeStart] at hs hb ⊢

private theorem G_expr_nonblock_not {t ts e rest}
    (h : G (t :: ts) (.expr e) rest) (hb : isBlockLikeStart t = false) :
    t ≠ Tok.rb ∧ t ≠ Tok.kwLet ∧ t ≠ Tok.kwWhile := by
  obtain ⟨u, us, heq, hstart⟩ := G_expr_head h
  injection heq with hu _ 
  subst hu
  exact exprStart_not_blockItemsBranches hstart hb

private theorem G_stmt_kwLet_elim {tail s rest}
    (h : G (Tok.kwLet :: tail) (.stmt s) rest) :
    ∃ x toks e, s = .letStmt x e ∧
      tail = Tok.ident x :: Tok.assign :: toks ∧
      G toks (.expr e) (Tok.semi :: rest) := by
  cases h with
  | stmt_let hE => exact ⟨_, _, _, rfl, rfl, hE⟩
  | stmt_expr hE =>
      obtain ⟨u, us, heq, hstart⟩ := G_expr_head hE
      injection heq with hu _
      subst hu
      simp [isExprStart] at hstart

private theorem G_stmt_kwWhile_elim {tail s rest}
    (h : G (Tok.kwWhile :: tail) (.stmt s) rest) :
    ∃ toks c rpRest b, s = .whileStmt c b ∧
      tail = Tok.lp :: toks ∧
      G toks (.expr c) (Tok.rp :: rpRest) ∧
      G rpRest (.block b) rest := by
  cases h with
  | stmt_while hC hB => exact ⟨_, _, _, _, rfl, rfl, hC, hB⟩
  | stmt_expr hE =>
      obtain ⟨u, us, heq, hstart⟩ := G_expr_head hE
      injection heq with hu _
      subst hu
      simp [isExprStart] at hstart

private theorem parse_nil_expr (fuel : Nat) : parse fuel .expr [] = none :=
  (parse_nil_modes fuel).2.2.1

private theorem parse_nil_blockItems (fuel : Nat) : parse fuel .blockItems [] = none :=
  (parse_nil_modes fuel).2.2.2.2.2.2.2.2.2.1

private theorem parse_nil_block (fuel : Nat) : parse fuel .block [] = none :=
  (parse_nil_modes fuel).2.2.2.2.2.2.2.2.2.2

private theorem parse_sound_blockLikeItem (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse.blockLikeItem n toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .blockItems := by
  unfold parse.blockLikeItem at h
  split at h
  case h_1 =>
      rename_i x bl rem heqBL
      split at h
      case h_1 =>
          rename_i _ rbRest
          cases h
          have hBL := ih .blockLike toks (.blockLike bl) (Tok.rb :: rest) heqBL
          exact ⟨G.blockItems_tailBlock hBL.1, rfl⟩
      case h_2 => simp at h
      case h_3 =>
          rename_i _ hNotRb hNotSemi
          cases rem with
          | nil =>
              rw [parse_nil_blockItems n] at h
              simp at h
          | cons t r =>
              have htRb : t ≠ Tok.rb := by
                intro ht
                subst ht
                exact hNotRb r rfl
              have htSemi : t ≠ Tok.semi := by
                intro ht
                subst ht
                exact hNotSemi r rfl
              split at h
              case h_1 =>
                  rename_i y ss tail rest2 heqBI
                  cases h
                  have hBL := ih .blockLike toks (.blockLike bl) (t :: r) heqBL
                  have hBI := ih .blockItems (t :: r) (.blockItems ss tail) rest heqBI
                  exact ⟨G.blockItems_stmtBlock hBL.1 htRb htSemi hBI.1, rfl⟩
              case h_2 => simp at h
  case h_2 => simp at h

private theorem parse_sound_blockItems (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .blockItems toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .blockItems := by
  unfold parse at h
  split at h
  case h_1 =>
      rename_i _ restInner
      cases h
      exact ⟨G.blockItems_nil, rfl⟩
  case h_2 =>
      rename_i _ tail
      exact parse_sound_blockLikeItem n ih (Tok.lb :: tail) frag rest h
  case h_3 =>
      rename_i _ tail
      exact parse_sound_blockLikeItem n ih (Tok.kwIf :: tail) frag rest h
  case h_4 =>
      rename_i _ tail
      exact parse_sound_blockLikeItem n ih (Tok.kwMatch :: tail) frag rest h
  case h_5 =>
      rename_i _ tail
      exact parse_sound_blockLikeItem n ih (Tok.kwUnsafe :: tail) frag rest h
  case h_6 =>
      rename_i _ tail
      split at h
      case h_1 =>
          rename_i _ s rest1 heqS
          split at h
          case h_1 =>
              rename_i _ ss tailBlock rest2 heqBI
              cases h
              have hS := ih .stmt (Tok.kwLet :: tail) (.stmt s) rest1 heqS
              have hBI := ih .blockItems rest1 (.blockItems ss tailBlock) rest heqBI
              obtain ⟨x, toks, e, hs, htail, hE⟩ := G_stmt_kwLet_elim hS.1
              subst hs
              subst htail
              exact ⟨G.blockItems_let hE hBI.1, rfl⟩
          case h_2 => simp at h
      case h_2 => simp at h
  case h_7 =>
      rename_i _ tail
      split at h
      case h_1 =>
          rename_i _ s rest1 heqS
          split at h
          case h_1 =>
              rename_i _ ss tailBlock rest2 heqBI
              cases h
              have hS := ih .stmt (Tok.kwWhile :: tail) (.stmt s) rest1 heqS
              have hBI := ih .blockItems rest1 (.blockItems ss tailBlock) rest heqBI
              obtain ⟨toks, c, rpRest, b, hs, htail, hC, hB⟩ := G_stmt_kwWhile_elim hS.1
              subst hs
              subst htail
              exact ⟨G.blockItems_while hC hB hBI.1, rfl⟩
          case h_2 => simp at h
      case h_2 => simp at h
  case h_8 =>
      rename_i _ hNotRb hNotLb hNotIf hNotMatch hNotUnsafe hNotLet hNotWhile
      split at h
      case h_1 =>
          rename_i x e r2 heqE
          split at h
          case h_1 =>
              rename_i y ss tailBlock rest2 heqBI
              cases h
              cases toks with
              | nil =>
                  rw [parse_nil_expr n] at heqE
                  simp at heqE
              | cons t ts =>
                  have hStart : isBlockLikeStart t = false := by
                    cases t <;> simp [isBlockLikeStart]
                    all_goals first
                      | exact (hNotIf ts rfl).elim
                      | exact (hNotMatch ts rfl).elim
                      | exact (hNotUnsafe ts rfl).elim
                      | exact (hNotLb ts rfl).elim
                  have hE := ih .expr (t :: ts) (.expr e) (Tok.semi :: r2) heqE
                  have hBI := ih .blockItems r2 (.blockItems ss tailBlock) rest heqBI
                  exact ⟨G.blockItems_exprStmt hStart hE.1 hBI.1, rfl⟩
          case h_2 => simp at h
      case h_2 =>
          rename_i x e r2 heqE
          cases h
          cases toks with
          | nil =>
              rw [parse_nil_expr n] at heqE
              simp at heqE
          | cons t ts =>
              have hStart : isBlockLikeStart t = false := by
                cases t <;> simp [isBlockLikeStart]
                all_goals first
                  | exact (hNotIf ts rfl).elim
                  | exact (hNotMatch ts rfl).elim
                  | exact (hNotUnsafe ts rfl).elim
                  | exact (hNotLb ts rfl).elim
              have hE := ih .expr (t :: ts) (.expr e) (Tok.rb :: rest) heqE
              exact ⟨G.blockItems_tailExpr hStart hE.1, rfl⟩
      case h_3 => simp at h

private theorem parse_sound_block (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .block toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .block := by
  unfold parse at h
  split at h
  case h_1 =>
      rename_i _ restInner
      split at h
      case h_1 =>
          rename_i x ss tail rest2 heqBI
          cases h
          have hBI := ih .blockItems restInner (.blockItems ss tail) rest heqBI
          exact ⟨G.block_mk hBI.1, rfl⟩
      case h_2 => simp at h
  case h_2 => simp at h

private theorem parse_sound_funs (n : Nat)
    (ih : ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse n mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode)
    (toks : List Tok) (frag : Frag) (rest : List Tok)
    (h : parse (n + 1) .funs toks = some (frag, rest)) :
    G toks frag rest ∧ fragMode frag = .funs := by
  unfold parse at h
  split at h
  case h_1 =>
      rename_i hNil
      cases h
      exact ⟨G.funs_nil, rfl⟩
  case h_2 =>
      rename_i name restInner
      split at h
      case h_1 =>
          rename_i x b rest1 heqB
          split at h
          case h_1 =>
              rename_i y fs rest2 heqF
              cases h
              have hB := ih .block restInner (.block b) rest1 heqB
              have hF := ih .funs rest1 (.funs fs) rest heqF
              exact ⟨G.funs_cons (name := name) hB.1 hF.1, rfl⟩
          case h_2 => simp at h
      case h_2 => simp at h
  case h_3 => simp at h

theorem parse_sound (fuel : Nat) :
    ∀ (mode : Mode) (toks : List Tok) (frag : Frag) (rest : List Tok),
      parse fuel mode toks = some (frag, rest) → G toks frag rest ∧ fragMode frag = mode := by
  induction fuel with
  | zero =>
      intro mode toks frag rest h
      simp [parse] at h
  | succ n ih =>
      intro mode toks frag rest h
      cases mode with
      | atom => exact parse_sound_atom n ih toks frag rest h
      | mul => exact parse_sound_mul n ih toks frag rest h
      | chainMul acc => exact parse_sound_chainMul n ih acc toks frag rest h
      | expr => exact parse_sound_expr n ih toks frag rest h
      | chainAdd acc => exact parse_sound_chainAdd n ih acc toks frag rest h
      | pat => exact parse_sound_pat n ih toks frag rest h
      | arms => exact parse_sound_arms n ih toks frag rest h
      | ifNode => exact parse_sound_ifNode n ih toks frag rest h
      | matchNode => exact parse_sound_matchNode n ih toks frag rest h
      | blockLike => exact parse_sound_blockLike n ih toks frag rest h
      | stmt => exact parse_sound_stmt n ih toks frag rest h
      | blockItems => exact parse_sound_blockItems n ih toks frag rest h
      | block => exact parse_sound_block n ih toks frag rest h
      | funs => exact parse_sound_funs n ih toks frag rest h

private def threshold (toks : List Tok) (frag : Frag) : Nat :=
  64 * toks.length + modeRank (fragMode frag)

private theorem apply_ih {toks : List Tok} {frag : Frag} {rest : List Tok}
    (ih : ∀ extra, parse (threshold toks frag + extra) (fragMode frag) toks =
      some (frag, rest))
    {n : Nat} (hge : threshold toks frag ≤ n) :
    parse n (fragMode frag) toks = some (frag, rest) := by
  have h := ih (n - threshold toks frag)
  have hEq : threshold toks frag + (n - threshold toks frag) = n := by omega
  rw [hEq] at h
  exact h

private theorem parse_fuel_succ {f : Nat} (h : 0 < f) : ∃ n, f = n + 1 :=
  ⟨f - 1, by omega⟩

private theorem G_length_le {toks : List Tok} {frag : Frag} {rest : List Tok}
    (h : G toks frag rest) : rest.length ≤ toks.length := by
  induction h
  all_goals
    try simp only [List.length_cons, List.length_nil] at *
    try omega

private theorem parse_chainMul_stop (fuel : Nat) (acc : Cst) (toks : List Tok)
    (h : headIs Tok.star toks = false) :
    parse (fuel + 1) (.chainMul acc) toks = some (.chainMul acc acc, toks) := by
  cases toks with
  | nil => simp [parse]
  | cons t ts =>
      have ht : t ≠ Tok.star := by
        intro hEq
        subst hEq
        simp [headIs] at h
      cases t <;> simp [parse, headIs] at h ⊢

private theorem parse_chainAdd_stop (fuel : Nat) (acc : Cst) (toks : List Tok)
    (h : headIs Tok.plus toks = false) :
    parse (fuel + 1) (.chainAdd acc) toks = some (.chainAdd acc acc, toks) := by
  cases toks with
  | nil => simp [parse]
  | cons t ts =>
      have ht : t ≠ Tok.plus := by
        intro hEq
        subst hEq
        simp [headIs] at h
      cases t <;> simp [parse, headIs] at h ⊢

private theorem G_pat_not_rb {toks : List Tok} {pat : Cst} {rest : List Tok}
    (h : G toks (.pat pat) rest) : ∀ r, toks ≠ Tok.rb :: r := by
  cases h <;> intro r hEq <;> simp at hEq

private theorem parse_arms_single (m : Nat) (toks : List Tok) (pat body : Cst)
    (rest2 rest : List Tok)
    (hnotrb : ∀ r, toks ≠ Tok.rb :: r)
    (i1 : parse m .pat toks = some (.pat pat, Tok.fatArrow :: rest2))
    (i2 : parse m .expr rest2 = some (.expr body, Tok.rb :: rest)) :
    parse (m + 1) .arms toks = some (.arms [.arm pat body], rest) := by
  cases toks with
  | nil =>
      have hnil : parse m .pat [] = none := (parse_nil_modes m).2.2.2.1
      simp [hnil] at i1
  | cons t ts =>
      have htr : t ≠ Tok.rb := by
        intro hEq
        subst hEq
        exact hnotrb ts rfl
      cases t <;> try simp [parse] at htr ⊢
      all_goals
        rw [i1]
        try try dsimp only
        rw [i2]
        try try dsimp only

private theorem parse_arms_cons (m : Nat) (toks : List Tok) (pat body : Cst)
    (rest2 r3 : List Tok) (arms : List Cst) (rest : List Tok)
    (hnotrb : ∀ r, toks ≠ Tok.rb :: r)
    (i1 : parse m .pat toks = some (.pat pat, Tok.fatArrow :: rest2))
    (i2 : parse m .expr rest2 = some (.expr body, Tok.comma :: r3))
    (i3 : parse m .arms r3 = some (.arms arms, rest)) :
    parse (m + 1) .arms toks = some (.arms (.arm pat body :: arms), rest) := by
  cases toks with
  | nil =>
      have hnil : parse m .pat [] = none := (parse_nil_modes m).2.2.2.1
      simp [hnil] at i1
  | cons t ts =>
      have htr : t ≠ Tok.rb := by
        intro hEq
        subst hEq
        exact hnotrb ts rfl
      cases t <;> try simp [parse] at htr ⊢
      all_goals
        rw [i1]
        try try dsimp only
        rw [i2]
        try try dsimp only
        rw [i3]
        try try dsimp only

private theorem G_blockLike_head {toks : List Tok} {bl : BlockLike} {rest : List Tok}
    (h : G toks (.blockLike bl) rest) :
    ∃ t ts, toks = t :: ts ∧ isBlockLikeStart t = true := by
  cases h with
  | blockLike_block hb =>
      obtain ⟨r, hr⟩ := G_block_head hb
      exact ⟨Tok.lb, r, hr, rfl⟩
  | blockLike_if _ => exact ⟨Tok.kwIf, _, rfl, rfl⟩
  | blockLike_match _ => exact ⟨Tok.kwMatch, _, rfl, rfl⟩
  | blockLike_unsafe _ => exact ⟨Tok.kwUnsafe, _, rfl, rfl⟩

private theorem G_blockLike_length_lt {toks : List Tok} {bl : BlockLike}
    {rest : List Tok} (h : G toks (.blockLike bl) rest) :
    rest.length < toks.length := by
  cases h with
  | blockLike_block hb =>
      cases hb with
      | block_mk hBI =>
          have := G_length_le hBI
          simp only [List.length_cons]
          omega
  | blockLike_if he =>
      have := G_length_le he
      simp only [List.length_cons]
      omega
  | blockLike_match hm =>
      have := G_length_le hm
      simp only [List.length_cons]
      omega
  | blockLike_unsafe hb =>
      have := G_length_le hb
      simp only [List.length_cons]
      omega

private theorem parse_blockItems_call_blockLikeItem (m : Nat) (toks : List Tok)
    (hhead : ∃ t ts, toks = t :: ts ∧ isBlockLikeStart t = true) :
    parse (m + 1) .blockItems toks = parse.blockLikeItem m toks := by
  obtain ⟨t, ts, hr, htrue⟩ := hhead
  subst toks
  cases t <;> simp [isBlockLikeStart] at htrue
  all_goals
    unfold parse
    try dsimp only

private theorem parse_stmt_let (k : Nat) (x : String) (toks : List Tok) (e : Cst)
    (rest : List Tok)
    (hE : parse k .expr toks = some (.expr e, Tok.semi :: rest)) :
    parse (k + 1) .stmt (Tok.kwLet :: Tok.ident x :: Tok.assign :: toks) =
      some (.stmt (.letStmt x e), rest) := by
  simp only [parse]
  rw [hE]

private theorem parse_stmt_while (k : Nat) (toks : List Tok) (c : Cst)
    (r2 : List Tok) (b : Cst) (rest : List Tok)
    (hE : parse k .expr toks = some (.expr c, Tok.rp :: r2))
    (hB : parse k .block r2 = some (.block b, rest)) :
    parse (k + 1) .stmt (Tok.kwWhile :: Tok.lp :: toks) =
      some (.stmt (.whileStmt c b), rest) := by
  simp only [parse]
  rw [hE]
  try try dsimp only
  rw [hB]

private theorem parse_complete_aux (toks : List Tok) (frag : Frag) (rest : List Tok)
(h : G toks frag rest) :
    ∀ n, threshold toks frag ≤ n → parse n (fragMode frag) toks = some (frag, rest) := by
  induction h with
  | @atom_num k rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
  | @atom_boolT rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @atom_boolF rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @atom_str s rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @atom_var x rest hx =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse, hx]

  | @atom_paren toks e rest h ih =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hgeC : threshold toks (.expr e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH := ih m hgeC
          simp only [fragMode] at hIH
          rw [hIH]

  | @atom_if toks c tb eb rest h ih =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hgeC : threshold toks (.ifNode c tb eb) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH := ih m hgeC
          simp only [fragMode] at hIH
          rw [hIH]

  | @atom_match toks s arms rest h ih =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hgeC : threshold toks (.matchNode s arms) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH := ih m hgeC
          simp only [fragMode] at hIH
          rw [hIH]

  | @atom_block toks b rest h ih =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          obtain ⟨r, hr⟩ := G_block_head h
          subst toks
          simp only [fragMode, parse]
          have hgeC : threshold (Tok.lb :: r) (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH := ih m hgeC
          simp only [fragMode] at hIH
          rw [hIH]

  | @atom_unsafe toks r b rest h ih =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hgeC : threshold toks (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH := ih m hgeC
          simp only [fragMode] at hIH
          rw [hIH]

  | @chainMul_done acc toks hh =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode]
          exact parse_chainMul_stop m acc toks hh

  | @chainMul_step acc toks b rest1 e rest p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.atom b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen := G_length_le p1
          have hge2 : threshold rest1 (.chainMul (.binop .mul acc b) e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @mul_mk toks a rest1 e rest2 p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.atom a) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen := G_length_le p1
          have hge2 : threshold rest1 (.chainMul a e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @chainAdd_done acc toks hh =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode]
          exact parse_chainAdd_stop m acc toks hh

  | @chainAdd_step acc toks b rest1 e rest p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.mul b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen := G_length_le p1
          have hge2 : threshold rest1 (.chainAdd (.binop .add acc b) e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @expr_mk toks m0 rest1 e rest2 p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.mul m0) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen := G_length_le p1
          have hge2 : threshold rest1 (.chainAdd m0 e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @pat_wild rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @pat_var x rest hx =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse, hx]

  | @pat_num k rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @pat_boolT rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @pat_boolF rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @pat_str s rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @arms_nil rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @arms_last toks pat rest2 body rest p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hnotrb := G_pat_not_rb p1
          have hge1 : threshold toks (.pat pat) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hlen1 := G_length_le p1
          have hge2 : threshold rest2 (.expr body) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hi1 := i1 m hge1
          have hi2 := i2 m hge2
          simp only [fragMode] at hi1 hi2
          exact parse_arms_single m toks pat body rest2 rest hnotrb hi1 hi2

  | @arms_cons toks pat rest2 body r3 arms rest p1 p2 p3 i1 i2 i3 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hnotrb := G_pat_not_rb p1
          have hge1 : threshold toks (.pat pat) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hlen1 := G_length_le p1
          have hge2 : threshold rest2 (.expr body) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hlen2 := G_length_le p2
          have hge3 : threshold r3 (.arms arms) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 hlen2 ⊢
            omega
          have hi1 := i1 m hge1
          have hi2 := i2 m hge2
          have hi3 := i3 m hge3
          simp only [fragMode] at hi1 hi2 hi3
          exact parse_arms_cons m toks pat body rest2 r3 arms rest hnotrb hi1 hi2 hi3

  | @ifNode_noElse toks c r2 tb rest p1 p2 hstop i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr c) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen1 := G_length_le p1
          have hge2 : threshold r2 (.block tb) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]
          try dsimp only
          cases rest with
          | nil => rfl
          | cons u us =>
              have hu : u ≠ Tok.kwElse := by
                intro hEq
                subst hEq
                simp [headIs] at hstop
              cases u <;> simp_all [headIs]

  | @ifNode_else toks c r2 tb r3 eb rest p1 p2 p3 i1 i2 i3 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr c) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen1 := G_length_le p1
          have hge2 : threshold r2 (.block tb) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]
          try dsimp only
          have hlen2 := G_length_le p2
          have hge3 : threshold r3 (.block eb) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 hlen2 ⊢
            omega
          have hIH3 := i3 m hge3
          simp only [fragMode] at hIH3
          rw [hIH3]

  | @matchNode_mk toks s r3 arms rest p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr s) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen1 := G_length_le p1
          have hge2 : threshold r3 (.arms arms) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @stmt_let x toks e rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]

  | @stmt_while toks c rpRest b rest p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr c) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen1 := G_length_le p1
          have hge2 : threshold rpRest (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]

  | @stmt_expr toks e rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hge1 : threshold toks (.expr e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          obtain ⟨t, ts, hr, hstart⟩ := G_expr_head p1
          subst toks
          cases t <;> simp [isExprStart] at hstart
          all_goals
            simp only [fragMode, parse]
            rw [hIH1]

  | @blockLike_block toks b rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          obtain ⟨r, hr⟩ := G_block_head p1
          subst toks
          simp only [fragMode, parse]
          have hge1 : threshold (Tok.lb :: r) (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]

  | @blockLike_if toks c tb eb rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.ifNode c tb eb) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]

  | @blockLike_match toks s arms rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.matchNode s arms) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]

  | @blockLike_unsafe toks r b rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]

  | @blockItems_nil rest =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @blockItems_tailBlock toks bl rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hge1 : threshold toks (.blockLike bl) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hBL := i1 m hge1
          simp only [fragMode] at hBL
          have hhead := G_blockLike_head p1
          simp only [fragMode]
          rw [parse_blockItems_call_blockLikeItem m toks hhead]
          unfold parse.blockLikeItem
          rw [hBL]
          try dsimp only

  | @blockItems_stmtBlock toks bl t r stmts tail rest pB ht1 ht2 pBI iB iBI =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hgeB : threshold toks (.blockLike bl) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hBL := iB m hgeB
          simp only [fragMode] at hBL
          have hlenB := G_blockLike_length_lt pB
          have hgeBI : threshold (t :: r) (.blockItems stmts tail) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlenB ⊢
            omega
          have hBI := iBI m hgeBI
          simp only [fragMode] at hBI
          have hhead := G_blockLike_head pB
          simp only [fragMode]
          rw [parse_blockItems_call_blockLikeItem m toks hhead]
          unfold parse.blockLikeItem
          rw [hBL]
          try dsimp only
          cases t <;> simp_all [hBI]

  | @blockItems_let x toks e rest stmts tail rest' pE pBI iE iBI =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hmpos : 0 < m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge
            omega
          obtain ⟨k, hk⟩ := parse_fuel_succ hmpos
          subst m
          simp only [fragMode, parse]
          have hgeE : threshold toks (.expr e) ≤ k := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hE := iE k hgeE
          simp only [fragMode] at hE
          rw [hE]
          try dsimp only
          have hlen := G_length_le pE
          have hgeBI : threshold rest (.blockItems stmts tail) ≤ k + 1 := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen ⊢
            omega
          have hBI := iBI (k + 1) hgeBI
          simp only [fragMode] at hBI
          rw [hBI]
          try dsimp only

  | @blockItems_while toks c rpRest b rest stmts tail rest' p1 p2 p3 i1 i2 i3 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hmpos : 0 < m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge
            omega
          obtain ⟨k, hk⟩ := parse_fuel_succ hmpos
          subst m
          simp only [fragMode, parse]
          have hge1 : threshold toks (.expr c) ≤ k := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hE := i1 k hge1
          simp only [fragMode] at hE
          have hlen1 := G_length_le p1
          have hge2 : threshold rpRest (.block b) ≤ k := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hB := i2 k hge2
          simp only [fragMode] at hB
          rw [hE]
          try dsimp only
          rw [hB]
          try dsimp only
          have hlen2 := G_length_le p2
          have hge3 : threshold rest (.blockItems stmts tail) ≤ k + 1 := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 hlen2 ⊢
            omega
          have hBI := i3 (k + 1) hge3
          simp only [fragMode] at hBI
          rw [hBI]
          try dsimp only

  | @blockItems_exprStmt t ts e rest stmts tail rest' hstart pE pBI iE iBI =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hnot := G_expr_nonblock_not pE hstart
          rcases hnot with ⟨hRb, hLet, hWhile⟩
          have hgeE : threshold (t :: ts) (.expr e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hE := iE m hgeE
          simp only [fragMode] at hE
          have hlen := G_length_le pE
          have hgeBI : threshold rest (.blockItems stmts tail) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen ⊢
            omega
          have hBI := iBI m hgeBI
          simp only [fragMode] at hBI
          simp only [fragMode, parse]
          cases t <;> simp_all [isBlockLikeStart, parse, hE, hBI]

  | @blockItems_tailExpr t ts e rest hstart pE iE =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          have hnot := G_expr_nonblock_not pE hstart
          rcases hnot with ⟨hRb, hLet, hWhile⟩
          have hgeE : threshold (t :: ts) (.expr e) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hE := iE m hgeE
          simp only [fragMode] at hE
          simp only [fragMode, parse]
          cases t <;> simp_all [isBlockLikeStart, parse, hE]

  | @block_mk toks stmts tail rest p1 i1 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold toks (.blockItems stmts tail) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only

  | @funs_nil =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp [fragMode, parse]

  | @funs_cons name rest b rest1 fs rest2 p1 p2 i1 i2 =>
      intro n hge
      cases n with
      | zero =>
          unfold threshold at hge
          simp only [fragMode, modeRank] at hge
          omega
      | succ m =>
          simp only [fragMode, parse]
          have hge1 : threshold rest (.block b) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge ⊢
            omega
          have hIH1 := i1 m hge1
          simp only [fragMode] at hIH1
          rw [hIH1]
          try dsimp only
          have hlen1 := G_length_le p1
          have hge2 : threshold rest1 (.funs fs) ≤ m := by
            simp only [threshold, fragMode, modeRank, List.length_cons] at hge hlen1 ⊢
            omega
          have hIH2 := i2 m hge2
          simp only [fragMode] at hIH2
          rw [hIH2]
          try dsimp only



/-! ### Structural well-formedness and formatter preservation -/

inductive WNode where
  | expr (e : Cst)
  | pat (p : Cst)
  | arms (as : List Cst)
  | blockItems (ss : List Cst) (tail : Option Cst)
  | block (b : Cst)
  | optBlock (o : Option Cst)
  | funs (fs : List CFun)

/-- Structural well-formedness of CST nodes.  In particular, `WF` encodes
the §4.6.1 rule that a block-like statement may not be the final item of a
block unless a value tail expression follows it. -/
inductive WF : WNode → Prop where
  | patWild : WF (.pat .patWild)
  | patVar {x} : x ≠ "_" → WF (.pat (.patVar x))
  | patLit {l} : WF (.pat (.patLit l))
  | exprLit {l} : WF (.expr (.lit l))
  | exprVar {x} : x ≠ "_" → WF (.expr (.var x))
  | exprBinop {op a b} : WF (.expr a) → WF (.expr b) → WF (.expr (.binop op a b))
  | exprIf {c tb eb} : WF (.expr c) → WF (.block tb) → WF (.optBlock eb) →
      WF (.expr (.ifExpr c tb eb))
  | exprMatch {s arms} : WF (.expr s) → WF (.arms arms) →
      WF (.expr (.matchExpr s arms))
  | exprBlock {b} : WF (.block b) → WF (.expr (.blockExpr b))
  | exprUnsafe {r b} : WF (.block b) → WF (.expr (.unsafeExpr r b))
  | armsNil : WF (.arms [])
  | armsCons {p e rest} : WF (.pat p) → WF (.expr e) → WF (.arms rest) →
      WF (.arms (.arm p e :: rest))
  | optBlockNone : WF (.optBlock none)
  | optBlockSome {b} : WF (.block b) → WF (.optBlock (some b))
  | block {stmts tail} : WF (.blockItems stmts tail) → WF (.block (.block stmts tail))
  | itemsNil : WF (.blockItems [] none)
  | itemsTail {e} : WF (.expr e) → WF (.blockItems [] (some e))
  | itemsLet {x e ss tail} : WF (.expr e) → WF (.blockItems ss tail) →
      WF (.blockItems (.letStmt x e :: ss) tail)
  | itemsWhile {c b ss tail} : WF (.expr c) → WF (.block b) → WF (.blockItems ss tail) →
      WF (.blockItems (.whileStmt c b :: ss) tail)
  | itemsExpr {e ss tail} : WF (.expr e) → WF (.blockItems ss tail) →
      WF (.blockItems (.exprStmt e :: ss) tail)
  | itemsBlock {b ss tail} : WF (.block b) → (ss ≠ [] ∨ tail.isSome = true) →
      WF (.blockItems ss tail) → WF (.blockItems (.blockStmt b :: ss) tail)
  | itemsIf {c tb eb ss tail} : WF (.expr c) → WF (.block tb) → WF (.optBlock eb) →
      (ss ≠ [] ∨ tail.isSome = true) → WF (.blockItems ss tail) →
      WF (.blockItems (.ifStmt c tb eb :: ss) tail)
  | itemsMatch {s arms ss tail} : WF (.expr s) → WF (.arms arms) →
      (ss ≠ [] ∨ tail.isSome = true) → WF (.blockItems ss tail) →
      WF (.blockItems (.matchStmt s arms :: ss) tail)
  | itemsUnsafe {r b ss tail} : WF (.block b) → (ss ≠ [] ∨ tail.isSome = true) →
      WF (.blockItems ss tail) → WF (.blockItems (.unsafeStmt r b :: ss) tail)
  | funsNil : WF (.funs [])
  | funsCons {name body fs} : WF (.block body) → WF (.funs fs) →
      WF (.funs (⟨name, body⟩ :: fs))

def WellFormedProgram (p : CProgram) : Prop := WF (.funs p.funcs)

def headTokenIsBlockLike : List Tok → Bool
  | [] => true
  | t :: _ => isBlockLikeStart t

private def PatFmt (p : Cst) : Prop :=
  ∀ rest, G (formatCst p ++ rest) (.pat p) rest

private def BlockFmt (b : Cst) : Prop :=
  ∀ rest, G (formatCst b ++ rest) (.block b) rest

private def OptBlockFmt (o : Option Cst) : Prop :=
  match o with
  | none => True
  | some b => BlockFmt b

private def ExprFmt (e : Cst) : Prop :=
  (∀ rest, headIs Tok.kwElse rest = false →
      G (formatCst e ++ rest) (.atom e) rest) ∧
  (∀ bl, e.asBlockLike? = some bl → ∀ rest, headIs Tok.kwElse rest = false →
      G (formatCst e ++ rest) (.blockLike bl) rest) ∧
  (e.asBlockLike? = none → headTokenIsBlockLike (formatCst e) = false)

private def ArmsFmt (arms : List Cst) : Prop :=
  ∀ rest, G (formatList arms ++ Tok.rb :: rest) (.arms arms) rest

private def ItemsFmt (ss : List Cst) (tail : Option Cst) : Prop :=
  ∀ rest,
    G (formatList ss ++ (formatTail tail ++ Tok.rb :: rest))
      (.blockItems ss tail) rest

private def FunsFmt (fs : List CFun) : Prop :=
  G (formatFuns fs) (.funs fs) []

private def FormatProp : WNode → Prop
  | .expr e => ExprFmt e
  | .pat p => PatFmt p
  | .arms as => ArmsFmt as
  | .blockItems ss tail => ItemsFmt ss tail
  | .block b => BlockFmt b
  | .optBlock o => OptBlockFmt o
  | .funs fs => FunsFmt fs

private theorem G_expr_of_atom {toks : List Tok} {e : Cst} {rest : List Tok}
    (h : G toks (.atom e) rest)
    (hStar : headIs Tok.star rest = false)
    (hPlus : headIs Tok.plus rest = false) :
    G toks (.expr e) rest := by
  have hMul : G toks (.mul e) rest := G.mul_mk h (G.chainMul_done hStar)
  exact G.expr_mk hMul (G.chainAdd_done hPlus)

private theorem G_expr_of_exprFmt {e : Cst} (he : ExprFmt e)
    {rest : List Tok} (hkw : headIs Tok.kwElse rest = false)
    (hstar : headIs Tok.star rest = false) (hplus : headIs Tok.plus rest = false) :
    G (formatCst e ++ rest) (.expr e) rest :=
  G_expr_of_atom (he.1 rest hkw) hstar hplus

private theorem exprStart_not_rb_semi {t : Tok} (h : isExprStart t = true) :
    t ≠ Tok.rb ∧ t ≠ Tok.semi ∧ t ≠ Tok.kwElse := by
  cases t <;> simp [isExprStart] at h ⊢

private theorem blockLikeStart_not_rb_semi {t : Tok} (h : isBlockLikeStart t = true) :
    t ≠ Tok.rb ∧ t ≠ Tok.semi ∧ t ≠ Tok.kwElse := by
  cases t <;> simp [isBlockLikeStart] at h ⊢

private theorem G_blockItems_nonempty_head {toks : List Tok} {ss : List Cst}
    {tail : Option Cst} {rest : List Tok}
    (h : G toks (.blockItems ss tail) rest)
    (hnon : ss ≠ [] ∨ tail.isSome = true) :
    ∃ t r, toks = t :: r ∧ t ≠ Tok.rb ∧ t ≠ Tok.semi ∧ t ≠ Tok.kwElse := by
  cases h with
  | blockItems_nil =>
      simp [Option.isSome] at hnon
  | blockItems_tailBlock hBL =>
      obtain ⟨t, ts, heq, hstart⟩ := G_blockLike_head hBL
      obtain ⟨hrb, hsemi, hkw⟩ := blockLikeStart_not_rb_semi hstart
      exact ⟨t, ts, heq, hrb, hsemi, hkw⟩
  | blockItems_stmtBlock hBL _ _ _ =>
      obtain ⟨t, ts, heq, hstart⟩ := G_blockLike_head hBL
      obtain ⟨hrb, hsemi, hkw⟩ := blockLikeStart_not_rb_semi hstart
      exact ⟨t, ts, heq, hrb, hsemi, hkw⟩
  | blockItems_let _ _ =>
      exact ⟨Tok.kwLet, _, rfl, by simp, by simp, by simp⟩
  | blockItems_while _ _ _ =>
      exact ⟨Tok.kwWhile, _, rfl, by simp, by simp, by simp⟩
  | blockItems_exprStmt _ hE _ =>
      obtain ⟨u, us, heq, hstart⟩ := G_expr_head hE
      exact ⟨u, us, heq, (exprStart_not_rb_semi hstart).1,
        (exprStart_not_rb_semi hstart).2.1, (exprStart_not_rb_semi hstart).2.2⟩
  | blockItems_tailExpr _ hE =>
      obtain ⟨u, us, heq, hstart⟩ := G_expr_head hE
      exact ⟨u, us, heq, (exprStart_not_rb_semi hstart).1,
        (exprStart_not_rb_semi hstart).2.1, (exprStart_not_rb_semi hstart).2.2⟩

private theorem asBlockLike?_toExpr {e : Cst} {bl : BlockLike}
    (h : e.asBlockLike? = some bl) : bl.toExpr = e := by
  cases e <;> simp [Cst.asBlockLike?, BlockLike.toExpr] at h ⊢
  all_goals (cases h; rfl)

private theorem WF_format : ∀ (w : WNode), WF w → FormatProp w := by
  intro w h
  induction h with
  | patWild =>
      change PatFmt .patWild
      intro rest
      change G (Tok.ident "_" :: rest) (.pat .patWild) rest
      exact G.pat_wild

  | @patVar x hx =>
      change PatFmt (.patVar x)
      intro rest
      change G (Tok.ident x :: rest) (.pat (.patVar x)) rest
      exact G.pat_var hx

  | @patLit l =>
      change PatFmt (.patLit l)
      intro rest
      cases l with
      | num k =>
          change G (Tok.num k :: rest) (.pat (.patLit (.num k))) rest
          exact G.pat_num
      | bool b =>
          cases b
          · change G (Tok.kwFalse :: rest) (.pat (.patLit (.bool false))) rest
            exact G.pat_boolF
          · change G (Tok.kwTrue :: rest) (.pat (.patLit (.bool true))) rest
            exact G.pat_boolT
      | str s =>
          change G (Tok.str s :: rest) (.pat (.patLit (.str s))) rest
          exact G.pat_str

  | @exprLit l =>
      change ExprFmt (.lit l)
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        cases l with
        | num k =>
            change G (Tok.num k :: rest) (.atom (.lit (.num k))) rest
            exact G.atom_num
        | bool b =>
            cases b
            · change G (Tok.kwFalse :: rest) (.atom (.lit (.bool false))) rest
              exact G.atom_boolF
            · change G (Tok.kwTrue :: rest) (.atom (.lit (.bool true))) rest
              exact G.atom_boolT
        | str s =>
            change G (Tok.str s :: rest) (.atom (.lit (.str s))) rest
            exact G.atom_str
      · intro bl hbl
        simp [Cst.asBlockLike?] at hbl
      · intro hnone
        cases l with
        | num k => simp [formatCst, formatLit, headTokenIsBlockLike, isBlockLikeStart]
        | bool b => cases b <;> simp [formatCst, formatLit, headTokenIsBlockLike, isBlockLikeStart]
        | str s => simp [formatCst, formatLit, headTokenIsBlockLike, isBlockLikeStart]

  | @exprVar x hx =>
      change ExprFmt (.var x)
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        change G (Tok.ident x :: rest) (.atom (.var x)) rest
        exact G.atom_var hx
      · intro bl hbl
        simp [Cst.asBlockLike?] at hbl
      · intro hnone
        simp [formatCst, headTokenIsBlockLike, isBlockLikeStart]

  | @exprBinop op a b ha hb iha ihb =>
      change ExprFmt (.binop op a b)
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        cases op with
        | add =>
            simp [formatCst, binOpTok, List.append_assoc]
            have hAtomA := iha.1 (Tok.plus :: (formatCst b ++ Tok.rp :: rest)) (by simp [headIs])
            have hAtomB := ihb.1 (Tok.rp :: rest) (by simp [headIs])
            have hMulA := G.mul_mk hAtomA
              (G.chainMul_done (acc := a) (toks := Tok.plus :: (formatCst b ++ Tok.rp :: rest))
                (by simp [headIs]))
            have hMulB := G.mul_mk hAtomB
              (G.chainMul_done (acc := b) (toks := Tok.rp :: rest) (by simp [headIs]))
            have hChain := G.chainAdd_step (acc := a) hMulB
              (G.chainAdd_done (acc := .binop .add a b) (toks := Tok.rp :: rest)
                (by simp [headIs]))
            have hExpr := G.expr_mk hMulA hChain
            exact G.atom_paren hExpr
        | mul =>
            simp [formatCst, binOpTok, List.append_assoc]
            have hAtomA := iha.1 (Tok.star :: (formatCst b ++ Tok.rp :: rest)) (by simp [headIs])
            have hAtomB := ihb.1 (Tok.rp :: rest) (by simp [headIs])
            have hChain := G.chainMul_step (acc := a) hAtomB
              (G.chainMul_done (acc := .binop .mul a b) (toks := Tok.rp :: rest)
                (by simp [headIs]))
            have hMul := G.mul_mk hAtomA hChain
            have hExpr := G.expr_mk hMul
              (G.chainAdd_done (acc := .binop .mul a b) (toks := Tok.rp :: rest)
                (by simp [headIs]))
            exact G.atom_paren hExpr
      · intro bl hbl rest hkw
        simp [Cst.asBlockLike?] at hbl
      · intro hnone
        simp [formatCst, headTokenIsBlockLike, isBlockLikeStart]

  | @exprIf c tb eb hc htb heb ic itb ieb =>
      change ExprFmt (.ifExpr c tb eb)
      have iebF : OptBlockFmt eb := ieb
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        cases eb with
        | none =>
            simp [formatCst, List.append_assoc]
            have hC := G_expr_of_exprFmt ic
              (rest := Tok.rp :: (formatCst tb ++ rest))
              (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
            have hTB := itb rest
            exact G.atom_if (G.ifNode_noElse hC hTB hkw)
        | some b =>
            simp [formatCst, List.append_assoc]
            have hC := G_expr_of_exprFmt ic
              (rest := Tok.rp :: (formatCst tb ++ Tok.kwElse :: (formatCst b ++ rest)))
              (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
            have hTB := itb (Tok.kwElse :: (formatCst b ++ rest))
            have hB : BlockFmt b := by simpa [OptBlockFmt] using iebF
            have hB' := hB rest
            exact G.atom_if (G.ifNode_else hC hTB hB')
      · intro bl hbl rest hkw
        obtain rfl : bl = .ifE c tb eb := by simpa [Cst.asBlockLike?] using hbl.symm
        cases eb with
        | none =>
            simp [formatCst, List.append_assoc]
            have hC := G_expr_of_exprFmt ic
              (rest := Tok.rp :: (formatCst tb ++ rest))
              (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
            have hTB := itb rest
            exact G.blockLike_if (G.ifNode_noElse hC hTB hkw)
        | some b =>
            simp [formatCst, List.append_assoc]
            have hC := G_expr_of_exprFmt ic
              (rest := Tok.rp :: (formatCst tb ++ Tok.kwElse :: (formatCst b ++ rest)))
              (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
            have hTB := itb (Tok.kwElse :: (formatCst b ++ rest))
            have hB : BlockFmt b := by simpa [OptBlockFmt] using iebF
            have hB' := hB rest
            exact G.blockLike_if (G.ifNode_else hC hTB hB')
      · intro hnone
        simp [Cst.asBlockLike?] at hnone
  | @exprMatch s arms hs harms is iarms =>
      change ExprFmt (.matchExpr s arms)
      have iarmsF : ArmsFmt arms := iarms
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        simp [formatCst, List.append_assoc]
        have hS := G_expr_of_exprFmt is
          (rest := Tok.rp :: Tok.lb :: (formatList arms ++ Tok.rb :: rest))
          (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
        have hA := iarmsF rest
        exact G.atom_match (G.matchNode_mk hS hA)
      · intro bl hbl rest hkw
        obtain rfl : bl = .matchE s arms := by simpa [Cst.asBlockLike?] using hbl.symm
        simp [formatCst, List.append_assoc]
        have hS := G_expr_of_exprFmt is
          (rest := Tok.rp :: Tok.lb :: (formatList arms ++ Tok.rb :: rest))
          (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
        have hA := iarmsF rest
        exact G.blockLike_match (G.matchNode_mk hS hA)
      · intro hnone
        simp [Cst.asBlockLike?] at hnone
  | @exprBlock b hb ib =>
      change ExprFmt (.blockExpr b)
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        change G (formatCst b ++ rest) (.atom (.blockExpr b)) rest
        exact G.atom_block (ib rest)
      · intro bl hbl rest hkw
        obtain rfl : bl = .block b := by simpa [Cst.asBlockLike?] using hbl.symm
        change G (formatCst b ++ rest) (.blockLike (.block b)) rest
        exact G.blockLike_block (ib rest)
      · intro hnone
        simp [Cst.asBlockLike?] at hnone

  | @exprUnsafe r b hb ib =>
      change ExprFmt (.unsafeExpr r b)
      refine ⟨?_, ?_, ?_⟩
      · intro rest hkw
        change G (Tok.kwUnsafe :: Tok.str r :: (formatCst b ++ rest))
          (.atom (.unsafeExpr r b)) rest
        exact G.atom_unsafe (ib rest)
      · intro bl hbl rest hkw
        obtain rfl : bl = .unsafeE r b := by simpa [Cst.asBlockLike?] using hbl.symm
        change G (Tok.kwUnsafe :: Tok.str r :: (formatCst b ++ rest))
          (.blockLike (.unsafeE r b)) rest
        exact G.blockLike_unsafe (ib rest)
      · intro hnone
        simp [Cst.asBlockLike?] at hnone

  | armsNil =>
      change ArmsFmt []
      intro rest
      change G (Tok.rb :: rest) (.arms []) rest
      exact G.arms_nil

  | @armsCons p e rest hp he hrest ip ie irest =>
      change ArmsFmt (.arm p e :: rest)
      intro outer
      simp [formatCst, formatList, List.append_assoc]
      have hP := ip (Tok.fatArrow :: (formatCst e ++ Tok.comma ::
        (formatList rest ++ Tok.rb :: outer)))
      have hEa := ie.1 (Tok.comma :: (formatList rest ++ Tok.rb :: outer))
        (by simp [headIs])
      have hE := G_expr_of_atom hEa (by simp [headIs]) (by simp [headIs])
      have hR : ArmsFmt rest := irest
      exact G.arms_cons hP hE (hR outer)

  | optBlockNone =>
      change OptBlockFmt none
      trivial

  | @optBlockSome b hb ib =>
      change OptBlockFmt (some b)
      exact ib

  | @block stmts tail hi ii =>
      change BlockFmt (.block stmts tail)
      intro outer
      cases tail with
      | none =>
          simp [formatCst, List.append_assoc]
          have hI : G (formatList stmts ++ Tok.rb :: outer)
              (.blockItems stmts none) outer := by
            simpa [ItemsFmt, formatTail, List.append_assoc] using (ii outer)
          exact G.block_mk hI
      | some e =>
          simp [formatCst, List.append_assoc]
          have hI : G (formatList stmts ++ (formatCst e ++ Tok.rb :: outer))
              (.blockItems stmts (some e)) outer := by
            simpa [ItemsFmt, formatTail, List.append_assoc] using (ii outer)
          exact G.block_mk hI

  | itemsNil =>
      change ItemsFmt [] none
      intro rest
      change G (Tok.rb :: rest) (.blockItems [] none) rest
      exact G.blockItems_nil

  | @itemsTail e he ie =>
      change ItemsFmt [] (some e)
      intro outer
      change G (formatCst e ++ Tok.rb :: outer) (.blockItems [] (some e)) outer
      cases hbl : e.asBlockLike? with
      | some bl =>
          have hBL := ie.2.1 bl hbl (Tok.rb :: outer) (by simp [headIs])
          have hEq : bl.toExpr = e := asBlockLike?_toExpr hbl
          have h := G.blockItems_tailBlock hBL
          simpa [hEq] using h
      | none =>
          have hHead := ie.2.2 hbl
          have hAtom := ie.1 (Tok.rb :: outer) (by simp [headIs])
          have hExpr := G_expr_of_atom hAtom (by simp [headIs]) (by simp [headIs])
          cases hfmt : formatCst e with
          | nil =>
              simp [hfmt, headTokenIsBlockLike] at hHead
          | cons t ts =>
              have ht : isBlockLikeStart t = false := by
                rw [hfmt] at hHead
                simpa [headTokenIsBlockLike] using hHead
              rw [hfmt] at hExpr
              simpa only [List.append_eq, List.cons_append] using G.blockItems_tailExpr ht hExpr

  | @itemsLet x e ss tail he hi ie ii =>
      change ItemsFmt (.letStmt x e :: ss) tail
      intro outer
      simp [ItemsFmt, formatList, formatCst, List.append_assoc]
      have hExpr := G_expr_of_exprFmt ie
        (rest := Tok.semi :: (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
        (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))
          (.blockItems ss tail) outer := ii outer
      exact G.blockItems_let hExpr hI

  | @itemsWhile c b ss tail hc hb hi ic ib ii =>
      change ItemsFmt (.whileStmt c b :: ss) tail
      intro outer
      simp [ItemsFmt, formatList, formatCst, List.append_assoc]
      have hExpr := G_expr_of_exprFmt ic
        (rest := Tok.rp :: (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
        (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
      have hB := ib (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))
          (.blockItems ss tail) outer := ii outer
      exact G.blockItems_while hExpr hB hI

  | @itemsExpr e ss tail he hi ie ii =>
      change ItemsFmt (.exprStmt e :: ss) tail
      intro outer
      cases hbl : e.asBlockLike? with
      | some bl =>
          simp [ItemsFmt, formatList, formatCst, isBlockLikeExpr, hbl, List.append_assoc]
          have hAtomInner := ie.1
            (rest := Tok.rp :: Tok.semi :: (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
            (by simp [headIs])
          have hExprInner := G_expr_of_atom hAtomInner (by simp [headIs]) (by simp [headIs])
          have hAtomParen := G.atom_paren hExprInner
          have hExprStmt := G_expr_of_atom hAtomParen (by simp [headIs]) (by simp [headIs])
          have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))
              (.blockItems ss tail) outer := ii outer
          exact G.blockItems_exprStmt (t := Tok.lp) (by simp [isBlockLikeStart])
            hExprStmt hI
      | none =>
          simp [ItemsFmt, formatList, formatCst, isBlockLikeExpr, hbl, List.append_assoc]
          have hHead := ie.2.2 hbl
          have hExprFull := G_expr_of_exprFmt ie
            (rest := Tok.semi :: (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
            (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
          have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))
              (.blockItems ss tail) outer := ii outer
          cases hfmt : formatCst e with
          | nil => simp [hfmt, headTokenIsBlockLike] at hHead
          | cons t ts =>
              have ht : isBlockLikeStart t = false := by
                rw [hfmt] at hHead
                simpa [headTokenIsBlockLike] using hHead
              rw [hfmt] at hExprFull
              have hExprFull' : G (t :: (ts ++ Tok.semi ::
                  (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
                  (.expr e) (Tok.semi ::
                  (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))) := by
                simpa only [List.cons_append] using hExprFull
              exact G.blockItems_exprStmt ht hExprFull' hI

  | @itemsBlock b ss tail hb hnon hi ib ii =>
      change ItemsFmt (.blockStmt b :: ss) tail
      intro outer
      simp [ItemsFmt, formatList, formatCst, List.append_assoc]
      have hBL : G (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))) (.blockLike (.block b)) (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) :=
        G.blockLike_block (ib (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) (.blockItems ss tail) outer := ii outer
      obtain ⟨t, rTail, hCeq, htrb, htsemi, _⟩ := G_blockItems_nonempty_head hI hnon
      rw [hCeq] at hBL hI ⊢
      exact G.blockItems_stmtBlock hBL htrb htsemi hI

  | @itemsIf c tb eb ss tail hc htb heb hnon hi ic itb ieb ii =>
      change ItemsFmt (.ifStmt c tb eb :: ss) tail
      intro outer
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) (.blockItems ss tail) outer := ii outer
      obtain ⟨t, rTail, hCeq, htrb, htsemi, htkw⟩ := G_blockItems_nonempty_head hI hnon
      have hNotElse : headIs Tok.kwElse (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) = false := by
        rw [hCeq]
        simp [headIs, htkw]
      cases eb with
      | none =>
          simp [ItemsFmt, formatList, formatCst, List.append_assoc]
          have hCexpr := G_expr_of_exprFmt ic
            (rest := Tok.rp :: (formatCst tb ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
            (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
          have hIf := G.ifNode_noElse hCexpr (itb (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))) hNotElse
          have hBL : G (Tok.kwIf :: (Tok.lp :: (formatCst c ++ Tok.rp ::
              (formatCst tb ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))))
              (.blockLike (.ifE c tb none)) (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) := G.blockLike_if hIf
          rw [hCeq] at hBL hI ⊢
          exact G.blockItems_stmtBlock hBL htrb htsemi hI
      | some b =>
          simp [ItemsFmt, formatList, formatCst, List.append_assoc]
          have hEB : OptBlockFmt (some b) := ieb
          have hB : BlockFmt b := by simpa [OptBlockFmt] using hEB
          have hCexpr := G_expr_of_exprFmt ic
            (rest := Tok.rp :: (formatCst tb ++ (Tok.kwElse :: (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))))
            (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
          have hTB := itb (Tok.kwElse :: (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
          have hIf := G.ifNode_else hCexpr hTB (hB (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
          have hBL : G (Tok.kwIf :: (Tok.lp :: (formatCst c ++ Tok.rp ::
              (formatCst tb ++ (Tok.kwElse :: (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))))))
              (.blockLike (.ifE c tb (some b))) (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) := G.blockLike_if hIf
          rw [hCeq] at hBL hI ⊢
          exact G.blockItems_stmtBlock hBL htrb htsemi hI

  | @itemsMatch s arms ss tail hs harms hnon hi is iarms ii =>
      change ItemsFmt (.matchStmt s arms :: ss) tail
      intro outer
      simp [ItemsFmt, formatList, formatCst, List.append_assoc]
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) (.blockItems ss tail) outer := ii outer
      obtain ⟨t, rTail, hCeq, htrb, htsemi, _⟩ := G_blockItems_nonempty_head hI hnon
      have iarmsF : ArmsFmt arms := iarms
      have hS := G_expr_of_exprFmt is
        (rest := Tok.rp :: Tok.lb :: (formatList arms ++ Tok.rb :: (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
        (by simp [headIs]) (by simp [headIs]) (by simp [headIs])
      have hNode := G.matchNode_mk hS (iarmsF (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
      have hBL : G (Tok.kwMatch :: (Tok.lp :: (formatCst s ++ Tok.rp ::
          Tok.lb :: (formatList arms ++ Tok.rb :: (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))))
          (.blockLike (.matchE s arms)) (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) := G.blockLike_match hNode
      rw [hCeq] at hBL hI ⊢
      exact G.blockItems_stmtBlock hBL htrb htsemi hI

  | @itemsUnsafe r b ss tail hb hnon hi ib ii =>
      change ItemsFmt (.unsafeStmt r b :: ss) tail
      intro outer
      simp [ItemsFmt, formatList, formatCst, List.append_assoc]
      have hI : G (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) (.blockItems ss tail) outer := ii outer
      obtain ⟨t, rTail, hCeq, htrb, htsemi, _⟩ := G_blockItems_nonempty_head hI hnon
      have hBL : G (Tok.kwUnsafe :: Tok.str r :: (formatCst b ++ (formatList ss ++ (formatTail tail ++ Tok.rb :: outer))))
          (.blockLike (.unsafeE r b)) (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)) := G.blockLike_unsafe (ib (formatList ss ++ (formatTail tail ++ Tok.rb :: outer)))
      rw [hCeq] at hBL hI ⊢
      exact G.blockItems_stmtBlock hBL htrb htsemi hI

  | funsNil =>
      change FunsFmt []
      change G [] (.funs []) []
      exact G.funs_nil

  | @funsCons name body fs hb hf ib ifun =>
      change FunsFmt (⟨name, body⟩ :: fs)
      simp [FunsFmt, formatFuns, formatFun, List.append_assoc]
      have hBody := ib (formatFuns fs)
      have hFs : FunsFmt fs := ifun
      exact G.funs_cons hBody hFs



theorem parseProgram_complete (toks : List Tok) (p : CProgram)
    (h : GProgram toks p) : parseProgram toks = some p := by
  have hG : G toks (.funs p.funcs) [] := h
  have hge : threshold toks (.funs p.funcs) ≤ 64 * (toks.length + 1) + 64 := by
    simp only [threshold, fragMode, modeRank]
    omega
  have hp := parse_complete_aux toks (.funs p.funcs) [] hG
    (64 * (toks.length + 1) + 64) hge
  simp only [fragMode] at hp
  cases p with
  | mk funcs =>
      simp only [parseProgram]
      rw [hp]

theorem parseProgram_sound (toks : List Tok) (p : CProgram)
    (h : parseProgram toks = some p) : GProgram toks p := by
  unfold parseProgram at h
  split at h
  case h_1 =>
      rename_i x fs hparse
      injection h with hEq
      subst hEq
      have hs := parse_sound (64 * (toks.length + 1) + 64) .funs toks (.funs fs) [] hparse
      exact hs.1
  case h_2 =>
      simp at h

theorem parseProgram_deterministic (toks : List Tok) (p q : CProgram)
    (hp : parseProgram toks = some p) (hq : parseProgram toks = some q) : p = q := by
  rw [hp] at hq
  exact Option.some.inj hq

theorem GProgram_unique {toks : List Tok} {p q : CProgram}
    (hp : GProgram toks p) (hq : GProgram toks q) : p = q := by
  have hp' := parseProgram_complete toks p hp
  have hq' := parseProgram_complete toks q hq
  rw [hp'] at hq'
  exact Option.some.inj hq'

theorem formatProgram_grammar (p : CProgram) (h : WellFormedProgram p) :
    GProgram (formatProgram p) p := by
  have hF : FunsFmt p.funcs := WF_format (.funs p.funcs) h
  exact hF

theorem parse_formatProgram (p : CProgram) (h : WellFormedProgram p) :
    parseProgram (formatProgram p) = some p :=
  parseProgram_complete (formatProgram p) p (formatProgram_grammar p h)

theorem formatProgram_idempotent (p : CProgram) (h : WellFormedProgram p) :
    (match parseProgram (formatProgram p) with
     | some q => formatProgram q
     | none => []) = formatProgram p := by
  rw [parse_formatProgram p h]

/-- T1: lexer/parser determinism and canonical formatter preservation. -/
theorem T1_parse_determinism :
    (∀ (cs : List Char) (t1 t2 : List Tok),
      lex cs = t1 → lex cs = t2 → t1 = t2) ∧
    (∀ (toks : List Tok) (p q : CProgram),
      parseProgram toks = some p → parseProgram toks = some q → p = q) ∧
    (∀ (toks : List Tok) (p q : CProgram),
      GProgram toks p → GProgram toks q → p = q) ∧
    (∀ (toks : List Tok) (p : CProgram),
      GProgram toks p → parseProgram toks = some p) ∧
    (∀ (toks : List Tok) (p : CProgram),
      parseProgram toks = some p → GProgram toks p) ∧
    (∀ p : CProgram, WellFormedProgram p → parseProgram (formatProgram p) = some p) ∧
    (∀ p : CProgram, WellFormedProgram p →
      (match parseProgram (formatProgram p) with
       | some q => formatProgram q
       | none => []) = formatProgram p) := by
  refine ⟨?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · exact lex_deterministic
  · exact parseProgram_deterministic
  · exact fun _ _ _ => GProgram_unique
  · exact parseProgram_complete
  · exact parseProgram_sound
  · exact parse_formatProgram
  · exact formatProgram_idempotent

end Surface

open Surface

theorem T1_parse_determinism :
    (∀ (cs : List Char) (t1 t2 : List Tok),
      lex cs = t1 → lex cs = t2 → t1 = t2) ∧
    (∀ (toks : List Tok) (p q : CProgram),
      parseProgram toks = some p → parseProgram toks = some q → p = q) ∧
    (∀ (toks : List Tok) (p q : CProgram),
      GProgram toks p → GProgram toks q → p = q) ∧
    (∀ (toks : List Tok) (p : CProgram),
      GProgram toks p → parseProgram toks = some p) ∧
    (∀ (toks : List Tok) (p : CProgram),
      parseProgram toks = some p → GProgram toks p) ∧
    (∀ p : CProgram, WellFormedProgram p → parseProgram (formatProgram p) = some p) ∧
    (∀ p : CProgram, WellFormedProgram p →
      (match parseProgram (formatProgram p) with
       | some q => formatProgram q
       | none => []) = formatProgram p) := Surface.T1_parse_determinism

end Cerulean
