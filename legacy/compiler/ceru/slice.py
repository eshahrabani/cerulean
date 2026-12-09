"""Proven-complete semantic slices (spec chapter 18.3).

A slice is the target item plus the transitive project closure it needs, grouped
back into one file per module. `complete` is only claimed after the emitted
files are recompiled standalone and the target's interface hash is unchanged.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import ast
from .driver import CheckOptions, CheckOutcome, fn_signature_text
from .model import ConstInfo, FnInfo, ForeignInfo, TypeDef, fn_qualified
from .source import Span, posix
from .trust import (
    SymbolEntry,
    analyze_staged,
    contract_text,
    digest,
    interface_hash,
    item_text,
    relative_diagnostics,
    relative_source_path,
    resolve_symbol,
    span_with_modifiers,
    symbol_entries,
    symbol_hash,
    test_hash,
    test_symbol,
)


class SliceError(Exception):
    """A slice cannot be materialized."""


@dataclass
class _Unit:
    key: str
    module: str
    path: str
    start: int
    span: Span
    text: str
    symbols: list[str] = field(default_factory=list)
    type_paths: list[tuple[str, ...]] = field(default_factory=list)
    refs: list[tuple[str, ...]] = field(default_factory=list)


def _units_by_module(outcome: CheckOutcome, root: Path) -> dict[str, list[_Unit]]:
    out: dict[str, list[_Unit]] = {}
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        try:
            relative_source_path(mod.path, root)
        except ValueError:
            # A module outside the source root (a package or the standard
            # library) is available at recompilation time; it is not emitted.
            continue
        units: list[_Unit] = []
        for item in mod.ast.items:
            if isinstance(item, ast.ImportDecl):
                continue
            span = span_with_modifiers(
                item.span, list(getattr(item, "attrs", []) or []), mod.source
            )
            unit = _Unit(
                key=f"{mod.name}@{span.start}",
                module=mod.name,
                path=mod.path,
                start=span.start,
                span=span,
                text=item_text(outcome, span),
            )
            for node in ast.walk(item):
                if isinstance(node, (ast.TypePath, ast.DynTypeNode)):
                    unit.type_paths.append(tuple(node.path))
                elif isinstance(node, (ast.PathExpr, ast.PathPattern)):
                    unit.refs.append(tuple(node.path))
            units.append(unit)
        out[mod.name] = units
    return out


def _find_unit(units: dict[str, list[_Unit]], entry: SymbolEntry) -> _Unit | None:
    for unit in units.get(entry.module, []):
        if unit.span.file == entry.span.file and unit.start <= entry.span.start < unit.span.end:
            return unit
    return None


def _assign_symbols(units: dict[str, list[_Unit]], entries: dict[str, SymbolEntry]) -> dict[str, str]:
    """Attach every symbol entry to its enclosing top-level unit."""
    symbol_unit: dict[str, str] = {}
    for name, entry in entries.items():
        unit = _find_unit(units, entry)
        if unit is None:
            continue
        unit.symbols.append(name)
        symbol_unit[name] = unit.key
    for group in units.values():
        for unit in group:
            unit.symbols.sort()
    return symbol_unit


def _resolve_type(
    outcome: CheckOutcome, module: str, path: tuple[str, ...], entries: dict[str, SymbolEntry]
) -> str | None:
    if not path:
        return None
    program = outcome.program
    mod = program.modules.get(module)
    if mod is not None:
        sym = mod.symbols.get(path[0])
        if isinstance(sym, TypeDef):
            return sym.name
        if len(path) > 1:
            target = mod.import_targets.get(path[0])
            other = program.modules.get(target or "")
            if other is not None:
                sym = other.symbols.get(path[1])
                if isinstance(sym, TypeDef):
                    return sym.name
    matches = [td.name for td in program.types.values() if not td.builtin and td.short == path[0] and td.name in entries]
    return matches[0] if len(matches) == 1 else None


def _resolve_ref(outcome: CheckOutcome, module: str, path: tuple[str, ...]) -> str | None:
    if not path:
        return None
    program = outcome.program
    mod = program.modules.get(module)
    if mod is not None:
        sym = mod.symbols.get(path[0])
        if isinstance(sym, FnInfo):
            return sym.qualified
        if isinstance(sym, TypeDef):
            return sym.name
        if isinstance(sym, ConstInfo):
            return sym.qualified
        if isinstance(sym, ForeignInfo):
            return fn_qualified(mod.name, sym.name)
        if len(path) > 1:
            target = mod.import_targets.get(path[0])
            other = program.modules.get(target or "")
            if other is not None:
                sym = other.symbols.get(path[1])
                if isinstance(sym, FnInfo):
                    return sym.qualified
                if isinstance(sym, TypeDef):
                    return sym.name
                if isinstance(sym, ConstInfo):
                    return sym.qualified
    return None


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


def _target_interface(outcome: CheckOutcome, entry: SymbolEntry, tests: list) -> dict:
    module = outcome.program.modules.get(entry.module)
    source_text = module.source.text if module else ""
    if entry.kind == "function":
        fn = entry.obj
        return {
            "signature": fn_signature_text(fn),
            "requires": [contract_text(c.expr, source_text) for c in fn.contracts if c.kind == "requires"],
            "ensures": [contract_text(c.expr, source_text) for c in fn.contracts if c.kind == "ensures"],
            "capabilities": sorted(outcome.program.capabilities.get(fn.qualified, set())),
            "tests": sorted({test.name for test in tests}),
            "test_hashes": {test_symbol(test): test_hash(outcome, test) for test in tests},
        }
    if entry.kind == "type":
        td = entry.obj
        return {
            "signature": f"{td.kind} {td.short}",
            "requires": [],
            "ensures": [],
            "capabilities": [],
            "tests": sorted({test.name for test in tests}),
            "test_hashes": {test_symbol(test): test_hash(outcome, test) for test in tests},
        }
    return {
        "signature": entry.symbol,
        "requires": [],
        "ensures": [],
        "capabilities": [],
        "tests": sorted({test.name for test in tests}),
        "test_hashes": {test_symbol(test): test_hash(outcome, test) for test in tests},
    }


def _render_file(outcome: CheckOutcome, module: str, units: list[_Unit], root: Path) -> dict:
    mod = outcome.program.modules[module]
    ordered = sorted(units, key=lambda u: u.start)
    referenced = set()
    for unit in ordered:
        referenced.update(path[0] for path in unit.type_paths)
        referenced.update(path[0] for path in unit.refs)
    imports = [imp for imp in mod.imports if imp.path[-1] in referenced]
    lines = ["module " + ".".join(mod.ast.module_path) + ";", ""]
    if imports:
        for imp in sorted(imports, key=lambda i: i.path):
            lines.append("import " + ".".join(imp.path) + ";")
        lines.append("")
    for idx, unit in enumerate(ordered):
        if idx:
            lines.append("")
        lines.extend(unit.text.split("\n"))
    text = "\n".join(lines).rstrip("\n") + "\n"
    symbols = {
        name: symbol_hash(outcome, name) for name in sorted(s for u in ordered for s in u.symbols)
    }
    return {"path": posix(relative_source_path(mod.path, root)), "text": text, "symbols": symbols}


def build_slice(
    outcome: CheckOutcome,
    symbol: str,
    *,
    root: Path,
    budget: int | None = None,
    include_tests: bool = False,
) -> dict:
    entries = symbol_entries(outcome)
    entry = resolve_symbol(outcome, symbol)
    if entry.symbol not in entries:
        raise SliceError(f"symbol `{symbol}` has no source declaration")

    units = _units_by_module(outcome, root)
    symbol_unit = _assign_symbols(units, entries)
    by_key = {unit.key: unit for group in units.values() for unit in group}

    start_key = symbol_unit.get(entry.symbol)
    if start_key is None:
        raise SliceError(f"symbol `{symbol}` is not emitted from a project module")

    tests = _associated_tests(outcome, entry.module, entry.short())
    seeds = [start_key]
    if include_tests:
        for test in tests:
            key = symbol_unit.get(test_symbol(test))
            if key:
                seeds.append(key)

    needed: set[str] = set()
    queue = list(seeds)
    while queue:
        key = queue.pop()
        if key in needed or key not in by_key:
            continue
        needed.add(key)
        unit = by_key[key]
        for symbol_name in unit.symbols:
            for callee in sorted(outcome.program.call_graph.get(symbol_name, ())):
                target = symbol_unit.get(callee)
                if target:
                    queue.append(target)
        for path in unit.type_paths:
            name = _resolve_type(outcome, unit.module, path, entries)
            if name and symbol_unit.get(name):
                queue.append(symbol_unit[name])
        for path in unit.refs:
            name = _resolve_ref(outcome, unit.module, path)
            if name and symbol_unit.get(name):
                queue.append(symbol_unit[name])

    emitted_symbols = {name for key in needed for name in by_key[key].symbols}
    files = []
    for module in sorted(units):
        chosen = [by_key[key] for key in needed if by_key[key].module == module]
        if chosen:
            files.append(_render_file(outcome, module, chosen, root))

    omitted = [
        {"symbol": name, "reason": "not reachable from target"}
        for name in sorted(entries)
        if name not in emitted_symbols
    ]

    payload = {
        "schema": "cerulean.slice.v1",
        "ok": False,
        "complete": False,
        "target": entry.symbol,
        "program_hash": None,
        "interface_hash": None,
        "slice_hash": None,
        "over_budget": False,
        "budget": budget,
        "files": [],
        "target_interface": _target_interface(outcome, entry, tests),
        "omitted": omitted,
        "certificate": {
            "method": "standalone-recompile",
            "standalone_ok": False,
            "target_interface_hash": None,
            "diagnostics": [],
        },
        "diagnostics": [],
    }
    if not outcome.sink.ok:
        payload["diagnostics"] = relative_diagnostics(outcome, root)
        return payload

    from .driver import program_source_hash

    payload["program_hash"] = program_source_hash(outcome)
    payload["files"] = files
    payload["slice_hash"] = digest(files)
    if entry.kind == "function":
        full_interface = interface_hash(outcome, entry.obj)
        payload["interface_hash"] = full_interface
        payload["certificate"]["target_interface_hash"] = full_interface
    else:
        payload["interface_hash"] = symbol_hash(outcome, entry.symbol)
        payload["certificate"]["target_interface_hash"] = payload["interface_hash"]

    with tempfile.TemporaryDirectory(prefix="ceru-slice-") as td:
        dest = Path(td)
        for item in files:
            target = dest / item["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["text"], encoding="utf-8")
        staged = analyze_staged(dest, CheckOptions(check_format=False, max_errors=None))
        standalone_ok = staged.sink.ok
        payload["certificate"]["standalone_ok"] = standalone_ok
        if not standalone_ok:
            payload["certificate"]["diagnostics"] = relative_diagnostics(staged, dest)
        else:
            standalone_entry = symbol_entries(staged).get(entry.symbol)
            standalone_interface = None
            if standalone_entry is not None and standalone_entry.kind == "function":
                standalone_interface = interface_hash(staged, standalone_entry.obj)
            elif standalone_entry is not None:
                standalone_interface = symbol_hash(staged, standalone_entry.symbol)
            preserved = standalone_interface == payload["interface_hash"]
            payload["complete"] = bool(standalone_ok and preserved)

    payload["ok"] = True
    _apply_budget(payload, budget)
    return payload


def _apply_budget(payload: dict, budget: int | None) -> None:
    if budget is None:
        return
    over = False
    while len(json.dumps(payload)) // 4 > budget:
        interface = payload["target_interface"]
        if interface["tests"] or interface["test_hashes"]:
            interface["tests"] = []
            interface["test_hashes"] = {}
            over = True
            continue
        if payload["omitted"]:
            payload["omitted"] = []
            over = True
            continue
        if interface["requires"] or interface["ensures"]:
            interface["requires"] = []
            interface["ensures"] = []
            over = True
            continue
        if interface["signature"]:
            interface["signature"] = ""
            over = True
            continue
        over = True
        break
    payload["over_budget"] = over


def write_slice_tree(payload: dict, out_dir: Path) -> None:
    out = Path(out_dir)
    if out.exists() and not out.is_dir():
        raise SliceError(f"`--out` is not a directory: {out}")
    if out.is_dir() and any(out.iterdir()):
        raise SliceError(f"`--out` directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    for item in payload.get("files", []):
        target = out / item["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item["text"], encoding="utf-8")

