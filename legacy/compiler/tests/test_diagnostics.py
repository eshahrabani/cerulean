from __future__ import annotations

import json
import unittest
from pathlib import Path

from helpers import ROOT, validate_diagnostics, validate_verify

from ceru.diag import DiagnosticSink, Diagnostic, _CATEGORY_RULES
from ceru.source import Source, SourceMap, Span


class DiagnosticTests(unittest.TestCase):
    def test_spec_fixtures_validate(self):
        validate_diagnostics(json.loads((ROOT / "spec/fixtures/e0305.json").read_text()))
        validate_diagnostics(json.loads((ROOT / "spec/fixtures/e0809.json").read_text()))
        validate_diagnostics(json.loads((ROOT / "spec/fixtures/diagnostics-empty.json").read_text()))
        validate_verify(json.loads((ROOT / "spec/fixtures/verify-minimal.json").read_text()))

    def test_sink_sorts_and_deduplicates(self):
        sources = SourceMap()
        sources.add(Source("a.ceru", "module a;\n"))
        sink = DiagnosticSink(max_errors=None)
        span = Span("a.ceru", 0, 6)
        sink.error("E0201", "same", span)
        sink.error("E0201", "same", span)
        sink.warning("W0201", "wide", span)
        self.assertEqual(len(sink.diagnostics), 2)
        doc = sink.to_json(sources)
        validate_diagnostics(doc)
        self.assertEqual(doc["summary"], {"errors": 1, "warnings": 1})
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0201", "W0201"])

    def test_max_errors_limits_output_but_not_summary(self):
        sources = SourceMap()
        sources.add(Source("a.ceru", "module a;\n"))
        sink = DiagnosticSink(max_errors=1)
        for i in range(3):
            sink.error("E0201", f"error {i}", Span("a.ceru", i, i + 1))
        doc = sink.to_json(sources)
        validate_diagnostics(doc)
        self.assertEqual(len(doc["diagnostics"]), 1)
        self.assertEqual(doc["summary"]["errors"], 3)

    def test_catalog_covers_emitted_codes(self):
        root = ROOT / "spec/diagnostics/catalog.md"
        text = root.read_text(encoding="utf-8")
        missing = [code for code in _CATEGORY_RULES if code not in text]
        self.assertEqual(missing, [])

    def test_span_line_column(self):
        sources = SourceMap()
        sources.add(Source("a.ceru", "module a;\nfn f() {}\n"))
        sink = DiagnosticSink(max_errors=None)
        sink.error("E0201", "x", Span("a.ceru", 16, 17))
        doc = sink.to_json(sources)
        primary = doc["diagnostics"][0]["primary"]
        self.assertEqual(primary["line"], 2)
        self.assertGreaterEqual(primary["column"], 1)


if __name__ == "__main__":
    unittest.main()
