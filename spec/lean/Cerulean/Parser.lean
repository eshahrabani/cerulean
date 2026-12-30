import Cerulean.Lexer

/-!
# Parser determinism and statement/expression disambiguation (§4.6)

Formalizes:

* a deterministic one-token statement-head classifier and the statement/
  expression disambiguation rules of §4.6.1 (`disambiguate`), with theorems for
  value contexts, final block expressions, non-final block statements, and the
  no-trailing-semicolon rule for block statements;
* a concrete fuel-bounded type parser covering every production of the type
  grammar (`tuple`, `array`, `fn`, `extern fn`, `dyn`, raw pointers,
  `unknown`, `Never`, type paths with args, and optional `?`), with
  `parseType_unique` (at most one parse per token stream), acceptance/rejection
  examples, and the double-`?` rejection rule (§4.6.1 rule 5);
* `parser_unique`, the general at-most-one-result property for deterministic
  token parsers that composes with `lexRun_unique` to give at most one CST per
  source.
-/

namespace Cerulean

abbrev Toks := List TokenKind

/-- A token parser: from remaining tokens to an optional result and remaining
tokens. -/
abbrev Parser (α : Type) := Toks → Option (α × Toks)

theorem parser_unique {α : Type} (p : Parser α) {ts : Toks} {a1 a2 : α} {r1 r2 : Toks}
    (h1 : p ts = some (a1, r1)) (h2 : p ts = some (a2, r2)) : a1 = a2 ∧ r1 = r2 := by
  rw [h1] at h2
  simp only [Option.some.injEq, Prod.mk.injEq] at h2
  exact h2

def memString (s : String) : List String → Bool
  | [] => false
  | x :: xs => if x = s then true else memString s xs

def parseNameTok : Toks → Option (Name × Toks)
  | .ident s :: rest => some (s, rest)
  | .keyword s :: rest =>
      if memString s reservedTypeNames && s ≠ "unknown" && s ≠ "Never" then
        some (s, rest)
      else
        none
  | _ => none

def parsePathAux (acc : List Name) : Toks → Option (List Name × Toks)
  | [] => some (acc, [])
  | .symbol "." :: .ident s :: rest => parsePathAux (acc ++ [s]) rest
  | .symbol "." :: .keyword s :: rest =>
      if memString s reservedTypeNames && s ≠ "unknown" && s ≠ "Never" then
        parsePathAux (acc ++ [s]) rest
      else
        none
  | .symbol "." :: _ => none
  | tok :: rest => some (acc, tok :: rest)

def parsePath (ts : Toks) : Option (List Name × Toks) :=
  match ts with
  | .ident s :: rest => parsePathAux [s] rest
  | .keyword s :: rest =>
      if memString s reservedTypeNames && s ≠ "unknown" && s ≠ "Never" then
        parsePathAux [s] rest
      else
        none
  | _ => none

def joinNames (xs : List Name) : Name :=
  xs.foldl (fun acc x => if acc = "" then x else acc ++ "." ++ x) ""

def digitChar (c : Char) : Bool :=
  decide (48 ≤ c.toNat ∧ c.toNat ≤ 57)

def natOfDigits (cs : List Char) : Option Nat :=
  if cs.isEmpty then none
  else if cs.all digitChar then
    some (cs.foldl (fun acc c => acc * 10 + (c.toNat - 48)) 0)
  else
    none

