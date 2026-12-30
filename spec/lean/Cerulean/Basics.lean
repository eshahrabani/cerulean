/-!
# Cerulean formal core — basics

Shared names and small helpers for the Lean 4 formalization of the Cerulean
specification. This file is part of the normative artifact `spec/lean/`.
-/

namespace Cerulean

/-- A source name (identifier, path segment, symbol). -/
abbrev Name := String

/-- A UTF-8 byte span, `start` inclusive, `end` exclusive. -/
structure Span where
  file : Name
  start : Nat
  end_ : Nat
  deriving Repr, DecidableEq, BEq, Inhabited

/-- A rational value used by the numeric model. -/
structure Rat where
  num : Int
  den : Nat
  den_pos : den > 0
  deriving Repr

/-- Version string of the Lean formalization corresponding to this spec revision. -/
def formalizationVersion : String := "cerulean-lean-0.1"

end Cerulean
