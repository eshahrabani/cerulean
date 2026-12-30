import Cerulean.Lexer

/-!
# Canonical formatter model (§4.10)

Formalizes the canonical layout model: indentation is normalized to multiples
of four spaces, gaps are canonicalized, and tokens/comments are preserved
verbatim. Proves:

* `roundIndent_idempotent` and `normalizeGap_idempotent`;
* `formatLayout_idempotent` — formatting is idempotent;
* `formatLayout_preserves_tokens` — the token stream (and therefore AST
  semantics) is unchanged, so formatting is semantics-preserving;
* `formatLayout_preserves_comments` — comments are never dropped;
* `formatLayout_semantics` — any semantic interpretation of the token stream is
  invariant under formatting;
* `formatLayout_canonical` — the result is already canonical;
* `normalizeGap_canonical` — canonical indentation is a multiple of four.
-/

namespace Cerulean

inductive Gap where
  | none
  | space
  | newline (indent : Nat)
  | blankLine (indent : Nat)
  deriving Repr, DecidableEq, BEq, Inhabited

/-- Round indentation down to a multiple of four spaces. -/
def roundIndent (n : Nat) : Nat := 4 * (n / 4)

theorem roundIndent_idempotent (n : Nat) :
    roundIndent (roundIndent n) = roundIndent n := by
  unfold roundIndent
  have h : 4 * (n / 4) / 4 = n / 4 :=
    Nat.mul_div_right (n / 4) (by decide : 0 < 4)
  rw [h]

theorem roundIndent_multiple_of_four (n : Nat) :
    ∃ k, roundIndent n = 4 * k :=
  ⟨n / 4, rfl⟩

def normalizeGap : Gap → Gap
  | .none => .none
  | .space => .space
  | .newline indent => .newline (roundIndent indent)
  | .blankLine indent => .blankLine (roundIndent indent)

theorem normalizeGap_idempotent (g : Gap) :
    normalizeGap (normalizeGap g) = normalizeGap g := by
  cases g with
  | none => rfl
  | space => rfl
  | newline indent =>
      simp only [normalizeGap, roundIndent_idempotent]
  | blankLine indent =>
      simp only [normalizeGap, roundIndent_idempotent]

/-- A gap is canonical when newline indentation is a multiple of four. -/
def Gap.canonical : Gap → Prop
  | .none => True
  | .space => True
  | .newline indent => ∃ k, indent = 4 * k
  | .blankLine indent => ∃ k, indent = 4 * k

theorem normalizeGap_canonical (g : Gap) : (normalizeGap g).canonical := by
  cases g with
  | none => exact True.intro
  | space => exact True.intro
  | newline indent =>
      exact ⟨indent / 4, rfl⟩
  | blankLine indent =>
      exact ⟨indent / 4, rfl⟩

inductive LayoutItem where
  | tok (t : Token)
  | comment (text : String)
  | gap (g : Gap)
  deriving Repr

def formatLayout : List LayoutItem → List LayoutItem
  | [] => []
  | .tok t :: rest => .tok t :: formatLayout rest
  | .comment c :: rest => .comment c :: formatLayout rest
  | .gap g :: rest => .gap (normalizeGap g) :: formatLayout rest

theorem formatLayout_idempotent (xs : List LayoutItem) :
    formatLayout (formatLayout xs) = formatLayout xs := by
  induction xs with
  | nil => rfl
  | cons x rest ih =>
      cases x with
      | tok t => simp [formatLayout, ih]
      | comment c => simp [formatLayout, ih]
      | gap g => simp [formatLayout, normalizeGap_idempotent, ih]

/-- Token stream of a layout (gaps and comments removed). -/
def tokensOf : List LayoutItem → List Token
  | [] => []
  | .tok t :: rest => t :: tokensOf rest
  | .comment _ :: rest => tokensOf rest
  | .gap _ :: rest => tokensOf rest

/-- Comment stream of a layout. -/
def commentsOf : List LayoutItem → List String
  | [] => []
  | .tok _ :: rest => commentsOf rest
  | .comment c :: rest => c :: commentsOf rest
  | .gap _ :: rest => commentsOf rest

theorem formatLayout_preserves_tokens (xs : List LayoutItem) :
    tokensOf (formatLayout xs) = tokensOf xs := by
  induction xs with
  | nil => rfl
  | cons x rest ih =>
      cases x with
      | tok t => simp [formatLayout, tokensOf, ih]
      | comment c => simp [formatLayout, tokensOf, ih]
      | gap g => simp [formatLayout, tokensOf, ih]

theorem formatLayout_preserves_comments (xs : List LayoutItem) :
    commentsOf (formatLayout xs) = commentsOf xs := by
  induction xs with
  | nil => rfl
  | cons x rest ih =>
      cases x with
      | tok t => simp [formatLayout, commentsOf, ih]
      | comment c => simp [formatLayout, commentsOf, ih]
      | gap g => simp [formatLayout, commentsOf, ih]

/-- Formatting is semantics-preserving for any semantic function of the token
stream: the formatted layout denotes exactly the same program. -/
theorem formatLayout_semantics {α : Type} (sem : List Token → α) (xs : List LayoutItem) :
    sem (tokensOf (formatLayout xs)) = sem (tokensOf xs) := by
  rw [formatLayout_preserves_tokens]

def CanonicalLayout (xs : List LayoutItem) : Prop :=
  formatLayout xs = xs

theorem formatLayout_canonical (xs : List LayoutItem) :
    CanonicalLayout (formatLayout xs) :=
  formatLayout_idempotent xs

theorem format_check_iff (xs : List LayoutItem) :
    CanonicalLayout xs ↔ formatLayout xs = xs := Iff.rfl

end Cerulean
