"""Deterministic whole-program attestations (spec chapter 18.5).

An attestation binds source, semantic artifact, authority, trust, contracts,
tests, seeds, and toolchain into one record that an independent party
recomputes. It carries no timestamps, no durations, and no absolute paths.
"""

from __future__ import annotations

from pathlib import Path

from .diag import TOOLCHAIN, target_triple
from .driver import (
    CheckOutcome,
    program_artifact_hash,
    program_source_hash,
    verify_report,
)
from .trust import (
    bytes_digest,
    canonical_json,
    default_symbol_names,
    digest,
    display_path,
    relative_diagnostics,
    symbol_hash,
    test_hash,
)

SCHEMA = "cerulean.attest.v1"
CHECK_KEYS = ("fmt", "parse", "names", "types", "ownership", "caps", "contracts", "policy", "tests")


def attestation_digest(record: dict) -> str:
    body = {key: value for key, value in record.items() if key not in ("attestation_hash", "verify")}
    return digest(body)


def _boolean_checks(report: dict) -> dict[str, bool]:
    return {key: bool(value.get("ok")) for key, value in report["checks"].items() if key in CHECK_KEYS}


def _empty(root: Path, outcome: CheckOutcome, seed: int, checks: dict, diagnostics: list) -> dict:
    return {
        "schema": SCHEMA,
        "ok": False,
        "toolchain": TOOLCHAIN,
        "target": target_triple(),
        "seed": seed,
        "source_hash": None,
        "artifact_hash": None,
        "lockfile_hash": "",
        "symbols": {},
        "capabilities": {},
        "policy": {
            "ok": checks.get("policy", False),
            "deny": sorted(outcome.program.policy_deny),
            "least_authority": bool(outcome.program.policy_least_authority),
        },
        "unsafe": [],
        "foreign": [],
        "contracts": {"proved": 0, "unknown": 0, "counterexamples": 0, "results": []},
        "tests": [],
        "checks": checks,
        "attestation_hash": None,
        "diagnostics": diagnostics,
    }


def build_attestation(
    outcome: CheckOutcome,
    tests: list[dict],
    proofs: list,
    *,
    seed: int,
    root: Path,
) -> dict:
    report = verify_report(outcome, tests)
    checks = _boolean_checks(report)
    diagnostics = relative_diagnostics(outcome, root)
    record = _empty(root, outcome, seed, checks, diagnostics)
    if not outcome.sink.ok:
        # A red tree has no identity to attest and no file may be written.
        return record

    record["source_hash"] = program_source_hash(outcome)
    record["artifact_hash"] = program_artifact_hash(outcome)
    record["lockfile_hash"] = outcome.program.lockfile_hash or ""

    entries = default_symbol_names(outcome)
    record["symbols"] = {name: symbol_hash(outcome, name) for name in entries}
    record["capabilities"] = {
        fn: sorted(caps) for fn, caps in sorted(outcome.program.capabilities.items()) if caps
    }
    record["unsafe"] = [
        {
            "function": fn,
            "reason": reason,
            "file": display_path(span.file, root),
            "start": span.start,
            "end": span.end,
        }
        for fn, reason, span in sorted(
            outcome.program.unsafe_sites, key=lambda item: (item[0], item[1], item[2].start)
        )
    ]
    record["foreign"] = [
        {"symbol": name, "abi": fi.abi, "functions": sorted(fi.functions)}
        for name, fi in sorted(outcome.program.foreigns.items())
    ]

    results = []
    for proof in sorted(proofs, key=lambda p: (p.function, p.clause)):
        entry = {"function": proof.function, "clause": proof.clause, "status": proof.status}
        if proof.reason:
            entry["reason"] = proof.reason
        results.append(entry)
    record["contracts"] = {
        "proved": sum(1 for proof in proofs if proof.status == "proved"),
        "unknown": sum(1 for proof in proofs if proof.status == "unknown"),
        "counterexamples": sum(1 for proof in proofs if proof.status == "counterexample"),
        "results": results,
    }

    hashes = {test.name: test_hash(outcome, test) for test in outcome.program.tests}
    record["tests"] = [
        {
            "name": result["name"],
            "status": result["status"],
            "seed": result.get("seed"),
            "test_hash": hashes.get(result["name"], ""),
            "witness_hash": bytes_digest(result["minimized"].encode("utf-8"))
            if result.get("minimized")
            else None,
        }
        for result in sorted(tests, key=lambda r: r["name"])
    ]

    record["ok"] = all(checks.values()) and record["contracts"]["counterexamples"] == 0
    record["attestation_hash"] = attestation_digest(record)
    return record


def verify_attestation(record: dict, current: dict) -> dict:
    """Compare a stored attestation with a freshly rebuilt one."""
    mismatches = []
    for key in sorted(set(record) | set(current)):
        if key in ("verify", "attestation_hash"):
            continue
        expected = record.get(key)
        actual = current.get(key)
        if canonical_json(expected) != canonical_json(actual):
            mismatches.append({"field": key, "expected": expected, "actual": actual})
    return {"ok": not mismatches, "mismatches": mismatches}


def with_verification(current: dict, verification: dict, diagnostic: dict | None) -> dict:
    """Attach a verification result and keep `attestation_hash` self-consistent."""
    doc = dict(current)
    if not verification["ok"]:
        doc["ok"] = False
        if diagnostic is not None:
            doc["diagnostics"] = list(doc["diagnostics"]) + [diagnostic]
    doc["verify"] = verification
    doc["attestation_hash"] = attestation_digest(doc)
    return doc
