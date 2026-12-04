from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli, validate_diagnostics

BOOTSTRAP = ROOT / "bootstrap"
ENTRY = BOOTSTRAP / "src/main.ceru"
TESTS = BOOTSTRAP / "tests"

try:
    import resource
except ImportError:  # pragma: no cover - non-POSIX
    resource = None


def rel(path: Path | str) -> str:
    return str(Path(path).resolve().relative_to(ROOT))


def _limit_memory() -> None:
    if resource is not None:
        limit = 2 * 1024 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def run_binary(binary: Path, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(binary), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        preexec_fn=_limit_memory,
    )


@unittest.skipIf(os.environ.get("CERULEAN_SKIP_BOOTSTRAP") == "1", "bootstrap tests disabled")
@unittest.skipUnless(shutil.which("cc") or shutil.which("gcc") or shutil.which("clang"), "no C compiler")
class BootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp(prefix="bootstrap-", dir=str(ROOT / "build")))
        cls.stage0 = cls.out / "ceru-self0"
        proc = run_cli("build", rel(ENTRY), "--backend", "c", "--out", rel(cls.stage0))
        if proc.returncode != 0:
            raise AssertionError(f"stage 0 build failed:\n{proc.stdout}\n{proc.stderr}")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_stage0_checks_itself_and_negatives(self):
        proc = run_binary(self.stage0, "check", rel(ENTRY))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("check: ok", proc.stdout)

        expected = {
            "err_arity.ceru": "E0208",
            "err_borrow_move.ceru": "E0303",
            "err_borrow_mut.ceru": "E0305",
            "err_borrow_temp.ceru": "E0314",
            "err_builtin_arity.ceru": "E0208",
            "err_cast.ceru": "E0601",
            "err_cond.ceru": "E0201",
            "err_field.ceru": "E0203",
            "err_init.ceru": "E0302",
            "err_inout.ceru": "E0308",
            "err_match.ceru": "E0204",
            "err_move.ceru": "E0301",
            "err_mut.ceru": "E0308",
            "err_return_view.ceru": "E0304",
            "err_name.ceru": "E0102",
            "err_take.ceru": "E0307",
        }
        for name, code in expected.items():
            proc = run_binary(self.stage0, "check", rel(TESTS / name))
            self.assertNotEqual(proc.returncode, 0, name)
            self.assertIn(code, proc.stderr, name)

    def test_fixpoint_and_stage2_execution(self):
        stage1 = self.out / "stage1"
        proc = run_binary(self.stage0, "build", rel(ENTRY), "--out", rel(stage1))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        proc = run_binary(stage1, "check", rel(ENTRY))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        stage2 = self.out / "stage2"
        proc = run_binary(stage1, "build", rel(ENTRY), "--out", rel(stage2))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        stage1_c = Path(str(stage1) + ".c").read_bytes()
        stage2_c = Path(str(stage2) + ".c").read_bytes()
        self.assertEqual(stage1_c, stage2_c, "bootstrap fixpoint failed: generated C differs")

        hello = self.out / "ok_hello"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_hello.ceru"), "--out", rel(hello))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(hello)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "hello, cerulean")

        feature = self.out / "ok_features"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_features.ceru"), "--out", rel(feature))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(feature)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.splitlines(), ["3,4;1,2; total=10 area=15 a=1", "positive"])

        casts = self.out / "ok_casts"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_casts.ceru"), "--out", rel(casts))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(casts)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "casts ok")

        interfaces = self.out / "ok_interfaces"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_interfaces.ceru"), "--out", rel(interfaces))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(interfaces)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "9.14 7")

        deferred = self.out / "ok_deferred"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_deferred.ceru"), "--out", rel(deferred))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(deferred)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "1")

        borrow_end = self.out / "ok_borrow_end"
        proc = run_binary(stage2, "build", rel(TESTS / "ok_borrow_end.ceru"), "--out", rel(borrow_end))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(borrow_end)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_stage0_json_diagnostics(self):
        import json

        proc = run_binary(self.stage0, "check", rel(ROOT / "examples/hello.ceru"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        validate_diagnostics(doc)
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["diagnostics"], [])

        bad = self.out / "bad.ceru"
        bad.write_text("module bad;\nfn main(_caps: Caps) { let x = missing; }\n", encoding="utf-8")
        proc = run_binary(self.stage0, "check", rel(bad), "--json")
        self.assertEqual(proc.returncode, 1)
        doc = json.loads(proc.stdout)
        validate_diagnostics(doc)
        self.assertFalse(doc["ok"])
        self.assertTrue(doc["diagnostics"])

    def test_stage0_builds_runtime_kernel(self):
        stage1 = self.out / "kernel-stage1"
        proc = run_binary(self.stage0, "build", rel(ENTRY), "--out", rel(stage1))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stage2 = self.out / "kernel-stage2"
        proc = run_binary(stage1, "build", rel(ENTRY), "--out", rel(stage2))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        kernel = self.out / "bench-kernel"
        proc = run_binary(
            stage2,
            "build",
            rel(ROOT / "benchmark/kernels/cerulean/all.ceru"),
            "--out",
            rel(kernel),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for domain, expected in (("integer", "999999000045"), ("float", "1498499500")):
            run = subprocess.run(
                [str(kernel), domain], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=60
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            fields = run.stdout.split()
            self.assertEqual(fields[0], "RESULT")
            self.assertEqual(fields[1], expected)

    def test_stage0_supports_c_ffi(self):
        exe = self.out / "ffi-c"
        proc = run_binary(self.stage0, "build", rel(ROOT / "examples/ffi-c.ceru"), "--out", rel(exe))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(exe)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "3.0")

    def test_stage0_rejects_unsupported_foreign(self):
        proc = run_binary(
            self.stage0,
            "build",
            rel(ROOT / "examples/ffi-rust.ceru"),
            "--out",
            rel(self.out / "ffi-rust"),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("E0809", proc.stderr)


if __name__ == "__main__":
    unittest.main()
