"""Cerulean lexer: UTF-8 source, byte spans, comments, and raw foreign code."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .diag import DiagnosticSink
from .source import Source, Span

KEYWORDS = {
    "as",
    "asm",
    "async",
    "await",
    "break",
    "const",
    "continue",
    "dyn",
    "else",
    "enum",
    "extern",
    "false",
    "fn",
    "for",
    "foreign",
    "if",
    "impl",
    "import",
    "in",
    "inout",
    "interface",
    "is",
    "let",
    "loop",
    "match",
    "module",
    "move",
    "pub",
    "requires",
    "ensures",
    "invariant",
    "return",
    "self",
    "static",
    "struct",
    "take",
    "test",
    "property",
    "forall",
    "true",
    "try",
    "type",
    "unsafe",
    "unknown",
    "var",
    "while",
}

PRIMITIVE_TYPES = {
    "bool",
    "char",
    "i8",
    "i16",
    "i32",
    "i64",
    "u8",
    "u16",
    "u32",
    "u64",
    "isize",
    "usize",
    "f32",
    "f64",
    "Never",
    "Text",
    "Bytes",
}

INT_SUFFIXES = {
    "i8",
    "i16",
    "i32",
    "i64",
    "u8",
    "u16",
    "u32",
    "u64",
    "isize",
    "usize",
}
FLOAT_SUFFIXES = {"f32", "f64"}
LANGS = {"C", "C++", "Rust", "Asm"}

OPERATORS = [
    "<<=",
    ">>=",
    "..=",
    "->",
    "=>",
    "?.",
    "??",
    "..",
    "==",
    "!=",
    "<=",
    ">=",
    "&&",
    "||",
    "+=",
    "-=",
    "*=",
    "/=",
    "%=",
    "&=",
    "|=",
    "^=",
    "<<",
    ">>",
    "+",
    "-",
    "*",
    "/",
    "%",
    "&",
    "|",
    "^",
    "!",
    "=",
    "<",
    ">",
    "(",
    ")",
    "[",
    "]",
    "{",
    "}",
    ",",
    ";",
    ":",
    ".",
    "?",
    "@",
    "$",
    "~",
]

_ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="}


@dataclass
class Token:
    kind: str
    value: str
    start: int
    end: int
    cstart: int
    cend: int
    line: int = 1
    col: int = 1
    lexeme: str = ""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind},{self.value!r},{self.start}:{self.end})"

    @property
    def span(self) -> Span:
        return Span("", self.start, self.end)


@dataclass
class Comment:
    text: str
    start: int
    end: int
    cstart: int
    cend: int
    line: int
    col: int
    own_line: bool
    doc: bool


class Lexer:
    def __init__(self, source: Source, sink: DiagnosticSink):
        self.source = source
        self.sink = sink
        self.text = source.text
        self.n = len(self.text)
        self.pos = 0
        self.tokens: list[Token] = []
        self.comments: list[Comment] = []
        self._foreign_seen = False
        self._foreign_pending = False
        self._foreign_depth = 0

    # -- helpers -----------------------------------------------------
    def _byte(self, cpos: int) -> int:
        return self.source.c2b[cpos]

    def _tok(self, kind: str, value: str, cstart: int, cend: int) -> Token:
        start = self._byte(cstart)
        end = self._byte(cend)
        line, col = self.source.line_col(start)
        return Token(
            kind,
            value,
            start,
            end,
            cstart,
            cend,
            line,
            col,
            self.text[cstart:cend],
        )

    def _error(self, code: str, message: str, cstart: int, cend: int, **kw) -> None:
        self.sink.error(
            code,
            message,
            Span(self.source.path, self._byte(cstart), self._byte(cend)),
            **kw,
        )

    def _skip_trivia(self) -> None:
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch in " \t\r\n\v\f":
                self.pos += 1
                continue
            if ch == "/" and self.pos + 1 < self.n:
                nxt = self.text[self.pos + 1]
                if nxt == "/":
                    self._scan_line_comment()
                    continue
                if nxt == "*":
                    self._scan_block_comment()
                    continue
            break

    def _scan_line_comment(self) -> None:
        start = self.pos
        self.pos += 2
        while self.pos < self.n and self.text[self.pos] != "\n":
            self.pos += 1
        text = self.text[start : self.pos]
        line_start = self.text.rfind("\n", 0, start) + 1
        own_line = self.text[line_start:start].strip() == ""
        line, col = self.source.line_col(self._byte(start))
        self.comments.append(
            Comment(
                text,
                self._byte(start),
                self._byte(self.pos),
                start,
                self.pos,
                line,
                col,
                own_line,
                text.startswith("///"),
            )
        )

    def _scan_block_comment(self) -> None:
        start = self.pos
        self.pos += 2
        while self.pos + 1 < self.n:
            if self.text[self.pos] == "*" and self.text[self.pos + 1] == "/":
                self.pos += 2
                text = self.text[start : self.pos]
                line_start = self.text.rfind("\n", 0, start) + 1
                own_line = self.text[line_start:start].strip() == ""
                line, col = self.source.line_col(self._byte(start))
                self.comments.append(
                    Comment(
                        text,
                        self._byte(start),
                        self._byte(self.pos),
                        start,
                        self.pos,
                        line,
                        col,
                        own_line,
                        False,
                    )
                )
                return
            self.pos += 1
        self.pos = self.n
        self._error("E0001", "unterminated block comment", start, self.n)

    # -- literals ----------------------------------------------------
    def _scan_string(self, prefix: str) -> None:
        start = self.pos - len(prefix)
        quote = self.pos
        self.pos += 1
        out: list[str] = []
        if prefix == "f":
            depth = 0
            while self.pos < self.n:
                ch = self.text[self.pos]
                if ch == "\\":
                    if self.pos + 1 >= self.n:
                        break
                    self.pos += 2
                    continue
                if ch == '"' and depth == 0:
                    self.pos += 1
                    self._tok_str(start, self.pos, "fstr", self.text[quote + 1 : self.pos - 1])
                    return
                if ch == "{":
                    if self.pos + 1 < self.n and self.text[self.pos + 1] == "{":
                        self.pos += 2
                        continue
                    depth += 1
                elif ch == "}":
                    if self.pos + 1 < self.n and self.text[self.pos + 1] == "}" and depth == 0:
                        self.pos += 2
                        continue
                    depth = max(0, depth - 1)
                self.pos += 1
            self._error("E0004", "unterminated interpolated string", start, self.n)
            self.pos = self.n
            self._tok_str(start, self.pos, "fstr", self.text[quote + 1 : self.pos])
            return

        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch == '"':
                self.pos += 1
                if prefix == "r":
                    inner = self.text[quote + 1 : self.pos - 1]
                    if "\n" in inner:
                        self._error("E0004", "raw string may not span lines", start, self.pos)
                    self._tok_str(start, self.pos, "rawstr", inner)
                elif prefix == "b":
                    value = self._decode_bytes(quote + 1, self.pos - 1)
                    tok = self._tok("bytestr", value, start, self.pos)
                    self.tokens.append(tok)
                else:
                    value, ok = self._decode_escapes(quote + 1, self.pos - 1)
                    if ok:
                        tok = self._tok("str", value, start, self.pos)
                        # Preserve the original lexeme for canonical formatting.
                        self.tokens.append(tok)
                    else:
                        self._tok_str(start, self.pos, "str", value)
                return
            if ch == "\n":
                self._error("E0004", "string literal may not span lines", start, self.pos)
                self._tok_str(start, self.pos, "str", "".join(out))
                return
            if ch == "\\":
                self.pos += 1
                if self.pos < self.n:
                    self.pos += 1
                continue
            self.pos += 1
        self._error("E0004", "unterminated string literal", start, self.n)
        self.pos = self.n
        self._tok_str(start, self.pos, "str", self.text[quote + 1 : self.pos])

    def _tok_str(self, cstart: int, cend: int, kind: str, value: str) -> None:
        tok = self._tok(kind, value, cstart, cend)
        self.tokens.append(tok)

    def _decode_bytes(self, cstart: int, cend: int) -> str:
        out = bytearray()
        i = cstart
        while i < cend:
            ch = self.text[i]
            if ch == "\\" and i + 1 < cend:
                esc = self.text[i + 1]
                if esc == "x" and i + 3 < cend:
                    try:
                        out.append(int(self.text[i + 2 : i + 4], 16))
                        i += 4
                        continue
                    except ValueError:
                        self._error("E0004", "invalid byte escape", i, i + 4)
                        i += 4
                        continue
                mapped = {"n": 10, "t": 9, "r": 13, "\\": 92, '"': 34, "0": 0}.get(esc)
                if mapped is None:
                    self._error("E0004", f"invalid byte-string escape \\{esc}", i, i + 2)
                    i += 2
                    continue
                out.append(mapped)
                i += 2
                continue
            try:
                b = ch.encode("ascii")
            except UnicodeEncodeError:
                self._error("E0004", "byte string must be ASCII", i, i + 1)
                i += 1
                continue
            out.extend(b)
            i += 1
        return out.decode("latin-1")

    def _decode_escapes(self, cstart: int, cend: int) -> tuple[str, bool]:
        out: list[str] = []
        ok = True
        i = cstart
        while i < cend:
            ch = self.text[i]
            if ch != "\\":
                out.append(ch)
                i += 1
                continue
            if i + 1 >= cend:
                self._error("E0004", "trailing backslash in string", i, i + 1)
                ok = False
                break
            esc = self.text[i + 1]
            simple = {
                "n": "\n",
                "t": "\t",
                "r": "\r",
                "\\": "\\",
                '"': '"',
                "'": "'",
                "0": "\0",
            }
            if esc in simple:
                out.append(simple[esc])
                i += 2
                continue
            if esc == "u" and i + 2 < cend and self.text[i + 2] == "{":
                close = self.text.find("}", i + 3, cend)
                if close == -1:
                    self._error("E0004", "unterminated unicode escape", i, cend)
                    ok = False
                    break
                digits = self.text[i + 3 : close]
                try:
                    cp = int(digits, 16)
                    if not (0 <= cp <= 0x10FFFF) or 0xD800 <= cp <= 0xDFFF:
                        raise ValueError
                    out.append(chr(cp))
                except ValueError:
                    self._error("E0004", "invalid unicode escape", i, close + 1)
                    ok = False
                i = close + 1
                continue
            self._error("E0004", f"invalid escape \\{esc}", i, i + 2)
            ok = False
            i += 2
        return "".join(out), ok

    def _scan_char(self) -> None:
        start = self.pos
        self.pos += 1
        value: list[str] = []
        ok = True
        if self.pos < self.n and self.text[self.pos] == "\\":
            if self.pos + 1 < self.n:
                esc = self.text[self.pos + 1]
                simple = {
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    "\\": "\\",
                    "'": "'",
                    '"': '"',
                    "0": "\0",
                }
                if esc in simple:
                    value.append(simple[esc])
                    self.pos += 2
                elif esc == "u" and self.pos + 2 < self.n and self.text[self.pos + 2] == "{":
                    close = self.text.find("}", self.pos + 3)
                    if close == -1:
                        self._error("E0004", "unterminated character escape", start, self.n)
                        self.pos = self.n
                        return
                    try:
                        cp = int(self.text[self.pos + 3 : close], 16)
                        if not (0 <= cp <= 0x10FFFF) or 0xD800 <= cp <= 0xDFFF:
                            raise ValueError
                        value.append(chr(cp))
                    except ValueError:
                        self._error("E0004", "invalid character escape", self.pos, close + 1)
                        ok = False
                    self.pos = close + 1
                else:
                    self._error("E0004", f"invalid character escape \\{esc}", self.pos, self.pos + 2)
                    ok = False
                    self.pos += 2
            else:
                self._error("E0004", "unterminated character literal", start, self.n)
                self.pos = self.n
                return
        elif self.pos < self.n and self.text[self.pos] != "'":
            value.append(self.text[self.pos])
            self.pos += 1
        if self.pos >= self.n or self.text[self.pos] != "'":
            self._error("E0004", "unterminated character literal", start, self.pos)
            while self.pos < self.n and self.text[self.pos] != "'":
                self.pos += 1
            if self.pos < self.n:
                self.pos += 1
            return
        self.pos += 1
        if len(value) != 1:
            self._error("E0004", "character literal must contain exactly one character", start, self.pos)
            ok = False
        if ok:
            self.tokens.append(self._tok("char", value[0], start, self.pos))
        else:
            self.tokens.append(self._tok("char", value[0] if value else "", start, self.pos))

    def _scan_number(self) -> None:
        start = self.pos
        text = self.text
        if text[self.pos] == "0" and self.pos + 1 < self.n and text[self.pos + 1] in "xXbBoO":
            base_ch = text[self.pos + 1].lower()
            base = {"x": 16, "b": 2, "o": 8}[base_ch]
            self.pos += 2
            digits_start = self.pos
            valid = "0123456789abcdefABCDEF" if base == 16 else ("01" if base == 2 else "01234567")
            while self.pos < self.n and (text[self.pos] in valid or text[self.pos] == "_"):
                self.pos += 1
            digits = text[digits_start : self.pos].replace("_", "")
            suffix = self._scan_suffix()
            if suffix:
                if suffix not in INT_SUFFIXES:
                    self._error("E0004", f"invalid integer suffix `{suffix}`", self.pos - len(suffix), self.pos)
                    suffix = ""
            if not digits:
                self._error("E0004", "integer literal has no digits", start, self.pos)
                value = 0
            else:
                try:
                    value = int(digits, base)
                except ValueError:
                    self._error("E0004", "invalid integer literal", start, self.pos)
                    value = 0
            tok = self._tok("int", str(value), start, self.pos)
            tok.value = str(value)
            tok.lexeme = text[start : self.pos]
            tok.extra_suffix = suffix  # type: ignore[attr-defined]
            self.tokens.append(tok)
            return

        while self.pos < self.n and (text[self.pos].isdigit() or text[self.pos] == "_"):
            self.pos += 1
        is_float = False
        if self.pos < self.n and text[self.pos] == ".":
            if self.pos + 1 < self.n and text[self.pos + 1].isdigit():
                is_float = True
                self.pos += 1
                while self.pos < self.n and (text[self.pos].isdigit() or text[self.pos] == "_"):
                    self.pos += 1
        if self.pos < self.n and text[self.pos] in "eE":
            save = self.pos
            self.pos += 1
            if self.pos < self.n and text[self.pos] in "+-":
                self.pos += 1
            if self.pos < self.n and text[self.pos].isdigit():
                is_float = True
                while self.pos < self.n and (text[self.pos].isdigit() or text[self.pos] == "_"):
                    self.pos += 1
            else:
                self.pos = save
        suffix = self._scan_suffix()
        raw = text[start : self.pos - len(suffix) if suffix else self.pos]
        cleaned = raw.replace("_", "")
        if is_float:
            if suffix and suffix not in FLOAT_SUFFIXES:
                self._error("E0004", f"invalid float suffix `{suffix}`", self.pos - len(suffix), self.pos)
                suffix = ""
            try:
                value = float(cleaned)
            except ValueError:
                self._error("E0004", "invalid float literal", start, self.pos)
                value = 0.0
            tok = self._tok("float", repr(value), start, self.pos)
            tok.extra_suffix = suffix  # type: ignore[attr-defined]
            tok.lexeme = text[start : self.pos]
            self.tokens.append(tok)
        else:
            if suffix and suffix not in INT_SUFFIXES:
                self._error("E0004", f"invalid integer suffix `{suffix}`", self.pos - len(suffix), self.pos)
                suffix = ""
            try:
                value = int(cleaned, 10)
            except ValueError:
                self._error("E0004", "invalid integer literal", start, self.pos)
                value = 0
            tok = self._tok("int", str(value), start, self.pos)
            tok.extra_suffix = suffix  # type: ignore[attr-defined]
            tok.lexeme = text[start : self.pos]
            self.tokens.append(tok)

    def _scan_suffix(self) -> str:
        start = self.pos
        while self.pos < self.n and (
            self.text[self.pos].isascii() and (self.text[self.pos].isalnum() or self.text[self.pos] == "_")
        ):
            self.pos += 1
        return self.text[start : self.pos]

    # -- raw foreign blocks -----------------------------------------
    def _peek_language(self, pos: int) -> tuple[str, int, int] | None:
        i = pos
        while i < self.n and self.text[i] in " \t":
            i += 1
        for lang in ("C++", "Rust", "Asm", "C"):
            if self.text.startswith(lang, i):
                end = i + len(lang)
                if end >= self.n or self.text[end] in " \t\r\n":
                    return lang, i, end
        return None

    def _scan_raw_after_code(self) -> None:
        # self.pos is just after the `code` identifier.
        save = self.pos
        while self.pos < self.n and self.text[self.pos] in " \t":
            self.pos += 1
        lang_info = self._peek_language(self.pos)
        if lang_info is None:
            self.pos = save
            return
        lang, lang_start, lang_end = lang_info
        lang_tok = self._tok("lang", lang, lang_start, lang_end)
        self.tokens.append(lang_tok)
        self.pos = lang_end
        if self.pos < self.n and self.text[self.pos] == "\r":
            self.pos += 1
        if self.pos >= self.n or self.text[self.pos] != "\n":
            self._error("E0005", "`code LANG` must be followed by a newline", lang_start, self.pos)
            return
        self.pos += 1
        body_start = self.pos
        # Find a terminator line: first non-space token `end LANG` at EOL.
        line_start = body_start
        body_end = self.n
        term_start = term_end = lang2_start = lang2_end = None
        while line_start <= self.n:
            line_end = self.text.find("\n", line_start)
            if line_end == -1:
                line_end = self.n
            stripped = self.text[line_start:line_end].strip()
            m = re.match(r"end\s+(\S+)$", stripped)
            if m:
                body_end = line_start
                token_pos = self.text.find("end", line_start, line_end)
                term_start = token_pos
                term_end = token_pos + 3
                tag = m.group(1)
                tag_pos = self.text.find(tag, term_end, line_end)
                lang2_start, lang2_end = tag_pos, tag_pos + len(tag)
                if tag != lang:
                    self._error(
                        "E0005",
                        f"foreign block opened with `code {lang}` but closed with `end {tag}`",
                        term_start,
                        line_end,
                        expected={"end": lang},
                        found={"end": tag},
                    )
                else:
                    # Correct terminator: consume its newline as well.
                    pass
                self.pos = line_end + (1 if line_end < self.n else 0)
                break
            if line_end >= self.n:
                break
            line_start = line_end + 1
        body = self.text[body_start:body_end]
        raw_tok = self._tok("rawcode", body, body_start, body_end)
        self.tokens.append(raw_tok)
        if term_start is not None:
            self.tokens.append(self._tok("ident", "end", term_start, term_end))
            if lang2_start is not None and lang2_end is not None:
                self.tokens.append(self._tok("lang", lang, lang2_start, lang2_end))
        else:
            self.pos = self.n
            self._error("E0005", f"missing `end {lang}` terminator", body_start, body_end)

    # -- driver ------------------------------------------------------
    def tokenize(self) -> tuple[list[Token], list[Comment]]:
        src = self.source
        if src.decode_error is not None:
            self.sink.error(
                "E0006",
                "source is not valid UTF-8",
                Span(src.path, src.decode_error, min(src.decode_error + 1, len(src.data))),
            )
        while True:
            self._skip_trivia()
            if self.pos >= self.n:
                break
            cstart = self.pos
            ch = self.text[self.pos]

            if ch == '"' or (
                ch in "rfb"
                and self.pos + 1 < self.n
                and self.text[self.pos + 1] == '"'
            ):
                prefix = ""
                if ch != '"':
                    prefix = ch
                    self.pos += 1
                self._scan_string(prefix)
                continue

            if ch.isascii() and (ch.isalpha() or ch == "_"):
                self.pos += 1
                while self.pos < self.n and self.text[self.pos].isascii() and (
                    self.text[self.pos].isalnum() or self.text[self.pos] == "_"
                ):
                    self.pos += 1
                word = self.text[cstart : self.pos]
                if word == "code" and self._foreign_depth > 0:
                    self.tokens.append(self._tok("ident", word, cstart, self.pos))
                    self._scan_raw_after_code()
                    continue
                if word == "foreign":
                    self._foreign_seen = True
                    self._foreign_pending = True
                kind = "kw" if word in KEYWORDS else "ident"
                self.tokens.append(self._tok(kind, word, cstart, self.pos))
                continue

            if ch.isdigit():
                self._scan_number()
                continue

            if ch == "'":
                self._scan_char()
                continue

            matched = None
            for op in OPERATORS:
                if self.text.startswith(op, self.pos):
                    matched = op
                    break
            if matched is not None:
                self.pos += len(matched)
                tok = self._tok("op", matched, cstart, self.pos)
                self.tokens.append(tok)
                if matched == "{":
                    if self._foreign_pending:
                        self._foreign_depth = 1
                        self._foreign_pending = False
                    elif self._foreign_depth > 0:
                        self._foreign_depth += 1
                elif matched == "}":
                    if self._foreign_depth > 0:
                        self._foreign_depth -= 1
                continue

            if not ch.isascii():
                self.pos += 1
                self._error("E0006", "non-ASCII character outside a string or comment", cstart, self.pos)
                continue
            self.pos += 1
            self._error("E0001", f"unexpected character {ch!r}", cstart, self.pos)

        eof = self._tok("eof", "", self.n, self.n)
        self.tokens.append(eof)
        return self.tokens, self.comments


def tokenize(source: Source, sink: DiagnosticSink) -> tuple[list[Token], list[Comment]]:
    return Lexer(source, sink).tokenize()


def is_assign_op(op: str) -> bool:
    return op in _ASSIGN_OPS
