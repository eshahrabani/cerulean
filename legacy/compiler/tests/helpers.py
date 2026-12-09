from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COMPILER = ROOT / "legacy" / "compiler"
EXAMPLES = ROOT / "examples"
LAUNCHER = ROOT / "legacy" / "ceru"
sys.path.insert(0, str(COMPILER))

from ceru.check import Checker
from ceru.diag import DiagnosticSink
from ceru.program import load_program, LoadOptions


def check_text(text: str, name: str = "m.ceru"):
    """Check one source text in a temporary directory; return outcome data."""
    td = tempfile.TemporaryDirectory()
    path = Path(td.name) / name
    path.write_text(text, encoding="utf-8")
    sink = DiagnosticSink(max_errors=None)
    program = load_program([str(path)], sink, LoadOptions())
    if not any(d.code.startswith("E000") for d in sink.diagnostics):
        Checker(program, sink).check()
    return td, path, program, sink


def codes(text: str, name: str = "m.ceru") -> list[str]:
    td, path, program, sink = check_text(text, name)
    out = [d.code for d in sink.diagnostics]
    td.cleanup()
    return out


def run_cli(*args: str, cwd: Path | str | None = None, stdin: str | None = None):
    env = dict(os.environ)
    return subprocess.run(
        [sys.executable, str(LAUNCHER), *args],
        cwd=str(cwd or ROOT),
        input=stdin,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def canonical_copy(relative: str) -> tempfile.TemporaryDirectory:
    td = tempfile.TemporaryDirectory()
    target = Path(td.name) / Path(relative).name
    target.write_text((ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8")
    proc = run_cli("fmt", str(target))
    assert proc.returncode == 0, proc.stderr
    return td


TRUST_SCHEMAS = {
    "identity": "identity-v1.json",
    "slice": "slice-v1.json",
    "patch": "patch-v1.json",
    "attest": "attest-v1.json",
}


def jsonschema_available() -> bool:
    try:
        import jsonschema  # noqa: F401
        import referencing  # noqa: F401
    except ImportError:
        return False
    return True


def load_trust_schema(kind: str) -> dict:
    return json.loads((ROOT / f"spec/{kind}.schema.json").read_text())


def jsonschema_registry():
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT202012

    diag_schema = json.loads((ROOT / "spec/diagnostics.schema.json").read_text())
    verify_schema = json.loads((ROOT / "spec/verify.schema.json").read_text())
    resources = {"https://cerulean.dev/schemas/diagnostics-v1.json": diag_schema}
    for kind, uri in TRUST_SCHEMAS.items():
        resources[f"https://cerulean.dev/schemas/{uri}"] = load_trust_schema(kind)
    registry = Registry()
    for uri, schema in resources.items():
        registry = registry.with_resource(
            uri, Resource.from_contents(schema, default_specification=DRAFT202012)
        )
    return diag_schema, verify_schema, registry


def validate_diagnostics(doc) -> None:
    from jsonschema import Draft202012Validator

    schema = json.loads((ROOT / "spec/diagnostics.schema.json").read_text())
    Draft202012Validator(schema).validate(doc)


def validate_verify(doc) -> None:
    from jsonschema import Draft202012Validator

    _, schema, registry = jsonschema_registry()
    Draft202012Validator(schema, registry=registry).validate(doc)


def _validate_with_registry(schema: dict, doc) -> None:
    from jsonschema import Draft202012Validator

    _, _, registry = jsonschema_registry()
    Draft202012Validator(schema, registry=registry).validate(doc)


def validate_identity(doc) -> None:
    _validate_with_registry(load_trust_schema("identity"), doc)


def validate_slice(doc) -> None:
    _validate_with_registry(load_trust_schema("slice"), doc)


def validate_patch(doc) -> None:
    _validate_with_registry(load_trust_schema("patch"), doc)


def validate_attest(doc) -> None:
    _validate_with_registry(load_trust_schema("attest"), doc)
