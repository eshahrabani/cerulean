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

    def test_unsupported_flag_falls_back_to_reference(self):
        proc = run_launcher("check", "examples/hello.ceru", "--max-errors", "1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
