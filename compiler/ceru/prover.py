"""Small SMT-style linear arithmetic prover for Cerulean contracts.

The prover deliberately supports a finite, auditable subset: linear
arithmetic over integers/reals, comparisons, boolean connectives, `implies`,
and straight-line function bodies.  It returns ``proved``, ``counterexample``,
or ``unknown``; unsupported constructs are never reported as proved.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable

from . import ast
from .model import FnInfo, ProgramInfo


@dataclass(frozen=True)
class Lin:
    const: Fraction
    terms: tuple[tuple[str, Fraction], ...] = ()

    def __add__(self, other: "Lin") -> "Lin":
        terms = dict(self.terms)
        for name, coeff in other.terms:
            terms[name] = terms.get(name, Fraction(0)) + coeff
        return Lin(self.const + other.const, tuple(sorted((k, v) for k, v in terms.items() if v)))

    def __neg__(self) -> "Lin":
        return Lin(-self.const, tuple((k, -v) for k, v in self.terms))

    def __sub__(self, other: "Lin") -> "Lin":
        return self + (-other)

    def scale(self, value: Fraction) -> "Lin":
        return Lin(self.const * value, tuple((k, v * value) for k, v in self.terms if v * value))

    def evaluate(self, env: dict[str, Fraction]) -> Fraction:
        return self.const + sum(coeff * env.get(name, Fraction(0)) for name, coeff in self.terms)

    @staticmethod
    def number(value: int | float) -> "Lin":
        return Lin(Fraction(value))

    @staticmethod
    def variable(name: str) -> "Lin":
        return Lin(Fraction(0), ((name, Fraction(1)),))


@dataclass(frozen=True)
class Atom:
    op: str  # <=, <, ==, !=
    left: Lin
    right: Lin


Formula = object
TRUE: Formula = ("const", True)
FALSE: Formula = ("const", False)


def _atom(op: str, left: Lin, right: Lin) -> Formula:
    return ("atom", Atom(op, left, right))


def _and(items: Iterable[Formula]) -> Formula:
    flat: list[Formula] = []
    for item in items:
        if item == TRUE:
            continue
        if item == FALSE:
            return FALSE
        if isinstance(item, tuple) and item and item[0] == "and":
            flat.extend(item[1])
        else:
            flat.append(item)
    if not flat:
        return TRUE
    if len(flat) == 1:
        return flat[0]
    return ("and", tuple(flat))


def _or(items: Iterable[Formula]) -> Formula:
    flat: list[Formula] = []
    for item in items:
        if item == FALSE:
            continue
        if item == TRUE:
            return TRUE
        if isinstance(item, tuple) and item and item[0] == "or":
            flat.extend(item[1])
        else:
            flat.append(item)
    if not flat:
        return FALSE
    if len(flat) == 1:
        return flat[0]
    return ("or", tuple(flat))


def _not(value: Formula) -> Formula:
    if value == TRUE:
        return FALSE
    if value == FALSE:
        return TRUE
    if isinstance(value, tuple) and value[0] == "not":
        return value[1]
    if isinstance(value, tuple) and value[0] == "atom":
        atom: Atom = value[1]
        if atom.op == "<=":
            return _atom("<", atom.right, atom.left)
        if atom.op == "<":
            return _atom("<=", atom.right, atom.left)
        if atom.op == "==":
            return _atom("!=", atom.left, atom.right)
        return _atom("==", atom.left, atom.right)
    if isinstance(value, tuple) and value[0] == "and":
        return _or(_not(item) for item in value[1])
    if isinstance(value, tuple) and value[0] == "or":
        return _and(_not(item) for item in value[1])
    return FALSE


class Unsupported(Exception):
    pass


def linear(expr: ast.Expr, env: dict[str, Lin]) -> Lin:
    if isinstance(expr, ast.ParenExpr):
        return linear(expr.expr, env)
    if isinstance(expr, ast.IntLit):
        return Lin.number(expr.value)
    if isinstance(expr, ast.FloatLit):
        return Lin.number(expr.value)
    if isinstance(expr, ast.PathExpr) and len(expr.path) == 1:
        if expr.path[0] in env:
            return env[expr.path[0]]
        raise Unsupported(expr.path[0])
    if isinstance(expr, ast.UnaryExpr) and expr.op == "-":
        return -linear(expr.expr, env)
    if isinstance(expr, ast.BinaryExpr):
        if expr.op in ("+", "-"):
            left = linear(expr.left, env)
            right = linear(expr.right, env)
            return left + right if expr.op == "+" else left - right
        if expr.op == "*":
            left = linear(expr.left, env)
            right = linear(expr.right, env)
            if left.terms and right.terms:
                raise Unsupported("nonlinear multiplication")
            if left.terms:
                return left.scale(right.const)
            return right.scale(left.const)
        if expr.op == "/":
            left = linear(expr.left, env)
            right = linear(expr.right, env)
            if right.terms or right.const == 0:
                raise Unsupported("nonlinear division")
            return left.scale(Fraction(1, 1) / right.const)
        if expr.op == "old" or expr.op == "result":
            raise Unsupported(expr.op)
    if isinstance(expr, ast.CallExpr):
        # old(expr) and result(...) are represented as calls/path in the AST.
        if isinstance(expr.callee, ast.PathExpr) and expr.callee.path[-1] == "old" and expr.args:
            return linear(expr.args[0].expr, env)
    raise Unsupported(type(expr).__name__)


def formula(expr: ast.Expr, env: dict[str, Lin]) -> Formula:
    if isinstance(expr, ast.ParenExpr):
        return formula(expr.expr, env)
    if isinstance(expr, ast.BoolLit):
        return TRUE if expr.value else FALSE
    if isinstance(expr, ast.UnaryExpr) and expr.op == "!":
        return _not(formula(expr.expr, env))
    if isinstance(expr, ast.BinaryExpr):
        if expr.op == "&&":
            return _and([formula(expr.left, env), formula(expr.right, env)])
        if expr.op == "||":
            return _or([formula(expr.left, env), formula(expr.right, env)])
        if expr.op == "implies":
            return _or([_not(formula(expr.left, env)), formula(expr.right, env)])
        if expr.op in ("<", "<=", ">", ">=", "==", "!="):
            left = linear(expr.left, env)
            right = linear(expr.right, env)
            if expr.op == ">":
                return _atom("<", right, left)
            if expr.op == ">=":
                return _atom("<=", right, left)
            return _atom(expr.op, left, right)
    raise Unsupported(f"boolean expression {type(expr).__name__}")


@dataclass
class SymbolicResult:
    requires: list[Formula]
    ensures: list[Formula]
    returned: Lin | None
    supported: bool = True
    reason: str = ""


def _branch_formula(cond: ast.Expr, env: dict[str, Lin]) -> tuple[Formula, Formula]:
    try:
        f = formula(cond, env)
        return f, _not(f)
    except Unsupported:
        raise


def symbolic_function(fn: FnInfo) -> SymbolicResult:
    if fn.decl is None or fn.decl.body is None:
        return SymbolicResult([], [], None, False, "no body")
    env: dict[str, Lin] = {p.name: Lin.variable(p.name) for p in fn.params}
    old_env = dict(env)
    requires: list[Formula] = []
    ensures: list[Formula] = []
    returned: Lin | None = None
    try:
        for contract in fn.contracts:
            if contract.kind == "requires":
                requires.append(formula(contract.expr, env))
        returned = _exec_block(fn.decl.body, env, old_env)
        # Re-evaluate ensures after the body, with old and result available.
        final_env = dict(env)
        final_env.update(old_env)
        if returned is not None:
            final_env["result"] = returned
        ensures = [formula(c.expr, final_env) for c in fn.contracts if c.kind == "ensures"]
        return SymbolicResult(requires, ensures, returned)
    except Unsupported as exc:
        return SymbolicResult([], [], None, False, str(exc))


def _exec_block(block: ast.Block, env: dict[str, Lin], old_env: dict[str, Lin]) -> Lin | None:
    for stmt in block.statements:
        if isinstance(stmt, ast.LetStmt):
            if not isinstance(stmt.pattern, ast.BindingPattern):
                raise Unsupported("destructuring")
            env[stmt.pattern.name] = linear(stmt.init, env) if stmt.init is not None else Lin.number(0)
        elif isinstance(stmt, ast.VarStmt):
            env[stmt.name] = linear(stmt.init, env) if stmt.init is not None else Lin.number(0)
        elif isinstance(stmt, ast.AssignStmt):
            if not isinstance(stmt.target, ast.PathExpr) or len(stmt.target.path) != 1:
                raise Unsupported("field assignment")
            name = stmt.target.path[0]
            if stmt.op == "=":
                env[name] = linear(stmt.value, env)
            elif stmt.op in ("+=", "-=", "*=", "/="):
                current = env.get(name)
                if current is None:
                    raise Unsupported("unknown assignment")
                value = linear(stmt.value, env)
                if stmt.op == "+=":
                    env[name] = current + value
                elif stmt.op == "-=":
                    env[name] = current - value
                elif stmt.op == "*=":
                    if current.terms and value.terms:
                        raise Unsupported("nonlinear assignment")
                    env[name] = current.scale(value.const) if current.terms else value.scale(current.const)
                else:
                    if value.terms or value.const == 0:
                        raise Unsupported("nonlinear assignment")
                    env[name] = current.scale(Fraction(1, 1) / value.const)
            else:
                raise Unsupported("compound assignment")
        elif isinstance(stmt, ast.ReturnStmt):
            return linear(stmt.value, env) if stmt.value is not None else Lin.number(0)
        elif isinstance(stmt, ast.IfExpr):
            raise Unsupported("branching")
        elif isinstance(stmt, ast.ExprStmt):
            if isinstance(stmt.expr, ast.IfExpr):
                raise Unsupported("branching")
        elif isinstance(stmt, ast.WhileStmt):
            raise Unsupported("loops")
        elif isinstance(stmt, ast.AssumeStmt):
            continue
        else:
            raise Unsupported(type(stmt).__name__)
    if block.tail is not None:
        return linear(block.tail, env)
    return None


def dnf(value: Formula) -> list[list[Atom]]:
    if value == TRUE:
        return [[]]
    if value == FALSE:
        return []
    if not isinstance(value, tuple):
        return []
    tag = value[0]
    if tag == "atom":
        atom: Atom = value[1]
        if atom.op == "!=":
            return [[Atom("<", atom.left, atom.right)], [Atom("<", atom.right, atom.left)]]
        return [[atom]]
    if tag == "and":
        result = [[]]
        for item in value[1]:
            branches = dnf(item)
            result = [left + right for left in result for right in branches]
        return result
    if tag == "or":
        result = []
        for item in value[1]:
            result.extend(dnf(item))
        return result
    if tag == "not":
        return dnf(_not(value[1]))
    return []


def _constraints(atoms: list[Atom]) -> list[tuple[dict[str, Fraction], Fraction, bool]]:
    out = []
    for atom in atoms:
        if atom.op in ("<=", "<"):
            expr = atom.left - atom.right
            out.append((dict(expr.terms), -expr.const, atom.op == "<"))
        elif atom.op == "==":
            expr = atom.left - atom.right
            out.append((dict(expr.terms), -expr.const, False))
            out.append(({k: -v for k, v in expr.terms.items()}, expr.const, False))
    return out


def feasible(atoms: list[Atom]) -> bool:
    constraints = _constraints(atoms)
    variables = sorted({name for coeffs, _, _ in constraints for name in coeffs})
    current = constraints
    for variable in variables:
        positive = [c for c in current if c[0].get(variable, Fraction(0)) > 0]
        negative = [c for c in current if c[0].get(variable, Fraction(0)) < 0]
        zero = [c for c in current if c[0].get(variable, Fraction(0)) == 0]
        combined = list(zero)
        for pos in positive:
            for neg in negative:
                coeffs = dict(pos[0])
                scale = -neg[0][variable] / pos[0][variable]
                for name, value in neg[0].items():
                    coeffs[name] = coeffs.get(name, Fraction(0)) + value * scale
                bound = pos[1] + neg[1] * scale
                strict = pos[2] or neg[2]
                coeffs.pop(variable, None)
                combined.append((coeffs, bound, strict))
        current = combined
    for coeffs, bound, strict in current:
        if not coeffs and (bound < 0 or (bound == 0 and strict)):
            return False
    return True


def _assignments(variables: list[str]) -> Iterable[dict[str, Fraction]]:
    # Small, deterministic search for a structured counterexample.
    values = [Fraction(v) for v in range(-8, 9)]
    for combo in itertools.product(values, repeat=len(variables)):
        yield dict(zip(variables, combo))


def counterexample(atoms: list[Atom]) -> dict[str, int | float] | None:
    variables = sorted(
        {
            name
            for atom in atoms
            for name, _ in (*atom.left.terms, *atom.right.terms)
        }
    )
    for assignment in _assignments(variables):
        if all(_eval_atom(atom, assignment) for atom in atoms):
            return {name: int(value) if value.denominator == 1 else float(value) for name, value in assignment.items()}
    return None


def _eval_atom(atom: Atom, env: dict[str, Fraction]) -> bool:
    left = atom.left.evaluate(env)
    right = atom.right.evaluate(env)
    if atom.op == "<=":
        return left <= right
    if atom.op == "<":
        return left < right
    if atom.op == "==":
        return left == right
    return left != right


@dataclass
class ProofResult:
    function: str
    clause: str
    status: str  # proved | counterexample | unknown
    counterexample: dict | None = None
    reason: str = ""


def prove_function(fn: FnInfo) -> list[ProofResult]:
    symbolic = symbolic_function(fn)
    if not symbolic.supported:
        return [
            ProofResult(fn.qualified, c.kind, "unknown", None, symbolic.reason)
            for c in fn.contracts
            if c.kind in ("requires", "ensures")
        ]
    assumptions = _and(symbolic.requires)
    results: list[ProofResult] = []
    for contract in fn.contracts:
        if contract.kind != "ensures":
            continue
        # Recompute the formula in the final symbolic environment.
        try:
            # symbolic_function already produced final formulas in order; map by identity index.
            index = [c for c in fn.contracts if c.kind == "ensures"].index(contract)
            ensure_formula = symbolic.ensures[index]
        except (ValueError, IndexError):
            results.append(ProofResult(fn.qualified, contract.kind, "unknown", None, "internal clause mapping"))
            continue
        query = _and([assumptions, _not(ensure_formula)])
        branches = dnf(query)
        if all(not feasible(branch) for branch in branches):
            results.append(ProofResult(fn.qualified, contract.kind, "proved"))
        else:
            witness = None
            for branch in branches:
                if feasible(branch):
                    witness = counterexample(branch)
                    if witness is not None:
                        break
            results.append(
                ProofResult(
                    fn.qualified,
                    contract.kind,
                    "counterexample" if witness is not None else "unknown",
                    witness,
                    "" if witness is not None else "could not construct a witness",
                )
            )
    return results


def prove_program(program: ProgramInfo) -> list[ProofResult]:
    results: list[ProofResult] = []
    for fn in sorted(program.functions.values(), key=lambda f: f.qualified):
        if fn.decl is None or fn.is_foreign or not fn.contracts:
            continue
        results.extend(prove_function(fn))
    return results
