#!/usr/bin/env python3
"""Self-hosted compiler acceptance tests.

These tests drive only the installed self-hosted binary (and the repository
files it produces). Differential comparison against the legacy reference lives
in tests/parity/run_parity.py and is invoked separately by the replacement
gate.
"""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = ROOT / "build" / "selfhost" / "ceru-self"
WORK = ROOT / "build" / "selfhost-tests"


def run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(SELF), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def jsonschema_available() -> bool:
    try:
        import jsonschema  # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(SELF.is_file(), "self-hosted compiler is not built; run bootstrap/bootstrap.sh")
class SelfHostedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        WORK.mkdir(parents=True, exist_ok=True)

    def test_version(self) -> None:
        proc = run(["--version"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("ceru-self", proc.stdout)

    def test_check_positive_corpus(self) -> None:
        files = [
            "examples/hello.ceru",
            "examples/types.ceru",
            "examples/ownership.ceru",
            "examples/overview.ceru",
            "examples/proofs.ceru",
            "examples/capabilities.ceru",
            "bootstrap/src/main.ceru",
        ]
        for path in files:
            proc = run(["check", path])
            self.assertEqual(proc.returncode, 0, f"{path}: {proc.stdout}{proc.stderr}")

    def test_check_negative_fixtures(self) -> None:
        for path in sorted((ROOT / "bootstrap" / "tests").glob("err_*.ceru")):
            proc = run(["check", str(path.relative_to(ROOT))])
            self.assertNotEqual(proc.returncode, 0, f"{path.name}: expected failure")
            self.assertIn("E0", proc.stderr, f"{path.name}: missing catalogued code")

    def test_check_json_schema(self) -> None:
        proc = run(["check", "--json", "examples/hello.ceru"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["diagnostics"], [])
        if jsonschema_available():
            import jsonschema

            schema = json.loads((ROOT / "spec" / "diagnostics.schema.json").read_text())
            jsonschema.Draft202012Validator(schema).validate(doc)

    def test_fmt_check_examples(self) -> None:
        proc = run(["fmt", "--check", "examples"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_run_hello(self) -> None:
        out = "build/selfhost-tests/hello"
        proc = run(["run", "examples/hello.ceru", "--backend", "c", "--out", out])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "hello, cerulean\n")

    def test_tests_contracts(self) -> None:
        out = "build/selfhost-tests/contracts"
        proc = run(["test", "examples/contracts.ceru", "--out", out])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("2 passed, 0 failed", proc.stdout)

    def test_verify_examples(self) -> None:
        proc = run(["verify", "examples", "--json"], timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["diagnostics"], [])
        if jsonschema_available():
            import jsonschema
            from referencing import Registry, Resource
            from referencing.jsonschema import DRAFT202012

            diag_schema = json.loads(
                (ROOT / "spec" / "diagnostics.schema.json").read_text()
            )
            verify_schema = json.loads((ROOT / "spec" / "verify.schema.json").read_text())
            registry = Registry().with_resource(
                "https://cerulean.dev/schemas/diagnostics-v1.json",
                Resource.from_contents(diag_schema, default_specification=DRAFT202012),
            )
            jsonschema.Draft202012Validator(
                verify_schema, registry=registry
            ).validate(doc)

    def test_fixpoint_evidence(self) -> None:
        stage1 = (ROOT / "build" / "bootstrap" / "stage1.c").read_bytes()
        stage2 = (ROOT / "build" / "bootstrap" / "stage2.c").read_bytes()
        self.assertEqual(stage1, stage2)

    def test_launcher_is_python_free(self) -> None:
        text = (ROOT / "ceru").read_text()
        self.assertNotIn("python3", text.lower())
        self.assertNotIn("sys.path", text)
        self.assertIn("build/selfhost/ceru-self", text)

    def test_launcher_check(self) -> None:
        proc = subprocess.run(
            [str(ROOT / "ceru"), "check", "examples/hello.ceru"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
