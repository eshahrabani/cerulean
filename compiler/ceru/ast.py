"""Cerulean AST.

The AST is intentionally close to the normative grammar. Every node carries
UTF-8 byte spans. The formatter works from this tree and re-attaches comments
from the lexer's comment table by source position.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .source import Span


@dataclass
class Node:
    span: Span


# ---------------------------------------------------------------- types


@dataclass
class TypeNode(Node):
    pass


@dataclass
class TypePath(TypeNode):
    path: list[str]
    args: list[TypeNode] = field(default_factory=list)


@dataclass
class OptionalType(TypeNode):
    inner: TypeNode


@dataclass
class TupleTypeNode(TypeNode):
    elems: list[TypeNode]


@dataclass
class ArrayTypeNode(TypeNode):
    elem: TypeNode
    size: int | None = None


@dataclass
class FnTypeNode(TypeNode):
    params: list[TypeNode]
    ret: TypeNode
    extern_abi: str | None = None


@dataclass
class DynTypeNode(TypeNode):
    path: list[str]
    args: list[TypeNode] = field(default_factory=list)


@dataclass
class PtrTypeNode(TypeNode):
    mutable: bool
    inner: TypeNode


# ------------------------------------------------------------ attributes


@dataclass
class AttrArg:
    name: str | None
    value: object
    span: Span


@dataclass
class Attribute(Node):
    name: str
    args: list[AttrArg]


# ------------------------------------------------------------- contracts


@dataclass
class Contract(Node):
    kind: str  # requires | ensures
    expr: "Expr"


# --------------------------------------------------------------- params


@dataclass
class TypeParam(Node):
    name: str
    bounds: list[TypeNode] = field(default_factory=list)


@dataclass
class Param(Node):
    name: str
    mode: str | None
    ty: TypeNode


# --------------------------------------------------------------- fields


@dataclass
class StructField(Node):
    pub: bool
    name: str
    ty: TypeNode


@dataclass
class EnumVariant(Node):
    name: str
    fields: list[StructField] | None = None
    positional: list[TypeNode] | None = None


# --------------------------------------------------------------- patterns


@dataclass
class Pattern(Node):
    pass


@dataclass
class WildcardPattern(Pattern):
    pass


@dataclass
class BindingPattern(Pattern):
    name: str


@dataclass
class LiteralPattern(Pattern):
    value: "Expr"


@dataclass
class RangePattern(Pattern):
    start: "Expr"
    end: "Expr"
    inclusive: bool


@dataclass
class TuplePattern(Pattern):
    elems: list[Pattern]


@dataclass
class FieldPattern(Node):
    name: str
    pattern: Pattern | None


@dataclass
class PathPattern(Pattern):
    path: list[str]
    fields: list[FieldPattern] | None = None
    positional: list[Pattern] | None = None


# ------------------------------------------------------------ expressions


@dataclass
class Expr(Node):
    pass


@dataclass
class IntLit(Expr):
    value: int
    suffix: str
    lexeme: str


@dataclass
class FloatLit(Expr):
    value: float
    suffix: str
    lexeme: str


@dataclass
class StringLit(Expr):
    value: str
    lexeme: str
    kind: str  # str | rawstr | bytestr | char


@dataclass
class BoolLit(Expr):
    value: bool


@dataclass
class FStringLit(Expr):
    parts: list[str | Expr]
    lexeme: str


@dataclass
class UnitLit(Expr):
    pass


@dataclass
class TupleLit(Expr):
    elems: list[Expr]


@dataclass
class ArrayLit(Expr):
    items: list[Expr]


@dataclass
class PathExpr(Expr):
    path: list[str]


@dataclass
class SelfExpr(Expr):
    pass


@dataclass
class CallArg(Node):
    mode: str | None
    expr: Expr


@dataclass
class CallExpr(Expr):
    callee: Expr
    args: list[CallArg]


@dataclass
class IndexExpr(Expr):
    base: Expr
    index: Expr


@dataclass
class FieldExpr(Expr):
    base: Expr
    name: str
    optional: bool = False


@dataclass
class FieldInit(Node):
    name: str
    expr: Expr


@dataclass
class StructInitExpr(Expr):
    base: Expr
    fields: list[FieldInit]


@dataclass
class ParenExpr(Expr):
    expr: Expr


@dataclass
class CastExpr(Expr):
    kind: str  # as | as? | as!
    expr: Expr
    target: TypeNode


@dataclass
class IsExpr(Expr):
    expr: Expr
    target: TypeNode


@dataclass
class UnaryExpr(Expr):
    op: str
    expr: Expr


@dataclass
class BinaryExpr(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class RangeExpr(Expr):
    left: Expr
    right: Expr
    inclusive: bool


@dataclass
class MatchArm(Node):
    pattern: Pattern
    guard: Expr | None
    body: Expr


@dataclass
class BlockExpr(Expr):
    block: "Block"


@dataclass
class IfExpr(Expr):
    cond: Expr
    then_block: "Block"
    else_expr: Expr | None


@dataclass
class MatchExpr(Expr):
    scrutinee: Expr
    take: bool
    arms: list[MatchArm]


@dataclass
class UnsafeExpr(Expr):
    reason: str
    block: "Block"


@dataclass
class AsmOperand(Node):
    kind: str
    name: str | None = None
    expr: Expr | None = None
    ty: TypeNode | None = None
    names: list[str] = field(default_factory=list)


@dataclass
class AsmExpr(Expr):
    template: str
    operands: list[AsmOperand]


@dataclass
class ClosureParam(Node):
    name: str
    ty: TypeNode | None


@dataclass
class ClosureExpr(Expr):
    is_move: bool
    params: list[ClosureParam]
    body: Expr


# ------------------------------------------------------------- statements


@dataclass
class Stmt(Node):
    pass


@dataclass
class LetStmt(Stmt):
    pattern: Pattern
    ty: TypeNode | None
    init: Expr | None


@dataclass
class VarStmt(Stmt):
    name: str
    ty: TypeNode | None
    init: Expr | None


@dataclass
class AssignStmt(Stmt):
    target: Expr
    op: str
    value: Expr


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class WhileStmt(Stmt):
    cond: Expr
    body: "Block"


@dataclass
class ForStmt(Stmt):
    pattern: Pattern
    mode: str | None
    iter: Expr
    body: "Block"


@dataclass
class LoopStmt(Stmt):
    body: "Block"


@dataclass
class ReturnStmt(Stmt):
    value: Expr | None


@dataclass
class BreakStmt(Stmt):
    pass


@dataclass
class ContinueStmt(Stmt):
    pass


@dataclass
class AssumeStmt(Stmt):
    expr: Expr


@dataclass
class Block(Node):
    statements: list[Stmt]
    tail: Expr | None


# ------------------------------------------------------------------ items


@dataclass
class FnSig(Node):
    name: str
    type_params: list[TypeParam]
    params: list[Param]
    ret: TypeNode
    contracts: list[Contract]


@dataclass
class FnDecl(Node):
    attrs: list[Attribute]
    pub: bool
    is_async: bool
    is_unsafe: bool
    name: str
    type_params: list[TypeParam]
    params: list[Param]
    ret: TypeNode
    contracts: list[Contract]
    body: Block
    is_method: bool = False


@dataclass
class StructDecl(Node):
    attrs: list[Attribute]
    pub: bool
    name: str
    type_params: list[TypeParam]
    fields: list[StructField]
    invariant: Expr | None


@dataclass
class EnumDecl(Node):
    attrs: list[Attribute]
    pub: bool
    name: str
    type_params: list[TypeParam]
    variants: list[EnumVariant]


@dataclass
class InterfaceDecl(Node):
    attrs: list[Attribute]
    pub: bool
    name: str
    type_params: list[TypeParam]
    methods: list[FnSig]


@dataclass
class ImplDecl(Node):
    attrs: list[Attribute]
    pub: bool
    target: TypeNode
    interface: TypeNode | None
    methods: list[FnDecl]


@dataclass
class ConstDecl(Node):
    attrs: list[Attribute]
    pub: bool
    name: str
    ty: TypeNode
    value: Expr


@dataclass
class StaticDecl(Node):
    attrs: list[Attribute]
    pub: bool
    mutable: bool
    name: str
    ty: TypeNode
    value: Expr


@dataclass
class TypeAlias(Node):
    attrs: list[Attribute]
    pub: bool
    name: str
    ty: TypeNode


@dataclass
class ImportDecl(Node):
    path: list[str]


@dataclass
class ForeignInclude(Node):
    path: str


@dataclass
class ForeignLink(Node):
    name: str


@dataclass
class ForeignFn(Node):
    pub: bool
    sig: FnSig


@dataclass
class CodeBlock(Node):
    lang: str
    body: str
    body_span: Span


@dataclass
class ForeignDecl(Node):
    attrs: list[Attribute]
    pub: bool
    abi: str
    name: str
    items: list[object]


@dataclass
class TestDecl(Node):
    attrs: list[Attribute]
    name: str
    body: Block


@dataclass
class PropertyDecl(Node):
    attrs: list[Attribute]
    name: str
    params: list[Param]
    body: Block


@dataclass
class Program(Node):
    module_path: list[str]
    items: list[Node]
    source_path: str
    tokens: list[object] = field(default_factory=list)
    comments: list[object] = field(default_factory=list)


# ---------------------------------------------------------------- helpers


def expr_node_children(expr: Expr) -> list[Node]:
    """Direct child nodes of an expression, including type nodes."""
    out: list[Node] = []
    for value in vars(expr).values():
        if isinstance(value, Node):
            out.append(value)
        elif isinstance(value, list):
            out.extend(v for v in value if isinstance(v, Node))
    return out


def walk(node: Node):
    """Deterministic pre-order traversal over an AST subtree."""
    yield node
    for value in vars(node).values():
        if isinstance(value, Node):
            yield from walk(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, Node):
                    yield from walk(item)
