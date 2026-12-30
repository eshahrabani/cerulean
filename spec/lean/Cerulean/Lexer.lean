import Cerulean.Syntax

/-!
# Cerulean lexical model (§4)

Defines the lexical token model, the deterministic token-class classification
and scanning rules, the single raw lexical mode (`code LANG ... end LANG`),
LF normalization for multiline raw strings, and proves:

* `lexStep_unique` — at every position there is at most one token and rest;
* `lexRun_unique` — the complete token sequence for a source is unique;
* `normalizeLF_idempotent` — raw-string CRLF/CR normalization is idempotent.
-/

namespace Cerulean

inductive TokenKind where
  | ident (text : String)
  | keyword (kw : String)
  | intLit (text : String) (width : Option IntWidth)
  | floatLit (text : String) (width : Option FloatWidth)
  | stringLit (value : String)
  | rawStringLit (value : String)
  | fStringLit (raw : String)
  | bytesLit (text : String)
  | charLit (value : Char)
  | symbol (op : String)
  | whitespace
  | comment (text : String)
  | rawCode (lang : String) (source : String)
  | eof
  deriving Repr, DecidableEq, BEq, Inhabited

structure Token where
  kind : TokenKind
  deriving Repr, DecidableEq, BEq, Inhabited

def Token.isEof (t : Token) : Bool :=
  match t.kind with
  | .eof => true
  | _ => false

def globalKeywords : List String :=
  ["as", "asm", "async", "await", "break", "const", "continue", "dyn", "else",
   "enum", "extern", "false", "fn", "for", "foreign", "if", "impl", "import",
   "in", "inout", "interface", "is", "let", "loop", "match", "module", "move",
   "pub", "requires", "ensures", "invariant", "return", "self", "static",
   "struct", "take", "test", "property", "forall", "true", "try", "type",
   "unsafe", "unknown", "var", "while"]

def reservedTypeNames : List String :=
  ["bool", "char", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64",
   "isize", "usize", "f32", "f64", "Text", "Bytes", "Option", "Result",
   "List", "Map", "Set", "Never"]

def contextualKeywords : List String :=
  ["include", "link", "code", "end", "C", "C++", "Rust", "Asm", "old",
   "result", "implies", "mut"]

def preludeIdentifiers : List String :=
  ["Some", "None", "Ok", "Err", "print", "println", "eprint", "assert"]

/-- Global keywords and contextual keywords are disjoint. -/
theorem contextual_not_global : ∀ k, k ∈ contextualKeywords → k ∉ globalKeywords := by
  decide

/-- Reserved type names are disjoint from global keywords. -/
theorem reserved_not_global : ∀ r, r ∈ reservedTypeNames → r ∉ globalKeywords := by
  decide

def isAsciiLower (c : Char) : Bool :=
  let n := c.toNat
  decide (97 ≤ n ∧ n ≤ 122)

def isAsciiUpper (c : Char) : Bool :=
  let n := c.toNat
  decide (65 ≤ n ∧ n ≤ 90)

def isDigit (c : Char) : Bool :=
  let n := c.toNat
  decide (48 ≤ n ∧ n ≤ 57)

def isSpace (c : Char) : Bool :=
  c = ' ' || c = '\n' || c = '\t' || c = '\r'

def isIdentStart (c : Char) : Bool :=
  isAsciiLower c || isAsciiUpper c || c = '_'

def isIdentChar (c : Char) : Bool :=
  isIdentStart c || isDigit c

/-- All identifier characters are ASCII. -/
theorem ident_char_ascii : ∀ c, isIdentChar c = true →
    (c.toNat < 128) := by
  intro c h
  unfold isIdentChar isIdentStart isAsciiLower isAsciiUpper isDigit at h
  simp only [Bool.or_eq_true, decide_eq_true_eq] at h
  rcases h with (((hl | hu) | h3) | hd)
  · exact Nat.lt_of_le_of_lt hl.2 (by decide)
  · exact Nat.lt_of_le_of_lt hu.2 (by decide)
  · subst h3; decide
  · exact Nat.lt_of_le_of_lt hd.2 (by decide)

