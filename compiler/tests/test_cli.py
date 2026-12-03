from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, canonical_copy, run_cli, validate_diagnostics, validate_verify


class CliTests(unittest.TestCase):
    def test_check_json_schema(self):
        proc = run_cli("check", str(ROOT / "examples/hello.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        validate_diagnostics(doc)
        self.assertEqual(doc["schema"], "cerulean.diagnostics.v1")
        self.assertTrue(doc["ok"])

    def test_error_json_schema(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.ceru"
            path.write_text("module bad;\nfn f(x: i32) -> i32 { let y = x; }\n")
            proc = run_cli("check", str(path), "--json")
            self.assertEqual(proc.returncode, 1)
            doc = json.loads(proc.stdout)
            validate_diagnostics(doc)
            self.assertFalse(doc["ok"])
            self.assertTrue(doc["diagnostics"])

    def test_verify_schema_and_certificate(self):
        td = canonical_copy("examples/hello.ceru")
        try:
            path = Path(td.name) / "hello.ceru"
            out = Path(td.name) / "cert.json"
            proc = run_cli("verify", str(path), "--json", "--certificate", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            validate_verify(doc)
            self.assertTrue(doc["ok"])
            self.assertIsNotNone(doc["certificate"])
            self.assertTrue(out.is_file())
        finally:
            td.cleanup()

    def test_verify_requires_canonical_format(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "hello.ceru"
            path.write_text('module hello;\nfn main(_caps: Caps) {\n  print("hello");\n}\n')
            proc = run_cli("verify", str(path))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("fmt", proc.stdout)

    def test_fmt_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "hello.ceru"
            path.write_text((ROOT / "examples/hello.ceru").read_text())
            first = run_cli("fmt", str(path))
            self.assertEqual(first.returncode, 0, first.stderr)
            once = path.read_text()
            second = run_cli("fmt", str(path))
            self.assertEqual(second.returncode, 0)
            self.assertEqual(once, path.read_text())
            check = run_cli("fmt", "--check", str(path))
            self.assertEqual(check.returncode, 0, check.stderr)

    def test_fix_missing_semicolon(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "f.ceru"
            path.write_text('module f;\nfn main(_caps: Caps) {\n  print("a")\n  print("b");\n}\n')
            dry = run_cli("fix", str(path), "--dry-run")
            self.assertEqual(dry.returncode, 0)
            self.assertIn('"fixes"', dry.stdout)
            self.assertIn('"E0002"', dry.stdout)
            apply = run_cli("fix", str(path))
            self.assertEqual(apply.returncode, 0)
            self.assertIn('"applied": true', apply.stdout)
            self.assertEqual(run_cli("check", str(path)).returncode, 0)

    def test_explain(self):
        proc = run_cli("explain", "E0305", "--json")
        self.assertEqual(proc.returncode, 0)
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["code"], "E0305")
        self.assertEqual(doc["rule"], "ownership.exclusive")

    def test_context(self):
        proc = run_cli("context", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["symbol"], "contracts.withdraw")
        self.assertIn("amount > 0", doc["requires"])
        self.assertTrue(doc["callers"])

    def test_caps(self):
        proc = run_cli("caps", str(ROOT / "examples/capabilities.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertTrue(any(row["symbol"].endswith("main") and "Fs" in row["capabilities"] for row in rows))
        self.assertFalse(any(row["symbol"] == "print" for row in rows))

    def test_audit(self):
        proc = run_cli("audit", str(ROOT / "examples/ffi-c.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertTrue(doc["unsafe"])
        self.assertTrue(doc["foreign"])

    def test_build_is_deterministic(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "hello.ceru"
            path.write_text((ROOT / "examples/hello.ceru").read_text())
            out1 = Path(td) / "a.ir.json"
            out2 = Path(td) / "b.ir.json"
            p1 = run_cli("build", str(path), "--out", str(out1))
            p2 = run_cli("build", str(path), "--out", str(out2))
            self.assertEqual(p1.returncode, 0, p1.stderr)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            a = json.loads(out1.read_text())
            b = json.loads(out2.read_text())
            self.assertEqual(a["artifact_hash"], b["artifact_hash"])
            self.assertEqual(a, b)
            self.assertNotIn(str(td), out1.read_text())

    def test_run_json(self):
        proc = run_cli("run", str(ROOT / "examples/hello.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        validate_verify(doc)
        self.assertEqual(doc["tests"][0]["name"], "main")
        self.assertIn("hello, cerulean", doc["tests"][0]["message"])

    def test_run_refuses_ill_typed_code(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.ceru"
            path.write_text('module bad;\nfn main(_caps: Caps) { let x: i32 = "s"; }\n')
            proc = run_cli("run", str(path), "--json")
            self.assertEqual(proc.returncode, 1)
            doc = json.loads(proc.stdout)
            validate_verify(doc)
            self.assertFalse(doc["ok"])

    def test_test_json(self):
        proc = run_cli("test", str(ROOT / "examples/contracts.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        validate_verify(doc)
        self.assertEqual(len(doc["tests"]), 2)
        self.assertTrue(all(t["status"] == "passed" for t in doc["tests"]))

    def test_agent_check_and_valid_next(self):
        lines = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "check", "params": {"paths": [str(ROOT / "examples/hello.ceru")]}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "valid_next", "params": {"file": str(ROOT / "examples/hello.ceru"), "position": 95}}),
        ]
        proc = run_cli("agent", stdin="\n".join(lines) + "\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(responses[0]["id"], 1)
        self.assertTrue(responses[0]["result"]["ok"])
        self.assertIn("grammar_state", responses[1]["result"])

    def test_checkpoint_and_restore(self):
        td = canonical_copy("examples/hello.ceru")
        try:
            path = Path(td.name) / "hello.ceru"
            cp = run_cli("checkpoint", str(path), "--reason", "test", "--json", cwd=td.name)
            self.assertEqual(cp.returncode, 0, cp.stderr)
            doc = json.loads(cp.stdout)
            cid = doc["id"]
            path.write_text("changed\n")
            refused = run_cli("restore", cid, cwd=td.name)
            self.assertEqual(refused.returncode, 1)
            forced = run_cli("restore", cid, "--force", cwd=td.name)
            self.assertEqual(forced.returncode, 0, forced.stderr)
            self.assertTrue(path.read_text().startswith("module hello;"))
        finally:
            td.cleanup()


if __name__ == "__main__":
    unittest.main()
