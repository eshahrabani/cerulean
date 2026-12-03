from __future__ import annotations

import unittest
from pathlib import Path

from helpers import EXAMPLES, ROOT, check_text

from ceru.diag import DiagnosticSink
from ceru.format import format_program
from ceru.lexer import tokenize
from ceru.parser import parse_source
from ceru.source import Source


class LexerParserTests(unittest.TestCase):
    def test_all_examples_parse(self):
        for path in sorted(EXAMPLES.glob("*.ceru")):
            sink = DiagnosticSink(max_errors=None)
            source = Source(str(path), path.read_bytes())
            program = parse_source(source, sink)
            self.assertFalse([d for d in sink.diagnostics if d.severity == "error"], path)
            self.assertTrue(program.items, path)

    def test_byte_spans(self):
        src = Source("x.ceru", "module x;\nlet n = 1i64;\n")
        sink = DiagnosticSink(max_errors=None)
        tokens, comments = tokenize(src, sink)
        self.assertEqual(sink.diagnostics, [])
        self.assertEqual(tokens[0].value, "module")
        self.assertEqual(tokens[0].start, 0)
        self.assertEqual(tokens[0].end, 6)
        self.assertEqual(tokens[-1].kind, "eof")

    def test_raw_block_body(self):
        text = 'module f;\nforeign "c" m {\n  code C\nint x = 1;\n  end C\n}\n'
        src = Source("f.ceru", text)
        sink = DiagnosticSink(max_errors=None)
        tokens, _ = tokenize(src, sink)
        raw = [t for t in tokens if t.kind == "rawcode"]
        self.assertEqual(len(raw), 1)
        self.assertIn("int x = 1;", raw[0].value)
        self.assertFalse(sink.diagnostics)

    def test_missing_raw_terminator(self):
        text = 'module f;\nforeign "c" m {\n  code C\nint x = 1;\n}\n'
        sink = DiagnosticSink(max_errors=None)
        parse_source(Source("f.ceru", text), sink)
        self.assertTrue(any(d.code == "E0005" for d in sink.diagnostics))

    def test_comments_are_collected(self):
        text = "// one\nmodule c; /* two */\nfn main(_caps: Caps) { // three\n}\n"
        sink = DiagnosticSink(max_errors=None)
        tokens, comments = tokenize(Source("c.ceru", text), sink)
        self.assertEqual(len(comments), 3)
        self.assertEqual(comments[0].text, "// one")
        self.assertEqual(sink.diagnostics, [])

    def test_fstring_parts(self):
        text = 'module f;\nfn main(_caps: Caps) { print(f"a {1 + 2} b"); }\n'
        sink = DiagnosticSink(max_errors=None)
        program = parse_source(Source("f.ceru", text), sink)
        self.assertFalse(sink.diagnostics)
        # Traverse to the f-string.
        from ceru import ast

        found = None
        for node in ast.walk(program):
            if isinstance(node, ast.FStringLit):
                found = node
        self.assertIsNotNone(found)
        self.assertTrue(any(isinstance(p, ast.Expr) for p in found.parts))

    def test_missing_semicolon_fix(self):
        text = 'module m;\nfn main(_caps: Caps) {\n  print("a")\n  print("b");\n}\n'
        td, path, program, sink = check_text(text, "m.ceru")
        try:
            diags = [d for d in sink.diagnostics if d.code == "E0002"]
            self.assertTrue(diags)
            self.assertTrue(diags[0].fixes)
            self.assertTrue(any(edit.replacement == ";" for fix in diags[0].fixes for edit in fix.edits))
        finally:
            td.cleanup()

    def test_formatter_is_idempotent_on_examples(self):
        for path in sorted(EXAMPLES.glob("*.ceru")):
            text = path.read_text(encoding="utf-8")
            sink = DiagnosticSink(max_errors=None)
            program = parse_source(Source(str(path), text), sink)
            self.assertFalse(sink.errors, path)
            once = format_program(program, text)
            sink2 = DiagnosticSink(max_errors=None)
            program2 = parse_source(Source(str(path), once), sink2)
            self.assertFalse(sink2.errors, path)
            twice = format_program(program2, once)
            self.assertEqual(once, twice, path)

    def test_formatter_preserves_comments(self):
        text = (
            "// top\nmodule c; // trailing\n\n"
            "/// doc\nfn f(x: i32) -> i32 {\n  // body\n  let y = x; // tail\n  return y;\n}\n"
        )
        sink = DiagnosticSink(max_errors=None)
        program = parse_source(Source("c.ceru", text), sink)
        out = format_program(program, text)
        for needle in ("// top", "// trailing", "/// doc", "// body", "// tail"):
            self.assertIn(needle, out)
        sink2 = DiagnosticSink(max_errors=None)
        program2 = parse_source(Source("c.ceru", out), sink2)
        self.assertEqual(out, format_program(program2, out))


if __name__ == "__main__":
    unittest.main()
