from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli

FIXTURE = ROOT / "tests/fixtures/manifest"


class ManifestTests(unittest.TestCase):
    def copy_project(self, td: Path) -> Path:
        target = td / "project"
        shutil.copytree(FIXTURE, target)
        return target / "app"

    def test_lock_is_deterministic_and_build_uses_dependency(self):
        with tempfile.TemporaryDirectory() as td:
            app = self.copy_project(Path(td))
            first = run_cli("lock", str(app), "--json")
            self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
            payload = json.loads(first.stdout)
            self.assertTrue(payload["ok"])
            lock = (app / "cerulean.lock").read_text(encoding="utf-8")
            self.assertIn('source = "../dep"', lock)
            second = run_cli("lock", str(app), "--json")
            self.assertEqual(second.returncode, 0, second.stderr + second.stdout)
            self.assertEqual((app / "cerulean.lock").read_text(encoding="utf-8"), lock)

            exe = Path(td) / "app"
            build = run_cli("build", str(app), "--out", str(exe))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.stdout, "42\n")
            manifest = json.loads(Path(str(exe) + ".manifest.json").read_text())
            self.assertEqual(manifest["package"]["name"], "manifest_app")
            self.assertEqual(manifest["lockfile_hash"], payload["lockfile_hash"])

    def test_stale_lock_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            app = self.copy_project(Path(td))
            lock = run_cli("lock", str(app))
            self.assertEqual(lock.returncode, 0, lock.stderr + lock.stdout)
            dep = app.parent / "dep/src/dep.ceru"
            dep.write_text(dep.read_text() + "\n// changed\n")
            build = run_cli("build", str(app), "--out", str(Path(td) / "app"))
            self.assertNotEqual(build.returncode, 0)
            self.assertTrue("lockfile is stale" in build.stderr + build.stdout or "hash mismatch" in build.stderr + build.stdout)

    def test_add_and_remove_dependency_commands(self):
        with tempfile.TemporaryDirectory() as td:
            app = self.copy_project(Path(td))
            removed = run_cli("remove", "dep", str(app), "--json")
            self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
            self.assertNotIn("dep =", (app / "cerulean.toml").read_text())
            added = run_cli(
                "add", "dep", str(app),
                "--dependency-path", "../dep", "--version", "0.1.0", "--json",
            )
            self.assertEqual(added.returncode, 0, added.stderr + added.stdout)
            self.assertIn("dep =", (app / "cerulean.toml").read_text())
            self.assertIn('source = "../dep"', (app / "cerulean.lock").read_text())

    def test_vendor_copies_local_dependency(self):
        with tempfile.TemporaryDirectory() as td:
            app = self.copy_project(Path(td))
            proc = run_cli("vendor", str(app), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertTrue((app / "vendor/dep/src/dep.ceru").is_file())


if __name__ == "__main__":
    unittest.main()