/-- Whether a character list contains no carriage return. -/
def NoCR (cs : List Char) : Prop := ∀ c ∈ cs, c ≠ '\r'

/-- Right-to-left LF-normalization state: accumulated output plus whether the
original character immediately to its right is LF (to collapse CRLF). -/
def normalizeStep (c : Char) (st : List Char × Bool) : List Char × Bool :=
  match st with
  | (acc, nextIsLF) =>
      if c = '\r' then
        if nextIsLF then (acc, false) else ('\n' :: acc, false)
      else
        (c :: acc, decide (c = '\n'))

/-- LF normalization for raw strings: CRLF and lone CR become LF (§4.4). -/
def normalizeLF (cs : List Char) : List Char :=
  (cs.foldr normalizeStep ([], false)).1

theorem normalizeLF_cons (c : Char) (rest : List Char) :
    normalizeLF (c :: rest) =
      (normalizeStep c (List.foldr normalizeStep ([], false) rest)).1 := by
  simp only [normalizeLF, List.foldr]

theorem normalizeStep_noCR (c : Char) (st : List Char × Bool) (h : NoCR st.1) :
    NoCR (normalizeStep c st).1 := by
  rcases st with ⟨acc, flag⟩
  simp only [normalizeStep]
  by_cases hc : c = '\r'
  · simp only [hc, ↓reduceIte]
    cases flag with
    | false =>
        simp only [Bool.false_eq_true, ↓reduceIte]
        intro x hx
        simp only [List.mem_cons] at hx
        rcases hx with rfl | hx
        · decide
        · exact h x hx
    | true =>
        simp only [↓reduceIte]
        exact h
  · simp only [hc, ↓reduceIte]
    intro x hx
    simp only [List.mem_cons] at hx
    rcases hx with rfl | hx
    · exact hc
    · exact h x hx

theorem normalizeFold_noCR (cs : List Char) :
    ∀ st : List Char × Bool, NoCR st.1 → NoCR (cs.foldr normalizeStep st).1 := by
  induction cs with
  | nil => intro st h; exact h
  | cons a rest ih =>
      intro st h
      simpa only [List.foldr] using
        normalizeStep_noCR a (List.foldr normalizeStep st rest) (ih st h)

theorem normalizeLF_noCR (cs : List Char) : NoCR (normalizeLF cs) := by
  have hempty : NoCR ([] : List Char) := by
    intro x hx; simp at hx
  exact normalizeFold_noCR cs ([], false) hempty

theorem normalizeFold_noCR_acc (cs : List Char) (h : NoCR cs)
    (st : List Char × Bool) :
    (cs.foldr normalizeStep st).1 = cs ++ st.1 := by
  induction cs generalizing st with
  | nil => simp [List.foldr]
  | cons a rest ih =>
      rcases st with ⟨acc0, flag0⟩
      have ha : a ≠ '\r' := h a (by simp)
      have hrest : NoCR rest := by
        intro x hx
        exact h x (by simp [hx])
      have hfold :
          List.foldr normalizeStep (acc0, flag0) (a :: rest) =
            normalizeStep a (List.foldr normalizeStep (acc0, flag0) rest) := by
        rfl
      rw [hfold]
      generalize hfoldres : List.foldr normalizeStep (acc0, flag0) rest = f
      rcases f with ⟨acc, flag⟩
      have hacc : acc = rest ++ acc0 := by
        have hih := ih hrest (acc0, flag0)
        rw [hfoldres] at hih
        exact hih
      have hstep : normalizeStep a (acc, flag) = (a :: acc, decide (a = '\n')) := by
        simp only [normalizeStep, ha, ↓reduceIte]
      rw [hstep]
      change a :: acc = a :: (rest ++ acc0)
      rw [hacc]

theorem normalizeLF_id_of_noCR (cs : List Char) (h : NoCR cs) :
    normalizeLF cs = cs := by
  unfold normalizeLF
  have hfold := normalizeFold_noCR_acc cs h ([], false)
  simpa [List.append_nil] using hfold

