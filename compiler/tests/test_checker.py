from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, check_text, codes

from ceru.check import Checker
from ceru.diag import DiagnosticSink
from ceru.program import LoadOptions, load_program


class CheckerTests(unittest.TestCase):
    def test_examples_check_clean(self):
        for path in sorted((ROOT / "examples").glob("*.ceru")):
            sink = DiagnosticSink(max_errors=None)
            program = load_program([str(path)], sink, LoadOptions())
            Checker(program, sink).check()
            self.assertFalse(sink.errors, (path, [(d.code, d.message) for d in sink.errors]))

    def test_type_mismatch(self):
        self.assertIn("E0201", codes('module m;\nfn main(_caps: Caps) { let x: i32 = "s"; }\n'))

    def test_unknown_symbol(self):
        self.assertIn("E0102", codes("module m;\nfn main(_caps: Caps) { nope(); }\n"))

    def test_shadowing(self):
        self.assertIn("E0105", codes('module m;\nfn f(x: i32) -> i32 { let x = 1; return x; }\n'))

    def test_unused_local(self):
        self.assertIn("E0112", codes("module m;\nfn f() { let x = 1; }\n"))

    def test_naming(self):
        self.assertIn("E0113", codes("module m;\nstruct bad { X: i32 }\n"))

    def test_exhaustive_match(self):
        self.assertIn(
            "E0204",
            codes(
                "module m;\nenum E { A, B, C }\nfn f(e: E) -> i32 { return match (e) { E.A => 1, E.B => 2, }; }\n"
            ),
        )

    def test_missing_return(self):
        self.assertIn("E0209", codes("module m;\nfn f(x: i32) -> i32 { let y = x; }\n"))

    def test_generic_function(self):
        self.assertNotIn(
            "E0201",
            codes(
                "module m;\nfn id[T](x: T) -> T { return x; }\n"
                'fn main(_caps: Caps) { print(f"{id(1)} {id("x")}"); }\n'
            ),
        )

    def test_interface_and_impl(self):
        code = """module m;
interface Area { fn area(self) -> f64; }
enum Shape { Circle { r: f64 }, Rect { w: f64, h: f64 } }
impl Area for Shape {
  fn area(self) -> f64 {
    return match (self) {
      Shape.Circle { r } => 3.14 * r * r,
      Shape.Rect { w, h } => w * h,
    };
  }
}
fn main(_caps: Caps) { let s = Shape.Circle { r: 2.0 }; print(f"{s.area()}"); }
"""
        self.assertEqual(codes(code), [])

    def test_unknown_narrowing(self):
        code = """module m;
fn f(v: unknown) -> usize {
  if (v is Text) { return v.byte_len(); }
  return 0;
}
"""
        self.assertEqual(codes(code), [])

    def test_unknown_without_narrowing(self):
        self.assertIn(
            "E0102",
            codes("module m;\nfn f(v: unknown) -> usize { return v.byte_len(); }\n"),
        )

    def test_option_and_result(self):
        code = """module m;
fn parse(v: unknown) -> Result[u16, Text] {
  let n = match (v as? i64) { Some(x) => x, None => { return Err("not int"); }, };
  let p = match (n as? u16) { Some(x) => x, None => { return Err("range"); }, };
  return Ok(p);
}
fn main(_caps: Caps) { print(f"{parse(Int(7)).is_ok()}"); }
"""
        self.assertEqual(codes(code), [])

    def test_private_cross_module(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.ceru").write_text("module a;\nfn secret() -> i32 { return 1; }\n")
            (root / "b.ceru").write_text('module b;\nimport a;\nfn main(_caps: Caps) { print(f"{a.secret()}"); }\n')
            sink = DiagnosticSink(max_errors=None)
            program = load_program([str(root)], sink, LoadOptions())
            Checker(program, sink).check()
            self.assertTrue(any(d.code == "E0111" for d in sink.diagnostics))

    def test_import_cycle(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.ceru").write_text("module a;\nimport b;\npub fn f() -> i32 { return 1; }\n")
            (root / "b.ceru").write_text("module b;\nimport a;\npub fn g() -> i32 { return 2; }\n")
            sink = DiagnosticSink(max_errors=None)
            load_program([str(root)], sink, LoadOptions())
            self.assertTrue(any(d.code == "E0104" for d in sink.diagnostics))

    def test_module_path_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "main.ceru").write_text("module wrong;\nfn main(_caps: Caps) {}\n")
            sink = DiagnosticSink(max_errors=None)
            load_program([str(root.parent)], sink, LoadOptions())
            self.assertTrue(any(d.code == "E0106" for d in sink.diagnostics))

    def test_cfg_inactive_item_is_not_checked(self):
        self.assertNotIn(
            "E0201",
            codes(
                'module m;\n@cfg(target_arch = "another")\nfn f() -> i32 { return "x"; }\n'
                "fn main(_caps: Caps) { }\n"
            ),
        )

    def test_contract_types(self):
        self.assertIn(
            "E0401",
            codes("module m;\nfn f(x: i32) -> i32 requires x { return x; }\n"),
        )

    def test_old_outside_ensures(self):
        self.assertIn(
            "E0410",
            codes("module m;\nfn f(x: i32) -> i32 requires old(x) > 0 { return x; }\n"),
        )

    def test_result_is_not_ambiguous_in_return(self):
        self.assertEqual(
            codes("module m;\nfn f() -> Result[(), Text] { return Ok(()); }\n"),
            [],
        )


if __name__ == "__main__":
    unittest.main()
