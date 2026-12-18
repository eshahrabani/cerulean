"""Canonical Cerulean formatter.

Formatting is deterministic and idempotent. Comments are preserved by
position: leading comments are emitted before the next item/statement,
same-line trailing comments stay on their line. Raw foreign code is emitted
verbatim between canonical ``code``/``end`` lines.
"""

from __future__ import annotations

from . import ast
from .lexer import Comment
from .source import Span

INDENT = "    "

BIN_PREC = {
    "implies": 0,
    "..": 1,
    "..=": 1,
    "??": 2,
    "||": 3,
    "&&": 4,
    "==": 5,
    "!=": 5,
    "is": 6,
    "<": 7,
    "<=": 7,
    ">": 7,
    ">=": 7,
    "|": 8,
    "^": 9,
    "&": 10,
    "<<": 11,
    ">>": 11,
    "+": 12,
    "-": 12,
    "*": 13,
    "/": 13,
    "%": 13,
}
RIGHT_ASSOC = {"??", "implies"}
CAST_PREC = 14
PREFIX_PREC = 15
POSTFIX_PREC = 20
PRIMARY_PREC = 20


def type_name(path: list[str]) -> str:
    return ".".join(path)


class Formatter:
    def __init__(self, source_text: str, comments: list[Comment]):
        self.source_text = source_text
        self.comments = sorted(comments, key=lambda c: c.start)
        self._emitted: set[int] = set()

    # -- public -------------------------------------------------------
    def format_program(self, program: ast.Program) -> str:
        out: list[str] = []
        self._emit_leading(program.span.start, 0, out)
        out.append("module " + ".".join(program.module_path) + ";")
        out.append("")

        imports = [i for i in program.items if isinstance(i, ast.ImportDecl)]
        others = [i for i in program.items if not isinstance(i, ast.ImportDecl)]
        if imports:
            first_import = min(i.span.start for i in imports)
            self._emit_leading(first_import, 0, out)
            for imp in sorted(imports, key=lambda i: i.path):
                out.append("import " + ".".join(imp.path) + ";")
                self._take_trailing(imp.span, out)
            out.append("")
        for idx, item in enumerate(others):
            if idx:
                out.append("")
            self._emit_leading(item.span.start, 0, out)
            lines = self._format_item(item, 0)
            out.extend(lines)
            self._take_trailing(item.span, out)
        # Remaining comments at end of file.
        self._emit_leading(1 << 62, 0, out)
        while out and out[-1] == "":
            out.pop()
        return "\n".join(out) + "\n"

    # -- comments -----------------------------------------------------
    def _emit_leading(self, before: int, indent: int, out: list[str]) -> None:
        for c in self.comments:
            if c.start in self._emitted:
                continue
            if c.end <= before:
                if c.own_line:
                    self._emit_comment_block(c, indent, out)
                else:
                    # A comment that was trailing on a line whose node was not
                    # formatted (for example inside an expression): keep it as
                    # a standalone comment rather than dropping it.
                    self._emit_comment_block(c, indent, out)
                self._emitted.add(c.start)

    def _emit_comment_block(self, c: Comment, indent: int, out: list[str]) -> None:
        text = c.text
        if "\n" in text:
            lines = text.split("\n")
            out.append(" " * indent + lines[0])
            for line in lines[1:]:
                out.append(" " * indent + line)
        else:
            out.append(" " * indent + text)

    def _take_trailing(self, span: Span, out: list[str]) -> None:
        if not out:
            return
        # Determine the line of the node's end.
        line_end = self.source_text.find("\n", span.end)
        if line_end == -1:
            line_end = len(self.source_text)
        for c in self.comments:
            if c.start in self._emitted:
                continue
            if span.end <= c.start <= line_end and not c.own_line:
                out[-1] = out[-1].rstrip() + "  " + c.text
                self._emitted.add(c.start)

    # -- items --------------------------------------------------------
    def _format_item(self, item: ast.Node, indent: int) -> list[str]:
        pad = " " * indent
        lines: list[str] = []
        attrs = getattr(item, "attrs", [])
        for attr in attrs:
            lines.append(pad + self._format_attr(attr))
        pub = getattr(item, "pub", False)
        prefix = "pub " if pub else ""

        if isinstance(item, ast.FnDecl):
            lines.extend(self._format_fn(item, indent, prefix, include_attrs=False))
        elif isinstance(item, ast.StructDecl):
            lines.append(pad + f"{prefix}struct {item.name}{self._format_type_params(item.type_params)} {{")
            for field in item.fields:
                self._emit_leading(field.span.start, indent + 4, lines)
                fprefix = "pub " if field.pub else ""
                lines.append(
                    " " * (indent + 4)
                    + f"{fprefix}{field.name}: {self._format_type(field.ty)},"
                )
                self._take_trailing(field.span, lines)
            if item.invariant is not None:
                lines.append(
                    " " * (indent + 4)
                    + "invariant "
                    + self._expr(item.invariant, indent + 4)
                    + ","
                )
            lines.append(pad + "}")
        elif isinstance(item, ast.EnumDecl):
            lines.append(pad + f"{prefix}enum {item.name}{self._format_type_params(item.type_params)} {{")
            for variant in item.variants:
                if variant.fields is not None:
                    fields = ", ".join(
                        ("pub " if f.pub else "") + f"{f.name}: {self._format_type(f.ty)}"
                        for f in variant.fields
                    )
                    lines.append(
                        " " * (indent + 4) + f"{variant.name} {{ {fields} }},"
                    )
                elif variant.positional is not None:
                    args = ", ".join(self._format_type(t) for t in variant.positional)
                    lines.append(" " * (indent + 4) + f"{variant.name}({args}),")
                else:
                    lines.append(" " * (indent + 4) + f"{variant.name},")
            lines.append(pad + "}")
        elif isinstance(item, ast.InterfaceDecl):
            lines.append(
                pad + f"{prefix}interface {item.name}{self._format_type_params(item.type_params)} {{"
            )
            for method in item.methods:
                lines.append(" " * (indent + 4) + self._format_fn_sig(method) + ";")
            lines.append(pad + "}")
        elif isinstance(item, ast.ImplDecl):
            head = f"{prefix}impl {self._format_type(item.target)}"
            if item.interface is not None:
                head = f"{prefix}impl {self._format_type(item.interface)} for {self._format_type(item.target)}"
            lines.append(pad + head + " {")
            for idx, method in enumerate(item.methods):
                if idx:
                    lines.append("")
                lines.extend(self._format_fn(method, indent + 4, "", include_attrs=False))
            lines.append(pad + "}")
        elif isinstance(item, ast.ConstDecl):
            lines.append(
                pad
                + f"{prefix}const {item.name}: {self._format_type(item.ty)} = {self._expr(item.value, indent)};"
            )
        elif isinstance(item, ast.StaticDecl):
            mut = "mut " if item.mutable else ""
            lines.append(
                pad
                + f"{prefix}static {mut}{item.name}: {self._format_type(item.ty)} = {self._expr(item.value, indent)};"
            )
        elif isinstance(item, ast.TypeAlias):
            lines.append(
                pad + f"{prefix}type {item.name} = {self._format_type(item.ty)};"
            )
        elif isinstance(item, ast.ForeignDecl):
            lines.append(pad + f'{prefix}foreign "{item.abi}" {item.name} {{')
            for sub in item.items:
                if isinstance(sub, ast.ForeignInclude):
                    lines.append(" " * (indent + 4) + f'include "{sub.path}";')
                elif isinstance(sub, ast.ForeignLink):
                    lines.append(" " * (indent + 4) + f'link "{sub.name}";')
                elif isinstance(sub, ast.ForeignFn):
                    fprefix = "pub " if sub.pub else ""
                    lines.append(
                        " " * (indent + 4)
                        + fprefix
                        + self._format_fn_sig(sub.sig)
                        + ";"
                    )
                elif isinstance(sub, ast.CodeBlock):
                    lines.append(" " * (indent + 4) + f"code {sub.lang}")
                    body = sub.body
                    if body and not body.startswith("\n"):
                        # body normally starts with a newline already consumed
                        pass
                    body_lines = body.split("\n")
                    if body_lines and body_lines[-1] == "":
                        body_lines.pop()
                    for bline in body_lines:
                        lines.append(bline)
                    lines.append(" " * (indent + 4) + f"end {sub.lang}")
            lines.append(pad + "}")
        elif isinstance(item, ast.TestDecl):
            lines.append(pad + f'test "{_escape(item.name)}" {{')
            lines.extend(self._format_block(item.body, indent)[1:])
        elif isinstance(item, ast.PropertyDecl):
            params = self._format_params(item.params)
            lines.append(pad + f'property "{_escape(item.name)}" forall ({params}) {{')
            lines.extend(self._format_block(item.body, indent)[1:])
        elif isinstance(item, ast.ImportDecl):  # imported section handles these
            lines.append(pad + "import " + ".".join(item.path) + ";")
        else:  # pragma: no cover - internal invariant
            lines.append(pad + f"/* unsupported item {type(item).__name__} */")
        return lines

    def _format_attr(self, attr: ast.Attribute) -> str:
        if not attr.args:
            return f"@{attr.name}"
        args = []
        for arg in attr.args:
            if arg.name is None:
                args.append(self._attr_value(arg.value))
            elif arg.value is True:
                args.append(arg.name)
            else:
                args.append(f"{arg.name} = {self._attr_value(arg.value)}")
        return f"@{attr.name}({', '.join(args)})"

    def _attr_value(self, value: object) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, str):
            return '"' + _escape(value) + '"'
        return str(value)

    def _format_type_params(self, params: list[ast.TypeParam]) -> str:
        if not params:
            return ""
        parts = []
        for p in params:
            if p.bounds:
                parts.append(p.name + ": " + " + ".join(self._format_type(b) for b in p.bounds))
            else:
                parts.append(p.name)
        return "[" + ", ".join(parts) + "]"

    def _format_params(self, params: list[ast.Param]) -> str:
        parts = []
        for p in params:
            if p.name == "self":
                parts.append((p.mode + " " if p.mode else "") + "self")
            else:
                mode = (p.mode + " ") if p.mode else ""
                parts.append(f"{p.name}: {mode}{self._format_type(p.ty)}")
        return ", ".join(parts)

    def _return_suffix(self, ret: ast.TypeNode) -> str:
        if isinstance(ret, ast.TupleTypeNode) and not ret.elems:
            return ""
        return " -> " + self._format_type(ret)

    def _format_fn_sig(self, sig: ast.FnSig) -> str:
        return (
            f"fn {sig.name}{self._format_type_params(sig.type_params)}"
            f"({self._format_params(sig.params)}){self._return_suffix(sig.ret)}"
            + "".join(
                f"\n{' ' * 2}{c.kind} {self._expr(c.expr, 2)}" for c in sig.contracts
            )
        )

    def _format_fn(
        self, fn: ast.FnDecl, indent: int, prefix: str, include_attrs: bool = True
    ) -> list[str]:
        pad = " " * indent
        lines: list[str] = []
        if include_attrs:
            for attr in fn.attrs:
                lines.append(pad + self._format_attr(attr))
        head = pad
        if prefix:
            head += prefix
        if fn.is_async:
            head += "async "
        if fn.is_unsafe:
            head += "unsafe "
        head += (
            f"fn {fn.name}{self._format_type_params(fn.type_params)}"
            f"({self._format_params(fn.params)}){self._return_suffix(fn.ret)}"
        )
        lines.append(head)
        for c in fn.contracts:
            lines.append(
                " " * (indent + 2) + c.kind + " " + self._expr(c.expr, indent + 2)
            )
        block_lines = self._format_block(fn.body, indent)
        if fn.contracts:
            lines.append(block_lines[0])
        else:
            lines[-1] += " " + block_lines[0].strip()
        lines.extend(block_lines[1:])
        return lines

    # -- blocks -------------------------------------------------------
    def _format_block(self, block: ast.Block, indent: int) -> list[str]:
        pad = " " * indent
        body_indent = indent + 4
        lines = [pad + "{"]
        for stmt in block.statements:
            self._emit_leading(stmt.span.start, body_indent, lines)
            stmt_lines = self._format_stmt(stmt, body_indent)
            lines.extend(stmt_lines)
            self._take_trailing(stmt.span, lines)
        if block.tail is not None:
            self._emit_leading(block.tail.span.start, body_indent, lines)
            tail = self._expr(block.tail, body_indent)
            lines.extend((" " * body_indent + tail).split("\n"))
            self._take_trailing(block.tail.span, lines)
        self._emit_leading(block.span.end, body_indent, lines)
        lines.append(pad + "}")
        return lines

    def _format_stmt(self, stmt: ast.Stmt, indent: int) -> list[str]:
        pad = " " * indent
        if isinstance(stmt, ast.LetStmt):
            pat = self._pattern(stmt.pattern)
            ty = f": {self._format_type(stmt.ty)}" if stmt.ty is not None else ""
            init = f" = {self._expr(stmt.init, indent)}" if stmt.init is not None else ""
            return _with_continuation(pad + f"let {pat}{ty}{init};", indent)
        if isinstance(stmt, ast.VarStmt):
            ty = f": {self._format_type(stmt.ty)}" if stmt.ty is not None else ""
            init = f" = {self._expr(stmt.init, indent)}" if stmt.init is not None else ""
            text = pad + f"var {stmt.name}{ty}{init};"
            return _with_continuation(text, indent)
        if isinstance(stmt, ast.AssignStmt):
            text = pad + f"{self._expr(stmt.target, indent)} {stmt.op} {self._expr(stmt.value, indent)};"
            return _with_continuation(text, indent)
        if isinstance(stmt, ast.ExprStmt):
            expr = stmt.expr
            text = pad + self._expr(expr, indent)
            if not isinstance(expr, (ast.IfExpr, ast.MatchExpr, ast.UnsafeExpr, ast.BlockExpr)):
                text += ";"
            return _with_continuation(text, indent)
        if isinstance(stmt, ast.WhileStmt):
            cond = self._expr(stmt.cond, indent)
            return [pad + f"while ({cond}) {{"] + self._format_block(stmt.body, indent)[1:]
        if isinstance(stmt, ast.ForStmt):
            mode = (stmt.mode + " ") if stmt.mode else ""
            iterable = self._expr(stmt.iter, indent)
            return [
                pad
                + f"for ({self._pattern(stmt.pattern)} in {mode}{iterable}) {{"
            ] + self._format_block(stmt.body, indent)[1:]
        if isinstance(stmt, ast.LoopStmt):
            return [pad + "loop {"] + self._format_block(stmt.body, indent)[1:]
        if isinstance(stmt, ast.ReturnStmt):
            value = " " + self._expr(stmt.value, indent) if stmt.value is not None else ""
            return _with_continuation(pad + f"return{value};", indent)
        if isinstance(stmt, ast.BreakStmt):
            return [pad + "break;"]
        if isinstance(stmt, ast.ContinueStmt):
            return [pad + "continue;"]
        if isinstance(stmt, ast.AssumeStmt):
            return _with_continuation(pad + "assume " + self._expr(stmt.expr, indent) + ";", indent)
        return [pad + "/* unsupported statement */"]

    # -- types --------------------------------------------------------
    def _format_type(self, ty: ast.TypeNode | None) -> str:
        if ty is None:
            return "()"
        if isinstance(ty, ast.TypePath):
            base = ".".join(ty.path)
            if ty.args:
                base += "[" + ", ".join(self._format_type(a) for a in ty.args) + "]"
            return base
        if isinstance(ty, ast.OptionalType):
            inner = self._format_type(ty.inner)
            if isinstance(ty.inner, (ast.TupleTypeNode, ast.FnTypeNode)):
                inner = f"({inner})"
            return inner + "?"
        if isinstance(ty, ast.TupleTypeNode):
            if not ty.elems:
                return "()"
            if len(ty.elems) == 1:
                return "(" + self._format_type(ty.elems[0]) + ",)"
            return "(" + ", ".join(self._format_type(e) for e in ty.elems) + ")"
        if isinstance(ty, ast.ArrayTypeNode):
            if ty.size is None:
                return "[" + self._format_type(ty.elem) + "]"
            return f"[{self._format_type(ty.elem)}; {ty.size}]"
        if isinstance(ty, ast.FnTypeNode):
            abi = f'extern "{_escape(ty.extern_abi)}" ' if ty.extern_abi is not None else ""
            return f"{abi}fn({', '.join(self._format_type(p) for p in ty.params)}) -> {self._format_type(ty.ret)}"
        if isinstance(ty, ast.DynTypeNode):
            base = "dyn " + ".".join(ty.path)
            if ty.args:
                base += "[" + ", ".join(self._format_type(a) for a in ty.args) + "]"
            return base
        if isinstance(ty, ast.PtrTypeNode):
            return ("*mut " if ty.mutable else "*const ") + self._format_type(ty.inner)
        return "()"

    # -- patterns -----------------------------------------------------
    def _pattern(self, pat: ast.Pattern) -> str:
        if isinstance(pat, ast.WildcardPattern):
            return "_"
        if isinstance(pat, ast.BindingPattern):
            return pat.name
        if isinstance(pat, ast.LiteralPattern):
            return self._expr(pat.value, 0)
        if isinstance(pat, ast.RangePattern):
            op = "..=" if pat.inclusive else ".."
            return f"{self._expr(pat.start, 0)}{op}{self._expr(pat.end, 0)}"
        if isinstance(pat, ast.TuplePattern):
            return "(" + ", ".join(self._pattern(p) for p in pat.elems) + ")"
        if isinstance(pat, ast.PathPattern):
            base = ".".join(pat.path)
            if pat.fields is not None:
                fields = []
                for f in pat.fields:
                    if f.pattern is None:
                        fields.append(f.name)
                    else:
                        fields.append(f"{f.name}: {self._pattern(f.pattern)}")
                return base + " { " + ", ".join(fields) + " }"
            if pat.positional is not None:
                return base + "(" + ", ".join(self._pattern(p) for p in pat.positional) + ")"
            return base
        return "_"

    # -- expressions --------------------------------------------------
    def _prec(self, expr: ast.Expr) -> int:
        if isinstance(expr, ast.BinaryExpr):
            return BIN_PREC.get(expr.op, 0)
        if isinstance(expr, ast.IsExpr):
            return BIN_PREC["is"]
        if isinstance(expr, ast.RangeExpr):
            return 1
        if isinstance(expr, ast.CastExpr):
            return CAST_PREC
        if isinstance(expr, ast.UnaryExpr):
            return PREFIX_PREC
        return PRIMARY_PREC

    def _paren(self, text: str, expr: ast.Expr, parent_prec: int) -> str:
        if self._prec(expr) < parent_prec and not isinstance(expr, ast.ParenExpr):
            return "(" + text + ")"
        return text

    def _expr(self, expr: ast.Expr, indent: int = 0, parent_prec: int = 0) -> str:
        pad = " " * indent
        if isinstance(expr, ast.ParenExpr):
            return "(" + self._expr(expr.expr, indent) + ")"
        if isinstance(expr, ast.IntLit):
            return expr.lexeme
        if isinstance(expr, ast.FloatLit):
            return expr.lexeme
        if isinstance(expr, ast.StringLit):
            return expr.lexeme
        if isinstance(expr, ast.FStringLit):
            return expr.lexeme
        if isinstance(expr, ast.BoolLit):
            return "true" if expr.value else "false"
        if isinstance(expr, ast.UnitLit):
            return "()"
        if isinstance(expr, ast.TupleLit):
            if len(expr.elems) == 1:
                return "(" + self._expr(expr.elems[0], indent) + ",)"
            return "(" + ", ".join(self._expr(e, indent) for e in expr.elems) + ")"
        if isinstance(expr, ast.ArrayLit):
            return "[" + ", ".join(self._expr(e, indent) for e in expr.items) + "]"
        if isinstance(expr, ast.PathExpr):
            return ".".join(expr.path)
        if isinstance(expr, ast.SelfExpr):
            return "self"
        if isinstance(expr, ast.CallExpr):
            callee = self._expr(expr.callee, indent, POSTFIX_PREC)
            args = []
            for arg in expr.args:
                prefix = (arg.mode + " ") if arg.mode else ""
                args.append(prefix + self._expr(arg.expr, indent))
            return f"{callee}({', '.join(args)})"
        if isinstance(expr, ast.IndexExpr):
            base = self._expr(expr.base, indent, POSTFIX_PREC)
            return f"{base}[{self._expr(expr.index, indent)}]"
        if isinstance(expr, ast.FieldExpr):
            base = self._expr(expr.base, indent, POSTFIX_PREC)
            op = "?." if expr.optional else "."
            return f"{base}{op}{expr.name}"
        if isinstance(expr, ast.StructInitExpr):
            base = self._expr(expr.base, indent, POSTFIX_PREC)
            fields = ", ".join(
                f"{f.name}: {self._expr(f.expr, indent)}" for f in expr.fields
            )
            return f"{base} {{ {fields} }}" if fields else f"{base} {{}}"
        if isinstance(expr, ast.CastExpr):
            text = f"{self._expr(expr.expr, indent, CAST_PREC)} {expr.kind} {self._format_type(expr.target)}"
            return self._paren(text, expr, parent_prec)
        if isinstance(expr, ast.IsExpr):
            text = f"{self._expr(expr.expr, indent, BIN_PREC['is'] + 1)} is {self._format_type(expr.target)}"
            return self._paren(text, expr, parent_prec)
        if isinstance(expr, ast.UnaryExpr):
            operand = self._expr(expr.expr, indent, PREFIX_PREC)
            if expr.op in ("try", "await"):
                text = f"{expr.op} {operand}"
            else:
                text = f"{expr.op}{operand}"
            return self._paren(text, expr, parent_prec)
        if isinstance(expr, ast.BinaryExpr):
            prec = BIN_PREC.get(expr.op, 0)
            right_prec = prec if expr.op in RIGHT_ASSOC else prec + 1
            left = self._expr(expr.left, indent, prec)
            right = self._expr(expr.right, indent, right_prec)
            text = f"{left} {expr.op} {right}"
            return self._paren(text, expr, parent_prec)
        if isinstance(expr, ast.RangeExpr):
            op = "..=" if expr.inclusive else ".."
            text = f"{self._expr(expr.left, indent, 2)}{op}{self._expr(expr.right, indent, 2)}"
            return self._paren(text, expr, parent_prec)
        if isinstance(expr, ast.IfExpr):
            return self._if_expr(expr, indent)
        if isinstance(expr, ast.MatchExpr):
            return self._match_expr(expr, indent)
        if isinstance(expr, ast.BlockExpr):
            return "\n".join(self._format_block(expr.block, indent))
        if isinstance(expr, ast.UnsafeExpr):
            head = f'unsafe "{_escape(expr.reason)}" {{'
            lines = [head] + self._format_block(expr.block, indent)[1:]
            return "\n".join(lines)
        if isinstance(expr, ast.AsmExpr):
            parts = ['"' + _escape(expr.template) + '"']
            for op in expr.operands:
                if op.kind == "in":
                    parts.append(f'in("{_escape(op.name or "")}") ' + self._expr(op.expr, indent))  # type: ignore[arg-type]
                elif op.kind == "inout":
                    parts.append(
                        f'inout("{_escape(op.name or "")}") {op.names[0]}: {self._format_type(op.ty)}'
                    )
                elif op.kind == "out":
                    parts.append(
                        f'out("{_escape(op.name or "")}") -> {op.names[0]}: {self._format_type(op.ty)}'
                    )
                elif op.kind == "const":
                    parts.append("const " + self._expr(op.expr, indent))  # type: ignore[arg-type]
                elif op.kind == "sym":
                    parts.append("sym " + ".".join(op.names))
                elif op.kind == "clobber":
                    parts.append(f'clobber("{_escape(op.name or "")}")')
                elif op.kind == "options":
                    parts.append("options(" + ", ".join(op.names) + ")")
            return "asm(" + ", ".join(parts) + ")"
        if isinstance(expr, ast.ClosureExpr):
            move = "move " if expr.is_move else ""
            params = ", ".join(
                p.name + (f": {self._format_type(p.ty)}" if p.ty is not None else "")
                for p in expr.params
            )
            if expr.params:
                head = f"{move}|{params}|"
            else:
                head = f"{move}||"
            body = self._expr(expr.body, indent)
            if isinstance(expr.body, ast.BlockExpr):
                return head + " " + body.lstrip()
            return head + " " + body
        return "/* expr */"

    def _if_expr(self, expr: ast.IfExpr, indent: int) -> str:
        pad = " " * indent
        cond = self._expr(expr.cond, indent)
        block_lines = self._format_block(expr.then_block, indent)
        lines = [f"if ({cond}) {{"] + block_lines[1:]
        if expr.else_expr is not None:
            if isinstance(expr.else_expr, ast.IfExpr):
                inner = self._if_expr(expr.else_expr, indent)
                lines[-1] += " else " + inner
            elif isinstance(expr.else_expr, ast.BlockExpr):
                else_lines = self._format_block(expr.else_expr.block, indent)
                lines[-1] += " else {"
                lines.extend(else_lines[1:])
            else:
                lines[-1] += " else " + self._expr(expr.else_expr, indent)
        return "\n".join(lines)

    def _match_expr(self, expr: ast.MatchExpr, indent: int) -> str:
        take = "take " if expr.take else ""
        lines = [f"match ({take}{self._expr(expr.scrutinee, indent)}) {{"]
        for arm in expr.arms:
            pat = self._pattern(arm.pattern)
            guard = f" if {self._expr(arm.guard, indent + 4)}" if arm.guard is not None else ""
            body = self._expr(arm.body, indent + 4)
            body_lines = body.split("\n")
            first = body_lines[0].lstrip() if body_lines[0].startswith(" ") else body_lines[0]
            lines.append(" " * (indent + 4) + f"{pat}{guard} => {first}")
            for bl in body_lines[1:]:
                lines.append(bl)
            lines[-1] += ","
        lines.append(" " * indent + "}")
        return "\n".join(lines)


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace("\0", "\\0")
    )


def _with_continuation(text: str, indent: int) -> list[str]:
    lines = text.split("\n")
    if len(lines) == 1:
        return lines
    out = [lines[0]]
    out.extend(" " * indent + line if not line.startswith(" " * indent) else line for line in lines[1:])
    return out


def format_program(program: ast.Program, source_text: str) -> str:
    return Formatter(source_text, list(program.comments)).format_program(program)