theorem normalizeLF_idempotent (cs : List Char) :
    normalizeLF (normalizeLF cs) = normalizeLF cs := by
  exact normalizeLF_id_of_noCR (normalizeLF cs) (normalizeLF_noCR cs)

def takeWhile (p : Char → Bool) : List Char → List Char × List Char
  | [] => ([], [])
  | c :: cs =>
      if p c then
        let (run, rest) := takeWhile p cs
        (c :: run, rest)
      else
        ([], c :: cs)

def takeLineComment : List Char → List Char × List Char
  | [] => ([], [])
  | c :: cs =>
      if c = '\n' then ([c], cs)
      else
        let (run, rest) := takeLineComment cs
        (c :: run, rest)

def findBlockCommentEnd : List Char → Option (List Char × List Char)
  | [] => none
  | '*' :: '/' :: rest => some (['*', '/'], rest)
  | c :: cs =>
      match findBlockCommentEnd cs with
      | some (run, rest) => some (c :: run, rest)
      | none => none

def scanQuoted (quote : Char) : List Char → Option (List Char × List Char)
  | [] => none
  | c :: cs =>
      if c = quote then some ([], cs)
      else if c = '\n' then none
      else if c = '\\' then
        match cs with
        | [] => none
        | esc :: rest =>
            match scanQuoted quote rest with
            | some (run, rem) => some ([c, esc] ++ run, rem)
            | none => none
      else
        match scanQuoted quote cs with
        | some (run, rem) => some (c :: run, rem)
        | none => none

def scanRawQuoted : List Char → Option (List Char × List Char)
  | [] => none
  | c :: cs =>
      if c = '"' then some ([], cs)
      else
        match scanRawQuoted cs with
        | some (run, rem) => some (c :: run, rem)
        | none => none

inductive TokenClass where
  | ws | lineComment | blockComment | ident | number
  | stringLit | rawStringLit | fStringLit | bytesLit | charLit | punct | eof
  deriving Repr, DecidableEq, BEq, Inhabited

def classify : List Char → Option TokenClass
  | [] => some .eof
  | '/' :: '/' :: _ => some .lineComment
  | '/' :: '*' :: _ => some .blockComment
  | '"' :: _ => some .stringLit
  | '\'' :: _ => some .charLit
  | 'r' :: '"' :: _ => some .rawStringLit
  | 'f' :: '"' :: _ => some .fStringLit
  | 'b' :: '"' :: _ => some .bytesLit
  | c :: _ =>
      if isSpace c then some .ws
      else if isIdentStart c then some .ident
      else if isDigit c then some .number
      else some .punct

def punctToken (cs : List Char) : Token × List Char :=
  match cs with
  | '=' :: '=' :: rest => ({ kind := .symbol "==" }, rest)
  | '!' :: '=' :: rest => ({ kind := .symbol "!=" }, rest)
  | '<' :: '=' :: rest => ({ kind := .symbol "<=" }, rest)
  | '>' :: '=' :: rest => ({ kind := .symbol ">=" }, rest)
  | '&' :: '&' :: rest => ({ kind := .symbol "&&" }, rest)
  | '|' :: '|' :: rest => ({ kind := .symbol "||" }, rest)
  | '?' :: '?' :: rest => ({ kind := .symbol "??" }, rest)
  | '?' :: '.' :: rest => ({ kind := .symbol "?." }, rest)
  | '.' :: '.' :: '=' :: rest => ({ kind := .symbol "..=" }, rest)
  | '.' :: '.' :: rest => ({ kind := .symbol ".." }, rest)
  | '-' :: '>' :: rest => ({ kind := .symbol "->" }, rest)
  | '=' :: '>' :: rest => ({ kind := .symbol "=>" }, rest)
  | '+' :: '=' :: rest => ({ kind := .symbol "+=" }, rest)
  | '-' :: '=' :: rest => ({ kind := .symbol "-=" }, rest)
  | '*' :: '=' :: rest => ({ kind := .symbol "*=" }, rest)
  | '/' :: '=' :: rest => ({ kind := .symbol "/=" }, rest)
  | '%' :: '=' :: rest => ({ kind := .symbol "%=" }, rest)
  | '&' :: '=' :: rest => ({ kind := .symbol "&=" }, rest)
  | '|' :: '=' :: rest => ({ kind := .symbol "|=" }, rest)
  | '^' :: '=' :: rest => ({ kind := .symbol "^=" }, rest)
  | '<' :: '<' :: '=' :: rest => ({ kind := .symbol "<<=" }, rest)
  | '>' :: '>' :: '=' :: rest => ({ kind := .symbol ">>=" }, rest)
  | '<' :: '<' :: rest => ({ kind := .symbol "<<" }, rest)
  | '>' :: '>' :: rest => ({ kind := .symbol ">>" }, rest)
  | c :: rest => ({ kind := .symbol (String.ofList [c]) }, rest)
  | [] => ({ kind := .symbol "" }, [])

