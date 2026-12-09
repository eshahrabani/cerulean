"""Semantic identity for the proof-carrying change protocol (spec chapter 18).

Every hash here is `sha256:` plus lowercase hex over canonical JSON of the
listed fields. Spans are UTF-8 byte offsets, so item text comes from
`Source.slice_bytes`, never from Python string indexes.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from . import ast
from .diag import TOOLCHAIN, target_triple
from .driver import (
    CheckOptions,
    CheckOutcome,
    analyze,
    fn_signature_text,
    program_artifact_hash,
    program_source_hash,
)
from .source import Span, posix
from .types import display_type


class SymbolError(Exception):
    """An unknown or ambiguous symbol selector. Carries the candidates."""

    def __init__(self, selector: str, candidates: list[str]):
        self.selector = selector
        self.candidates = sorted(candidates)
        if self.candidates:
            message = (
                f"ambiguous symbol `{selector}`: candidates are "
                + ", ".join(self.candidates)
            )
        else:
            message = f"unknown symbol `{selector}`"
        super().__init__(message)


def canonical_json(value: object) -> str:
    """Canonical JSON: sorted keys, no insignificant whitespace."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def bytes_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def source_root(paths: list[str]) -> Path:
    """The directory that module paths are relative to."""
    for raw in paths or ["."]:
        p = Path(raw)
        if p.is_dir():
            return p.resolve()
        resolved = p.resolve()
        for parent in resolved.parents:
            if parent.name == "src":
                return parent.parent
        return resolved.parent
    return Path(".").resolve()


def display_path(path: str, root: Path) -> str:
    """A root-relative POSIX path for documents. Never absolute."""
    try:
        resolved = Path(path).resolve()
        return posix(os.path.relpath(resolved, Path(root).resolve()))
    except (OSError, ValueError):
        return posix(path)


def relative_diagnostics(outcome: CheckOutcome, root: Path) -> list:
    """Diagnostics with every file path made root-relative."""
    out = []
    for diag in outcome.diagnostics_json()["diagnostics"]:
        entry = dict(diag)
        entry["primary"] = {**entry["primary"], "file": display_path(entry["primary"]["file"], root)}
        entry["labels"] = [
            {**label, "file": display_path(label["file"], root)} for label in entry.get("labels", [])
        ]
        if entry.get("related"):
            entry["related"] = [
                {**rel, "file": display_path(rel["file"], root)} if rel.get("file") else rel
                for rel in entry["related"]
            ]
        if entry.get("fixes"):
            entry["fixes"] = [
                {
                    **fix,
                    "edits": [
                        {**edit, "file": display_path(edit["file"], root)} for edit in fix.get("edits", [])
                    ],
                }
                for fix in entry["fixes"]
            ]
        out.append(entry)
    return out


def relative_source_path(path: str, root: Path) -> str:
    """POSIX path relative to ``root``. Raises ``ValueError`` outside the root."""
    resolved = Path(path).resolve()
    try:
        rel = resolved.relative_to(Path(root).resolve())
    except ValueError as exc:
        raise ValueError(f"source file is outside the source root: {path}") from exc
    return posix(rel.as_posix())


def item_text(outcome: CheckOutcome, span: Span | None) -> str:
    if span is None or not span.file:
        return ""
    source = outcome.sources.get(span.file)
    if source is None:
        return ""
    return source.slice_bytes(span.start, span.end)


def contract_text(expr: ast.Expr, source_text: str) -> str:
    from .format import Formatter

    try:
        return Formatter(source_text, [])._expr(expr, 0)
    except Exception:
        return "<contract>"


def test_symbol(test) -> str:
    return f"{test.module}::test::{test.name}"


# ------------------------------------------------------------ symbol table


