from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli, validate_diagnostics, validate_verify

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
            "err_bound.ceru": "E0207",
            "err_contract_type.ceru": "E0401",
            "err_borrow_mut.ceru": "E0305",
            "err_borrow_temp.ceru": "E0314",
            "err_bind_view.ceru": "E0309",
            "err_builtin_arity.ceru": "E0208",
            "err_cast.ceru": "E0601",
            "err_cond.ceru": "E0201",
            "err_field.ceru": "E0203",
            "err_impure_contract.ceru": "E0402",
            "err_init.ceru": "E0302",
            "err_inout.ceru": "E0308",
            "err_interface.ceru": "E0110",
            "err_interface_signature.ceru": "E0110",
            "err_match.ceru": "E0204",
            "err_missing_return.ceru": "E0209",
            "err_move.ceru": "E0301",
            "err_no_alloc.ceru": "E0406",
            "err_old_requires.ceru": "E0410",
            "err_no_alloc_transitive.ceru": "E0406",
            "err_no_panic.ceru": "E0407",
            "err_no_panic_transitive.ceru": "E0407",
            "err_move_index.ceru": "E0313",
            "err_partial_move.ceru": "E0301",
            "err_pure.ceru": "E0408",
            "err_pure_transitive.ceru": "E0408",
            "err_mut.ceru": "E0308",
            "err_return_view.ceru": "E0304",
            "err_shadow.ceru": "E0105",
            "err_store_view.ceru": "E0310",
            "err_view_assign.ceru": "E0310",
            "err_name.ceru": "E0102",
            "err_naming.ceru": "E0113",
            "err_take.ceru": "E0307",
            "err_unknown_method.ceru": "E0102",
            "err_unused.ceru": "E0112",
            "err_view_borrow.ceru": "E0309",
            "err_view_take.ceru": "E0309",
        }
        for name, code in expected.items():
            proc = run_binary(self.stage0, "check", rel(TESTS / name))
            self.assertNotEqual(proc.returncode, 0, name)
            self.assertIn(code, proc.stderr, name)

    def test_fixpoint_and_stage2_execution(self):
        stage1 = self.out / "stage1"
        proc = run_binary(self.stage0, "build", rel(ENTRY), "--backend", "c", "--out", rel(stage1))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        proc = run_binary(stage1, "check", rel(ENTRY))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        stage2 = self.out / "stage2"
        proc = run_binary(stage1, "build", rel(ENTRY), "--backend", "c", "--out", rel(stage2))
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

    def test_stage0_narrowing_and_cfg(self):
        for name in ("ok_narrow.ceru", "ok_cfg.ceru"):
            proc = run_binary(self.stage0, "check", rel(TESTS / name))
            self.assertEqual(proc.returncode, 0, (name, proc.stderr))

    def test_stage0_private_cross_module(self):
        td = self.out / "private-check"
        td.mkdir()
        (td / "a.ceru").write_text("module a;\nfn secret() -> i32 { return 1; }\n", encoding="utf-8")
        (td / "b.ceru").write_text(
            'module b;\nimport a;\nfn main(_caps: Caps) { print(f"{a.secret()}"); }\n',
            encoding="utf-8",
        )
        proc = run_binary(self.stage0, "check", rel(td))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("E0111", proc.stderr)

    def test_stage0_generic_bound_method(self):
        exe = self.out / "bound-method"
        proc = run_binary(self.stage0, "build", rel(TESTS / "ok_bound_method.ceru"), "--out", rel(exe))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(exe)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "12.56")

    def test_stage0_must_use_warning(self):
        import json

        path = self.out / "must_use.ceru"
        path.write_text(
            'module must_use;\n'
            '@must_use\n'
            'fn f() -> i32 { return 1; }\n'
            'fn main(_caps: Caps) { f(); }\n',
            encoding="utf-8",
        )
        proc = run_binary(self.stage0, "check", rel(path), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        validate_diagnostics(doc)
        self.assertTrue(any(item["code"] == "W0102" and item["severity"] == "warning" for item in doc["diagnostics"]))
        proc = run_binary(self.stage0, "verify", rel(path), "--json")
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        validate_verify(report)
        self.assertFalse(report["ok"])
        self.assertFalse(report["checks"]["contracts"]["ok"])

    def test_stage0_partial_field_moves(self):
        exe = self.out / "partial-move"
        proc = run_binary(self.stage0, "build", rel(TESTS / "ok_partial_move.ceru"), "--out", rel(exe))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        run = subprocess.run(
            [str(exe)], cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=30
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "ab")

    def test_stage0_capability_policy(self):
        import json

        path = self.out / "policy.ceru"
        path.write_text(
            'module policy;\n'
            'fn read(fs: Fs) -> Result[Text, IoError] { return fs.read_text("x"); }\n'
            'fn main(caps: Caps) { print(read(caps.fs)); }\n',
            encoding="utf-8",
        )
        proc = run_binary(self.stage0, "check", rel(path), "--deny", "fs", "--json")
        self.assertEqual(proc.returncode, 1)
        doc = json.loads(proc.stdout)
        validate_diagnostics(doc)
        self.assertFalse(doc["ok"])
        self.assertTrue(any(item["code"] == "E0502" for item in doc["diagnostics"]))

    def test_stage0_formats_and_verifies(self):
        import json

        path = self.out / "format.ceru"
        path.write_text(
            'module format;\nfn main(_caps: Caps) {\n  print("ok");\n}\n',
            encoding="utf-8",
        )
        proc = run_binary(self.stage0, "fmt", "--check", rel(path))
        self.assertEqual(proc.returncode, 1)
        proc = run_binary(self.stage0, "fmt", rel(path))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('    print("ok");', path.read_text(encoding="utf-8"))
        proc = run_binary(self.stage0, "fmt", "--check", rel(path))
        self.assertEqual(proc.returncode, 0, proc.stderr)

        proc = run_binary(self.stage0, "verify", rel(path), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        validate_verify(report)
        self.assertTrue(report["ok"])
        self.assertTrue(report["checks"]["fmt"]["ok"])

        bad = self.out / "bad.ceru"
        bad.write_text('module bad;\nfn main(_caps: Caps) {\n  print("bad");\n}\n', encoding="utf-8")
        proc = run_binary(self.stage0, "verify", rel(bad), "--json")
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        validate_verify(report)
        self.assertFalse(report["ok"])
        self.assertFalse(report["checks"]["fmt"]["ok"])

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
        proc = run_binary(self.stage0, "build", rel(ENTRY), "--backend", "c", "--out", rel(stage1))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stage2 = self.out / "kernel-stage2"
        proc = run_binary(stage1, "build", rel(ENTRY), "--backend", "c", "--out", rel(stage2))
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
            "--backend",
            "c",
            "--out",
            rel(self.out / "ffi-rust"),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("E0809", proc.stderr)


if __name__ == "__main__":
    unittest.main()
