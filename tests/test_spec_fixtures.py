#!/usr/bin/env python3
"""Validate normative specification fixture and catalog consistency."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "spec" / "fixtures"
CATALOG = ROOT / "spec" / "diagnostics" / "catalog.md"
SCHEMA = ROOT / "spec" / "diagnostics.schema.json"


def diagnostic_fixtures() -> list[tuple[Path, dict]]:
    fixtures = []
    for path in sorted(FIXTURES.glob("*.json")):
        doc = json.loads(path.read_text())
        if doc.get("schema") == "cerulean.diagnostics.v1":
            fixtures.append((path, doc))
    return fixtures


class SpecFixtureTests(unittest.TestCase):
    def test_diagnostic_fixtures_are_catalogued(self) -> None:
        catalog = CATALOG.read_text()
        fixtures = diagnostic_fixtures()
        self.assertGreaterEqual(len(fixtures), 5)
        required = {
            "code",
            "severity",
            "category",
            "message",
            "primary",
            "labels",
            "rule",
            "fixes",
            "docs",
        }
        for path, doc in fixtures:
            self.assertIn("diagnostics", doc, path.name)
            self.assertEqual(doc["schema"], "cerulean.diagnostics.v1", path.name)
            self.assertIsInstance(doc["ok"], bool, path.name)
            for diagnostic in doc["diagnostics"]:
                self.assertTrue(required <= diagnostic.keys(), path.name)
                self.assertIn(diagnostic["severity"], {"error", "warning", "note"}, path.name)
                self.assertIsInstance(diagnostic["labels"], list, path.name)
                self.assertIsInstance(diagnostic["fixes"], list, path.name)
                self.assertIn("file", diagnostic["primary"], path.name)
                code = diagnostic["code"]
                self.assertRegex(code, r"^[A-Z][0-9]{4}$")
                self.assertIn(f"| `{code}` |", catalog, f"{path.name}: {code}")
                self.assertEqual(
                    diagnostic.get("docs"), f"ceru://diagnostics/{code}", path.name
                )

    def test_diagnostic_fixtures_schema_valid(self) -> None:
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(SCHEMA.read_text())
        validator = jsonschema.Draft202012Validator(schema)
        for path, doc in diagnostic_fixtures():
            errors = sorted(validator.iter_errors(doc), key=lambda error: list(error.path))
            self.assertEqual(errors, [], f"{path.name}: {errors}")
        self.assertTrue(re.search(r"E0613", CATALOG.read_text()))


if __name__ == "__main__":
    unittest.main()