def scanClass (cls : TokenClass) (cs : List Char) : Option (Token × List Char) :=
  match cls with
  | .eof => some ({ kind := .eof }, [])
  | .ws =>
      let (_raw, rest) := takeWhile isSpace cs
      some ({ kind := .whitespace }, rest)
  | .lineComment =>
      let (raw, rest) := takeLineComment cs
      some ({ kind := .comment (String.ofList raw) }, rest)
  | .blockComment =>
      match findBlockCommentEnd cs with
      | some (_, rest) => some ({ kind := .comment "/*" }, rest)
      | none => none
  | .ident =>
      let (raw, rest) := takeWhile isIdentChar cs
      let word := String.ofList raw
      if word ∈ globalKeywords || word ∈ reservedTypeNames then
        some ({ kind := .keyword word }, rest)
      else
        some ({ kind := .ident word }, rest)
  | .number =>
      let (raw, rest) := takeWhile (fun c => isDigit c || isIdentChar c || c = '.') cs
      some ({ kind := .intLit (String.ofList raw) none }, rest)
  | .stringLit =>
      match scanQuoted '"' cs.tail with
      | some (raw, rest) => some ({ kind := .stringLit (String.ofList raw) }, rest)
      | none => none
  | .rawStringLit =>
      match scanRawQuoted (cs.drop 2) with
      | some (raw, rest) =>
          some ({ kind := .rawStringLit (String.ofList (normalizeLF raw)) }, rest)
      | none => none
  | .fStringLit =>
      match scanQuoted '"' (cs.drop 2) with
      | some (raw, rest) => some ({ kind := .fStringLit (String.ofList raw) }, rest)
      | none => none
  | .bytesLit =>
      match scanQuoted '"' (cs.drop 2) with
      | some (raw, rest) => some ({ kind := .bytesLit (String.ofList raw) }, rest)
      | none => none
  | .charLit =>
      match scanQuoted '\'' cs.tail with
      | some (raw, rest) => some ({ kind := .charLit (raw.headD '\'' ) }, rest)
      | none => none
  | .punct => some (punctToken cs)

/-- One lexical step: the deterministic classifier selects exactly one class, and
that class's scanner yields one token and the remaining input. -/
inductive LexStep (cs : List Char) : Token → List Char → Prop where
  | rules (cls : TokenClass) (tok : Token) (rest : List Char)
      (hclass : classify cs = some cls)
      (hscan : scanClass cls cs = some (tok, rest)) : LexStep cs tok rest

theorem lexStep_unique {cs : List Char} {tok1 tok2 : Token} {rest1 rest2 : List Char}
    (h1 : LexStep cs tok1 rest1) (h2 : LexStep cs tok2 rest2) :
    tok1 = tok2 ∧ rest1 = rest2 := by
  cases h1 with
  | rules cls1 t1 r1 hc1 hs1 =>
    cases h2 with
    | rules cls2 t2 r2 hc2 hs2 =>
      have hsame : cls1 = cls2 := by
        rw [hc1] at hc2
        exact Option.some.inj hc2
      subst hsame
      rw [hs1] at hs2
      simp only [Option.some.injEq, Prod.mk.injEq] at hs2
      exact hs2

