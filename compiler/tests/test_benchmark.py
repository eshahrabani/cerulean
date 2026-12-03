from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import ROOT

SUITE = ROOT / "benchmark"
REPORT = SUITE / "results/latest.json"
SCHEMA = SUITE / "report.schema.json"
RUNNER = SUITE / "run_benchmarks.py"
LANGUAGES = ("cerulean", "c", "cpp", "rust")


def rust_path() -> str | None:
    env_path = str(Path.home() / ".cargo/bin") + os.pathsep + os.environ.get("PATH", "")
    return shutil.which("rustc", path=env_path)


@unittest.skipUnless(RUNNER.is_file(), "benchmark runner is not present")
class BenchmarkReportTests(unittest.TestCase):
    def test_report_validates_against_schema(self):
        from jsonschema import Draft202012Validator

        report = json.loads(REPORT.read_text(encoding="utf-8"))
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(report)
        self.assertEqual(report["schema"], "cerulean.benchmark.v1")
        self.assertEqual(len(report["kernels"]), len(report["methodology"]["kernels"]))
        self.assertEqual(
            set(report["methodology"]["source_sha256"]), set(LANGUAGES)
        )

    def test_every_kernel_has_matching_language_checksums(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        for kernel in report["kernels"]:
            expected = kernel["expected_checksum"]
            self.assertEqual(set(kernel["checksums"]), set(LANGUAGES), kernel["name"])
            for language in LANGUAGES:
                self.assertEqual(kernel["checksums"][language], expected, kernel["name"])
                measurement = kernel["measurements"][language]
                self.assertIn("external_ms", measurement)
                self.assertGreaterEqual(len(measurement["external_ms"]["samples"]), 1)
                if kernel["internal_timing"]:
                    self.assertIn("internal_ns", measurement)
                    self.assertGreaterEqual(len(measurement["internal_ns"]["samples"]), 1)

    def test_report_has_build_and_summary_data(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        for language in LANGUAGES:
            build = report["builds"][language]
            self.assertGreater(build["median_ms"], 0)
            self.assertGreater(build["binary_bytes"], 0)
            self.assertGreaterEqual(len(build["durations_ms"]), 1)
            self.assertEqual(len(build["durations_ms"]), report["methodology"]["build_repetitions"])
        summary = report["summary"]
        self.assertIsInstance(summary["runtime_target_met"], bool)
        self.assertGreater(summary["runtime_geomean_ratio_vs_best_baseline"], 0)

    def test_runner_rejects_unknown_kernel(self):
        proc = subprocess.run(
            [sys.executable, str(RUNNER), "--validate-only", "--kernels", "not-a-kernel"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("unknown kernels", proc.stderr)


@unittest.skipUnless(RUNNER.is_file(), "benchmark runner is not present")
@unittest.skipUnless(
    shutil.which("gcc") or shutil.which("cc"),
    "C compiler is required for benchmark validation",
)
@unittest.skipUnless(
    shutil.which("g++") or shutil.which("c++"),
    "C++ compiler is required for benchmark validation",
)
@unittest.skipUnless(rust_path(), "Rust compiler is required for benchmark validation")
@unittest.skipUnless(shutil.which("llc"), "LLVM llc is required for benchmark validation")
class BenchmarkValidationTests(unittest.TestCase):
    def test_all_kernels_build_and_match_checksums(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(RUNNER),
                "--validate-only",
                "--quick",
                "--quiet",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        valid = [line for line in proc.stderr.splitlines() if line.startswith("VALID ")]
        self.assertEqual(len(valid), 9 * 4, proc.stderr)


if __name__ == "__main__":
    unittest.main()
