from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, check_text

from ceru.interp import CeruRuntimeError, Interpreter


def load_and_check(text: str, name: str = "m.ceru"):
    td, path, program, sink = check_text(text, name)
    if sink.errors:
        td.cleanup()
        raise AssertionError([(d.code, d.message) for d in sink.errors])
    return td, path, program


class RuntimeTests(unittest.TestCase):
    def run_code(self, text: str, cwd: str | None = None) -> tuple[bool, str]:
        td, path, program = load_and_check(text)
        try:
            interp = Interpreter(program, cwd=cwd or td.name)
            return interp.run_main([])
        finally:
            td.cleanup()

    def test_example_outputs(self):
        expected = {
            "hello.ceru": "hello, cerulean\n",
            "overview.ceru": "balance=70\n",
            "ownership.ceru": "1 6\n",
            "types.ceru": "1 0.5 types true\n",
            "concurrency.ceru": "10\n",
        }
        for name, want in expected.items():
            sink = __import__("ceru.diag", fromlist=["DiagnosticSink"]).DiagnosticSink(max_errors=None)
            from ceru.check import Checker
            from ceru.program import LoadOptions, load_program

            program = load_program([str(ROOT / "examples" / name)], sink, LoadOptions())
            Checker(program, sink).check()
            self.assertFalse(sink.errors, name)
            interp = Interpreter(program, cwd=str(ROOT))
            ok, out = interp.run_main([])
            self.assertTrue(ok, name)
            self.assertEqual(out, want, name)

    def test_example_tests(self):
        cases = {
            "contracts.ceru": 2,
            "capabilities.ceru": 1,
        }
        for name, count in cases.items():
            sink = __import__("ceru.diag", fromlist=["DiagnosticSink"]).DiagnosticSink(max_errors=None)
            from ceru.check import Checker
            from ceru.program import LoadOptions, load_program

            program = load_program([str(ROOT / "examples" / name)], sink, LoadOptions())
            Checker(program, sink).check()
            self.assertFalse(sink.errors, name)
            results = Interpreter(program, cwd=str(ROOT)).run_tests(seed=1)
            self.assertEqual(len(results), count)
            self.assertTrue(all(r["status"] == "passed" for r in results), results)

    def test_contract_violation(self):
        code = """module m;
fn f(x: i32) -> i32 requires x > 0 { return x; }
fn main(_caps: Caps) { print(f"{f(0)}"); }
"""
        td, path, program = load_and_check(code)
        try:
            with self.assertRaises(CeruRuntimeError) as ctx:
                Interpreter(program, cwd=td.name).run_main([])
            self.assertEqual(ctx.exception.code, "R0001")
        finally:
            td.cleanup()

    def test_unchecked_skips_contract(self):
        code = """module m;
@unchecked("test only")
fn f(x: i32) -> i32 requires x > 0 { return x; }
fn main(_caps: Caps) { print(f"{f(0)}"); }
"""
        td, path, program = load_and_check(code)
        try:
            ok, out = Interpreter(program, cwd=td.name).run_main([])
            self.assertTrue(ok)
            self.assertEqual(out, "0\n")
        finally:
            td.cleanup()

    def test_struct_invariant(self):
        code = """module m;
struct Port { value: u16, invariant value > 0 }
fn main(_caps: Caps) { let p = Port { value: 0 }; print(f"{p.value}"); }
"""
        td, path, program = load_and_check(code)
        try:
            with self.assertRaises(CeruRuntimeError) as ctx:
                Interpreter(program, cwd=td.name).run_main([])
            self.assertEqual(ctx.exception.code, "R0001")
        finally:
            td.cleanup()

    def test_property_failure_shrinks(self):
        code = """module m;
property "always fails" forall (x: u64) {
  assert(x < 0);
}
"""
        td, path, program = load_and_check(code)
        try:
            results = Interpreter(program, cwd=td.name).run_tests(seed=7)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["status"], "failed")
            self.assertIn("x = 0", results[0]["minimized"])
            self.assertIsNotNone(results[0]["seed"])
        finally:
            td.cleanup()

    def test_interface_dyn_dispatch(self):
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
fn total(shapes: [dyn Area]) -> f64 {
  var sum = 0.0;
  for (shape in shapes) { sum += shape.area(); }
  return sum;
}
fn main(_caps: Caps) {
  print(f"{total([Shape.Circle { r: 1.0 }, Shape.Rect { w: 2.0, h: 3.0 }])}");
}
"""
        td, path, program = load_and_check(code)
        try:
            ok, out = Interpreter(program, cwd=td.name).run_main([])
            self.assertTrue(ok)
            self.assertAlmostEqual(float(out.strip()), 3.14 + 6.0, places=6)
        finally:
            td.cleanup()

    @unittest.skipIf(shutil.which("gcc") is None, "gcc is not installed")
    def test_c_foreign_block(self):
        code = """module m;