@dataclass
class SymbolEntry:
    symbol: str
    kind: str  # function | type | const | static | foreign | test
    span: Span | None
    pub: bool
    obj: object
    module: str

    def short(self) -> str:
        if self.kind == "type":
            return getattr(self.obj, "short", self.symbol.rsplit(".", 1)[-1])
        return getattr(self.obj, "name", self.symbol.rsplit(".", 1)[-1])


def item_attrs(program, module: str, span: Span | None) -> list:
    """Attributes declared on the top-level item containing ``span``."""
    if span is None or not span.file:
        return []
    mod = program.modules.get(module)
    if mod is None:
        return []
    for item in mod.ast.items:
        item_span = getattr(item, "span", None)
        if item_span is None or item_span.file != span.file:
            continue
        if item_span.start <= span.start < item_span.end:
            return list(getattr(item, "attrs", []) or [])
    return []


_ITEM_PREFIX = b" \t\r\n"


def span_with_modifiers(span: Span | None, attrs: list, source=None) -> Span | None:
    """Extend an item span back over ``pub`` and leading ``@attributes``.

    Parser item spans start at the declaration keyword (``fn``/``struct``/...),
    so without this an edit to ``pub`` or to an attribute would be invisible to
    identity and to patch overlap detection, and an emitted slice would drop
    visibility. The scan is over bytes, because spans are byte offsets.
    """
    if span is None:
        return None
    start = span.start
    data = source.data if source is not None else None
    if data is not None:
        idx = start
        while idx > 0 and data[idx - 1] in _ITEM_PREFIX:
            idx -= 1
        if idx >= 3 and data[idx - 3 : idx] == b"pub":
            before = data[idx - 4 : idx - 3]
            if idx == 3 or not (before.isalnum() or before == b"_"):
                start = idx - 3
    for attr in attrs:
        if attr.span.file == span.file and attr.span.start < start:
            start = attr.span.start
    return span if start == span.start else Span(span.file, start, span.end)


def symbol_entries(outcome: CheckOutcome) -> dict[str, SymbolEntry]:
    """Every declared, source-backed symbol in the program, keyed canonically."""
    program = outcome.program
    modules = set(program.modules)
    out: dict[str, SymbolEntry] = {}

    def add(entry: SymbolEntry, attrs: list = ()) -> None:
        span = entry.span
        if span is None or not span.file or entry.module not in modules:
            return
        entry.span = span_with_modifiers(span, list(attrs), outcome.sources.get(span.file))
        out.setdefault(entry.symbol, entry)

    for fn in program.functions.values():
        if fn.is_foreign or fn.module not in modules:
            continue
        add(SymbolEntry(fn.qualified, "function", fn.span, fn.pub, fn, fn.module), fn.attrs)
    for td in program.types.values():
        if td.builtin:
            continue
        add(SymbolEntry(td.name, "type", td.span, td.pub, td, td.module), td.attrs)
    for info in program.consts.values():
        add(
            SymbolEntry(info.qualified, "const", info.span, info.pub, info, info.module),
            item_attrs(program, info.module, info.span),
        )
    for info in program.statics.values():
        add(
            SymbolEntry(info.qualified, "static", info.span, info.pub, info, info.module),
            item_attrs(program, info.module, info.span),
        )
    for name, fi in program.foreigns.items():
        decl = fi.decl
        add(SymbolEntry(name, "foreign", decl.span if decl is not None else None, fi.pub, fi, fi.module), fi_decl_attrs(decl))
    for test in program.tests:
        add(SymbolEntry(test_symbol(test), "test", test.span, True, test, test.module), test.attrs)
    return dict(sorted(out.items()))


def fi_decl_attrs(decl) -> list:
    return list(getattr(decl, "attrs", []) or []) if decl is not None else []


def resolve_symbol(outcome: CheckOutcome, selector: str) -> SymbolEntry:
    entries = symbol_entries(outcome)
    if selector in entries:
        return entries[selector]
    candidates = [name for name, entry in entries.items() if entry.short() == selector]
    if len(candidates) == 1:
        return entries[candidates[0]]
    raise SymbolError(selector, candidates)


