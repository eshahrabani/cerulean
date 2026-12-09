from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from helpers import (
    ROOT,
    canonical_copy,
    jsonschema_available,
    run_cli,
    validate_attest,
    validate_identity,
    validate_patch,
    validate_slice,
)

SCHEMA_SKIP = unittest.skipUnless(jsonschema_available(), "jsonschema is not installed")


def _json(proc, expect: int = 0):
    assert proc.returncode == expect, (proc.returncode, proc.stdout, proc.stderr)
    return json.loads(proc.stdout)


class IdentityTests(unittest.TestCase):
    def test_identity_is_deterministic(self):
        first = run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--all", "--json")
        second = run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--all", "--json")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        doc = json.loads(first.stdout)
        self.assertEqual(doc["schema"], "cerulean.identity.v1")
        self.assertTrue(doc["ok"])
        self.assertTrue(doc["program_hash"].startswith("sha256:"))
        self.assertIn("contracts.withdraw", doc["symbols"])
        self.assertFalse(any(name.startswith("std.") for name in doc["symbols"]))

    def test_identity_matches_context(self):
        identity = _json(run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw", "--json"))
        context = _json(run_cli("context", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw"))
        self.assertEqual(identity["symbols"]["contracts.withdraw"], context["symbol_hash"])
        self.assertEqual(identity["program_hash"], context["program_hash"])

    def test_identity_unknown_and_ambiguous(self):
        unknown = run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--for", "nope", "--json")
        doc = _json(unknown, expect=1)
        self.assertFalse(doc["ok"])
        self.assertEqual(doc["symbols"], {})
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0102"])
        self.assertIn("nope", doc["diagnostics"][0]["message"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.ceru").write_text("module a;\n\nfn shared() {}\n")
            (root / "b.ceru").write_text("module b;\n\nfn shared() {}\n")
            ambiguous = run_cli("identity", str(root), "--for", "shared", "--json")
            doc = _json(ambiguous, expect=1)
            self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0102"])
            message = doc["diagnostics"][0]["message"]
            self.assertIn("a.shared", message)
            self.assertIn("b.shared", message)

    def test_identity_matches_slice(self):
        identity = _json(run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw", "--json"))
        slice_doc = _json(run_cli("slice", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw", "--json"))
        self.assertTrue(slice_doc["complete"])
        self.assertEqual(identity["symbols"]["contracts.withdraw"], slice_doc["files"][0]["symbols"]["contracts.withdraw"])
        self.assertEqual(slice_doc["interface_hash"], slice_doc["certificate"]["target_interface_hash"])
        self.assertEqual(identity["program_hash"], slice_doc["program_hash"])

    @SCHEMA_SKIP
    def test_identity_schema(self):
        doc = _json(run_cli("identity", str(ROOT / "examples/contracts.ceru"), "--all", "--json"))
        validate_identity(doc)
        fixture = json.loads((ROOT / "spec/fixtures/identity-minimal.json").read_text())
        validate_identity(fixture)


class SliceTests(unittest.TestCase):
    def test_slice_overview_withdraw(self):
        doc = _json(run_cli("slice", str(ROOT / "examples/overview.ceru"), "--for", "withdraw", "--json"))
        self.assertTrue(doc["ok"])
        self.assertTrue(doc["complete"])
        self.assertTrue(doc["certificate"]["standalone_ok"])
        text = doc["files"][0]["text"]
        self.assertIn("struct Account", text)
        self.assertIn("enum BankError", text)
        self.assertNotIn("fn main", text)
        self.assertEqual(doc["target"], "overview.withdraw")

    def test_slice_recompiles_standalone(self):
        doc = _json(run_cli("slice", str(ROOT / "examples/overview.ceru"), "--for", "withdraw", "--json"))
        with tempfile.TemporaryDirectory() as td:
            for item in doc["files"]:
                target = Path(td) / item["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(item["text"], encoding="utf-8")
            check = run_cli("check", td)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_slice_out_refuses_nonempty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "occupied"
            target.mkdir()
            (target / "keep.txt").write_text("keep")
            proc = run_cli(
                "slice", str(ROOT / "examples/overview.ceru"), "--for", "withdraw", "--out", str(target), "--json"
            )
            doc = _json(proc, expect=1)
            self.assertFalse(doc["ok"])
            self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0905"])
            self.assertEqual((target / "keep.txt").read_text(), "keep")
            self.assertEqual(sorted(p.name for p in target.iterdir()), ["keep.txt"])

    def test_slice_out_writes_tree(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "slice"
            proc = run_cli(
                "slice", str(ROOT / "examples/overview.ceru"), "--for", "withdraw", "--out", str(target), "--json"
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((target / "overview.ceru").is_file())
            self.assertEqual(run_cli("check", str(target)).returncode, 0)

    def test_slice_budget_reports_over_budget(self):
        doc = _json(
            run_cli("slice", str(ROOT / "examples/overview.ceru"), "--for", "withdraw", "--budget", "1", "--json")
        )
        self.assertTrue(doc["over_budget"])
        self.assertTrue(doc["complete"])
        self.assertEqual(len(doc["files"]), 1)
        self.assertIn("fn withdraw", doc["files"][0]["text"])

    def test_slice_reports_incomplete(self):
        proc = run_cli("slice", "tests/fixtures/manifest/app", "--for", "main.main", "--json")
        doc = _json(proc)
        self.assertTrue(doc["ok"])
        self.assertFalse(doc["complete"])
        self.assertFalse(doc["certificate"]["standalone_ok"])
        required = run_cli("slice", "tests/fixtures/manifest/app", "--for", "main.main", "--require-complete", "--json")
        rejected = _json(required, expect=1)
        self.assertFalse(rejected["ok"])
        self.assertEqual([d["code"] for d in rejected["diagnostics"]], ["E0905"])

    def test_slice_unknown_symbol(self):
        proc = run_cli("slice", str(ROOT / "examples/overview.ceru"), "--for", "nope", "--json")
        doc = _json(proc, expect=1)
        self.assertFalse(doc["ok"])
        self.assertFalse(doc["complete"])
        self.assertEqual(doc["files"], [])
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0102"])

    @SCHEMA_SKIP
    def test_slice_schema(self):
        doc = _json(run_cli("slice", str(ROOT / "examples/contracts.ceru"), "--for", "withdraw", "--tests", "--json"))
        validate_slice(doc)
        fixture = json.loads((ROOT / "spec/fixtures/slice-minimal.json").read_text())
        validate_slice(fixture)


SHOP = """module shop;

pub struct Cart {
    items: u64,
}

enum CartError {
    Overflow,
}

pub fn add(cart: inout Cart, count: u64) -> Result[(), CartError]
  requires count > 0
  ensures result.is_ok() implies cart.items == old(cart.items) + count
{
    cart.items += count;
    return Ok(());
}

test "add is monotone" {
    var cart = Cart { items: 0 };
    assert(add(inout cart, 2).is_ok());
    assert(cart.items == 2);
}
"""

READ_IT = """fn read_it(fs: Fs, path: Text) -> Result[Text, IoError] {
    return fs.read_text(path);
}
"""

PUBLIC_READ_IT = """pub fn read_it(fs: Fs, path: Text) -> Result[Text, IoError] {
    return fs.read_text(path);
}
"""


class PatchTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name) / "shop"
        self.root.mkdir()
        self.path = self.root / "shop.ceru"
        self.path.write_text(SHOP, encoding="utf-8")
        fmt = run_cli("fmt", str(self.path))
        self.assertEqual(fmt.returncode, 0, fmt.stderr)
        check = run_cli("check", str(self.root))
        self.assertEqual(check.returncode, 0, check.stdout)

    # -- helpers ------------------------------------------------------
    def _data(self) -> bytes:
        return self.path.read_bytes()

    def _base(self):
        doc = _json(run_cli("identity", str(self.root), "--all", "--json"))
        return doc["program_hash"], doc["symbols"]

    def _patch(self, edits, *, declared=None, base_symbols=None, program_hash=None, name="patch.json"):
        base_hash, symbols = self._base()
        body = {
            "schema": "cerulean.patch.v1",
            "base": {
                "program_hash": program_hash if program_hash is not None else base_hash,
                "symbols": symbols if base_symbols is None else base_symbols,
            },
            "intent": "test patch",
            "edits": edits,
        }
        if declared is not None:
            body["declared"] = declared
        path = Path(self._td.name) / name
        path.write_text(json.dumps(body, indent=2), encoding="utf-8")
        return path

    def _replace(self, needle: bytes, replacement: str, file: str = "shop.ceru") -> dict:
        data = self._data()
        index = data.index(needle)
        return {"file": file, "start": index, "end": index + len(needle), "replacement": replacement}

    def _append(self, text: str, file: str = "shop.ceru") -> dict:
        data = self._data()
        return {"file": file, "start": len(data), "end": len(data), "replacement": text}

    def _run(self, *args):
        return run_cli("patch", "--patch", str(self._patch_path), str(self.root), *args)

    # -- tests --------------------------------------------------------
    def test_patch_check_reports_delta_without_writing(self):
        before = self._data()
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items += count + 0;")])
        doc = _json(self._run("--json"))
        self.assertTrue(doc["ok"])
        self.assertFalse(doc["applied"])
        self.assertIsNone(doc["change_hash"])
        self.assertNotIn("checks", doc)
        self.assertNotIn("tests", doc)
        self.assertEqual(doc["edits"][0]["replacement"], "cart.items += count + 0;")
        self.assertEqual(self._data(), before)

    def test_patch_applies_atomically_and_certifies(self):
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items += count + 0;")])
        certificate = Path(self._td.name) / "cert.json"
        proc = run_cli(
            "patch", "--patch", str(self._patch_path), str(self.root), "--apply",
            "--certificate", str(certificate), "--json",
        )
        doc = _json(proc)
        self.assertTrue(doc["ok"])
        self.assertTrue(doc["applied"])
        self.assertTrue(doc["change_hash"].startswith("sha256:"))
        self.assertEqual(json.loads(certificate.read_text()), doc)
        self.assertIn(b"cart.items += count + 0;", self._data())
        self.assertTrue(all(doc["checks"].values()))
        self.assertEqual([t["status"] for t in doc["tests"]], ["passed"])
        self.assertEqual(run_cli("verify", str(self.root)).returncode, 0)

    def test_stale_patch_is_rejected(self):
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items += count + 0;")])
        edited = self.path.read_text() + "\n"
        self.path.write_text(edited, encoding="utf-8")
        doc = _json(self._run("--json"), expect=1)
        self.assertFalse(doc["ok"])
        self.assertFalse(doc["applied"])
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0901"])
        self.assertEqual(self.path.read_text(), edited)

    def test_missing_symbol_hash_is_rejected(self):
        self._patch_path = self._patch(
            [self._replace(b"cart.items += count;", "cart.items += count + 0;")], base_symbols={}
        )
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0901"])
        self.assertIn("shop.add", doc["diagnostics"][0]["message"])
        self.assertNotIn(b"count + 0", self._data())

    def test_undeclared_capability_is_rejected(self):
        self._patch_path = self._patch([self._append("\n" + READ_IT)])
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0902"])
        self.assertEqual(doc["authority"]["added"], {"shop.read_it": ["Fs"]})
        self.assertEqual(doc["authority"]["declared"], {})
        self.assertNotIn(b"read_it", self._data())

    def test_declared_capability_applies(self):
        self._patch_path = self._patch(
            [self._append("\n" + READ_IT)],
            declared={
                "capabilities_added": {"shop.read_it": ["Fs"]},
                "reason": "read_it reads a file through an explicit Fs capability",
            },
        )
        doc = _json(self._run("--apply", "--json"))
        self.assertTrue(doc["ok"], doc["diagnostics"])
        self.assertTrue(doc["applied"])
        self.assertEqual(doc["authority"]["added"], {"shop.read_it": ["Fs"]})
        self.assertEqual(doc["obligations"]["changed"], [])
        self.assertEqual(doc["obligations"]["reason"], "read_it reads a file through an explicit Fs capability")
        self.assertIn(b"read_it", self._data())

    def test_public_capability_adds_an_obligation(self):
        self._patch_path = self._patch(
            [self._append("\n" + PUBLIC_READ_IT)],
            declared={"capabilities_added": {"shop.read_it": ["Fs"]}, "reason": "new public reader"},
        )
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0903"])
        self.assertEqual(doc["obligations"]["changed"], ["shop.read_it"])
        self.assertIn("undeclared change", doc["diagnostics"][0]["message"])

    def test_policy_denial_rejects_declared_capability(self):
        self._patch_path = self._patch(
            [self._append("\n" + PUBLIC_READ_IT)],
            declared={
                "capabilities_added": {"shop.read_it": ["Fs"]},
                "obligations_changed": ["shop.read_it"],
                "reason": "read_it reads a file through an explicit Fs capability",
            },
        )
        doc = _json(self._run("--apply", "--deny", "Fs", "--json"), expect=1)
        self.assertFalse(doc["ok"])
        self.assertFalse(doc["applied"])
        self.assertIn("E0502", [d["code"] for d in doc["diagnostics"]])
        self.assertNotIn(b"read_it", self._data())

    def test_undeclared_contract_change_is_rejected(self):
        data = self._data()
        line = b"  ensures result.is_ok() implies cart.items == old(cart.items) + count\n"
        index = data.index(line)
        self._patch_path = self._patch(
            [{"file": "shop.ceru", "start": index, "end": index + len(line), "replacement": ""}]
        )
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0903"])
        self.assertEqual(doc["obligations"]["changed"], ["shop.add"])
        self.assertIn(b"ensures", self._data())

    def test_declared_contract_change_applies(self):
        data = self._data()
        line = b"  ensures result.is_ok() implies cart.items == old(cart.items) + count\n"
        index = data.index(line)
        self._patch_path = self._patch(
            [{"file": "shop.ceru", "start": index, "end": index + len(line), "replacement": ""}],
            declared={"obligations_changed": ["shop.add"], "reason": "the postcondition was over-specified"},
        )
        doc = _json(self._run("--apply", "--json"))
        self.assertTrue(doc["ok"], doc["diagnostics"])
        self.assertTrue(doc["applied"])
        self.assertEqual(doc["obligations"]["changed"], ["shop.add"])
        self.assertNotIn(b"ensures", self._data())

    def test_removed_test_is_rejected_without_declaration(self):
        data = self._data()
        start = data.index(b'\n\ntest "add is monotone"')
        self._patch_path = self._patch(
            [{"file": "shop.ceru", "start": start, "end": len(data), "replacement": "\n"}]
        )
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0903"])
        self.assertIn("shop::test::add is monotone", doc["obligations"]["changed"])
        self.assertIn(b"add is monotone", self._data())

    def test_declared_but_unoccurred_change_rejected(self):
        self._patch_path = self._patch(
            [self._replace(b"cart.items += count;", "cart.items += count + 0;")],
            declared={"obligations_changed": ["shop.add"], "reason": "claimed without a delta"},
        )
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0903"])
        self.assertIn("declared but did not occur", doc["diagnostics"][0]["message"])

    def test_overlapping_edits_rejected(self):
        data = self._data()
        index = data.index(b"cart.items += count;")
        edits = [
            {"file": "shop.ceru", "start": index, "end": index + 8, "replacement": "cart"},
            {"file": "shop.ceru", "start": index + 4, "end": index + 12, "replacement": "items"},
        ]
        self._patch_path = self._patch(edits)
        proc = self._run("--json")
        doc = _json(proc, expect=2)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0904"])
        self.assertEqual(self._data(), data)

    def test_noncanonical_replacement_rejected(self):
        data = self._data()
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items+=count;")])
        doc = _json(self._run("--json"), expect=1)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0904"])
        self.assertIn("canonical", doc["diagnostics"][0]["message"])
        self.assertEqual(self._data(), data)

    def test_malformed_patch_rejected(self):
        path = Path(self._td.name) / "bad.json"
        path.write_text(json.dumps({"schema": "cerulean.patch.v1", "base": {}, "edits": []}), encoding="utf-8")
        proc = run_cli("patch", "--patch", str(path), str(self.root), "--json")
        doc = _json(proc, expect=2)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0904"])
        self.assertFalse(doc["applied"])

        unknown = Path(self._td.name) / "unknown.json"
        unknown.write_text(
            json.dumps({"schema": "cerulean.patch.v1", "base": {"program_hash": "sha256:" + "0" * 64, "symbols": {}}, "edits": [{"file": "shop.ceru", "start": 0, "end": 0, "replacement": ""}], "extra": 1}),
            encoding="utf-8",
        )
        proc = run_cli("patch", "--patch", str(unknown), str(self.root), "--json")
        doc = _json(proc, expect=2)
        self.assertIn("unknown patch field", doc["diagnostics"][0]["message"])

    def test_escape_path_rejected(self):
        self._patch_path = self._patch(
            [{"file": "../escape.ceru", "start": 0, "end": 0, "replacement": ""}]
        )
        doc = _json(self._run("--json"), expect=2)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0904"])

    def test_certificate_requires_apply(self):
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items += count + 0;")])
        proc = self._run("--certificate", str(Path(self._td.name) / "cert.json"), "--json")
        doc = _json(proc, expect=2)
        self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0904"])
        self.assertFalse((Path(self._td.name) / "cert.json").exists())

    @SCHEMA_SKIP
    def test_patch_schema(self):
        self._patch_path = self._patch([self._replace(b"cart.items += count;", "cart.items += count + 0;")])
        check_doc = _json(self._run("--json"))
        validate_patch(check_doc)
        apply_doc = _json(self._run("--apply", "--json"))
        validate_patch(apply_doc)
        fixture = json.loads((ROOT / "spec/fixtures/patch-minimal.json").read_text())
        validate_patch(fixture)


def _all_paths(value, out):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("file", "path") and isinstance(item, str):
                out.append(item)
            else:
                _all_paths(item, out)
    elif isinstance(value, list):
        for item in value:
            _all_paths(item, out)
    return out


class AttestTests(unittest.TestCase):
    def test_attestation_is_deterministic(self):
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "a.json"
            second = Path(td) / "b.json"
            one = run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--out", str(first))
            two = run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--out", str(second))
            self.assertEqual(one.returncode, 0, one.stderr)
            self.assertEqual(two.returncode, 0, two.stderr)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(one.stdout, two.stdout)

    def test_attestation_contains_contracts_and_tests(self):
        doc = _json(run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--json"))
        self.assertTrue(doc["ok"])
        self.assertTrue(doc["contracts"]["results"])
        self.assertTrue(doc["tests"])
        self.assertTrue(doc["source_hash"].startswith("sha256:"))
        self.assertTrue(doc["artifact_hash"].startswith("sha256:"))
        self.assertTrue(doc["attestation_hash"].startswith("sha256:"))
        self.assertTrue(doc["symbols"])
        self.assertEqual(doc["symbols"], json.loads(run_cli(
            "identity", str(ROOT / "examples/contracts.ceru"), "--json"
        ).stdout)["symbols"])

    def test_attestation_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "attest.json"
            made = run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--out", str(path))
            self.assertEqual(made.returncode, 0, made.stderr)
            proc = run_cli("attest", "--verify", str(path), str(ROOT / "examples/contracts.ceru"), "--json")
            doc = _json(proc)
            self.assertTrue(doc["verify"]["ok"])
            self.assertEqual(doc["verify"]["mismatches"], [])
            self.assertEqual(doc["diagnostics"], [])

    def test_tampered_attestation_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "attest.json"
            made = run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--out", str(path))
            self.assertEqual(made.returncode, 0, made.stderr)
            for mutation, field in (("status", "tests"), ("artifact_hash", "artifact_hash")):
                record = json.loads(path.read_text())
                if mutation == "status":
                    record["tests"][0]["status"] = "failed"
                else:
                    record["artifact_hash"] = "sha256:" + "0" * 64
                broken = Path(td) / f"broken-{mutation}.json"
                broken.write_text(json.dumps(record), encoding="utf-8")
                proc = run_cli("attest", "--verify", str(broken), str(ROOT / "examples/contracts.ceru"), "--json")
                doc = _json(proc, expect=1)
                self.assertFalse(doc["ok"])
                self.assertFalse(doc["verify"]["ok"])
                self.assertEqual([d["code"] for d in doc["diagnostics"]], ["E0906"])
                self.assertIn(field, [m["field"] for m in doc["verify"]["mismatches"]])

    def test_attestation_red_tree_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bad.ceru").write_text("module bad;\n\nfn main(_caps: Caps) {\n    let x: i32 = \"s\";\n}\n")
            out = root / "attest.json"
            proc = run_cli("attest", str(root / "bad.ceru"), "--out", str(out), "--json")
            self.assertEqual(proc.returncode, 1)
            doc = json.loads(proc.stdout)
            self.assertFalse(doc["ok"])
            self.assertIsNone(doc["attestation_hash"])
            self.assertIsNone(doc["source_hash"])
            self.assertEqual(doc["symbols"], {})
            self.assertTrue(doc["diagnostics"])
            self.assertFalse(out.exists())

    def test_attestation_has_no_durations_or_absolute_paths(self):
        doc = _json(run_cli("attest", str(ROOT / "examples/ffi-c.ceru"), "--json"))
        self.assertNotIn("duration_ms", json.dumps(doc))
        self.assertTrue(doc["unsafe"])
        self.assertTrue(doc["foreign"])
        paths = _all_paths(doc, [])
        self.assertTrue(paths)
        self.assertFalse([path for path in paths if path.startswith("/")])

    @SCHEMA_SKIP
    def test_attest_schema(self):
        doc = _json(run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--json"))
        validate_attest(doc)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "attest.json"
            run_cli("attest", str(ROOT / "examples/contracts.ceru"), "--out", str(path))
            record = json.loads(path.read_text())
            record["tests"][0]["status"] = "failed"
            broken = Path(td) / "broken.json"
            broken.write_text(json.dumps(record), encoding="utf-8")
            verify = _json(
                run_cli("attest", "--verify", str(broken), str(ROOT / "examples/contracts.ceru"), "--json"), expect=1
            )
            validate_attest(verify)
        fixture = json.loads((ROOT / "spec/fixtures/attest-minimal.json").read_text())
        validate_attest(fixture)


if __name__ == "__main__":
    unittest.main()
