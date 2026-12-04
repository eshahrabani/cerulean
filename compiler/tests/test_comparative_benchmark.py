from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

from helpers import ROOT

SUITE = ROOT / "benchmark" / "comparative"
RUNNER = SUITE / "run_comparative_benchmarks.py"
REPORT = SUITE / "results" / "latest.json"
SCHEMA = SUITE / "report.schema.json"


def load_runner():
    spec = importlib.util.spec_from_file_location("cerulean_comparative_benchmark_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(RUNNER.is_file(), "comparative benchmark runner is not present")
class ComparativeBenchmarkDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_runner()

    def test_major_language_set_is_fixed(self):
        expected = {
            "python", "c", "java", "cpp", "csharp", "javascript", "r", "go", "rust", "php",
        }
        self.assertEqual(set(self.runner.LANGUAGE_SELECTION), expected)
        self.assertEqual(len(self.runner.LANGUAGE_SELECTION), 10)
        for lang in self.runner.LANGUAGE_SELECTION:
            self.assertIn(lang, self.runner.LANGUAGES)
            source = SUITE / self.runner.LANGUAGES[lang]["source"]
            self.assertTrue(source.is_file(), source)

    def test_all_workloads_have_implementations(self):
        self.assertEqual(len(self.runner.CLBG), 10)
        self.assertEqual(len(self.runner.SYSTEMS), 9)
        self.assertEqual(len(self.runner.ALL_DOMAINS), 19)
        for lang in self.runner.LANGUAGE_SELECTION:
            source = SUITE / self.runner.LANGUAGES[lang]["source"]
            text = source.read_text(encoding="utf-8")
            for domain in self.runner.ALL_DOMAINS:
                self.assertIn(domain, text, f"{lang}: missing {domain}")

    def test_checksums_match_native_suite(self):
        native = self.runner.CLBG
        self.assertEqual(native["binary_trees"]["expected"], 14272324)
        self.assertEqual(native["fannkuch_redux"]["expected"], 1616)
        self.assertEqual(native["nbody"]["expected"], -169079859)
        self.assertEqual(native["regex_redux"]["expected"], 118192453639518276)
        self.assertEqual(self.runner.SYSTEMS["integer"]["expected"], 999999000045)
        self.assertEqual(self.runner.SYSTEMS["concurrency"]["expected"], 19199034)


@unittest.skipUnless(REPORT.is_file() and SCHEMA.is_file(), "comparative report is not present")
class ComparativeBenchmarkReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_report_is_schema_valid(self):
        from jsonschema import Draft202012Validator

        Draft202012Validator(self.schema).validate(self.report)

    def test_report_covers_every_language_and_workload(self):
        self.assertEqual(self.report["summary"]["language_count"], 11)
        self.assertEqual(self.report["summary"]["benchmark_count"], 19)
        self.assertEqual(len(self.report["languages"]), 11)
        self.assertEqual(len(self.report["benchmarks"]), 19)
        for item in self.report["benchmarks"]:
            self.assertTrue(item["validated"])
            self.assertEqual(len(item["results"]), 11)

    def test_cerulean_is_reference_and_ratios_are_positive(self):
        self.assertEqual(self.report["summary"]["reference"], "cerulean")
        self.assertAlmostEqual(
            self.report["summary"]["per_language"]["cerulean"]["geometric_mean_slowdown"],
            1.0,
            places=6,
        )
        for item in self.report["benchmarks"]:
            for result in item["results"].values():
                self.assertGreater(result["comparison_median_ms"], 0)
                self.assertGreater(result["slowdown_vs_cerulean"], 0)

    def test_selection_exclusions_are_recorded(self):
        skipped = {item["language"] for item in self.report["skipped"]}
        self.assertIn("sql", skipped)
        self.assertIn("visual_basic", skipped)

    def test_markdown_report_is_present(self):
        text = (SUITE / "results" / "latest.md").read_text(encoding="utf-8")
        self.assertIn("Geometric-mean slowdown vs Cerulean", text)
        self.assertIn("Per-workload medians", text)
        self.assertIn("Python", text)


if __name__ == "__main__":
    unittest.main()
