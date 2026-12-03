from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLES, ROOT, run_cli


def native_available() -> bool:
    return bool(shutil.which("cc") or shutil.which("gcc") or shutil.which("clang"))


@unittest.skipUnless(native_available(), "host C compiler is required")
class NativeBackendTests(unittest.TestCase):
    def build_example(self, name: str) -> tuple[tempfile.TemporaryDirectory, Path]:
        td = tempfile.TemporaryDirectory()
        out = Path(td.name) / "program"
        proc = run_cli("build", str(EXAMPLES / name), "--out", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertTrue(out.is_file())
        return td, out

    def run_exe(self, path: Path, *args: str):
        return subprocess.run([str(path), *args], capture_output=True, text=True, check=False)

    def test_hello_executable(self):
        td, exe = self.build_example("hello.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "hello, cerulean\n")
            manifest = exe.with_name(exe.name + ".manifest.json")
            self.assertTrue(manifest.is_file())
            self.assertIn('"artifact_hash"', manifest.read_text())
        finally:
            td.cleanup()

    def test_overview_structs_contracts_and_result(self):
        td, exe = self.build_example("overview.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "balance=70\n")
        finally:
            td.cleanup()

    def test_types_unknown_narrowing_and_match(self):
        td, exe = self.build_example("types.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "1 0.5 types true\n")
        finally:
            td.cleanup()

    def test_ownership_lists_and_slices(self):
        td, exe = self.build_example("ownership.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "1 6\n")
        finally:
            td.cleanup()

    def test_map_and_set_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "collections.ceru"
            path.write_text(
                'module collections;\n'
                'fn main(_caps: Caps) {\n'
                '    var m: Map[Text, i32] = Map.new();\n'
                '    m.insert("a", 1);\n'
                '    m.insert("b", 2);\n'
                '    var s: Set[i32] = Set.new();\n'
                '    let first = s.insert(3);\n'
                '    let second = s.insert(3);\n'
                '    print(f"{m.len()} {m.get("a") ?? 0} {first} {second} {s.len()}");\n'
                '}\n'
            )
            exe = Path(td) / "collections"
            proc = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            run = self.run_exe(exe)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "2 1 true false 1\n")

    def test_c_foreign_block(self):
        td, exe = self.build_example("ffi-c.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "3.0\n")
        finally:
            td.cleanup()

    @unittest.skipUnless(shutil.which("c++") or shutil.which("g++") or shutil.which("clang++"), "host C++ compiler is required")
    def test_cpp_foreign_block(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ffi_cpp.ceru"
            source = (EXAMPLES / "ffi-cpp.ceru").read_text()
            source += '\nfn main(_caps: Caps) { print(f"{area(2.0)}"); }\n'
            path.write_text(source)
            exe = Path(td) / "ffi_cpp"
            proc = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            run = self.run_exe(exe)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "12.566370614359172\n")

    def test_checked_wide_cast_and_byte_growth(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "wide.ceru"
            exe = Path(td) / "wide"
            path.write_text(
                'module wide;\n'
                'fn main(_caps: Caps) -> Result[(), ParseError] {\n'
                '    let zero: usize = 0;\n'
                '    let widened = match (zero as? i64) {\n'
                '        Some(value) => value,\n'
                '        None => {\n'
                '            return Err(ParseError { message: "wide cast failed" });\n'
                '        },\n'
                '    };\n'
                '    var bytes = Bytes.new();\n'
                '    var i: usize = 0;\n'
                '    while (i < 1000) {\n'
                '        bytes.push(65u8);\n'
                '        i += 1;\n'
                '    }\n'
                '    print(f"{widened} {bytes.len()}");\n'
                '    return Ok(());\n'
                '}\n'
            )
            proc = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            run = self.run_exe(exe)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "0 1000\n")

    def test_emit_c_is_deterministic(self):
        with tempfile.TemporaryDirectory() as td:
            out1 = Path(td) / "one.c"
            out2 = Path(td) / "two.c"
            p1 = run_cli("build", str(EXAMPLES / "hello.ceru"), "--emit", "c", "--out", str(out1))
            p2 = run_cli("build", str(EXAMPLES / "hello.ceru"), "--emit", "c", "--out", str(out2))
            self.assertEqual(p1.returncode, 0, p1.stderr)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertEqual(out1.read_text(), out2.read_text())
            self.assertIn("cr_call_builtin", out1.read_text())
            self.assertIn("int main", out1.read_text())

    def test_concurrency_closures_are_native(self):
        td, exe = self.build_example("concurrency.ceru")
        try:
            proc = self.run_exe(exe)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "10\n")
        finally:
            td.cleanup()

    def test_inline_assembly_is_reported(self):
        proc = run_cli("build", str(EXAMPLES / "inline-asm.ceru"), "--out", "/tmp/ceru-asm-test")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("E0809", proc.stderr + proc.stdout)
        self.assertIn("assembly", proc.stderr + proc.stdout)

    def test_run_native_flag(self):
        proc = run_cli("run", str(EXAMPLES / "hello.ceru"), "--native")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "hello, cerulean\n")

    def test_contract_failure_is_native_error(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "failure.ceru"
            path.write_text(
                'module failure;\nfn f(x: i32) -> i32 requires x > 0 { return x; }\n'
                'fn main(_caps: Caps) { let y = f(0); print(f"{y}"); }\n'
            )
            exe = Path(td) / "failure"
            proc = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            run = self.run_exe(exe)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("R0001", run.stderr)


if __name__ == "__main__":
    unittest.main()