foreign "c" fastmath {
  include "math.h";
  link "m";
  pub fn fast_sqrt(x: f64) -> f64;
  code C
    #include <math.h>
    double fast_sqrt(double x) { return sqrt(x); }
  end C
}
fn main(_caps: Caps) {
  unsafe "sqrt is total for non-negative inputs" { print(f"{fastmath.fast_sqrt(9.0)}"); }
}
"""
        td, path, program = load_and_check(code)
        try:
            ok, out = Interpreter(program, cwd=td.name).run_main([])
            self.assertTrue(ok)
            self.assertEqual(out, "3.0\n")
        finally:
            td.cleanup()

    @unittest.skipIf(shutil.which("g++") is None, "g++ is not installed")
    def test_cpp_foreign_block(self):
        code = """module m;
foreign "c++" geo {
  pub fn circle_area(r: f64) -> f64;
  code C++
    extern "C" double circle_area(double r) { return 3.0 * r * r; }
  end C++
}
fn main(_caps: Caps) {
  unsafe "circle_area is pure for r >= 0" { print(f"{geo.circle_area(2.0)}"); }
}
"""
        td, path, program = load_and_check(code)
        try:
            ok, out = Interpreter(program, cwd=td.name).run_main([])
            self.assertTrue(ok)
            self.assertEqual(out, "12.0\n")
        finally:
            td.cleanup()

    def test_generics_inherent_impls_and_unknown(self):
        code = """module m;
type UserId = i32;
const LIMIT: i32 = 3;
static BASE: i32 = 4;

struct Box[T] { value: T }

impl Box[i32] {
    fn get(self) -> i32 { return self.value; }
}

fn map[T, U](xs: [T], f: fn(T) -> U) -> List[U] {
    var out: List[U] = List.new();
    for (x in xs) { out.push(f(x)); }
    return out;
}

fn inc(x: i32) -> i32 { return x + 1; }

fn describe(v: unknown) -> Text {
    if (v is Text) { return v; }
    return "other";
}

fn main(_caps: Caps) {
    let b: Box[i32] = Box { value: 7 };
    let ys: List[i32] = map([1, 2, 3], inc);
    print(f"{b.get()} {ys.len()} {LIMIT + BASE} {describe(Text("hi"))} {describe(Bool(true))}");
}
"""
        td, path, program = load_and_check(code)
        try:
            ok, out = Interpreter(program, cwd=td.name).run_main([])
            self.assertTrue(ok)
            self.assertEqual(out, "7 3 7 hi other\n")
        finally:
            td.cleanup()

    def test_main_signature_is_enforced(self):
        code = "module m;\nfn main() {}\n"
        td, path, program = load_and_check(code)
        try:
            with self.assertRaises(CeruRuntimeError):
                Interpreter(program, cwd=td.name).run_main([])
        finally:
            td.cleanup()


if __name__ == "__main__":
    unittest.main()
