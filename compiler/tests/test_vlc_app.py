from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli

APP = ROOT / "examples/vlc_cerulean"
MEDIA = ROOT / "tests/fixtures/media"


class VlcApplicationTests(unittest.TestCase):
    def test_vlc_self_test_and_screenshot_on_both_backends(self):
        with tempfile.TemporaryDirectory() as td:
            for backend in ("llvm", "c"):
                exe = Path(td) / f"vlc-{backend}"
                screenshot = Path(td) / f"vlc-{backend}.png"
                build = run_cli(
                    "build",
                    str(APP),
                    "--out",
                    str(exe),
                    "--backend",
                    backend,
                )
                self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
                run = subprocess.run(
                    [
                        str(exe),
                        "--self-test",
                        "--fixtures",
                        str(MEDIA),
                        "--screenshot",
                        str(screenshot),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
                self.assertIn("track 0: WAV / PCM", run.stdout)
                self.assertIn("track 1: OGG / Vorbis", run.stdout)
                self.assertIn("track 2: MP4 / H.264", run.stdout)
                self.assertIn("duration=2000", run.stdout)
                self.assertIn("screenshot=true", run.stdout)
                self.assertIn("vlc self-test: ok", run.stdout)
                self.assertTrue(screenshot.is_file())
                self.assertGreater(screenshot.stat().st_size, 1000)
                self.assertEqual(screenshot.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
