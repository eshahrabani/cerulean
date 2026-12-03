from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli

SOURCE = '''module parallel_probe;

import std.time;

fn pause(clock: Clock) {
    time.sleep(clock, time.millis(400));
}

fn main(caps: Caps) {
    let start = time.now(caps.clock);
    let _ = caps.spawn.scope(|s| {
        let a = s.task(|| pause(caps.clock));
        let b = s.task(|| pause(caps.clock));
        let _ = a.join();
        let _ = b.join();
    });
    let end = time.now(caps.clock);
    let elapsed = time.elapsed(start, end);
    print(f"{elapsed.nanos}");
}
'''


class ParallelExecutionTests(unittest.TestCase):
    def test_scope_tasks_overlap(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "parallel_probe.ceru"
            path.write_text(SOURCE)
            for backend in ("llvm", "c"):
                exe = Path(td) / f"parallel-{backend}"
                build = run_cli("build", str(path), "--out", str(exe), "--backend", backend)
                self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
                run = subprocess.run([str(exe)], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                elapsed = int(run.stdout.strip())
                self.assertLess(elapsed, 700_000_000, f"tasks did not overlap on {backend}: {elapsed} ns")

    def test_checked_in_concurrency_example_still_runs(self):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "concurrency"
            build = run_cli("build", str(ROOT / "examples/concurrency.ceru"), "--out", str(exe))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "10\n")


if __name__ == "__main__":
    unittest.main()
