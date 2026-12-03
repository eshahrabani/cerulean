from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from helpers import codes, run_cli


class CapabilityAndAnalysisTests(unittest.TestCase):
    def test_no_alloc(self):
        code = """module m;
@no_alloc
fn f() -> i32 { let xs: List[i32] = List.new(); return 1; }
"""
        self.assertIn("E0406", codes(code))

    def test_no_panic(self):
        code = """module m;
@no_panic
fn f(xs: [i32]) -> i32 { return xs[0]; }
"""
        self.assertIn("E0407", codes(code))

    def test_pure(self):
        code = """module m;
@pure
fn f() { print("x"); }
"""
        self.assertIn("E0408", codes(code))

    def test_impure_contract(self):
        code = """module m;
fn sniff() -> bool { print("x"); return true; }
fn f() -> i32 requires sniff() { return 1; }
"""
        self.assertIn("E0402", codes(code))

    def test_policy_denial(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "p.ceru"
            path.write_text(
                "module p;\n"
                'fn read(fs: Fs) -> Result[Text, IoError] { return fs.read_text("x"); }\n'
                "fn main(caps: Caps) { print(read(caps.fs)); }\n"
            )
            proc = run_cli("check", str(path), "--deny", "fs", "--json")
            self.assertEqual(proc.returncode, 1)
            doc = json.loads(proc.stdout)
            self.assertTrue(any(d["code"] == "E0502" for d in doc["diagnostics"]))

    def test_must_use_promoted_in_verify(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "must.ceru"
            path.write_text(
                "module must;\n@must_use\nfn f() -> i32 { return 1; }\n"
                "fn main(_caps: Caps) { f(); }\n"
            )
            fmt = run_cli("fmt", str(path))
            self.assertEqual(fmt.returncode, 0, fmt.stderr)
            proc = run_cli("verify", str(path), "--json")
            self.assertEqual(proc.returncode, 1)
            doc = json.loads(proc.stdout)
            self.assertTrue(any(d["code"] == "W0102" and d["severity"] == "error" for d in doc["diagnostics"]))


if __name__ == "__main__":
    unittest.main()
