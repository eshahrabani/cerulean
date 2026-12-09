from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli


def gtk_available() -> bool:
    if not shutil.which("pkg-config") or not (shutil.which("cc") or shutil.which("gcc")):
        return False
    return subprocess.run(["pkg-config", "--exists", "gtk4"]).returncode == 0


@unittest.skipUnless(gtk_available(), "GTK4 development files are required")
class GuiApplicationTests(unittest.TestCase):
    def test_gui_app_builds_and_self_tests(self):
        with tempfile.TemporaryDirectory() as td:
            for backend in ("llvm", "c"):
                exe = Path(td) / f"gui_studio_{backend}"
                proc = run_cli(
                    "build",
                    str(ROOT / "examples/gui_studio"),
                    "--out",
                    str(exe),
                    "--backend",
                    backend,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                run = subprocess.run([str(exe), "--self-test"], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("gui self-test: ok", run.stdout)


if __name__ == "__main__":
    unittest.main()