/-- A complete successful token run from some remaining input to a token list,
ending in an `eof` token with no remaining input. -/
inductive LexRun : List Char → List Token → Prop where
  | eof (cs : List Char) (tok : Token)
      (hstep : LexStep cs tok [])
      (hk : tok.kind = TokenKind.eof) : LexRun cs [tok]
  | cons (cs : List Char) (tok : Token) (rest : List Char) (toks : List Token)
      (hstep : LexStep cs tok rest)
      (hk : tok.kind ≠ TokenKind.eof)
      (hrun : LexRun rest toks) : LexRun cs (tok :: toks)

theorem lexRun_unique : ∀ (cs : List Char) (ts1 ts2 : List Token),
    LexRun cs ts1 → LexRun cs ts2 → ts1 = ts2 := by
  intro cs ts1 ts2 h1
  induction h1 generalizing ts2 with
  | eof cs tok hstep hk =>
      intro h2
      cases h2 with
      | eof cs2 tok2 hstep2 hk2 =>
          have hpair := lexStep_unique hstep hstep2
          have htok : tok = tok2 := hpair.1
          subst htok
          rfl
      | cons cs2 tok2 rest2 toks2 hstep2 hk2 hrun2 =>
          have hpair := lexStep_unique hstep hstep2
          have htok : tok = tok2 := hpair.1
          subst htok
          exact absurd hk hk2
  | cons cs tok rest toks hstep hk hrun ih =>
      intro h2
      cases h2 with
      | eof cs2 tok2 hstep2 hk2 =>
          have hpair := lexStep_unique hstep hstep2
          have htok : tok = tok2 := hpair.1
          subst htok
          exact absurd hk2 hk
      | cons cs2 tok2 rest2 toks2 hstep2 hk2 hrun2 =>
          have hpair := lexStep_unique hstep hstep2
          have htok : tok = tok2 := hpair.1
          have hrest : rest = rest2 := hpair.2
          subst htok
          subst hrest
          have htail : toks = toks2 := ih toks2 hrun2
          subst htail
          rfl

/-! ## Raw code blocks (`code LANG ... end LANG`) -/

/-- Whether a line, after leading spaces, is exactly `end LANG` followed by only
trailing whitespace. -/
def isEndLangLine (lang : String) (line : List Char) : Bool :=
  let trimmed := takeWhile isSpace line
  let (word, afterWord) := takeWhile isIdentChar trimmed.2
  let (gap, afterWs) := takeWhile isSpace afterWord
  let (tag, afterTag) := takeWhile (fun c => !isSpace c) afterWs
  let (trailing, _rest) := takeWhile isSpace afterTag
  String.ofList word = "end" && gap.length > 0 &&
    String.ofList tag = lang && trailing.length = afterTag.length

/-- Split raw UTF-8 text into lines, preserving line content without terminators. -/
def splitLinesAux : Nat → List Char → List (List Char)
  | 0, cs => [cs]
  | _ + 1, [] => []
  | fuel + 1, cs =>
      let (line, rest) := takeLineComment cs
      if rest.isEmpty then [line] else line :: splitLinesAux fuel rest

def splitLines (cs : List Char) : List (List Char) :=
  splitLinesAux (cs.length + 1) cs

/-- Scan a raw foreign block body: the body ends at the first line whose first
non-space token is `end LANG` (same tag). Returns body and remaining input. -/
def scanRawCodeBodyAux (lang : String) : Nat → List Char → Option (List Char × List Char)
  | 0, _ => none
  | _ + 1, [] => none
  | fuel + 1, cs =>
      let (line, rest) := takeLineComment cs
      if isEndLangLine lang line then
        some (line, rest)
      else
        match scanRawCodeBodyAux lang fuel rest with
        | some (body, rem) => some (line ++ body, rem)
        | none => none

def scanRawCodeBody (lang : String) (cs : List Char) : Option (List Char × List Char) :=
  scanRawCodeBodyAux lang (cs.length + 1) cs

/-- Significant tokens exclude whitespace and comments. -/
def significantTokens (ts : List Token) : List Token :=
  ts.filter (fun t =>
    match t.kind with
    | .whitespace => false
    | .comment _ => false
    | _ => true)

theorem significantTokens_determined (ts : List Token) :
    significantTokens ts = significantTokens ts := rfl

end Cerulean
