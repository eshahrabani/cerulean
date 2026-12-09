from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

from helpers import ROOT

SUITE = ROOT / "benchmark" / "native"
RUNNER = SUITE / "run_native_benchmarks.py"
REPORT = SUITE / "results" / "latest.json"
SCHEMA = SUITE / "report.schema.json"


def load_runner():
    spec = importlib.util.spec_from_file_location("cerulean_native_benchmark_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(RUNNER.is_file(), "native benchmark runner is not present")
class NativeBenchmarkDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_runner()

    def test_standard_clbg_tasks_are_present(self):
        expected = {
            "binary_trees",
            "fannkuch_redux",
            "fasta",
            "k_nucleotide",
            "mandelbrot",
            "nbody",
            "pidigits",
            "regex_redux",
            "reverse_complement",
            "spectral_norm",
        }
        self.assertEqual(set(self.runner.CLBG), expected)
        for name, spec in self.runner.CLBG.items():
            self.assertIsInstance(spec["expected"], int, name)
            self.assertTrue((SUITE / "kernels" / spec["source"]).is_file(), name)

    def test_systems_workloads_are_present(self):
        expected = {
            "startup",
            "integer",
            "float",
            "memory",
            "sort",
            "text",
            "map",
            "concurrency",
            "io",
        }
        self.assertEqual(set(self.runner.SYSTEMS), expected)
        self.assertTrue((SUITE / "kernels" / "systems.ceru").is_file())

    def test_suite_is_cerulean_only(self):
        namespace = type(
            "Args",
            (),
            {
                "backend": "c",
                "warmups": 1,
                "repetitions": 7,
                "build_repetitions": 3,
                "no_pin": False,
            },
        )()
        methodology = self.runner.methodology(namespace)
        self.assertEqual(methodology["languages"], ["cerulean"])
        self.assertIn("no other-language benchmark code", methodology["implementation_policy"])
        for spec in self.runner.CLBG.values():
            self.assertTrue(spec["source"].endswith(".ceru"))
        for path in (SUITE / "kernels").iterdir():
            self.assertEqual(path.suffix, ".ceru", path.name)


@unittest.skipUnless(REPORT.is_file(), "native benchmark report is not present")
class NativeBenchmarkReportTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_is_schema_valid(self):
        from jsonschema import Draft202012Validator

        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(self.report)
        self.assertEqual(self.report["schema"], "cerulean.native-benchmark.v1")
        self.assertEqual(self.report["methodology"]["languages"], ["cerulean"])

    def test_every_benchmark_has_validated_samples(self):
        expected_names = set(self.report["benchmarks"][i]["name"] for i in range(len(self.report["benchmarks"])))
        self.assertEqual(len(expected_names), self.report["summary"]["benchmark_count"])
        for item in self.report["benchmarks"]:
            self.assertTrue(item["validated"], item["name"])
            self.assertEqual(item["internal"]["median_ms"] >= 0, True)
            self.assertEqual(item["external"]["median_ms"] >= 0, True)
            self.assertGreaterEqual(len(item["internal"]["samples_ms"]), 1)
            self.assertGreaterEqual(len(item["external"]["samples_ms"]), 1)
            low, high = item["internal"]["bootstrap_95_ci_ms"]
            self.assertLessEqual(low, high)

    def test_compiler_workloads_are_present(self):
        names = {item["name"] for item in self.report["compiler_workloads"]}
        self.assertEqual(names, {"check-self", "check-examples", "emit-self"})
        self.assertGreaterEqual(self.report["builds"].__len__(), 11)

    def test_report_does_not_claim_other_language_baselines(self):
        encoded = json.dumps(self.report)
        self.assertNotIn('"languages": ["c"', encoded)
        self.assertNotIn('"baseline"', encoded)
        self.assertNotIn("rust", encoded.lower())


if __name__ == "__main__":
    unittest.main()
