from __future__ import annotations

import os
import subprocess
import sys
import unittest

from helpers import ROOT

LAUNCHER = ROOT / "ceru"
SELF = ROOT / "build" / "selfhost" / "ceru-self"


def run_launcher(*args: str, reference: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("CERULEAN_SELFHOST", None)
    env.pop("CERULEAN_REFERENCE", None)
    if reference:
        env["CERULEAN_REFERENCE"] = "1"
    return subprocess.run(
        [sys.executable, str(LAUNCHER), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@unittest.skipUnless(SELF.is_file() and os.access(SELF, os.X_OK), "self-hosted compiler is not installed")
class SelfHostLauncherTests(unittest.TestCase):
    def test_default_check_uses_selfhost(self):
        proc = run_launcher("check", "examples/hello.ceru")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("bootstrap subset", proc.stdout)

    def test_reference_forces_python(self):
        proc = run_launcher("check", "examples/hello.ceru", reference=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "ok")

    def test_agent_check_jsonrpc(self):
        import json

        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "check",
            "params": {"paths": ["examples/hello.ceru"]},
        }
        env = dict(os.environ)
        env.pop("CERULEAN_SELFHOST", None)
        env.pop("CERULEAN_REFERENCE", None)
        proc = subprocess.run(
            [sys.executable, str(LAUNCHER), "agent"],
            cwd=str(ROOT),
            env=env,
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = json.loads(proc.stdout)
        self.assertEqual(response["id"], 1)
        self.assertTrue(response["result"]["ok"])

        request["id"] = 2
        request["method"] = "verify"
        proc = subprocess.run(
            [sys.executable, str(LAUNCHER), "agent"],
            cwd=str(ROOT),
            env=env,
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = json.loads(proc.stdout)
        self.assertEqual(response["id"], 2)
        self.assertEqual(response["result"]["schema"], "cerulean.verify.v1")
        self.assertTrue(response["result"]["ok"])

        request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "valid_next",
            "params": {"file": "examples/hello.ceru", "position": 95},
        }
        proc = subprocess.run(
            [sys.executable, str(LAUNCHER), "agent"],
            cwd=str(ROOT),
            env=env,
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = json.loads(proc.stdout)
        self.assertEqual(response["id"], 3)
        self.assertIn("grammar_state", response["result"])

        request = {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "capabilities",
            "params": {"paths": ["examples/capabilities.ceru"]},
        }
        proc = subprocess.run(
            [sys.executable, str(LAUNCHER), "agent"],
            cwd=str(ROOT),
            env=env,
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = json.loads(proc.stdout)
        self.assertEqual(response["id"], 4)
        self.assertTrue(any(row["symbol"].endswith("main") and "Fs" in row["capabilities"] for row in response["result"]))

        request = {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "context",
            "params": {"paths": ["examples/contracts.ceru"], "symbol": "withdraw"},
        }
        proc = subprocess.run(
            [sys.executable, str(LAUNCHER), "agent"],
            cwd=str(ROOT),
            env=env,
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = json.loads(proc.stdout)
        self.assertEqual(response["id"], 5)
        self.assertEqual(response["result"]["symbol"], "contracts.withdraw")
        self.assertIn("amount > 0", response["result"]["requires"])
        self.assertTrue(response["result"]["callers"])

    def test_default_fmt_and_verify_use_selfhost(self):
        import json
        import shutil
        import tempfile
        from pathlib import Path

        td = Path(tempfile.mkdtemp(prefix="launcher-fmt-", dir=str(ROOT / "build")))
        try:
            path = td / "format.ceru"
            path.write_text(
                'module format;\nfn main(_caps: Caps) {\n  print("ok");\n}\n',
                encoding="utf-8",
            )
            rel = str(path.relative_to(ROOT))
            proc = run_launcher("fmt", "--check", rel)
            self.assertEqual(proc.returncode, 1)
            proc = run_launcher("fmt", rel)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn('    print("ok");', path.read_text(encoding="utf-8"))
            proc = run_launcher("verify", rel, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["toolchain"], "cerulean-self 0.1.0")
            self.assertTrue(report["ok"])
        finally:
            shutil.rmtree(td, ignore_errors=True)


    def test_default_fmt_and_verify_cover_directories(self):
        import json
        import shutil
        import tempfile
        from pathlib import Path

        td = Path(tempfile.mkdtemp(prefix="launcher-dir-", dir=str(ROOT / "build")))
        try:
            good = td / "good.ceru"
            good.write_text(
                'module good;\n\ntest "one is one" {\n    assert(1 == 1);\n}\n',
                encoding="utf-8",
            )
            bad = td / "bad.ceru"
            bad.write_text(
                'module bad;\nfn main(_caps: Caps) {\n  print("ok");\n}\n',
                encoding="utf-8",
            )
            rel = str(td.relative_to(ROOT))
            proc = run_launcher("fmt", "--check", "--json", rel)
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["ok"])
            self.assertTrue(any(path.endswith("bad.ceru") for path in payload["files"]))
            proc = run_launcher("fmt", "--json", rel)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            proc = run_launcher("verify", rel, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["ok"])
            self.assertEqual(report["toolchain"], "cerulean-self 0.1.0")
            self.assertEqual(report["tests"][0]["status"], "passed")
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_non_core_command_falls_back_to_reference(self):
        proc = run_launcher("explain", "E0305", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('"E0305"', proc.stdout)

    def test_core_unsupported_flag_is_rejected(self):
        proc = run_launcher("check", "examples/hello.ceru", "--max-errors", "1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown flag", proc.stderr)


if __name__ == "__main__":
    unittest.main()
