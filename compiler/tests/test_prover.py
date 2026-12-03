from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from helpers import run_cli

PROVED = '''module probe;

fn inc(x: i32) -> i32
  requires x >= 0
  ensures result >= 1
{
    return x + 1;
}

fn main(_caps: Caps) {
    print(f"{inc(3)}");
}
'''

COUNTEREXAMPLE = '''module probe;

fn bad(x: i32) -> i32
  requires x > 0
  ensures result > 1
{
    return x;
}

fn main(_caps: Caps) {
    print(f"{bad(2)}");
}
'''

UNKNOWN = '''module probe;

fn weird(x: i32) -> i32
  requires x > 0
  ensures result > 0
{
    var total = x;
    while (total > 0) {
        total -= 1;
    }
    return total;
}

fn main(_caps: Caps) {
    print(f"{weird(2)}");
}
'''


class ProverTests(unittest.TestCase):
    def run_prove(self, source: str) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "probe.ceru"
            path.write_text(source)
            proc = run_cli("prove", str(path), "--json")
            return proc.returncode, json.loads(proc.stdout)

    def test_proves_linear_postcondition(self):
        code, payload = self.run_prove(PROVED)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["schema"], "cerulean.prove.v1")
        self.assertEqual(payload["results"][0]["status"], "proved")

    def test_reports_structured_counterexample(self):
        code, payload = self.run_prove(COUNTEREXAMPLE)
        self.assertEqual(code, 1, payload)
        result = payload["results"][0]
        self.assertEqual(result["status"], "counterexample")
        self.assertEqual(result["counterexample"], {"x": 1})

    def test_reports_unknown_for_unsupported_control_flow(self):
        code, payload = self.run_prove(UNKNOWN)
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload["results"][0]["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
