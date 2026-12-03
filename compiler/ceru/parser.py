"""Hand-written recursive-descent and Pratt parser for Cerulean v0.1."""

from __future__ import annotations

import copy
from dataclasses import fields, is_dataclass

from . import ast
from .diag import DiagnosticSink, Edit, Fix
from .lexer import Comment, Lexer, Token, is_assign_op, tokenize
from .source import Source, Span

ASSIGN_OPS = {
    "=",
    "+=",
    "-=",
    "*=",
    "/=",
    "%=",
    "&=",
    "|=",
    "^=",
    "<<=",
    ">>=",
}

# Higher binds tighter. Level numbers mirror appendix A.
BINARY_PREC = {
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
POSTFIX_PREC = 16

BLOCK_LIKE = (ast.IfExpr, ast.MatchExpr, ast.UnsafeExpr, ast.BlockExpr)


class ParseError(Exception):
    pass


class Parser:
    def __init__(
        self,
        source: Source,
        tokens: list[Token],
        comments: list[Comment],
        sink: DiagnosticSink,
    ):
        self.source = source
        self.tokens = tokens
        self.comments = comments
        self.sink = sink
        self.i = 0

    # -- token helpers ------------------------------------------------
    def peek(self, offset: int = 0) -> Token:
        idx = min(self.i + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def prev(self) -> Token:
        return self.tokens[max(0, self.i - 1)]

    def at(self, kind: str, value: str | None = None) -> bool:
        tok = self.peek()
        if tok.kind != kind:
            return False
        return value is None or tok.value == value

    def at_op(self, value: str) -> bool:
        return self.at("op", value)

    def at_kw(self, value: str) -> bool:
        return self.at("kw", value)

    def at_ident(self, value: str | None = None) -> bool:
        return self.at("ident", value)

    def advance(self) -> Token:
        tok = self.peek()
        if self.i < len(self.tokens) - 1:
            self.i += 1
        return tok

    def eat_op(self, value: str) -> Token | None:
        if self.at_op(value):
            return self.advance()
        return None

    def eat_kw(self, value: str) -> Token | None:
        if self.at_kw(value):
            return self.advance()
        return None

    def eat_ident(self, value: str | None = None) -> Token | None:
        if self.at_ident(value):
            return self.advance()
        return None

    def span_from(self, start: Token, end: Token | None = None) -> Span:
        end = end or self.prev()
        return Span(self.source.path, start.start, max(start.start, end.end))

    def zero_span(self, at: int | None = None) -> Span:
        pos = at if at is not None else self.peek().start
        return Span(self.source.path, pos, pos)

    def error(
        self,
        code: str,
        message: str,
        tok: Token | None = None,
        *,
        start: int | None = None,
        end: int | None = None,
        **kw,
    ) -> None:
        if start is not None:
            span = Span(self.source.path, start, end if end is not None else start)
        else:
            tok = tok or self.peek()
            span = Span(self.source.path, tok.start, tok.end)
        self.sink.error(code, message, span, **kw)

    def expect_op(self, value: str, message: str | None = None) -> Token:
        if self.at_op(value):
            return self.advance()
        tok = self.peek()
        self.error(
            "E0003",
            message or f"expected `{value}`",
            tok,
            expected={"token": value},
            found={"token": tok.value or tok.kind},
            fixes=[
                Fix(
                    f"insert `{value}`",
                    0.95,
                    True,
                    (Edit(self.source.path, tok.start, tok.start, value),),
                )
            ],
        )
        return Token("op", value, tok.start, tok.start, tok.cstart, tok.cstart)

    def expect_kw(self, value: str) -> Token:
        if self.at_kw(value):
            return self.advance()
        tok = self.peek()
        self.error(
            "E0001",
            f"expected `{value}`",
            tok,
            expected={"keyword": value},
            found={"token": tok.value or tok.kind},
        )
        return Token("kw", value, tok.start, tok.start, tok.cstart, tok.cstart)

    def expect_ident(self, what: str = "identifier") -> Token:
        tok = self.peek()
        if tok.kind == "ident":
            return self.advance()
        if tok.kind == "kw":
            self.error(
                "E0007",
                f"reserved keyword `{tok.value}` cannot be used as {what}",
                tok,
                expected={"kind": "identifier"},
                found={"keyword": tok.value},
            )
            return self.advance()
        self.error("E0001", f"expected {what}", tok)
        return Token("ident", "", tok.start, tok.start, tok.cstart, tok.cstart)

    def require_semicolon(self) -> None:
        if self.at_op(";"):
            self.advance()
            return
        tok = self.peek()
        if tok.kind == "eof" or tok.kind == "op" and tok.value == "}":
            pos = self.prev().end
            self.error(
                "E0002",
                "missing semicolon",
                start=pos,
                end=pos,
                expected={"token": ";"},
                fixes=[
                    Fix(
                        "insert `;`",
                        0.98,
                        True,
                        (Edit(self.source.path, pos, pos, ";"),),
                    )
                ],
            )
            return
        self.error(
            "E0002",
            "missing semicolon",
            tok,
            expected={"token": ";"},
            found={"token": tok.value or tok.kind},
            fixes=[
                Fix(
                    "insert `;`",
                    0.95,
                    True,
                    (Edit(self.source.path, self.prev().end, self.prev().end, ";"),),
                )
            ],
        )

    def require_comma(self) -> bool:
        if self.at_op(","):
            self.advance()
            return True
        tok = self.peek()
        if tok.kind == "op" and tok.value in (")", "]", "}"):
            return True
        if tok.kind == "eof":
            self.error(
                "E0003",
                "missing comma",
                tok,
                expected={"token": ","},
                fixes=[
                    Fix(
                        "insert `,`",
                        0.9,
                        True,
                        (Edit(self.source.path, tok.start, tok.start, ","),),
                    )
                ],
            )
            return False
        self.error("E0003", "expected `,`", tok)
        return False

    def skip_to(self, values: set[str]) -> None:
        while self.peek().kind != "eof":
            tok = self.peek()
            if tok.kind == "op" and tok.value in values:
                return
            if tok.kind == "ident" and tok.value in values:
                return
            self.advance()

    # -- entry --------------------------------------------------------
    def parse_program(self, module_path: list[str] | None = None) -> ast.Program:
        start = self.peek()
        declared: list[str] = []
        module_span = self.zero_span()
        if self.at_kw("module"):
            self.advance()
            declared = self.parse_module_path()
            module_span = self.span_from(start)
            self.require_semicolon()
        elif module_path is not None:
            declared = list(module_path)
            self.error(
                "E0106",
                "missing module declaration",
                self.peek(),
                expected={"module": ".".join(module_path)},
                fixes=[
                    Fix(
                        "insert module declaration",
                        0.95,
                        True,
                        (
                            Edit(
                                self.source.path,
                                0,
                                0,
                                f"module {'.'.join(module_path)};\n\n",
                            ),
                        ),
                    )
                ],
            )
        else:
            declared = [self.source.path.rsplit("/", 1)[-1].rsplit(".", 1)[0]]
            self.error("E0001", "expected `module` declaration", self.peek())
        items: list[ast.Node] = []
        while self.peek().kind != "eof":
            before = self.i
            attrs = self.parse_attributes()
            pub = False
            if self.at_kw("pub"):
                self.advance()
                pub = True
            try:
                item = self.parse_item(attrs, pub)
                if item is not None:
                    items.append(item)
            except ParseError:
                self.error("E0001", "could not parse item", self.peek())
                self.skip_to({";", "}"})
                if self.at_op(";") or self.at_op("}"):
                    self.advance()
            if self.i == before:
                self.error("E0001", "unexpected token", self.peek())
                self.advance()
        end = self.peek()
        return ast.Program(
            Span(self.source.path, start.start, end.end),
            declared,
            items,
            self.source.path,
            self.tokens,
            self.comments,
        )

    def parse_expression_only(self) -> ast.Expr:
        expr = self.parse_expr()
        if self.peek().kind != "eof":
            self.error("E0001", "unexpected token after expression", self.peek())
        return expr

    # -- shared bits --------------------------------------------------
    def parse_module_path(self) -> list[str]:
        path = [self.expect_ident("module name").value]
        while self.at_op("."):
            self.advance()
            path.append(self.expect_ident("module name").value)
        return path

    def parse_attributes(self) -> list[ast.Attribute]:
        attrs: list[ast.Attribute] = []
        while self.at_op("@"):
            start = self.advance()
            name = self.expect_ident("attribute name").value
            args: list[ast.AttrArg] = []
            if self.at_op("("):
                self.advance()
                while not self.at_op(")") and self.peek().kind != "eof":
                    arg_start = self.peek()
                    tok = self.peek()
                    if tok.kind in ("str", "rawstr", "int", "float", "char"):
                        self.advance()
                        value: object = tok.value
                        if tok.kind == "int":
                            value = int(tok.value)
                        elif tok.kind == "float":
                            value = float(tok.value)
                        args.append(ast.AttrArg(None, value, self.span_from(arg_start)))
                    else:
                        aname = self.expect_ident("attribute argument").value
                        value = True
                        if self.at_op("="):
                            self.advance()
                            vt = self.peek()
                            if vt.kind == "str":
                                self.advance()
                                value = vt.value
                            elif vt.kind == "rawstr":
                                self.advance()
                                value = vt.value
                            elif vt.kind == "int":
                                self.advance()
                                value = int(vt.value)
                            elif vt.kind == "float":
                                self.advance()
                                value = float(vt.value)
                            elif vt.kind == "kw" and vt.value in ("true", "false"):
                                self.advance()
                                value = vt.value == "true"
                            elif vt.kind == "ident":
                                self.advance()
                                value = vt.value
                            else:
                                self.error("E0001", "expected attribute value", vt)
                                self.advance()
                        args.append(ast.AttrArg(aname, value, self.span_from(arg_start)))
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                self.expect_op(")")
            attrs.append(ast.Attribute(self.span_from(start), name, args))
        return attrs

    def parse_item(self, attrs: list[ast.Attribute], pub: bool) -> ast.Node | None:
        start = self.peek()
        if self.at_kw("import"):
            if attrs or pub:
                self.error("E0001", "imports cannot have attributes or visibility", start)
            self.advance()
            path = self.parse_module_path()
            self.require_semicolon()
            return ast.ImportDecl(self.span_from(start), path)
        if self.at_kw("fn") or self.at_kw("async") or self.at_kw("unsafe"):
            return self.parse_fn(attrs, pub, start)
        if self.at_kw("struct"):
            return self.parse_struct(attrs, pub, start)
        if self.at_kw("enum"):
            return self.parse_enum(attrs, pub, start)
        if self.at_kw("interface"):
            return self.parse_interface(attrs, pub, start)
        if self.at_kw("impl"):
            return self.parse_impl(attrs, pub, start)
        if self.at_kw("const"):
            return self.parse_const(attrs, pub, start)
        if self.at_kw("static"):
            return self.parse_static(attrs, pub, start)
        if self.at_kw("type"):
            return self.parse_type_alias(attrs, pub, start)
        if self.at_kw("foreign"):
            return self.parse_foreign(attrs, pub, start)
        if self.at_kw("test"):
            return self.parse_test(attrs, start)
        if self.at_kw("property"):
            return self.parse_property(attrs, start)
        self.error("E0001", "expected an item declaration", self.peek())
        raise ParseError()

    def parse_type_params(self) -> list[ast.TypeParam]:
        params: list[ast.TypeParam] = []
        if not self.at_op("["):
            return params
        start = self.advance()
        while not self.at_op("]") and self.peek().kind != "eof":
            pstart = self.peek()
            name = self.expect_ident("type parameter").value
            bounds: list[ast.TypeNode] = []
            if self.at_op(":"):
                self.advance()
                bounds.append(self.parse_type())
                while self.at_op("+"):
                    self.advance()
                    bounds.append(self.parse_type())
            params.append(ast.TypeParam(self.span_from(pstart), name, bounds))
            if self.at_op(","):
                self.advance()
                continue
            break
        self.expect_op("]")
        if not params:
            self.error("E0001", "empty type parameter list", start)
        return params

    def parse_params(self, allow_receiver: bool = True) -> list[ast.Param]:
        params: list[ast.Param] = []
        if not self.at_op("("):
            return params
        self.advance()
        while not self.at_op(")") and self.peek().kind != "eof":
            pstart = self.peek()
            mode: str | None = None
            if self.at_kw("inout") or self.at_kw("take"):
                mode = self.advance().value
            if allow_receiver and self.at_kw("self"):
                self.advance()
                params.append(
                    ast.Param(
                        self.span_from(pstart),
                        "self",
                        mode,
                        ast.TypePath(self.span_from(pstart), ["Self"]),
                    )
                )
            else:
                name = self.expect_ident("parameter name").value
                self.expect_op(":")
                if mode is None and (self.at_kw("inout") or self.at_kw("take")):
                    mode = self.advance().value
                ty = self.parse_type()
                params.append(ast.Param(self.span_from(pstart), name, mode, ty))
            if self.at_op(","):
                self.advance()
                continue
            break
        self.expect_op(")")
        return params

    def parse_contracts(self) -> list[ast.Contract]:
        contracts: list[ast.Contract] = []
        while self.at_kw("requires") or self.at_kw("ensures"):
            start = self.advance()
            kind = start.value
            expr = self.parse_expr(contract=True)
            contracts.append(ast.Contract(self.span_from(start), kind, expr))
        return contracts

    def parse_fn(
        self, attrs: list[ast.Attribute], pub: bool, start: Token, is_method: bool = False
    ) -> ast.FnDecl:
        is_async = False
        is_unsafe = False
        if self.at_kw("async"):
            self.advance()
            is_async = True
        if self.at_kw("unsafe"):
            self.advance()
            is_unsafe = True
        self.expect_kw("fn")
        name = self.expect_ident("function name").value
        type_params = self.parse_type_params()
        params = self.parse_params()
        ret = self.parse_optional_return_type()
        contracts = self.parse_contracts()
        if self.at_op(";"):
            self.advance()
            self.error("E0001", "function declaration requires a body", self.prev())
            body = ast.Block(self.zero_span(), [], None)
        else:
            body = self.parse_block()
        return ast.FnDecl(
            self.span_from(start),
            attrs,
            pub,
            is_async,
            is_unsafe,
            name,
            type_params,
            params,
            ret,
            contracts,
            body,
            is_method,
        )

    def parse_optional_return_type(self) -> ast.TypeNode:
        if self.at_op("->"):
            self.advance()
            return self.parse_type()
        tok = self.peek()
        return ast.TupleTypeNode(Span(self.source.path, tok.start, tok.start), [])

    def parse_fn_sig(self, start: Token) -> ast.FnSig:
        self.expect_kw("fn")
        name = self.expect_ident("function name").value
        type_params = self.parse_type_params()
        params = self.parse_params()
        ret = self.parse_optional_return_type()
        contracts = self.parse_contracts()
        self.require_semicolon()
        return ast.FnSig(self.span_from(start), name, type_params, params, ret, contracts)

    def parse_struct(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.StructDecl:
        self.expect_kw("struct")
        name = self.expect_ident("struct name").value
        type_params = self.parse_type_params()
        self.expect_op("{")
        fields: list[ast.StructField] = []
        invariant: ast.Expr | None = None
        while not self.at_op("}") and self.peek().kind != "eof":
            if self.at_kw("invariant"):
                self.advance()
                invariant = self.parse_expr()
                self.require_comma()
                continue
            fpub = False
            if self.at_kw("pub"):
                self.advance()
                fpub = True
            fstart = self.peek()
            fname = self.expect_ident("field name").value
            self.expect_op(":")
            fty = self.parse_type()
            self.require_comma()
            fields.append(ast.StructField(self.span_from(fstart), fpub, fname, fty))
        self.expect_op("}")
        return ast.StructDecl(
            self.span_from(start), attrs, pub, name, type_params, fields, invariant
        )

    def parse_enum(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.EnumDecl:
        self.expect_kw("enum")
        name = self.expect_ident("enum name").value
        type_params = self.parse_type_params()
        self.expect_op("{")
        variants: list[ast.EnumVariant] = []
        while not self.at_op("}") and self.peek().kind != "eof":
            vstart = self.peek()
            vname = self.expect_ident("variant name").value
            named: list[ast.StructField] | None = None
            positional: list[ast.TypeNode] | None = None
            if self.at_op("{"):
                self.advance()
                named = []
                while not self.at_op("}") and self.peek().kind != "eof":
                    fpub = False
                    if self.at_kw("pub"):
                        self.advance()
                        fpub = True
                    fstart = self.peek()
                    fname = self.expect_ident("variant field name").value
                    self.expect_op(":")
                    fty = self.parse_type()
                    self.require_comma()
                    named.append(ast.StructField(self.span_from(fstart), fpub, fname, fty))
                self.expect_op("}")
            elif self.at_op("("):
                self.advance()
                positional = []
                while not self.at_op(")") and self.peek().kind != "eof":
                    positional.append(self.parse_type())
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                self.expect_op(")")
            self.require_comma()
            variants.append(
                ast.EnumVariant(self.span_from(vstart), vname, named, positional)
            )
        self.expect_op("}")
        return ast.EnumDecl(
            self.span_from(start), attrs, pub, name, type_params, variants
        )

    def parse_interface(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.InterfaceDecl:
        self.expect_kw("interface")
        name = self.expect_ident("interface name").value
        type_params = self.parse_type_params()
        self.expect_op("{")
        methods: list[ast.FnSig] = []
        while not self.at_op("}") and self.peek().kind != "eof":
            mstart = self.peek()
            if not self.at_kw("fn"):
                self.error("E0001", "expected an interface method signature", mstart)
                self.advance()
                continue
            methods.append(self.parse_fn_sig(mstart))
        self.expect_op("}")
        return ast.InterfaceDecl(
            self.span_from(start), attrs, pub, name, type_params, methods
        )

    def parse_impl(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.ImplDecl:
        self.expect_kw("impl")
        first = self.parse_type()
        interface: ast.TypeNode | None = None
        target = first
        if self.at_kw("for"):
            self.advance()
            target = self.parse_type()
            interface = first
        self.expect_op("{")
        methods: list[ast.FnDecl] = []
        while not self.at_op("}") and self.peek().kind != "eof":
            mstart = self.peek()
            mpub = False
            if self.at_kw("pub"):
                self.advance()
                mpub = True
            if not self.at_kw("fn"):
                self.error("E0001", "expected a method declaration", mstart)
                self.advance()
                continue
            methods.append(self.parse_fn([], mpub, mstart, is_method=True))
        self.expect_op("}")
        return ast.ImplDecl(
            self.span_from(start), attrs, pub, target, interface, methods
        )

    def parse_const(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.ConstDecl:
        self.expect_kw("const")
        name = self.expect_ident("constant name").value
        self.expect_op(":")
        ty = self.parse_type()
        self.expect_op("=")
        value = self.parse_expr()
        self.require_semicolon()
        return ast.ConstDecl(self.span_from(start), attrs, pub, name, ty, value)

    def parse_static(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.StaticDecl:
        self.expect_kw("static")
        mutable = False
        if self.at_ident("mut"):
            self.advance()
            mutable = True
        name = self.expect_ident("static name").value
        self.expect_op(":")
        ty = self.parse_type()
        self.expect_op("=")
        value = self.parse_expr()
        self.require_semicolon()
        return ast.StaticDecl(self.span_from(start), attrs, pub, mutable, name, ty, value)

    def parse_type_alias(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.TypeAlias:
        self.expect_kw("type")
        name = self.expect_ident("type alias name").value
        self.expect_op("=")
        ty = self.parse_type()
        self.require_semicolon()
        return ast.TypeAlias(self.span_from(start), attrs, pub, name, ty)

    def parse_foreign(
        self, attrs: list[ast.Attribute], pub: bool, start: Token
    ) -> ast.ForeignDecl:
        self.expect_kw("foreign")
        abi_tok = self.peek()
        if abi_tok.kind not in ("str", "rawstr"):
            self.error("E0001", "expected a foreign ABI string", abi_tok)
            abi = ""
        else:
            self.advance()
            abi = abi_tok.value
        name = self.expect_ident("foreign module name").value
        self.expect_op("{")
        items: list[object] = []
        while not self.at_op("}") and self.peek().kind != "eof":
            istart = self.peek()
            if self.at_ident("include"):
                self.advance()
                pt = self.peek()
                if pt.kind in ("str", "rawstr"):
                    self.advance()
                    self.require_semicolon()
                    items.append(ast.ForeignInclude(self.span_from(istart), pt.value))
                else:
                    self.error("E0001", "expected include path string", pt)
                    self.advance()
                continue
            if self.at_ident("link"):
                self.advance()
                pt = self.peek()
                if pt.kind in ("str", "rawstr"):
                    self.advance()
                    self.require_semicolon()
                    items.append(ast.ForeignLink(self.span_from(istart), pt.value))
                else:
                    self.error("E0001", "expected link library string", pt)
                    self.advance()
                continue
            if self.at_kw("pub") or self.at_kw("fn"):
                fpub = False
                if self.at_kw("pub"):
                    self.advance()
                    fpub = True
                if self.at_kw("fn"):
                    sig = self.parse_fn_sig(istart)
                    items.append(ast.ForeignFn(self.span_from(istart), fpub, sig))
                else:
                    self.error("E0001", "expected foreign function declaration", self.peek())
                continue
            if self.at_ident("code"):
                self.advance()
                lang_tok = self.peek()
                if lang_tok.kind != "lang":
                    self.error("E0005", "expected language tag after `code`", lang_tok)
                    self.skip_to({"}", "end"})
                    continue
                self.advance()
                raw = self.peek()
                body = ""
                body_span = self.zero_span()
                if raw.kind == "rawcode":
                    self.advance()
                    body = raw.value
                    body_span = Span(self.source.path, raw.start, raw.end)
                else:
                    self.error("E0005", "missing raw foreign code body", raw)
                if self.at_ident("end"):
                    self.advance()
                    end_lang = self.peek()
                    if end_lang.kind == "lang":
                        self.advance()
                        if end_lang.value != lang_tok.value:
                            self.error(
                                "E0005",
                                f"expected `end {lang_tok.value}`",
                                end_lang,
                                expected={"end": lang_tok.value},
                                found={"end": end_lang.value},
                            )
                    else:
                        self.error("E0005", "expected language tag after `end`", end_lang)
                else:
                    self.error("E0005", f"missing `end {lang_tok.value}`", raw)
                items.append(
                    ast.CodeBlock(
                        self.span_from(istart), lang_tok.value, body, body_span
                    )
                )
                continue
            self.error("E0001", "expected a foreign block item", istart)
            self.advance()
        self.expect_op("}")
        return ast.ForeignDecl(self.span_from(start), attrs, pub, abi, name, items)

    def parse_test(self, attrs: list[ast.Attribute], start: Token) -> ast.TestDecl:
        self.expect_kw("test")
        name_tok = self.peek()
        name = name_tok.value if name_tok.kind in ("str", "rawstr") else ""
        if name_tok.kind in ("str", "rawstr"):
            self.advance()
        else:
            self.error("E0001", "test name must be a string", name_tok)
        body = self.parse_block()
        return ast.TestDecl(self.span_from(start), attrs, name, body)

    def parse_property(
        self, attrs: list[ast.Attribute], start: Token
    ) -> ast.PropertyDecl:
        self.expect_kw("property")
        name_tok = self.peek()
        name = name_tok.value if name_tok.kind in ("str", "rawstr") else ""
        if name_tok.kind in ("str", "rawstr"):
            self.advance()
        else:
            self.error("E0001", "property name must be a string", name_tok)
        if self.at_kw("forall"):
            self.advance()
        else:
            self.error("E0001", "expected `forall`", self.peek())
        params = self.parse_params(allow_receiver=False)
        body = self.parse_block()
        return ast.PropertyDecl(self.span_from(start), attrs, name, params, body)

    # -- types --------------------------------------------------------
    def parse_type(self) -> ast.TypeNode:
        start = self.peek()
        node: ast.TypeNode
        if self.at_op("("):
            self.advance()
            if self.at_op(")"):
                end = self.advance()
                node = ast.TupleTypeNode(self.span_from(start, end), [])
            else:
                first = self.parse_type()
                if self.at_op(","):
                    elems = [first]
                    while self.at_op(","):
                        self.advance()
                        if self.at_op(")"):
                            break
                        elems.append(self.parse_type())
                    end = self.expect_op(")")
                    node = ast.TupleTypeNode(self.span_from(start, end), elems)
                else:
                    self.expect_op(")")
                    node = first
        elif self.at_op("["):
            self.advance()
            elem = self.parse_type()
            size: int | None = None
            if self.at_op(";"):
                self.advance()
                it = self.peek()
                if it.kind == "int":
                    self.advance()
                    size = int(it.value)
                else:
                    self.error("E0001", "expected array length", it)
            end = self.expect_op("]")
            node = ast.ArrayTypeNode(self.span_from(start, end), elem, size)
        elif self.at_kw("fn") or (self.at_kw("extern") and self.peek(1).kind in ("str", "rawstr")):
            extern_abi: str | None = None
            if self.at_kw("extern"):
                self.advance()
                abi = self.peek()
                if abi.kind in ("str", "rawstr"):
                    self.advance()
                    extern_abi = abi.value
                else:
                    self.error("E0001", "expected ABI string", abi)
            self.expect_kw("fn")
            self.expect_op("(")
            params: list[ast.TypeNode] = []
            while not self.at_op(")") and self.peek().kind != "eof":
                params.append(self.parse_type())
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op(")")
            self.expect_op("->")
            ret = self.parse_type()
            node = ast.FnTypeNode(self.span_from(start), params, ret, extern_abi)
        elif self.at_kw("dyn"):
            self.advance()
            path, args = self.parse_type_path()
            node = ast.DynTypeNode(self.span_from(start), path, args)
        elif self.at_kw("unknown"):
            self.advance()
            node = ast.TypePath(self.span_from(start), ["unknown"], [])
        elif self.at_op("*"):
            self.advance()
            mutable = False
            if self.at_kw("const") or self.at_ident("const") or self.at_ident("mut"):
                mutable = self.advance().value == "mut"
            inner = self.parse_type()
            node = ast.PtrTypeNode(self.span_from(start), mutable, inner)
        else:
            path = self.parse_type_path()
            node = ast.TypePath(self.span_from(start), path[0], path[1])
        if self.at_op("?"):
            q = self.advance()
            node = ast.OptionalType(self.span_from(start, q), node)
            if self.at_op("?"):
                q2 = self.advance()
                self.error(
                    "E0216",
                    "a type may have at most one optional suffix",
                    q2,
                    fixes=[
                        Fix(
                            "remove the extra `?`",
                            0.99,
                            True,
                            (Edit(self.source.path, q2.start, q2.end, ""),),
                        )
                    ],
                )
                node = ast.OptionalType(self.span_from(start, q2), node)
        return node

    def parse_type_path(self) -> tuple[list[str], list[ast.TypeNode]]:
        path = [self.expect_ident("type name").value]
        while self.at_op("."):
            self.advance()
            path.append(self.expect_ident("type name").value)
        args: list[ast.TypeNode] = []
        if self.at_op("["):
            self.advance()
            while not self.at_op("]") and self.peek().kind != "eof":
                args.append(self.parse_type())
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op("]")
        return path, args

    # -- statements ---------------------------------------------------
    def parse_block(self) -> ast.Block:
        start = self.peek()
        if not self.at_op("{"):
            self.error("E0003", "expected `{`", self.peek())
            return ast.Block(self.zero_span(), [], None)
        self.advance()
        statements: list[ast.Stmt] = []
        tail: ast.Expr | None = None
        while not self.at_op("}") and self.peek().kind != "eof":
            if self.at_kw("let"):
                statements.append(self.parse_let())
                continue
            if self.at_kw("var"):
                statements.append(self.parse_var())
                continue
            if self.at_kw("while"):
                statements.append(self.parse_while())
                continue
            if self.at_kw("for"):
                statements.append(self.parse_for())
                continue
            if self.at_kw("loop"):
                statements.append(self.parse_loop())
                continue
            if self.at_kw("return"):
                statements.append(self.parse_return())
                continue
            if self.at_kw("break"):
                st = self.advance()
                self.require_semicolon()
                statements.append(ast.BreakStmt(self.span_from(st)))
                continue
            if self.at_kw("continue"):
                st = self.advance()
                self.require_semicolon()
                statements.append(ast.ContinueStmt(self.span_from(st)))
                continue
            if self.at_ident("assume") and not (
                self.peek(1).kind == "op" and self.peek(1).value == "("
            ):
                st = self.advance()
                cond = self.parse_expr()
                self.require_semicolon()
                statements.append(ast.AssumeStmt(self.span_from(st), cond))
                continue
            expr = self.parse_expr()
            if self.at_op(";") or any(self.at("op", op) for op in ASSIGN_OPS):
                if self.at_op(";") is False:
                    op = self.advance().value
                    value = self.parse_expr()
                    statements.append(
                        ast.AssignStmt(self.span_from(expr.span and self._tok_at(expr.span.start) or self.peek()), expr, op, value)
                    )
                    self.require_semicolon()
                    continue
                self.advance()
                statements.append(ast.ExprStmt(self.span_from(self._tok_at(expr.span.start)), expr))
                continue
            if self.at_op("}"):
                tail = expr
                break
            if isinstance(expr, BLOCK_LIKE):
                statements.append(ast.ExprStmt(self.span_from(self._tok_at(expr.span.start)), expr))
                if self.at_op(";"):
                    semi = self.advance()
                    self.error(
                        "E0002",
                        "block-like statement must not have a trailing semicolon",
                        semi,
                        fixes=[
                            Fix(
                                "remove `;`",
                                0.95,
                                True,
                                (Edit(self.source.path, semi.start, semi.end, ""),),
                            )
                        ],
                    )
                continue
            self.error(
                "E0002",
                "missing semicolon",
                self.peek(),
                expected={"token": ";"},
                fixes=[
                    Fix(
                        "insert `;`",
                        0.95,
                        True,
                        (Edit(self.source.path, self.prev().end, self.prev().end, ";"),),
                    )
                ],
            )
            statements.append(ast.ExprStmt(self.span_from(self._tok_at(expr.span.start)), expr))
            # Recover conservatively: do not consume a token the next loop can use.
            if not self.at_op("}") and self.peek().kind != "eof":
                if self.at_op(";"):
                    self.advance()
        end = self.expect_op("}")
        return ast.Block(self.span_from(start, end), statements, tail)

    def _tok_at(self, byte_start: int) -> Token:
        for tok in self.tokens:
            if tok.start == byte_start:
                return tok
        return self.peek()

    def parse_let(self) -> ast.LetStmt:
        start = self.advance()
        pattern = self.parse_pattern()
        ty = None
        init = None
        if self.at_op(":"):
            self.advance()
            ty = self.parse_type()
        if self.at_op("="):
            self.advance()
            init = self.parse_expr()
        self.require_semicolon()
        return ast.LetStmt(self.span_from(start), pattern, ty, init)

    def parse_var(self) -> ast.VarStmt:
        start = self.advance()
        name = self.expect_ident("variable name").value
        ty = None
        init = None
        if self.at_op(":"):
            self.advance()
            ty = self.parse_type()
        if self.at_op("="):
            self.advance()
            init = self.parse_expr()
        self.require_semicolon()
        return ast.VarStmt(self.span_from(start), name, ty, init)

    def parse_while(self) -> ast.WhileStmt:
        start = self.advance()
        self.expect_op("(")
        cond = self.parse_expr()
        self.expect_op(")")
        body = self.parse_block()
        return ast.WhileStmt(self.span_from(start), cond, body)

    def parse_for(self) -> ast.ForStmt:
        start = self.advance()
        self.expect_op("(")
        pattern = self.parse_pattern()
        if not self.at_kw("in"):
            self.error("E0001", "expected `in`", self.peek())
        else:
            self.advance()
        mode: str | None = None
        if self.at_kw("inout") or self.at_kw("take"):
            mode = self.advance().value
        iterable = self.parse_expr()
        self.expect_op(")")
        body = self.parse_block()
        return ast.ForStmt(self.span_from(start), pattern, mode, iterable, body)

    def parse_loop(self) -> ast.LoopStmt:
        start = self.advance()
        body = self.parse_block()
        return ast.LoopStmt(self.span_from(start), body)

    def parse_return(self) -> ast.ReturnStmt:
        start = self.advance()
        value = None
        if not self.at_op(";"):
            value = self.parse_expr()
        self.require_semicolon()
        return ast.ReturnStmt(self.span_from(start), value)

    # -- patterns -----------------------------------------------------
    def parse_pattern(self) -> ast.Pattern:
        start = self.peek()
        if self.at_ident("_"):
            self.advance()
            return ast.WildcardPattern(self.span_from(start))
        if self.at_op("("):
            self.advance()
            elems: list[ast.Pattern] = []
            while not self.at_op(")") and self.peek().kind != "eof":
                elems.append(self.parse_pattern())
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op(")")
            return ast.TuplePattern(self.span_from(start), elems)
        if self.peek().kind in ("int", "float", "str", "rawstr", "char", "fstr"):
            expr = self.parse_primary()
            if self.at_op("..") or self.at_op("..="):
                inclusive = self.advance().value == "..="
                end = self.parse_primary()
                return ast.RangePattern(self.span_from(start), expr, end, inclusive)
            return ast.LiteralPattern(self.span_from(start), expr)
        if self.at_op("-") and self.peek(1).kind in ("int", "float"):
            self.advance()
            lit = self.parse_primary()
            expr = ast.UnaryExpr(self.span_from(start), "-", lit)
            return ast.LiteralPattern(self.span_from(start), expr)
        if self.at_kw("true") or self.at_kw("false"):
            expr = self.parse_primary()
            return ast.LiteralPattern(self.span_from(start), expr)
        path = [self.expect_ident("pattern").value]
        while self.at_op("."):
            self.advance()
            path.append(self.expect_ident("pattern path").value)
        fields: list[ast.FieldPattern] | None = None
        positional: list[ast.Pattern] | None = None
        if self.at_op("{"):
            self.advance()
            fields = []
            while not self.at_op("}") and self.peek().kind != "eof":
                fstart = self.peek()
                fname = self.expect_ident("field pattern").value
                pat = None
                if self.at_op(":"):
                    self.advance()
                    pat = self.parse_pattern()
                fields.append(ast.FieldPattern(self.span_from(fstart), fname, pat))
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op("}")
        elif self.at_op("("):
            self.advance()
            positional = []
            while not self.at_op(")") and self.peek().kind != "eof":
                positional.append(self.parse_pattern())
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op(")")
        return ast.PathPattern(self.span_from(start), path, fields, positional)

    # -- expressions --------------------------------------------------
    def parse_expr(self, contract: bool = False, min_prec: int = 0) -> ast.Expr:
        left = self.parse_prefix(contract)
        while True:
            tok = self.peek()
            op: str | None = None
            if tok.kind == "kw" and tok.value == "as":
                prec = CAST_PREC
                if prec < min_prec:
                    break
                self.advance()
                kind = "as"
                if self.at_op("?"):
                    self.advance()
                    kind = "as?"
                elif self.at_op("!"):
                    self.advance()
                    kind = "as!"
                ty = self.parse_type()
                left = ast.CastExpr(self.span_from(self._tok_at(left.span.start)), kind, left, ty)
                continue
            if tok.kind == "kw" and tok.value == "is":
                prec = BINARY_PREC["is"]
                if prec < min_prec:
                    break
                self.advance()
                ty = self.parse_type()
                left = ast.IsExpr(self.span_from(self._tok_at(left.span.start), self.prev()), left, ty)
                continue
            if contract and tok.kind == "ident" and tok.value == "implies":
                prec = 0
                if prec < min_prec:
                    break
                self.advance()
                right = self.parse_expr(contract, prec)
                left = ast.BinaryExpr(self.span_from(self._tok_at(left.span.start)), "implies", left, right)
                continue
            if tok.kind == "op" and tok.value in BINARY_PREC:
                op = tok.value
                prec = BINARY_PREC[op]
            if op is None or prec < min_prec:
                break
            self.advance()
            if op in ("..", "..="):
                right = self.parse_expr(contract, prec + 1)
                left = ast.RangeExpr(
                    self.span_from(self._tok_at(left.span.start)),
                    left,
                    right,
                    op == "..=",
                )
                continue
            next_min = prec + (0 if op in RIGHT_ASSOC else 1)
            right = self.parse_expr(contract, next_min)
            left = ast.BinaryExpr(
                self.span_from(self._tok_at(left.span.start)), op, left, right
            )
        return left

    def parse_prefix(self, contract: bool = False) -> ast.Expr:
        tok = self.peek()
        if tok.kind == "op" and tok.value in ("!", "-", "&"):
            start = self.advance()
            operand = self.parse_prefix(contract)
            return ast.UnaryExpr(self.span_from(start), tok.value, operand)
        if tok.kind == "kw" and tok.value in ("try", "await"):
            start = self.advance()
            operand = self.parse_prefix(contract)
            return ast.UnaryExpr(self.span_from(start), tok.value, operand)
        return self.parse_postfix(contract)

    def parse_postfix(self, contract: bool = False) -> ast.Expr:
        expr = self.parse_primary(contract)
        while True:
            tok = self.peek()
            if self.at_op("("):
                self.advance()
                args: list[ast.CallArg] = []
                while not self.at_op(")") and self.peek().kind != "eof":
                    astart = self.peek()
                    mode = None
                    if self.at_kw("inout") or self.at_kw("take"):
                        mode = self.advance().value
                    arg = self.parse_expr(contract)
                    args.append(ast.CallArg(self.span_from(astart), mode, arg))
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                end = self.expect_op(")")
                expr = ast.CallExpr(self.span_from(self._tok_at(expr.span.start), end), expr, args)
                continue
            if self.at_op("["):
                self.advance()
                index = self.parse_expr(contract)
                end = self.expect_op("]")
                expr = ast.IndexExpr(self.span_from(self._tok_at(expr.span.start), end), expr, index)
                continue
            if self.at_op("."):
                self.advance()
                name_tok = self.expect_ident("field or method name")
                if isinstance(expr, ast.PathExpr):
                    expr = ast.PathExpr(
                        self.span_from(self._tok_at(expr.span.start), name_tok),
                        expr.path + [name_tok.value],
                    )
                else:
                    expr = ast.FieldExpr(
                        self.span_from(self._tok_at(expr.span.start), name_tok),
                        expr,
                        name_tok.value,
                        False,
                    )
                continue
            if self.at_op("?."):
                self.advance()
                name_tok = self.expect_ident("field or method name")
                expr = ast.FieldExpr(
                    self.span_from(self._tok_at(expr.span.start), name_tok),
                    expr,
                    name_tok.value,
                    True,
                )
                continue
            if self.at_op("{") and not contract:
                self.advance()
                fields: list[ast.FieldInit] = []
                while not self.at_op("}") and self.peek().kind != "eof":
                    fstart = self.peek()
                    name = self.expect_ident("field name").value
                    self.expect_op(":")
                    value = self.parse_expr()
                    fields.append(ast.FieldInit(self.span_from(fstart), name, value))
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                end = self.expect_op("}")
                expr = ast.StructInitExpr(
                    self.span_from(self._tok_at(expr.span.start), end), expr, fields
                )
                continue
            break
        return expr

    def parse_primary(self, contract: bool = False) -> ast.Expr:
        tok = self.peek()
        if tok.kind == "int":
            self.advance()
            suffix = getattr(tok, "extra_suffix", "")
            return ast.IntLit(self.span_from(tok), int(tok.value), suffix, tok.lexeme or tok.value)
        if tok.kind == "float":
            self.advance()
            suffix = getattr(tok, "extra_suffix", "")
            return ast.FloatLit(self.span_from(tok), float(tok.value), suffix, tok.lexeme or tok.value)
        if tok.kind in ("str", "rawstr"):
            self.advance()
            return ast.StringLit(self.span_from(tok), tok.value, tok.lexeme, tok.kind)
        if tok.kind == "bytestr":
            self.advance()
            return ast.StringLit(self.span_from(tok), tok.value, tok.lexeme, "bytestr")
        if tok.kind == "char":
            self.advance()
            return ast.StringLit(self.span_from(tok), tok.value, tok.lexeme, "char")
        if tok.kind == "fstr":
            self.advance()
            return self.parse_fstring(tok)
        if tok.kind == "kw" and tok.value in ("true", "false"):
            self.advance()
            return ast.BoolLit(self.span_from(tok), tok.value == "true")
        if tok.kind == "kw" and tok.value == "self":
            self.advance()
            return ast.SelfExpr(self.span_from(tok))
        if tok.kind == "kw" and tok.value == "if":
            return self.parse_if(contract)
        if tok.kind == "kw" and tok.value == "match":
            return self.parse_match(contract)
        if tok.kind == "kw" and tok.value == "unsafe":
            return self.parse_unsafe(contract)
        if tok.kind == "kw" and tok.value == "asm":
            return self.parse_asm()
        if tok.kind == "op" and tok.value == "{":
            block = self.parse_block()
            return ast.BlockExpr(block.span, block)
        if tok.kind == "op" and tok.value in ("||", "|"):
            return self.parse_closure(False)
        if tok.kind == "kw" and tok.value == "move":
            self.advance()
            return self.parse_closure(True)
        if tok.kind == "op" and tok.value == "(":
            start = self.advance()
            if self.at_op(")"):
                end = self.advance()
                return ast.UnitLit(self.span_from(start, end))
            first = self.parse_expr(contract)
            if self.at_op(","):
                elems = [first]
                while self.at_op(","):
                    self.advance()
                    if self.at_op(")"):
                        break
                    elems.append(self.parse_expr(contract))
                end = self.expect_op(")")
                return ast.TupleLit(self.span_from(start, end), elems)
            end = self.expect_op(")")
            return ast.ParenExpr(self.span_from(start, end), first)
        if tok.kind == "op" and tok.value == "[":
            start = self.advance()
            items: list[ast.Expr] = []
            while not self.at_op("]") and self.peek().kind != "eof":
                items.append(self.parse_expr(contract))
                if self.at_op(","):
                    self.advance()
                    continue
                break
            end = self.expect_op("]")
            return ast.ArrayLit(self.span_from(start, end), items)
        if tok.kind == "ident":
            self.advance()
            return ast.PathExpr(self.span_from(tok), [tok.value])
        if tok.kind == "kw" and tok.value == "unknown":
            self.advance()
            return ast.PathExpr(self.span_from(tok), [tok.value])
        if tok.kind == "kw" and tok.value == "Never":
            self.advance()
            return ast.PathExpr(self.span_from(tok), ["Never"])
        self.error("E0001", f"expected an expression, found `{tok.value or tok.kind}`", tok)
        self.advance()
        return ast.PathExpr(self.span_from(tok), ["<error>"])

    def parse_if(self, contract: bool) -> ast.Expr:
        start = self.advance()
        if not self.at_op("("):
            self.error("E0003", "`if` condition must be parenthesized", self.peek())
        else:
            self.advance()
        cond = self.parse_expr(contract)
        self.expect_op(")")
        then_block = self.parse_block()
        else_expr = None
        if self.at_kw("else"):
            self.advance()
            if self.at_kw("if"):
                else_expr = self.parse_if(contract)
            else:
                block = self.parse_block()
                else_expr = ast.BlockExpr(block.span, block)
        return ast.IfExpr(self.span_from(start), cond, then_block, else_expr)

    def parse_match(self, contract: bool) -> ast.Expr:
        start = self.advance()
        self.expect_op("(")
        take = False
        if self.at_kw("take"):
            self.advance()
            take = True
        scrutinee = self.parse_expr(contract)
        self.expect_op(")")
        self.expect_op("{")
        arms: list[ast.MatchArm] = []
        while not self.at_op("}") and self.peek().kind != "eof":
            astart = self.peek()
            pattern = self.parse_pattern()
            guard = None
            if self.at_kw("if"):
                self.advance()
                guard = self.parse_expr(contract)
            self.expect_op("=>")
            body = self.parse_expr(contract)
            arms.append(ast.MatchArm(self.span_from(astart), pattern, guard, body))
            if self.at_op(","):
                self.advance()
                continue
            if self.at_op("}"):
                break
            self.error(
                "E0003",
                "match arm requires a trailing comma",
                self.peek(),
                fixes=[
                    Fix(
                        "insert `,`",
                        0.95,
                        True,
                        (Edit(self.source.path, self.prev().end, self.prev().end, ","),),
                    )
                ],
            )
            break
        self.expect_op("}")
        return ast.MatchExpr(self.span_from(start), scrutinee, take, arms)

    def parse_unsafe(self, contract: bool) -> ast.Expr:
        start = self.advance()
        reason = ""
        rt = self.peek()
        if rt.kind in ("str", "rawstr"):
            self.advance()
            reason = rt.value
            if not reason:
                self.error(
                    "E0602",
                    "unsafe reason must be non-empty",
                    rt,
                    fixes=[
                        Fix(
                            "provide a reason",
                            0.9,
                            True,
                            (Edit(self.source.path, rt.start, rt.end, '"reason required"'),),
                        )
                    ],
                )
        else:
            self.error("E0602", "unsafe block requires a reason string", rt)
        block = self.parse_block()
        return ast.UnsafeExpr(self.span_from(start), reason, block)

    def parse_asm(self) -> ast.Expr:
        start = self.advance()
        self.expect_op("(")
        template = ""
        tt = self.peek()
        if tt.kind in ("str", "rawstr"):
            self.advance()
            template = tt.value
        else:
            self.error("E0001", "asm template must be a string", tt)
        operands: list[ast.AsmOperand] = []
        while self.at_op(","):
            self.advance()
            if self.at_op(")"):
                break
            opstart = self.peek()
            name_tok = self.peek()
            name = name_tok.value if name_tok.kind == "ident" else ""
            if name in ("in", "out", "inout", "clobber", "options"):
                self.advance()
                self.expect_op("(")
                if name == "options":
                    names: list[str] = []
                    while not self.at_op(")") and self.peek().kind != "eof":
                        names.append(self.expect_ident("asm option").value)
                        if self.at_op(","):
                            self.advance()
                            continue
                        break
                    self.expect_op(")")
                    operands.append(ast.AsmOperand(self.span_from(opstart), "options", names=names))
                    continue
                ct = self.peek()
                constraint = ct.value if ct.kind in ("str", "rawstr") else ""
                if ct.kind in ("str", "rawstr"):
                    self.advance()
                else:
                    self.error("E0001", "expected asm constraint string", ct)
                self.expect_op(")")
                if name == "clobber":
                    operands.append(
                        ast.AsmOperand(self.span_from(opstart), "clobber", name=constraint)
                    )
                    continue
                if name == "in":
                    value = self.parse_expr()
                    operands.append(
                        ast.AsmOperand(
                            self.span_from(opstart), "in", name=constraint, expr=value
                        )
                    )
                elif name == "out":
                    self.expect_op("->")
                    ident = self.expect_ident("asm output binding").value
                    self.expect_op(":")
                    ty = self.parse_type()
                    operands.append(
                        ast.AsmOperand(
                            self.span_from(opstart),
                            "out",
                            name=constraint,
                            names=[ident],
                            ty=ty,
                        )
                    )
                else:  # inout
                    ident = self.expect_ident("asm inout binding").value
                    self.expect_op(":")
                    ty = self.parse_type()
                    operands.append(
                        ast.AsmOperand(
                            self.span_from(opstart),
                            "inout",
                            name=constraint,
                            names=[ident],
                            ty=ty,
                        )
                    )
            elif name == "const":
                self.advance()
                value = self.parse_expr()
                operands.append(ast.AsmOperand(self.span_from(opstart), "const", expr=value))
            elif name == "sym":
                self.advance()
                path = [self.expect_ident("asm symbol").value]
                while self.at_op("."):
                    self.advance()
                    path.append(self.expect_ident("asm symbol").value)
                operands.append(ast.AsmOperand(self.span_from(opstart), "sym", names=path))
            else:
                self.error("E0001", "expected asm operand", opstart)
                self.advance()
        self.expect_op(")")
        return ast.AsmExpr(self.span_from(start), template, operands)

    def parse_closure(self, is_move: bool) -> ast.Expr:
        start = self.tokens[max(0, self.i - 1)] if is_move else self.peek()
        params: list[ast.ClosureParam] = []
        if self.at_op("||"):
            self.advance()
        elif self.at_op("|"):
            self.advance()
            while not self.at_op("|") and self.peek().kind != "eof":
                pstart = self.peek()
                pname = self.expect_ident("closure parameter").value
                pty = None
                if self.at_op(":"):
                    self.advance()
                    pty = self.parse_type()
                params.append(ast.ClosureParam(self.span_from(pstart), pname, pty))
                if self.at_op(","):
                    self.advance()
                    continue
                break
            self.expect_op("|")
        else:
            self.error("E0001", "expected closure parameters", self.peek())
        if self.at_op("{"):
            block = self.parse_block()
            body: ast.Expr = ast.BlockExpr(block.span, block)
        else:
            body = self.parse_expr()
        return ast.ClosureExpr(self.span_from(start), is_move, params, body)

    def parse_fstring(self, tok: Token) -> ast.Expr:
        content = tok.value
        parts: list[str | ast.Expr] = []
        literal: list[str] = []
        i = 0
        base_char = tok.cstart + 2  # f"
        while i < len(content):
            ch = content[i]
            if ch == "{" and i + 1 < len(content) and content[i + 1] == "{":
                literal.append("{")
                i += 2
                continue
            if ch == "}" and i + 1 < len(content) and content[i + 1] == "}":
                literal.append("}")
                i += 2
                continue
            if ch == "{":
                depth = 1
                j = i + 1
                in_str = False
                esc = False
                while j < len(content) and depth > 0:
                    cj = content[j]
                    if in_str:
                        if esc:
                            esc = False
                        elif cj == "\\":
                            esc = True
                        elif cj == '"':
                            in_str = False
                    else:
                        if cj == '"':
                            in_str = True
                        elif cj == "{":
                            depth += 1
                        elif cj == "}":
                            depth -= 1
                    j += 1
                if depth != 0:
                    self.error("E0004", "unterminated interpolation hole", tok)
                    literal.append(content[i:])
                    break
                if literal:
                    parts.append("".join(literal))
                    literal = []
                hole_text = content[i + 1 : j - 1]
                hole_cstart = base_char + i + 1
                hole_cend = base_char + j - 1
                byte_start = self.source.c2b[hole_cstart]
                byte_end = self.source.c2b[hole_cend]
                hole_source = Source(
                    self.source.path, self.source.text[hole_cstart:hole_cend]
                )
                sub_sink = self.sink
                sub_tokens, sub_comments = tokenize(hole_source, sub_sink)
                sub_parser = Parser(hole_source, sub_tokens, sub_comments, sub_sink)
                expr = sub_parser.parse_expression_only()
                _shift_spans(expr, byte_start)
                parts.append(expr)
                i = j
                continue
            literal.append(ch)
            i += 1
        if literal:
            parts.append("".join(literal))
        return ast.FStringLit(Span(self.source.path, tok.start, tok.end), parts, tok.lexeme)


def _shift_spans(node: ast.Node, delta: int) -> None:
    from .ast import Node

    for value in vars(node).values():
        if isinstance(value, Node):
            _shift_spans(value, delta)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, Node):
                    _shift_spans(item, delta)
    span = node.span
    node.span = Span(span.file, span.start + delta, span.end + delta)


def parse_source(
    source: Source,
    sink: DiagnosticSink,
    module_path: list[str] | None = None,
) -> ast.Program:
    tokens, comments = tokenize(source, sink)
    parser = Parser(source, tokens, comments, sink)
    return parser.parse_program(module_path)
