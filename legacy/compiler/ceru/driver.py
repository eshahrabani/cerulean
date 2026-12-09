"""Shared analysis driver for the CLI, agent server, and tests."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .check import Checker
from .diag import TOOLCHAIN, DiagnosticSink, target_triple
from .format import format_program
from .model import ProgramInfo
from .program import LoadOptions, load_program
from .source import Source, SourceMap


@dataclass
class CheckOptions:
    target: str | None = None
    features: set[str] = field(default_factory=set)
    debug: bool = False
    test: bool = False
    policy_deny: set[str] = field(default_factory=set)
    policy_least_authority: bool = False
    check_format: bool = True
    max_errors: int | None = None
    promote_warnings: bool = False
    manifest_path: str | None = None
    validate_lock: bool = True


@dataclass
class CheckOutcome:
    program: ProgramInfo
    sink: DiagnosticSink
    sources: SourceMap
    fmt_ok: bool = True
    fmt_diffs: dict[str, tuple[str, str]] = field(default_factory=dict)
    parse_ok: bool = True
    manifest: object | None = None
    checked: bool = False

    @property
    def ok(self) -> bool:
        return self.sink.ok

    def codes_in(self, prefixes: tuple[str, ...]) -> list:
        return [d for d in self.sink.diagnostics if any(d.code.startswith(p) for p in prefixes)]

    def phase_ok(self, codes: tuple[str, ...]) -> bool:
        return not any(d.severity == "error" for d in self.codes_in(codes))

    def diagnostics_json(self) -> dict:
        return self.sink.to_json(self.sources)

    def check_map(self) -> dict:
        parse_ok = self.phase_ok(("E000",))
        names_ok = self.phase_ok(("E01",))
        types_ok = self.phase_ok(("E02", "E07"))
        ownership_ok = self.phase_ok(("E03",))
        caps_ok = self.phase_ok(("E05",))
        contracts_ok = self.phase_ok(("E04",))
        policy_ok = not any(
            d.severity == "error" and d.code in ("E0502", "E0504") for d in self.sink.diagnostics
        )
        return {
            "fmt": {"ok": self.fmt_ok, "duration_ms": 0.0, **({} if self.fmt_ok else {"message": "source is not canonically formatted"})},
            "parse": {"ok": parse_ok, "duration_ms": 0.0},
            "names": {"ok": names_ok, "duration_ms": 0.0},
            "types": {"ok": types_ok, "duration_ms": 0.0},
            "ownership": {"ok": ownership_ok, "duration_ms": 0.0},
            "caps": {"ok": caps_ok, "duration_ms": 0.0},
            "contracts": {"ok": contracts_ok, "duration_ms": 0.0},
            "tests": {"ok": True, "duration_ms": 0.0},
            "policy": {"ok": policy_ok, "duration_ms": 0.0},
        }


def collect_sources(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths or ["."]:
        p = Path(raw)
        if p.is_dir():
            src = p / "src"
            files.extend(sorted((src if src.is_dir() else p).rglob("*.ceru")))
        elif p.is_file():
            files.append(p)
    seen: set[str] = set()
    out: list[Path] = []
    for f in files:
        key = str(f.resolve())
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def analyze(paths: list[str], options: CheckOptions | None = None) -> CheckOutcome:
    options = options or CheckOptions()
    sink = DiagnosticSink(max_errors=options.max_errors)
    manifest = None
    package_roots: list[str] = []
    manifest_path = options.manifest_path
    if not manifest_path:
        from .manifest import find_manifest
        for raw in paths or ["."]:
            candidate = Path(raw)
            found = find_manifest(candidate if candidate.is_dir() else candidate.parent)
            if found is not None:
                manifest_path = str(found)
                break
    features = set(options.features)
    deny = set(options.policy_deny)
    least_authority = options.policy_least_authority
    if manifest_path:
        from .manifest import ManifestError, load_manifest, resolve
        try:
            manifest = resolve(load_manifest(manifest_path), validate_lock=options.validate_lock)
            package_roots = [str(root) for root in manifest.roots[1:]]
            features.update(manifest.manifest.features)
            deny.update(manifest.manifest.deny)
            least_authority = least_authority or manifest.manifest.require_least_authority
        except ManifestError as exc:
            sink.error("E0806", exc.message, _zero_span(str(exc.path or manifest_path)))
            manifest = None
    load_opts = LoadOptions(
        target=options.target,
        features=features,
        debug=options.debug,
        test=options.test,
        package_roots=package_roots,
    )
    program = load_program(paths, sink, load_opts)
    program.policy_deny = deny
    program.policy_least_authority = least_authority
    if manifest is not None:
        program.package_name = manifest.manifest.package.name
        program.package_version = manifest.manifest.package.version
        program.lockfile_hash = manifest.lock_hash
        program.manifest_hash = "sha256:" + __import__("hashlib").sha256(
            Path(manifest.manifest.path).read_bytes()
        ).hexdigest()
    outcome = CheckOutcome(program, sink, program.sources)
    outcome.manifest = manifest
    outcome.parse_ok = not any(
        d.severity == "error" and d.code.startswith("E000") for d in sink.diagnostics
    )
    if not program.modules and not any(d.code == "E0806" for d in sink.diagnostics):
        sink.error("E0806", "no Cerulean source files found", _zero_span(paths[0] if paths else "."))
    if outcome.parse_ok:
        try:
            Checker(program, sink).check()
            outcome.checked = True
        except Exception as exc:  # keep the tool alive on an internal failure
            sink.error(
                "E0001",
                f"internal compiler error while checking: {exc}",
                next(iter(program.modules.values())).ast.span if program.modules else None
                or _zero_span(paths[0] if paths else "."),
            )
    if options.promote_warnings:
        sink.promote({"W0102", "W0103", "W0301"})
    if options.check_format:
        _check_format(outcome)
    return outcome


def _zero_span(path: str):
    from .source import Span

    return Span(path, 0, 0)


def _check_format(outcome: CheckOutcome) -> None:
    ok = True
    for mod in outcome.program.modules.values():
        source = mod.source
        try:
            formatted = format_program(mod.ast, source.text)
        except Exception:
            ok = False
            continue
        if formatted != source.text:
            ok = False
            outcome.fmt_diffs[source.path] = (source.text, formatted)
    outcome.fmt_ok = ok


def format_files(paths: list[str], write: bool = False) -> tuple[dict[str, tuple[str, str]], DiagnosticSink, SourceMap]:
    """Format every source path. Returns diffs, diagnostics, sources."""
    sink = DiagnosticSink(max_errors=None)
    sources = SourceMap()
    diffs: dict[str, tuple[str, str]] = {}
    for path in collect_sources(paths):
        data = path.read_bytes()
        source = Source(str(path), data)
        sources.add(source)
        from .parser import parse_source

        before = len(sink.errors)
        program = parse_source(source, sink)
        if len(sink.errors) > before:
            continue
        formatted = format_program(program, source.text)
        if formatted != source.text:
            diffs[source.path] = (source.text, formatted)
            if write:
                path.write_text(formatted, encoding="utf-8")
    return diffs, sink, sources


def verify_report(
    outcome: CheckOutcome,
    tests: list[dict] | None = None,
    *,
    certificate: bool = False,
) -> dict:
    checks = outcome.check_map()
    tests = tests or []
    if tests:
        checks["tests"] = {
            "ok": all(t.get("status") != "failed" for t in tests),
            "duration_ms": 0.0,
        }
    else:
        if not outcome.sink.ok:
            checks["tests"] = {"ok": False, "duration_ms": 0.0, "message": "skipped: checks failed"}
        else:
            checks["tests"] = {"ok": True, "duration_ms": 0.0, "message": "no tests"}
    diag_json = outcome.diagnostics_json()
    checks_ok = all(c.get("ok", False) for c in checks.values())
    ok = checks_ok and diag_json["ok"]
    report = {
        "schema": "cerulean.verify.v1",
        "ok": ok,
        "toolchain": TOOLCHAIN,
        "target": target_triple(),
        "checks": checks,
        "diagnostics": diag_json["diagnostics"],
        "tests": tests,
        "certificate": None,
    }
    if certificate:
        source_hash = program_source_hash(outcome)
        artifact_hash = program_artifact_hash(outcome)
        caps = sorted({cap for caps in outcome.program.capabilities.values() for cap in caps})
        report["certificate"] = {
            "source_hash": source_hash,
            "artifact_hash": artifact_hash,
            "toolchain": TOOLCHAIN,
            "target": target_triple(),
            "policy_ok": checks["policy"]["ok"],
            "capabilities": caps,
            "unsafe": sorted({reason for _, reason, _ in outcome.program.unsafe_sites}),
            "foreign": sorted(outcome.program.foreigns),
        }
    return report


def program_source_hash(outcome: CheckOutcome) -> str:
    digest = hashlib.sha256()
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        digest.update(mod.name.encode())
        digest.update(b"\0")
        digest.update(mod.source.data)
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def program_artifact_hash(outcome: CheckOutcome) -> str:
    payload = {
        "schema": "cerulean.ir.v1",
        "toolchain": TOOLCHAIN,
        "modules": [
            {
                "name": mod.name,
                "source_hash": "sha256:" + hashlib.sha256(mod.source.data).hexdigest(),
                "items": sorted(
                    name
                    for name, sym in mod.symbols.items()
                    if hasattr(sym, "qualified") or hasattr(sym, "short")
                ),
            }
            for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name)
        ],
        "functions": [
            {
                "symbol": fn.qualified,
                "signature": fn_signature_text(fn),
                "capabilities": sorted(outcome.program.capabilities.get(fn.qualified, set())),
            }
            for fn in sorted(outcome.program.functions.values(), key=lambda f: f.qualified)
            if fn.decl is not None or fn.is_foreign
        ],
        "unsafe": [
            {"function": fn, "reason": reason} for fn, reason, _ in outcome.program.unsafe_sites
        ],
        "foreign": sorted(outcome.program.foreigns),
    }
    data = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def fn_signature_text(fn) -> str:
    from .check import Checker
    from .diag import DiagnosticSink

    parts = []
    for p in fn.params:
        if p.name == "self":
            parts.append((p.mode + " " if p.mode else "") + "self")
        else:
            mode = p.mode + " " if p.mode else ""
            parts.append(f"{p.name}: {mode}{_type_text(p.ty)}")
    ret = "" if _type_text(fn.ret) == "()" else " -> " + _type_text(fn.ret)
    return f"fn {fn.name}({', '.join(parts)}){ret}"


def _type_text(ty) -> str:
    from .types import display_type

    return display_type(ty)


def write_ir(outcome: CheckOutcome, out_path: str) -> dict:
    payload = {
        "schema": "cerulean.ir.v1",
        "toolchain": TOOLCHAIN,
        "target": target_triple(),
        "source_hash": program_source_hash(outcome),
        "artifact_hash": program_artifact_hash(outcome),
        "modules": [
            {
                "name": mod.name,
                "source_hash": "sha256:" + hashlib.sha256(mod.source.data).hexdigest(),
                "symbols": sorted(mod.symbols),
            }
            for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name)
        ],
        "functions": [
            {
                "symbol": fn.qualified,
                "signature": fn_signature_text(fn),
                "capabilities": sorted(outcome.program.capabilities.get(fn.qualified, set())),
                "contracts": [c.kind for c in fn.contracts],
            }
            for fn in sorted(outcome.program.functions.values(), key=lambda f: f.qualified)
            if fn.decl is not None or fn.is_foreign
        ],
        "capabilities": {
            fn: sorted(caps) for fn, caps in sorted(outcome.program.capabilities.items())
        },
        "unsafe": [
            {"function": fn, "reason": reason} for fn, reason, _ in outcome.program.unsafe_sites
        ],
        "foreign": {
            name: {"abi": fi.abi, "functions": sorted(fi.functions)}
            for name, fi in sorted(outcome.program.foreigns.items())
        },
    }
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload
