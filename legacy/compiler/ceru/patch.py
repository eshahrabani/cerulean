"""Semantic patches and change certificates (spec chapter 18.4).

A patch is a set of UTF-8 byte-range edits bound to the exact base it was
authored against. Applying one requires a green staged verification, an exact
declaration of every authority, trust, and obligation delta, and an all-or-none
write.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import ast
from .diag import TOOLCHAIN, target_triple
from .driver import CheckOptions, CheckOutcome, analyze, program_source_hash
from .format import format_program
from .model import ProgramInfo
from .source import Span, posix
from .trust import (
    analyze_staged,
    bytes_digest,
    digest,
    display_path,
    item_text,
    obligation_hash,
    relative_diagnostics,
    relative_source_path,
    stage_options,
    symbol_entries,
    symbol_hash,
    test_hash,
)

SCHEMA = "cerulean.patch.v1"
TRUST_KINDS = ("asm", "foreign", "unsafe")
TOP_KEYS = {"schema", "base", "intent", "edits", "declared"}
DECLARED_KEYS = {"capabilities_added", "trust_added", "obligations_changed", "reason"}
CHECK_KEYS = ("fmt", "parse", "names", "types", "ownership", "caps", "contracts", "policy", "tests")


class PatchError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = 1):
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code


@dataclass
class ParsedPatch:
    base_program_hash: str
    base_symbols: dict[str, str]
    intent: str
    edits: list[dict]
    declared: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    @property
    def declared_caps(self) -> dict[str, list[str]]:
        return {fn: sorted(caps) for fn, caps in (self.declared.get("capabilities_added") or {}).items()}

    @property
    def declared_trust(self) -> list[str]:
        return sorted(set(self.declared.get("trust_added") or []))

    @property
    def declared_obligations(self) -> list[str]:
        return sorted(set(self.declared.get("obligations_changed") or []))

    @property
    def reason(self) -> str:
        return self.declared.get("reason") or ""

    def edits_json(self) -> list[dict]:
        return [
            {"file": e["file"], "start": e["start"], "end": e["end"], "replacement": e["replacement"]}
            for e in self.edits
        ]


# ------------------------------------------------------------------ loading


def load_patch(path: Path) -> dict:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PatchError("E0904", f"cannot read patch document: {exc}", 2) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PatchError("E0904", f"patch document is not valid JSON: {exc}", 2) from exc
    if not isinstance(data, dict):
        raise PatchError("E0904", "patch document must be a JSON object", 2)
    return data


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PatchError("E0904", message, 2)


def parse_patch(data: dict) -> ParsedPatch:
    unknown = sorted(set(data) - TOP_KEYS)
    _require(not unknown, f"unknown patch field(s): {', '.join(unknown)}")
    _require(data.get("schema") == SCHEMA, f"`schema` must be `{SCHEMA}`")

    base = data.get("base")
    _require(isinstance(base, dict), "`base` is required and must be an object")
    _require(set(base) <= {"program_hash", "symbols"}, "`base` accepts only `program_hash` and `symbols`")
    program_hash = base.get("program_hash")
    _require(isinstance(program_hash, str) and program_hash.startswith("sha256:"), "`base.program_hash` is required")
    symbols = base.get("symbols")
    _require(isinstance(symbols, dict), "`base.symbols` is required and must be an object")
    for name, value in symbols.items():
        _require(isinstance(name, str) and name, "`base.symbols` keys must be symbol names")
        _require(isinstance(value, str) and value.startswith("sha256:"), f"`base.symbols[{name}]` must be a sha256 hash")

    intent = data.get("intent", "")
    _require(isinstance(intent, str), "`intent` must be a string")

    declared = data.get("declared", {})
    _require(isinstance(declared, dict), "`declared` must be an object")
    unknown = sorted(set(declared) - DECLARED_KEYS)
    _require(not unknown, f"unknown `declared` field(s): {', '.join(unknown)}")
    caps = declared.get("capabilities_added", {})
    _require(isinstance(caps, dict), "`declared.capabilities_added` must be an object")
    for fn, names in caps.items():
        _require(isinstance(fn, str) and fn, "`declared.capabilities_added` keys must be function symbols")
        _require(isinstance(names, list) and all(isinstance(n, str) for n in names), f"`declared.capabilities_added[{fn}]` must be a list of capability names")
    trust = declared.get("trust_added", [])
    _require(isinstance(trust, list) and all(isinstance(t, str) for t in trust), "`declared.trust_added` must be a list")
    bad = sorted(set(trust) - set(TRUST_KINDS))
    _require(not bad, f"`declared.trust_added` has unknown value(s): {', '.join(bad)}")
    obligations = declared.get("obligations_changed", [])
    _require(isinstance(obligations, list) and all(isinstance(o, str) for o in obligations), "`declared.obligations_changed` must be a list")
    reason = declared.get("reason", "")
    _require(isinstance(reason, str), "`declared.reason` must be a string")
    declares_something = bool(caps) or bool(trust) or bool(obligations)
    _require(not declares_something or reason.strip(), "`declared.reason` is required when a delta is declared")

    edits = data.get("edits")
    _require(isinstance(edits, list) and edits, "`edits` is required and must be non-empty")
    normalized = []
    for index, edit in enumerate(edits):
        _require(isinstance(edit, dict), f"`edits[{index}]` must be an object")
        _require(set(edit) == {"file", "start", "end", "replacement"}, f"`edits[{index}]` must have exactly file/start/end/replacement")
        file = edit["file"]
        _require(isinstance(file, str) and file, f"`edits[{index}].file` must be a non-empty string")
        start, end = edit["start"], edit["end"]
        _require(isinstance(start, int) and not isinstance(start, bool) and start >= 0, f"`edits[{index}].start` must be a non-negative integer")
        _require(isinstance(end, int) and not isinstance(end, bool) and end >= start, f"`edits[{index}].end` must be an integer >= start")
        _require(isinstance(edit["replacement"], str), f"`edits[{index}].replacement` must be a string")
        normalized.append({"file": file, "start": start, "end": end, "replacement": edit["replacement"]})
    return ParsedPatch(program_hash, symbols, intent, normalized, declared, data)


def resolve_edit_path(file: str, root: Path) -> Path:
    _require(not file.startswith("/"), f"patch path must be relative: {file}")
    _require("\\" not in file, f"patch path must use POSIX separators: {file}")
    parts = [part for part in file.split("/") if part not in ("", ".")]
    _require(not any(part == ".." for part in parts), f"patch path must not contain `..`: {file}")
    _require(bool(parts), f"patch path is empty: {file}")
    target = Path(root) / Path(*parts)
    try:
        target.resolve().relative_to(Path(root).resolve())
    except ValueError as exc:
        raise PatchError("E0904", f"patch path escapes the source root: {file}", 2) from exc
    _require(target.is_file(), f"patch path does not exist: {file}")
    return target


def _check_overlaps(edits: list[dict]) -> None:
    by_file: dict[str, list[dict]] = {}
    for edit in edits:
        by_file.setdefault(edit["file"], []).append(edit)
    for file, items in by_file.items():
        items.sort(key=lambda e: (e["start"], e["end"]))
        previous = None
        for edit in items:
            if previous is not None and edit["start"] < previous["end"]:
                raise PatchError(
                    "E0904",
                    f"overlapping edits in {file}: [{previous['start']},{previous['end']}) and [{edit['start']},{edit['end']})",
                    2,
                )
            if previous is not None and edit["start"] == previous["start"] and edit["start"] == edit["end"]:
                raise PatchError("E0904", f"duplicate insertion at {file}:{edit['start']}", 2)
            previous = edit


def _overlaps(span: Span, edits: list[dict], file: str) -> bool:
    for edit in edits:
        if edit["file"] != file:
            continue
        if span.start == span.end:
            inside = edit["start"] <= span.start <= edit["end"]
        elif edit["start"] == edit["end"]:
            inside = span.start < edit["start"] < span.end
        else:
            inside = edit["start"] < span.end and span.start < edit["end"]
        if inside:
            return True
    return False


# ------------------------------------------------------------------- deltas


def _caps(program: ProgramInfo) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for fn, caps in program.capabilities.items():
        entry = set(caps)
        if program.broad_authority.get(fn):
            entry.add("Caps")
        if entry:
            out[fn] = entry
    return out


def _caps_delta(before: ProgramInfo, after: ProgramInfo) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    old, new = _caps(before), _caps(after)
    added, removed = {}, {}
    for fn in sorted(set(old) | set(new)):
        gained = sorted(new.get(fn, set()) - old.get(fn, set()))
        lost = sorted(old.get(fn, set()) - new.get(fn, set()))
        if gained:
            added[fn] = gained
        if lost:
            removed[fn] = lost
    return added, removed


def _item_hash(outcome: CheckOutcome, span: Span | None) -> str:
    return bytes_digest(item_text(outcome, span).encode("utf-8"))


def _trust(outcome: CheckOutcome) -> dict[str, set]:
    program = outcome.program
    unsafe = {
        (fn, reason, _item_hash(outcome, span)) for fn, reason, span in program.unsafe_sites
    }
    foreign = {
        (name, fi.abi, _item_hash(outcome, fi.decl.span if fi.decl is not None else None))
        for name, fi in program.foreigns.items()
    }
    asm = set()
    for fn in program.functions.values():
        if fn.decl is None:
            continue
        for node in ast.walk(fn.decl):
            if isinstance(node, ast.AsmExpr):
                asm.add((fn.qualified, _item_hash(outcome, node.span)))
    return {"asm": asm, "foreign": foreign, "unsafe": unsafe}


def _trust_delta(before: CheckOutcome, after: CheckOutcome) -> list[str]:
    old, new = _trust(before), _trust(after)
    return [kind for kind in TRUST_KINDS if new[kind] - old[kind]]


def _obligations(outcome: CheckOutcome) -> tuple[dict[str, str], dict[str, str]]:
    api: dict[str, str] = {}
    tests: dict[str, str] = {}
    for name, entry in symbol_entries(outcome).items():
        if entry.kind == "test":
            tests[name] = test_hash(outcome, entry.obj)
        elif entry.pub and entry.kind in ("function", "type"):
            api[name] = obligation_hash(outcome, name)
    return api, tests


def _obligation_delta(before: CheckOutcome, after: CheckOutcome) -> list[str]:
    old_api, old_tests = _obligations(before)
    new_api, new_tests = _obligations(after)
    changed = set()
    for name, value in old_api.items():
        if new_api.get(name) != value:
            changed.add(name)
    for name in new_api:
        if name not in old_api:
            changed.add(name)
    for name, value in old_tests.items():
        if new_tests.get(name) != value:
            changed.add(name)
    return sorted(changed)


# ------------------------------------------------------------------ staging


def _apply_edits_to_bytes(data: bytes, edits: list[dict]) -> bytes:
    for edit in sorted(edits, key=lambda e: (e["start"], e["end"]), reverse=True):
        data = data[: edit["start"]] + edit["replacement"].encode("utf-8") + data[edit["end"] :]
    return data


def _copy_project(outcome: CheckOutcome, root: Path, dest: Path) -> dict[str, bytes]:
    copied: dict[str, bytes] = {}
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        try:
            rel = relative_source_path(mod.path, root)
        except ValueError:
            continue
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(mod.source.data)
        copied[rel] = mod.source.data
    return copied


def _staged_options(outcome: CheckOutcome, options: CheckOptions, *, run_tests: bool) -> CheckOptions:
    """The same analysis options, reusing the project's resolved manifest.

    Copying `cerulean.toml` into the staging root would re-resolve relative path
    dependencies against the temporary directory and break them, so the staged
    analysis reuses the manifest the original analysis resolved. Package roots
    live outside the source root and are never staged.
    """
    staged = stage_options(options)
    if outcome.manifest is not None:
        staged.manifest_path = str(outcome.manifest.manifest.path)
        # The lockfile pins `package_hash(manifest.root)`, which covers this
        # project's own sources. Staging the patched sources necessarily makes
        # that hash stale, so the staged analysis and the post-apply recheck
        # compare sources without validating root-package freshness. Dependency
        # roots still resolve; `ceru lock` regenerates the lock afterwards.
        staged.validate_lock = False
    staged.test = run_tests
    staged.promote_warnings = run_tests
    return staged


def empty_doc(patch: ParsedPatch | None, triple: str, diagnostics: list) -> dict:
    return {
        "schema": SCHEMA,
        "ok": False,
        "applied": False,
        "change_hash": None,
        "intent": patch.intent if patch is not None else "",
        "base": {
            "program_hash": patch.base_program_hash if patch is not None else None,
            "symbols": patch.base_symbols if patch is not None else {},
        },
        "result": {"program_hash": None, "symbols": {}},
        "edits": patch.edits_json() if patch is not None else [],
        "authority": {"added": {}, "removed": {}, "declared": {}, "policy_ok": False},
        "trust": {"added": [], "declared": []},
        "obligations": {"changed": [], "declared": [], "reason": ""},
        "toolchain": TOOLCHAIN,
        "target": triple,
        "diagnostics": diagnostics,
    }


def _span_for(outcome: CheckOutcome) -> Span:
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        return Span(mod.path, 0, 0)
    for path in outcome.sources.sources:
        return Span(path, 0, 0)
    return Span(".", 0, 0)


def _reject(doc: dict, error: PatchError, outcome: CheckOutcome, base: Path) -> dict:
    outcome.sink.error(error.code, error.message, _span_for(outcome))
    doc["diagnostics"] = relative_diagnostics(outcome, base)
    doc["_exit"] = error.exit_code
    return doc


def check_patch(
    outcome: CheckOutcome,
    patch: ParsedPatch,
    *,
    root: Path,
    options: CheckOptions,
    run_tests: bool,
    seed: int,
    paths: list[str] | None = None,
) -> dict:
    """Validate a patch against the current tree. Never writes source."""
    doc = empty_doc(patch, target_triple(), relative_diagnostics(outcome, root))

    if not outcome.sink.ok:
        return _reject(doc, PatchError("E0904", "cannot patch an ill-typed tree", 2), outcome, root)

    # 1. Edit paths and ranges are shape-level; overlaps are malformed input.
    try:
        for edit in patch.edits:
            resolve_edit_path(edit["file"], root)
        _check_overlaps(patch.edits)
    except PatchError as error:
        return _reject(doc, error, outcome, root)

    originals: dict[str, bytes] = {}
    for edit in patch.edits:
        rel = _relative_edit_file(edit["file"], root)
        if rel not in originals:
            originals[rel] = (Path(root) / rel).read_bytes()
    for edit in patch.edits:
        rel = _relative_edit_file(edit["file"], root)
        if edit["end"] > len(originals[rel]):
            return _reject(
                doc,
                PatchError(
                    "E0904",
                    f"edit range [{edit['start']},{edit['end']}) is out of range for {edit['file']} "
                    f"({len(originals[rel])} bytes)",
                    2,
                ),
                outcome,
                root,
            )

    # 2. The base must be exactly the tree we analyzed.
    current_hash = program_source_hash(outcome)
    if patch.base_program_hash != current_hash:
        return _reject(
            doc,
            PatchError(
                "E0901",
                f"patch base is stale: the patch was authored against {patch.base_program_hash} "
                f"but the tree is {current_hash}",
                1,
            ),
            outcome,
            root,
        )

    # 3. Every touched symbol must be bound by a matching base hash.
    spans = symbol_entries(outcome)
    touched = []
    for name, entry in spans.items():
        if entry.span is None:
            continue
        if _overlaps(entry.span, patch.edits, display_path(entry.span.file, root)):
            touched.append(name)
    for name in sorted(touched):
        expected = patch.base_symbols.get(name)
        current = symbol_hash(outcome, name)
        if expected is None:
            return _reject(
                doc,
                PatchError(
                    "E0901",
                    f"patch edits `{name}` but `base.symbols` has no hash for it; expected {current}",
                    1,
                ),
                outcome,
                root,
            )
        if expected != current:
            return _reject(
                doc,
                PatchError(
                    "E0901",
                    f"patch base hash for `{name}` is stale: expected {expected}, found {current}",
                    1,
                ),
                outcome,
                root,
            )

    patched = {
        file: _apply_edits_to_bytes(data, [e for e in patch.edits if _relative_edit_file(e["file"], root) == file])
        for file, data in originals.items()
    }

    staged_options = _staged_options(outcome, options, run_tests=run_tests)
    with tempfile.TemporaryDirectory(prefix="ceru-patch-") as td:
        dest = Path(td)
        _copy_project(outcome, root, dest)
        for file, data in patched.items():
            target = dest / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        staged = analyze_staged(dest, staged_options)

        # 4. The result must be canonical.
        for mod in sorted(staged.program.modules.values(), key=lambda m: m.name):
            try:
                rel = relative_source_path(mod.path, dest)
            except ValueError:
                continue
            if rel not in patched:
                continue
            try:
                formatted = format_program(mod.ast, mod.source.text)
            except Exception:
                formatted = ""
            if formatted != mod.source.text:
                return _reject(
                    doc,
                    PatchError("E0904", f"patch result in {rel} is not canonical; format the replacement", 1),
                    staged,
                    dest,
                )

        if not staged.sink.ok:
            doc["diagnostics"] = relative_diagnostics(staged, dest)
            doc["_exit"] = 1
            return doc

        checks = {key: value["ok"] for key, value in staged.check_map().items() if key in CHECK_KEYS}

        caps_added, caps_removed = _caps_delta(outcome.program, staged.program)
        trust_added = _trust_delta(outcome, staged)
        obligations_changed = _obligation_delta(outcome, staged)

        doc["authority"] = {
            "added": caps_added,
            "removed": caps_removed,
            "declared": patch.declared_caps,
            "policy_ok": checks["policy"],
        }
        doc["trust"] = {"added": trust_added, "declared": patch.declared_trust}
        doc["obligations"] = {
            "changed": obligations_changed,
            "declared": patch.declared_obligations,
            "reason": patch.reason,
        }
        doc["result"] = {
            "program_hash": program_source_hash(staged),
            "symbols": _result_symbols(staged, patch, touched),
        }
        doc["_staging"] = {
            "originals": originals,
            "patched": patched,
            "staged_hash": program_source_hash(staged),
            "options": options,
            "manifest_path": staged_options.manifest_path,
            "validate_lock": staged_options.validate_lock,
            "paths": list(paths or []),
            "staged": staged,
        }

        # 5. Declarations must match the actual deltas exactly.
        if caps_added != patch.declared_caps:
            return _reject(
                doc,
                PatchError(
                    "E0902",
                    "capability delta does not match `declared.capabilities_added`: "
                    f"added {_render_caps(caps_added)}, declared {_render_caps(patch.declared_caps)}",
                    1,
                ),
                staged,
                dest,
            )
        if trust_added != patch.declared_trust:
            return _reject(
                doc,
                PatchError(
                    "E0902",
                    "trust delta does not match `declared.trust_added`: "
                    f"added {', '.join(trust_added) or '-'}, declared {', '.join(patch.declared_trust) or '-'}",
                    1,
                ),
                staged,
                dest,
            )
        if obligations_changed != patch.declared_obligations:
            missing = [name for name in obligations_changed if name not in patch.declared_obligations]
            extra = [name for name in patch.declared_obligations if name not in obligations_changed]
            detail = []
            if missing:
                detail.append("undeclared change: " + ", ".join(missing))
            if extra:
                detail.append("declared but did not occur: " + ", ".join(extra))
            return _reject(
                doc,
                PatchError("E0903", "obligation delta does not match: " + "; ".join(detail), 1),
                staged,
                dest,
            )
        if (caps_added or trust_added or obligations_changed) and not patch.reason.strip():
            return _reject(
                doc,
                PatchError("E0903", "a delta requires a non-empty `declared.reason`", 1),
                staged,
                dest,
            )

        results: list[dict] = []
        if run_tests:
            results = _run_staged_tests(staged, seed)
            checks["tests"] = all(result["status"] != "failed" for result in results)
            doc["checks"] = checks
            doc["tests"] = _test_entries(staged, results)
            if not checks["tests"]:
                failed = [result["name"] for result in results if result["status"] == "failed"]
                doc["diagnostics"] = relative_diagnostics(staged, dest)
                doc["_exit"] = 1
                return doc
        doc["ok"] = all(checks.values())
        doc["_exit"] = 0 if doc["ok"] else 1
        return doc


def _render_caps(caps: dict[str, list[str]]) -> str:
    return json.dumps(caps, sort_keys=True) if caps else "-"


def _relative_edit_file(file: str, root: Path) -> str:
    return posix(str(resolve_edit_path(file, root).resolve().relative_to(Path(root).resolve())))


def _result_symbols(staged: CheckOutcome, patch: ParsedPatch, touched: list[str]) -> dict[str, str]:
    keys = set(patch.base_symbols) | set(touched)
    out = {}
    for name in sorted(keys):
        try:
            out[name] = symbol_hash(staged, name)
        except KeyError:
            continue
    return out


def _run_staged_tests(staged: CheckOutcome, seed: int) -> list[dict]:
    from .interp import Interpreter

    return Interpreter(staged.program, test_mode=True).run_tests(seed=seed)


def _test_entries(staged: CheckOutcome, results: list[dict]) -> list[dict]:
    hashes = {test.name: test_hash(staged, test) for test in staged.program.tests}
    out = []
    for result in sorted(results, key=lambda r: r["name"]):
        witness = result.get("minimized")
        out.append(
            {
                "name": result["name"],
                "status": result["status"],
                "seed": result.get("seed"),
                "test_hash": hashes.get(result["name"], ""),
                "witness_hash": bytes_digest(witness.encode("utf-8")) if witness else None,
            }
        )
    return out


# -------------------------------------------------------------------- apply


def apply_patch(patch: ParsedPatch, check: dict, *, root: Path) -> None:
    """Write the staged result. All edits or none."""
    staging = check.get("_staging")
    if not staging:
        raise PatchError("E0904", "patch was not staged; run the checks first", 2)
    originals: dict[str, bytes] = staging["originals"]
    patched: dict[str, bytes] = staging["patched"]

    # Concurrent-edit guard: the bytes we validated must still be on disk.
    for rel, data in sorted(originals.items()):
        path = Path(root) / rel
        try:
            current = path.read_bytes()
        except OSError as exc:
            raise PatchError("E0901", f"cannot re-read {rel} before applying: {exc}", 2) from exc
        if current != data:
            raise PatchError(
                "E0901",
                f"{rel} changed after the patch was checked; re-read the base and rebuild the patch",
                1,
            )

    written: list[str] = []
    try:
        for rel in sorted(patched):
            target = Path(root) / rel
            handle, tmp = tempfile.mkstemp(prefix=target.name + ".", dir=str(target.parent))
            try:
                with os.fdopen(handle, "wb") as fh:
                    fh.write(patched[rel])
                os.replace(tmp, target)
            except OSError:
                Path(tmp).unlink(missing_ok=True)
                raise
            written.append(rel)
    except OSError as exc:
        restored = _restore(root, originals, written)
        detail = f"; restored {', '.join(restored)}" if restored else ""
        raise PatchError("E0904", f"cannot write the patched tree: {exc}{detail}", 2) from exc

    staged_hash = staging["staged_hash"]
    recheck_paths = staging.get("paths") or [str(root)]
    recheck_options = stage_options(staging["options"])
    recheck_options.manifest_path = staging.get("manifest_path")
    recheck_options.validate_lock = staging.get("validate_lock", True)
    recheck = analyze(recheck_paths, recheck_options)
    actual = program_source_hash(recheck) if recheck.program.modules else ""
    if actual != staged_hash:
        restored = _restore(root, originals, written)
        detail = f"; restored {', '.join(restored)}" if restored else ""
        raise PatchError(
            "E0904",
            f"the applied tree does not match the staged result ({actual or 'unreadable'} != {staged_hash}){detail}",
            2,
        )


def _restore(root: Path, originals: dict[str, bytes], written: list[str]) -> list[str]:
    restored = []
    for rel in written:
        try:
            (Path(root) / rel).write_bytes(originals[rel])
            restored.append(rel)
        except OSError:
            continue
    return restored


def finalize(doc: dict, applied: bool) -> dict:
    """Set `applied` and derive `change_hash` from the final document."""
    doc["applied"] = bool(applied)
    doc["change_hash"] = None
    if applied and doc.get("ok"):
        body = {key: value for key, value in doc.items() if key not in ("change_hash", "_staging", "_exit")}
        doc["change_hash"] = digest(body)
    return doc


def public_doc(doc: dict) -> dict:
    """Strip private staging keys before serialization."""
    return {key: value for key, value in doc.items() if not key.startswith("_")}
