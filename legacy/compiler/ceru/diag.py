"""Stable diagnostics, structured fixes, and schema-shaped JSON emission."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .source import Source, SourceMap, Span

TOOLCHAIN = "cerulean 0.1.0"
DEFAULT_MAX_ERRORS = 20


@dataclass(frozen=True)
class Edit:
    file: str
    start: int
    end: int
    replacement: str

    def to_json(self) -> dict:
        return {
            "file": self.file,
            "start": self.start,
            "end": self.end,
            "replacement": self.replacement,
        }


@dataclass(frozen=True)
class Fix:
    title: str
    confidence: float
    semantics_preserving: bool
    edits: tuple[Edit, ...]

    def to_json(self) -> dict:
        return {
            "title": self.title,
            "confidence": self.confidence,
            "semantics_preserving": self.semantics_preserving,
            "edits": [e.to_json() for e in self.edits],
        }


@dataclass(frozen=True)
class Label:
    span: Span
    message: str


@dataclass(frozen=True)
class Related:
    code: str
    message: str
    span: Span | None = None


@dataclass
class Diagnostic:
    code: str
    message: str
    primary: Span
    severity: str = "error"
    category: str = ""
    labels: list[Label] = field(default_factory=list)
    expected: dict | None = None
    found: dict | None = None
    rule: str = ""
    fixes: list[Fix] = field(default_factory=list)
    related: list[Related] = field(default_factory=list)
    phase: str = ""

    def __post_init__(self) -> None:
        if not self.category or not self.rule:
            cat, rule = code_category(self.code)
            self.category = self.category or cat
            self.rule = self.rule or rule
        if self.severity == "error" and self.code.startswith("W"):
            self.severity = "warning"

    def key(self) -> tuple:
        return (
            self.primary.file,
            self.primary.start,
            self.primary.end,
            self.code,
            self.message,
        )

    def to_json(self, sources: SourceMap) -> dict:
        def span_json(span: Span) -> dict:
            out = {"file": span.file, "start": span.start, "end": span.end}
            line, col = sources.line_col(span.file, span.start)
            if line is not None:
                out["line"] = line
                out["column"] = col
            return out

        out: dict = {
            "code": self.code,
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "primary": span_json(self.primary),
            "labels": [
                {**span_json(lbl.span), "message": lbl.message} for lbl in self.labels
            ],
            "rule": self.rule,
            "fixes": [f.to_json() for f in self.fixes],
            "docs": f"ceru://diagnostics/{self.code}",
        }
        if self.expected is not None:
            out["expected"] = self.expected
        if self.found is not None:
            out["found"] = self.found
        if self.related:
            rels = []
            for rel in self.related:
                entry = {"code": rel.code, "message": rel.message}
                if rel.span is not None:
                    entry.update(span_json(rel.span))
                rels.append(entry)
            out["related"] = rels
        return out


class DiagnosticSink:
    def __init__(self, max_errors: int | None = DEFAULT_MAX_ERRORS):
        self._items: list[Diagnostic] = []
        self.max_errors = max_errors
        self._seen: set[tuple] = set()

    def add(self, diag: Diagnostic) -> Diagnostic | None:
        if diag.key() in self._seen:
            return None
        self._seen.add(diag.key())
        self._items.append(diag)
        return diag

    def error(self, code: str, message: str, span: Span, **kw) -> Diagnostic | None:
        return self.add(Diagnostic(code, message, span, severity="error", **kw))

    def warning(self, code: str, message: str, span: Span, **kw) -> Diagnostic | None:
        return self.add(Diagnostic(code, message, span, severity="warning", **kw))

    @property
    def diagnostics(self) -> list[Diagnostic]:
        return sorted(self._items, key=lambda d: d.key())

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def has(self, code: str | None = None) -> bool:
        return any(d.code == code for d in self._items) if code else bool(self._items)

    def promote(self, codes: set[str]) -> None:
        for diag in self._items:
            if diag.code in codes:
                diag.severity = "error"

    def visible(self) -> list[Diagnostic]:
        diags = self.diagnostics
        if self.max_errors is None or self.max_errors < 0:
            return diags
        errors = [d for d in diags if d.severity == "error"]
        others = [d for d in diags if d.severity != "error"]
        allowed = set(id(d) for d in errors[: self.max_errors])
        return [d for d in diags if d.severity != "error" or id(d) in allowed] + []

    def to_json(self, sources: SourceMap) -> dict:
        visible = self.visible()
        # Preserve deterministic sorted order rather than grouping warnings.
        visible = sorted(visible, key=lambda d: d.key())
        errors = len(self.errors)
        warnings = len(self.warnings)
        notes = len([d for d in self._items if d.severity == "note"])
        return {
            "schema": "cerulean.diagnostics.v1",
            "ok": errors == 0,
            "toolchain": TOOLCHAIN,
            "target": target_triple(),
            "diagnostics": [d.to_json(sources) for d in visible],
            "summary": {
                "errors": errors,
                "warnings": warnings,
                **({"notes": notes} if notes else {}),
            },
        }

    def render(self, sources: SourceMap, color: bool = False) -> str:
        lines: list[str] = []
        for diag in self.visible():
            loc = f"{diag.primary.file}:{diag.primary.start}"
            src = sources.get(diag.primary.file)
            if src is not None:
                line, col = src.line_col(diag.primary.start)
                loc = f"{diag.primary.file}:{line}:{col}"
            head = f"{diag.severity}[{diag.code}]: {diag.message}"
            lines.append(f"{loc}: {head}")
            if src is not None:
                line_no, _ = src.line_col(diag.primary.start)
                start_line = src.line_starts[line_no - 1]
                end = src.text.find("\n", src.char_of_byte(start_line))
                if end == -1:
                    end = len(src.text)
                text = src.text[src.char_of_byte(start_line) : end]
                lines.append(f"  {line_no:>4} | {text}")
                cstart = src.char_of_byte(diag.primary.start)
                cend = src.char_of_byte(diag.primary.end)
                pad = len(str(line_no))
                caret_start = cstart - src.char_of_byte(start_line)
                caret_len = max(1, min(cend, end) - cstart)
                lines.append(f"  {' ' * pad} | {' ' * caret_start}{'^' * caret_len}")
            for lbl in diag.labels:
                lsrc = sources.get(lbl.span.file)
                lloc = f"{lbl.span.file}:{lbl.span.start}"
                if lsrc is not None:
                    lline, lcol = lsrc.line_col(lbl.span.start)
                    lloc = f"{lbl.span.file}:{lline}:{lcol}"
                lines.append(f"  = {lloc}: {lbl.message}")
            for fix in diag.fixes:
                lines.append(f"  fix: {fix.title}")
        return "\n".join(lines)


def target_triple() -> str:
    import platform

    machine = platform.machine().lower()
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64"}.get(
        machine, machine
    )
    system = platform.system().lower()
    os_name = {"linux": "linux", "darwin": "macos", "windows": "windows"}.get(
        system, system
    )
    return f"{arch}-unknown-{os_name}-gnu"


_CATEGORY_RULES: dict[str, tuple[str, str]] = {
    "E0001": ("parse.unexpected", "parse.unexpected"),
    "E0002": ("parse.semicolon", "parse.semicolon"),
    "E0003": ("parse.delimiter", "parse.delimiter"),
    "E0004": ("parse.literal", "parse.literal"),
    "E0005": ("parse.foreign_terminator", "parse.foreign_terminator"),
    "E0006": ("parse.encoding", "parse.encoding"),
    "E0007": ("parse.keyword", "parse.keyword"),
    "E0101": ("names.module", "names.module"),
    "E0102": ("names.symbol", "names.symbol"),
    "E0103": ("names.import_duplicate", "names.import_duplicate"),
    "E0104": ("names.import_cycle", "names.import_cycle"),
    "E0105": ("names.shadowing", "names.shadowing"),
    "E0106": ("names.module_path", "names.module_path"),
    "E0107": ("names.import_unused", "names.import_unused"),
    "E0108": ("names.duplicate", "names.duplicate"),
    "E0109": ("names.orphan_impl", "names.orphan_impl"),
    "E0110": ("names.impl_coherence", "names.impl_coherence"),
    "E0111": ("names.private", "names.private"),
    "E0112": ("names.unused", "names.unused"),
    "E0113": ("names.convention", "names.convention"),
    "E0114": ("names.self", "names.self"),
    "E0115": ("names.unreachable", "names.unreachable"),
    "E0116": ("names.dead", "names.dead"),
    "E0201": ("types.mismatch", "types.mismatch"),
    "E0202": ("types.unknown", "types.unknown"),
    "E0203": ("types.field", "types.field"),
    "E0204": ("types.match_exhaustive", "types.match_exhaustive"),
    "E0205": ("types.inference", "types.inference"),
    "E0206": ("types.cast", "types.cast"),
    "E0207": ("types.bound", "types.bound"),
    "E0208": ("types.arguments", "types.arguments"),
    "E0209": ("types.return", "types.return"),
    "E0210": ("types.optional_chain", "types.optional_chain"),
    "E0211": ("types.pattern", "types.pattern"),
    "E0212": ("types.object_safety", "types.object_safety"),
    "E0213": ("types.generic_termination", "types.generic_termination"),
    "E0214": ("types.arity", "types.arity"),
    "E0215": ("types.never", "types.never"),
    "E0216": ("types.optional_suffix", "types.optional_suffix"),
    "E0301": ("ownership.move", "ownership.move"),
    "E0302": ("ownership.initialization", "ownership.initialization"),
    "E0303": ("ownership.move_borrowed", "ownership.move_borrowed"),
    "E0304": ("ownership.return_view", "ownership.return_view"),
    "E0305": ("ownership.exclusive", "ownership.exclusive"),
    "E0306": ("ownership.exclusive", "ownership.conflict"),
    "E0307": ("ownership.take", "ownership.take"),
    "E0308": ("ownership.inout", "ownership.inout"),
    "E0309": ("ownership.escape", "ownership.escape"),
    "E0310": ("ownership.store_view", "ownership.store_view"),
    "E0311": ("ownership.drop", "ownership.drop"),
    "E0312": ("ownership.definite_init", "ownership.definite_init"),
    "E0313": ("ownership.index_move", "ownership.index_move"),
    "E0314": ("ownership.temporary", "ownership.temporary"),
    "E0401": ("contracts.type", "contracts.type"),
    "E0402": ("contracts.purity", "contracts.purity"),
    "E0403": ("contracts.resources", "contracts.resources"),
    "E0404": ("contracts.unchecked", "contracts.unchecked"),
    "E0405": ("contracts.invariant", "contracts.invariant"),
    "E0406": ("contracts.no_alloc", "contracts.no_alloc"),
    "E0407": ("contracts.no_panic", "contracts.no_panic"),
    "E0408": ("contracts.pure", "contracts.pure"),
    "E0409": ("contracts.assume", "contracts.assume"),
    "E0410": ("contracts.old", "contracts.old"),
    "E0411": ("contracts.result", "contracts.result"),
    "E0412": ("contracts.position", "contracts.position"),
    "E0501": ("caps.missing", "caps.missing"),
    "E0502": ("caps.policy", "caps.policy"),
    "E0503": ("caps.widen", "caps.widen"),
    "E0504": ("caps.broad", "caps.broad"),
    "E0505": ("caps.pure", "caps.pure"),
    "E0506": ("caps.escape", "caps.escape"),
    "E0507": ("caps.construct", "caps.construct"),
    "E0508": ("caps.generic", "caps.generic"),
    "E0601": ("ffi.unsafe", "ffi.unsafe"),
    "E0602": ("ffi.reason", "ffi.reason"),
    "E0603": ("ffi.repr", "ffi.repr"),
    "E0604": ("ffi.abi", "ffi.abi"),
    "E0605": ("ffi.unwind", "ffi.unwind"),
    "E0606": ("ffi.asm_target", "ffi.asm_target"),
    "E0607": ("ffi.asm_operand", "ffi.asm_operand"),
    "E0608": ("ffi.signature", "ffi.signature"),
    "E0609": ("ffi.unsupported", "ffi.unsupported"),
    "E0610": ("ffi.pointer", "ffi.pointer"),
    "E0611": ("ffi.call", "ffi.call"),
    "E0612": ("ffi.asm", "ffi.asm"),
    "E0701": ("concurrency.send", "concurrency.send"),
    "E0702": ("concurrency.sync", "concurrency.sync"),
    "E0703": ("concurrency.await", "concurrency.await"),
    "E0704": ("concurrency.detach", "concurrency.detach"),
    "E0705": ("concurrency.scope", "concurrency.scope"),
    "E0706": ("concurrency.blocking", "concurrency.blocking"),
    "E0707": ("concurrency.join", "concurrency.join"),
    "E0801": ("build.reproducible", "build.reproducible"),
    "E0802": ("build.hash", "build.hash"),
    "E0803": ("build.toolchain", "build.toolchain"),
    "E0804": ("build.cycle", "build.cycle"),
    "E0805": ("build.feature", "build.feature"),
    "E0806": ("build.manifest", "build.manifest"),
    "E0807": ("build.cache", "build.cache"),
    "E0808": ("build.policy", "build.policy"),
    "E0809": ("build.unsupported", "build.unsupported"),
    "E0901": ("trust.stale_base", "trust.stale_base"),
    "E0902": ("trust.authority", "trust.authority"),
    "E0903": ("trust.obligation", "trust.obligation"),
    "E0904": ("trust.malformed", "trust.malformed"),
    "E0905": ("trust.slice", "trust.slice"),
    "E0906": ("trust.attestation", "trust.attestation"),
    "W0101": ("warnings.deprecated", "warnings.deprecated"),
    "W0102": ("warnings.must_use", "warnings.must_use"),
    "W0103": ("warnings.panic", "warnings.panic"),
    "W0201": ("warnings.authority", "warnings.authority"),
    "W0202": ("warnings.unused_capability", "warnings.unused_capability"),
    "W0203": ("warnings.unsafe", "warnings.unsafe"),
    "W0301": ("warnings.contract", "warnings.contract"),
    "W0302": ("warnings.large_foreign", "warnings.large_foreign"),
    "R0001": ("runtime.contract", "runtime.contract"),
    "R0002": ("runtime.panic", "runtime.panic"),
    "R0003": ("runtime.overflow", "runtime.overflow"),
    "R0004": ("runtime.bounds", "runtime.bounds"),
    "R0005": ("runtime.allocation", "runtime.allocation"),
    "R0006": ("runtime.task", "runtime.task"),
    "R0007": ("runtime.ffi", "runtime.ffi"),
    "R0008": ("runtime.assertion", "runtime.assertion"),
    "R0009": ("runtime.timeout", "runtime.timeout"),
    "R0010": ("runtime.property", "runtime.property"),
}


def code_category(code: str) -> tuple[str, str]:
    if code in _CATEGORY_RULES:
        return _CATEGORY_RULES[code]
    prefix = code[:1]
    area = {
        "E": "error",
        "W": "warning",
        "R": "runtime",
        "F": "foreign",
    }.get(prefix, "diagnostic")
    return area, code.lower()


def warning_codes() -> set[str]:
    return {c for c in _CATEGORY_RULES if c.startswith("W")}


def diagnostic_json(diags: list[Diagnostic], sources: SourceMap) -> dict:
    sink = DiagnosticSink(max_errors=None)
    for d in diags:
        sink.add(d)
    return sink.to_json(sources)