# ------------------------------------------------------------------- hashes


def _attr_text(attr: ast.Attribute) -> str:
    from .format import Formatter

    return Formatter("", [])._format_attr(attr)


def _contract_pairs(outcome: CheckOutcome, fn, module_source: str) -> list[list[str]]:
    pairs = [[c.kind, contract_text(c.expr, module_source)] for c in fn.contracts]
    return sorted(pairs)


def interface_hash(outcome: CheckOutcome, fn) -> str:
    module = outcome.program.modules.get(fn.module)
    source_text = module.source.text if module else ""
    return digest(
        {
            "symbol": fn.qualified,
            "signature": fn_signature_text(fn),
            "params": [display_type(p.ty) for p in fn.params],
            "ret": display_type(fn.ret),
            "requires": [
                contract_text(c.expr, source_text) for c in fn.contracts if c.kind == "requires"
            ],
            "ensures": [
                contract_text(c.expr, source_text) for c in fn.contracts if c.kind == "ensures"
            ],
            "capabilities": sorted(outcome.program.capabilities.get(fn.qualified, set())),
            "attrs": sorted(_attr_text(a) for a in fn.attrs),
            "is_unsafe": bool(fn.is_unsafe),
        }
    )


def _type_shape(outcome: CheckOutcome, td, module_source: str) -> dict:
    variants = []
    for name, variant in sorted(td.variants.items()):
        if variant.positional:
            shape = [display_type(ty) for ty in variant.positional]
        elif variant.fields:
            shape = [f"{fname}: {display_type(f.ty)}" for fname, f in sorted(variant.fields.items())]
        else:
            shape = []
        variants.append([name, shape])
    methods = [
        [name, interface_hash(outcome, fn)]
        for name, fn in sorted(td.methods.items())
        if fn.pub
    ]
    return {
        "fields": [[name, display_type(f.ty)] for name, f in sorted(td.fields.items())],
        "variants": variants,
        "invariant": contract_text(td.invariant, module_source) if td.invariant is not None else "",
        "methods": methods,
    }


def _associated_tests(outcome: CheckOutcome, module: str, short: str) -> list:
    out = []
    for test in outcome.program.tests:
        if test.module != module:
            continue
        if short and short in test.name:
            out.append(test)
            continue
        for node in ast.walk(test.body):
            if isinstance(node, ast.PathExpr) and node.path and node.path[0] == short:
                out.append(test)
                break
    return out


def test_hash(outcome: CheckOutcome, test) -> str:
    return digest(
        {
            "module": test.module,
            "name": test.name,
            "source_hash": bytes_digest(item_text(outcome, test.body.span).encode("utf-8")),
        }
    )


def obligation_hash(outcome: CheckOutcome, symbol: str) -> str:
    entry = symbol_entries(outcome)[symbol]
    module = outcome.program.modules.get(entry.module)
    module_source = module.source.text if module else ""
    if entry.kind == "function":
        fn = entry.obj
        tests = _associated_tests(outcome, fn.module, fn.name)
        return digest(
            {
                "symbol": symbol,
                "signature": fn_signature_text(fn),
                "contracts": _contract_pairs(outcome, fn, module_source),
                "test_hashes": sorted([[test_symbol(t), test_hash(outcome, t)] for t in tests]),
                "type_shape": {},
            }
        )
    if entry.kind == "type":
        td = entry.obj
        tests = _associated_tests(outcome, td.module, td.short)
        return digest(
            {
                "symbol": symbol,
                "signature": f"{td.kind} {td.name}",
                "contracts": [],
                "test_hashes": sorted([[test_symbol(t), test_hash(outcome, t)] for t in tests]),
                "type_shape": _type_shape(outcome, td, module_source),
            }
        )
    return digest({"symbol": symbol, "signature": "", "contracts": [], "test_hashes": [], "type_shape": {}})


