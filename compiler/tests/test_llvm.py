from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLES, run_cli


def llvm_available() -> bool:
    return bool(shutil.which("llc") and (shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")))


@unittest.skipUnless(llvm_available(), "LLVM llc and a C compiler are required")
class LLVMBackendTests(unittest.TestCase):
    def build(self, source: Path, out: Path, *extra: str):
        return run_cli("build", str(source), "--out", str(out), *extra)

    def test_default_build_is_llvm_and_runs(self):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "hello"
            proc = self.build(EXAMPLES / "hello.ceru", exe)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "hello, cerulean\n")
            manifest = json.loads(Path(str(exe) + ".manifest.json").read_text())
            self.assertEqual(manifest["backend"], "llvm")
            self.assertIn("llvm_ir_hash", manifest)

    def test_emit_llvm(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "hello.ll"
            proc = self.build(EXAMPLES / "hello.ceru", out, "--emit", "llvm")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            text = out.read_text()
            self.assertIn('target triple =', text)
            self.assertIn("define ptr @ceru_fn_hello_main", text)
            self.assertIn("@crh_call_builtin", text)
            second = Path(td) / "second.ll"
            proc = self.build(EXAMPLES / "hello.ceru", second, "--emit", "llvm")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertEqual(text, second.read_text())

    def test_llvm_reproducible(self):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "hello"
            proc = self.build(EXAMPLES / "hello.ceru", exe, "--repro")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            manifest = json.loads(Path(str(exe) + ".manifest.json").read_text())
            self.assertTrue(manifest.get("reproducible"))

    def test_llvm_and_c_backends_agree(self):
        with tempfile.TemporaryDirectory() as td:
            llvm_exe = Path(td) / "llvm"
            c_exe = Path(td) / "c"
            p1 = self.build(EXAMPLES / "overview.ceru", llvm_exe)
            p2 = self.build(EXAMPLES / "overview.ceru", c_exe, "--backend", "c")
            self.assertEqual(p1.returncode, 0, p1.stderr + p1.stdout)
            self.assertEqual(p2.returncode, 0, p2.stderr + p2.stdout)
            r1 = subprocess.run([str(llvm_exe)], capture_output=True, text=True)
            r2 = subprocess.run([str(c_exe)], capture_output=True, text=True)
            self.assertEqual((r1.returncode, r1.stdout), (r2.returncode, r2.stdout))
            self.assertEqual(r1.stdout, "balance=70\n")

    def test_interface_dispatch_agrees_with_c(self):
        source = (
            'module iface;\n'
            'struct Circle { r: f64 }\n'
            'struct Rect { w: f64, h: f64 }\n'
            'interface Area { fn area(self) -> f64; }\n'
            'impl Area for Circle { fn area(self) -> f64 { return 3.0 * self.r * self.r; } }\n'
            'impl Area for Rect { fn area(self) -> f64 { return self.w * self.h; } }\n'
            'fn total(shapes: [dyn Area]) -> f64 {\n'
            '  var sum = 0.0;\n'
            '  for (shape in shapes) { sum += shape.area(); }\n'
            '  return sum;\n'
            '}\n'
            'fn main(_caps: Caps) {\n'
            '  let shapes: [dyn Area] = [Circle { r: 2.0 }, Rect { w: 3.0, h: 4.0 }];\n'
            '  print(f"{total(shapes)}");\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "iface.ceru"
            path.write_text(source)
            llvm_exe = Path(td) / "llvm"
            c_exe = Path(td) / "c"
            p1 = self.build(path, llvm_exe)
            p2 = self.build(path, c_exe, "--backend", "c")
            self.assertEqual(p1.returncode, 0, p1.stderr + p1.stdout)
            self.assertEqual(p2.returncode, 0, p2.stderr + p2.stdout)
            r1 = subprocess.run([str(llvm_exe)], capture_output=True, text=True)
            r2 = subprocess.run([str(c_exe)], capture_output=True, text=True)
            self.assertEqual((r1.returncode, r1.stdout), (r2.returncode, r2.stdout))
            self.assertEqual(r1.stdout, "24.0\n")

    def test_llvm_contract_failure(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "failure.ceru"
            path.write_text(
                'module failure;\n'
                'fn f(x: i32) -> i32 requires x > 0 { return x; }\n'
                'fn main(_caps: Caps) { let y = f(0); print(f"{y}"); }\n'
            )
            exe = Path(td) / "failure"
            proc = self.build(path, exe)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("R0001", run.stderr)


if __name__ == "__main__":
    unittest.main()