mutual
  def parseTypeFuel (fuel : Nat) (ts : Toks) : Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match parseBaseTypeFuel f ts with
        | none => none
        | some (base, rest) =>
            match rest with
            | .symbol "?" :: rest2 => some (Ty.optionalTy base, rest2)
            | _ => some (base, rest)

  def parseBaseTypeFuel (fuel : Nat) (ts : Toks) : Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .keyword "fn" :: rest => parseFnTypeFuel f false "" rest
        | .keyword "extern" :: .stringLit abi :: .keyword "fn" :: rest =>
            parseFnTypeFuel f true abi rest
        | .symbol "*" :: rest => parseRawPtrFuel f rest
        | .keyword "unknown" :: rest => some (Ty.unknown, rest)
        | .keyword "Never" :: rest => some (Ty.never, rest)
        | .keyword "dyn" :: rest =>
            match parsePath rest with
            | some (names, rest2) => some (Ty.dynIface (joinNames names), rest2)
            | none => none
        | .symbol "(" :: rest => parseTupleTypeFuel f rest
        | .symbol "[" :: rest => parseBracketTypeFuel f rest
        | _ =>
            match parsePath ts with
            | none => none
            | some (names, rest) =>
                match rest with
                | .symbol "[" :: rest2 =>
                    match parseTypeArgsFuel f rest2 with
                    | none => none
                    | some (args, rest3) => some (Ty.path (joinNames names) args, rest3)
                | _ => some (Ty.path (joinNames names) [], rest)

  def parseFnTypeFuel (fuel : Nat) (isExtern : Bool) (abi : String) (ts : Toks) :
      Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .symbol "(" :: rest =>
            match parseTypeListFuel f rest with
            | none => none
            | some (params, rest2) =>
                match rest2 with
                | .symbol "->" :: rest3 =>
                    match parseTypeFuel f rest3 with
                    | none => none
                    | some (ret, rest4) =>
                        if isExtern then some (Ty.externFn abi params ret, rest4)
                        else some (Ty.fn params ret, rest4)
                | _ => none
        | _ => none

  def parseTypeListFuel (fuel : Nat) (ts : Toks) : Option (List Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .symbol ")" :: rest => some ([], rest)
        | _ =>
            match parseTypeFuel f ts with
            | none => none
            | some (t, rest) =>
                match parseTypeListRestFuel f rest with
                | none => none
                | some (ts2, rest2) => some (t :: ts2, rest2)

  def parseTypeListRestFuel (fuel : Nat) (ts : Toks) : Option (List Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .symbol ")" :: rest => some ([], rest)
        | .symbol "," :: .symbol ")" :: rest => some ([], rest)
        | .symbol "," :: rest =>
            match parseTypeFuel f rest with
            | none => none
            | some (t, rest2) =>
                match parseTypeListRestFuel f rest2 with
                | none => none
                | some (ts2, rest3) => some (t :: ts2, rest3)
        | _ => none

  def parseTypeArgsFuel (fuel : Nat) (ts : Toks) : Option (List Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match parseTypeFuel f ts with
        | none => none
        | some (t, rest) =>
            match parseTypeArgsRestFuel f rest with
            | none => none
            | some (ts2, rest2) => some (t :: ts2, rest2)

  def parseTypeArgsRestFuel (fuel : Nat) (ts : Toks) : Option (List Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .symbol "]" :: rest => some ([], rest)
        | .symbol "," :: .symbol "]" :: rest => some ([], rest)
        | .symbol "," :: rest =>
            match parseTypeFuel f rest with
            | none => none
            | some (t, rest2) =>
                match parseTypeArgsRestFuel f rest2 with
                | none => none
                | some (ts2, rest3) => some (t :: ts2, rest3)
        | _ => none

  def parseBracketTypeFuel (fuel : Nat) (ts : Toks) : Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match parseTypeFuel f ts with
        | none => none
        | some (t, rest) =>
            match rest with
            | .symbol ";" :: .intLit text _ :: .symbol "]" :: rest2 =>
                match natOfDigits text.toList with
                | some n => some (Ty.array t (some n), rest2)
                | none => none
            | .symbol "]" :: rest2 => some (Ty.array t none, rest2)
            | _ => none

  def parseTupleTypeFuel (fuel : Nat) (ts : Toks) : Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .symbol ")" :: rest => some (Ty.tuple [], rest)
        | _ =>
            match parseTypeFuel f ts with
            | none => none
            | some (t, rest) =>
                match rest with
                | .symbol "," :: rest2 =>
                    match parseTypeListFuel f rest2 with
                    | none => none
                    | some (ts2, rest3) => some (Ty.tuple (t :: ts2), rest3)
                | _ => none

  def parseRawPtrFuel (fuel : Nat) (ts : Toks) : Option (Ty × Toks) :=
    match fuel with
    | 0 => none
    | f + 1 =>
        match ts with
        | .keyword "const" :: rest =>
            match parseTypeFuel f rest with
            | none => none
            | some (t, rest2) => some (Ty.rawPtr false t, rest2)
        | .ident "mut" :: rest =>
            match parseTypeFuel f rest with
            | none => none
            | some (t, rest2) => some (Ty.rawPtr true t, rest2)
        | _ =>
            match parseTypeFuel f ts with
            | none => none
            | some (t, rest2) => some (Ty.rawPtr false t, rest2)
end

def parseType (ts : Toks) : Option (Ty × Toks) :=
  parseTypeFuel (ts.length + 2) ts

def parseTypeComplete (ts : Toks) : Option Ty :=
  match parseType ts with
  | some (t, []) => some t
  | _ => none

theorem parseType_unique {ts : Toks} {t1 t2 : Ty} {r1 r2 : Toks}
    (h1 : parseType ts = some (t1, r1)) (h2 : parseType ts = some (t2, r2)) :
    t1 = t2 ∧ r1 = r2 :=
  parser_unique parseType h1 h2

example : parseTypeComplete [.keyword "i32"] = some (Ty.path "i32" []) := by rfl

example : parseTypeComplete [.keyword "i32", .symbol "?"] =
    some (Ty.optionalTy (Ty.path "i32" [])) := by rfl

example : parseTypeComplete [.keyword "fn", .symbol "(",
      .keyword "i32", .symbol ",", .keyword "f64", .symbol ")",
      .symbol "->", .keyword "bool"] =
    some (Ty.fn [Ty.path "i32" [], Ty.path "f64" []] (Ty.path "bool" [])) := by rfl

example : parseTypeComplete [.symbol "[", .ident "i32", .symbol ";",
      .intLit "4" none, .symbol "]"] =
    some (Ty.array (Ty.path "i32" []) (some 4)) := by rfl

example : parseTypeComplete [.keyword "i32", .symbol "?", .symbol "?"] = none := by rfl

/-! ## Statement/expression disambiguation (§4.6.1) -/

inductive BlockLikeKind where
  | ifK
  | matchK
  | unsafeK
  | blockK
  deriving Repr, DecidableEq, BEq, Inhabited

inductive StmtHead where
  | letH
  | varH
  | whileH
  | forH
  | loopH
  | returnH
  | breakH
  | continueH
  | assumeH
  | blockLikeH (k : BlockLikeKind)
  | exprH
  deriving Repr, DecidableEq, BEq, Inhabited

/-- One-token statement-head classification. -/
def classifyStmtHead : TokenKind → StmtHead
  | .keyword "let" => .letH
  | .keyword "var" => .varH
  | .keyword "while" => .whileH
  | .keyword "for" => .forH
  | .keyword "loop" => .loopH
  | .keyword "return" => .returnH
  | .keyword "break" => .breakH
  | .keyword "continue" => .continueH
  | .keyword "assume" => .assumeH
  | .keyword "if" => .blockLikeH .ifK
  | .keyword "match" => .blockLikeH .matchK
  | .keyword "unsafe" => .blockLikeH .unsafeK
  | .symbol "{" => .blockLikeH .blockK
  | _ => .exprH

theorem classify_if : classifyStmtHead (.keyword "if") = .blockLikeH .ifK := rfl
theorem classify_match : classifyStmtHead (.keyword "match") = .blockLikeH .matchK := rfl
theorem classify_unsafe : classifyStmtHead (.keyword "unsafe") = .blockLikeH .unsafeK := rfl
theorem classify_block : classifyStmtHead (.symbol "{") = .blockLikeH .blockK := rfl

/-- Parser context: a value context, or the start of a statement in a block
(where `isFinal` marks the final position of the block). -/
inductive ParseContext where
  | value
  | stmtStart (isFinal : Bool)
  deriving Repr, DecidableEq, BEq, Inhabited

inductive ParseRole where
  | exprRole
  | stmtRole
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Rules 1–2 of §4.6.1: value contexts parse block-like constructs as
expressions; at statement start a block-like construct is an expression iff it
is the final item of the block, otherwise it is a statement. Non-block-like
heads are statements at statement start. -/
def disambiguate : ParseContext → Option BlockLikeKind → ParseRole
  | .value, _ => .exprRole
  | .stmtStart _, none => .stmtRole
  | .stmtStart true, some _ => .exprRole
  | .stmtStart false, some _ => .stmtRole

theorem value_context_is_expr (k : Option BlockLikeKind) :
    disambiguate .value k = .exprRole := by
  cases k <;> rfl

theorem final_block_like_is_expr (k : BlockLikeKind) :
    disambiguate (.stmtStart true) (some k) = .exprRole := by
  cases k <;> rfl

theorem nonfinal_block_like_is_stmt (k : BlockLikeKind) :
    disambiguate (.stmtStart false) (some k) = .stmtRole := by
  cases k <;> rfl

theorem non_block_like_stmt_is_stmt :
    disambiguate (.stmtStart true) none = .stmtRole ∧
    disambiguate (.stmtStart false) none = .stmtRole := by
  constructor <;> rfl

/-- Block-like constructs used as statements never take a trailing semicolon
(§4.6.1 rule 1; a semicolon is `E0002` with a remove-semicolon fix). -/
def trailingSemicolonAllowed (role : ParseRole) (isBlockLike : Bool) : Bool :=
  !(role == .stmtRole && isBlockLike)

theorem block_stmt_takes_no_semicolon :
    trailingSemicolonAllowed .stmtRole true = false := rfl

theorem expr_block_takes_semicolon :
    trailingSemicolonAllowed .exprRole true = true := rfl

/-- The statement head classifier is total and deterministic. -/
theorem classifyStmtHead_total (t : TokenKind) :
    ∃ h, classifyStmtHead t = h := ⟨classifyStmtHead t, rfl⟩

end Cerulean