def symbol_hash(outcome: CheckOutcome, symbol: str) -> str:
    entry = symbol_entries(outcome)[symbol]
    span = entry.span
    source_hash = bytes_digest(item_text(outcome, span).encode("utf-8"))
    payload: dict = {"kind": entry.kind, "symbol": symbol, "source_hash": source_hash}
    if entry.kind == "function":
        payload["interface_hash"] = interface_hash(outcome, entry.obj)
    elif entry.kind == "type":
        module = outcome.program.modules.get(entry.module)
        module_source = module.source.text if module else ""
        td = entry.obj
        payload["type_hash"] = digest(
            {
                "source_hash": source_hash,
                "invariant": contract_text(td.invariant, module_source) if td.invariant is not None else "",
            }
        )
    elif entry.kind in ("const", "static"):
        info = entry.obj
        payload["value_hash"] = digest(
            {
                "type": display_type(info.ty),
                "source_hash": bytes_digest(item_text(outcome, info.value.span).encode("utf-8")),
            }
        )
    elif entry.kind == "foreign":
        fi = entry.obj
        payload["foreign_hash"] = digest({"abi": fi.abi, "source_hash": source_hash})
    elif entry.kind == "test":
        payload["test_hash"] = test_hash(outcome, entry.obj)
    return digest(payload)


# ---------------------------------------------------------------- documents


def _diagnostics_doc(outcome: CheckOutcome, root: Path) -> list:
    return relative_diagnostics(outcome, root)


def _zero_span(outcome: CheckOutcome) -> Span:
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        return Span(mod.path, 0, 0)
    return Span(".", 0, 0)


def default_symbol_names(outcome: CheckOutcome, *, include_all: bool = False) -> list[str]:
    out = []
    for name, entry in symbol_entries(outcome).items():
        if entry.kind == "test":
            out.append(name)
            continue
        if entry.pub:
            out.append(name)
            continue
        if include_all and entry.kind in ("function", "type", "const", "foreign"):
            out.append(name)
    return sorted(out)


def build_identity(
    outcome: CheckOutcome,
    *,
    root: Path,
    selector: str | None = None,
    include_all: bool = False,
) -> dict:
    payload = {
        "schema": "cerulean.identity.v1",
        "ok": False,
        "toolchain": TOOLCHAIN,
        "target": target_triple(),
        "program_hash": None,
        "artifact_hash": None,
        "symbols": {},
        "diagnostics": _diagnostics_doc(outcome, root),
    }
    if not outcome.sink.ok:
        return payload
    payload["program_hash"] = program_source_hash(outcome)
    payload["artifact_hash"] = program_artifact_hash(outcome)
    if selector is not None:
        try:
            entry = resolve_symbol(outcome, selector)
        except SymbolError as exc:
            outcome.sink.error("E0102", str(exc), _zero_span(outcome))
            payload["diagnostics"] = _diagnostics_doc(outcome, root)
            return payload
        payload["symbols"] = {entry.symbol: symbol_hash(outcome, entry.symbol)}
    else:
        payload["symbols"] = {
            name: symbol_hash(outcome, name) for name in default_symbol_names(outcome, include_all=include_all)
        }
    payload["ok"] = True
    payload["diagnostics"] = _diagnostics_doc(outcome, root)
    return payload


# ------------------------------------------------------------------ staging


def analyze_staged(dest: Path, options: CheckOptions) -> CheckOutcome:
    return analyze([str(dest)], options)


def stage_options(options: CheckOptions) -> CheckOptions:
    """The same target/feature/policy options, without a caller manifest path."""
    return CheckOptions(
        target=options.target,
        features=set(options.features),
        debug=options.debug,
        test=options.test,
        policy_deny=set(options.policy_deny),
        policy_least_authority=options.policy_least_authority,
        check_format=options.check_format,
        max_errors=None,
        promote_warnings=options.promote_warnings,
        manifest_path=None,
        validate_lock=options.validate_lock,
    )


