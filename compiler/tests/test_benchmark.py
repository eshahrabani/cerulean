from __future__ import annotations

import importlib.util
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


def load_runner():
    spec = importlib.util.spec_from_file_location("cerulean_benchmark_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        self.assertEqual(report["schema"], "cerulean.benchmark.v2")
        self.assertEqual(len(report["kernels"]), len(report["methodology"]["kernels"]))
        self.assertEqual(
            set(report["methodology"]["source_sha256"]), set(LANGUAGES)
        )
        self.assertEqual(report["methodology"]["confidence_level"], 0.95)
        self.assertGreaterEqual(report["methodology"]["bootstrap_rounds"], 1000)
        self.assertEqual(report["methodology"]["alpha"], 0.05)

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
                for stats_name in ("external_ms", "internal_ns"):
                    if stats_name not in measurement:
                        continue
                    stats = measurement[stats_name]
                    self.assertEqual(stats["n"], len(stats["samples"]))
                    self.assertLessEqual(stats["ci95"][0], stats["ci95"][1])
                    self.assertGreaterEqual(stats["iqr"], 0)
                    self.assertGreaterEqual(stats["median_abs_dev"], 0)
                    self.assertGreaterEqual(stats["cv"], 0)
                if kernel["internal_timing"]:
                    self.assertIn("internal_ns", measurement)
                    self.assertGreaterEqual(len(measurement["internal_ns"]["samples"]), 1)

    def test_report_has_paired_statistics(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        for kernel in report["kernels"]:
            self.assertTrue(kernel["best_baseline_language"] in ("c", "rust"))
            for baseline in ("c", "cpp", "rust"):
                comparison = kernel["comparisons"][baseline]
                self.assertEqual(comparison["baseline"], baseline)
                self.assertGreaterEqual(comparison["n_pairs"], 2)
                self.assertLessEqual(
                    comparison["median_ratio_ci95"][0],
                    comparison["median_ratio_ci95"][1],
                )
                self.assertGreaterEqual(comparison["p_value"], 0.0)
                self.assertLessEqual(comparison["p_value"], 1.0)
                self.assertGreaterEqual(
                    comparison["p_value_holm"], comparison["p_value"]
                )
                self.assertLessEqual(comparison["p_value_holm"], 1.0)
                self.assertEqual(
                    comparison["significant_holm_0_05"],
                    comparison["p_value_holm"] <= 0.05,
                )
                self.assertGreaterEqual(
                    comparison["effect_size_rank_biserial"], -1.0
                )
                self.assertLessEqual(
                    comparison["effect_size_rank_biserial"], 1.0
                )
                self.assertIn(comparison["direction"], ("faster", "slower", "tie"))
        summary = report["summary"]
        primary = summary["primary_comparisons"]
        self.assertEqual(primary["tests"], 9 * 2)
        self.assertEqual(
            primary["significant_faster"]
            + primary["significant_slower"]
            + primary["not_significant"],
            primary["tests"],
        )
        self.assertEqual(len(summary["runtime_geomean_ratio_ci95"]), 2)
        self.assertLessEqual(
            summary["runtime_geomean_ratio_ci95"][0],
            summary["runtime_geomean_ratio_ci95"][1],
        )

    def test_markdown_reports_statistics(self):
        markdown = (SUITE / "results/latest.md").read_text(encoding="utf-8")
        for phrase in (
            "Paired comparisons",
            "95% CI",
            "p (Holm)",
            "Effect sizes",
            "Holm-Bonferroni",
            "Stopping rule",
        ):
            self.assertIn(phrase, markdown)

    def test_report_has_build_and_summary_data(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        for language in LANGUAGES:
            build = report["builds"][language]
            self.assertGreater(build["median_ms"], 0)
            self.assertGreater(build["binary_bytes"], 0)
            self.assertGreaterEqual(len(build["durations_ms"]), 1)
            self.assertEqual(len(build["durations_ms"]), report["methodology"]["build_repetitions"])
            self.assertGreaterEqual(build["mean_ms"], build["median_ms"] * 0.5)
            self.assertGreaterEqual(build["stdev_ms"], 0)
            self.assertEqual(len(build["ci95_ms"]), 2)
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
class BenchmarkStatisticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_runner()

    def test_exact_wilcoxon_known_boundaries(self):
        all_shifted = self.runner.exact_wilcoxon_signed_rank(
            [2.0] * 5, [1.0] * 5
        )
        self.assertEqual(all_shifted["p_value"], 2.0 / 2**5)
        self.assertEqual(all_shifted["effect_size_rank_biserial"], 1.0)
        identical = self.runner.exact_wilcoxon_signed_rank(
            [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]
        )
        self.assertEqual(identical["p_value"], 1.0)
        self.assertEqual(identical["n_nonzero"], 0)
        self.assertEqual(identical["zero_differences"], 3)

    def test_holm_adjustment_is_monotone_and_capped(self):
        adjusted = self.runner.holm_adjust({"a": 0.01, "b": 0.04, "c": 0.03})
        self.assertEqual(adjusted, {"a": 0.03, "c": 0.06, "b": 0.06})
        self.assertTrue(all(value <= 1.0 for value in adjusted.values()))

    def test_bootstrap_interval_is_ordered_and_deterministic(self):
        samples = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
        first = self.runner.bootstrap_ci(samples, seed=7, rounds=500)
        second = self.runner.bootstrap_ci(samples, seed=7, rounds=500)
        self.assertEqual(first, second)
        self.assertLessEqual(first[0], first[1])
        self.assertLessEqual(first[0], 4.0)
        self.assertGreaterEqual(first[1], 4.0)

    def test_paired_comparison_reports_ratio_ci_and_effect(self):
        comparison = self.runner.paired_comparison(
            [2.0, 2.1, 1.9, 2.2, 2.0],
            [1.0, 1.1, 0.9, 1.2, 1.0],
            baseline_name="c",
            domain="integer",
            metric="internal_ns",
            family="primary",
        )
        self.assertEqual(comparison["n_pairs"], 5)
        self.assertGreater(comparison["median_ratio"], 1.0)
        self.assertLessEqual(
            comparison["median_ratio_ci95"][0],
            comparison["median_ratio_ci95"][1],
        )
        self.assertGreaterEqual(comparison["effect_size_rank_biserial"], 0.0)
        self.assertEqual(comparison["direction"], "slower")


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
