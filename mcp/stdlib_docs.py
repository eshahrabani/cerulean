"""Extract compact API documentation from the Cerulean source standard library.

The extractor is intentionally line-based and read-only. The standard library
uses one top-level item per ``pub`` declaration with ordinary Cerulean
formatting, so a small scanner is enough to produce reliable signatures,
contracts, type definitions, and doc comments without compiling anything.
"""

from __future__ import annotations

import re
from pathlib import Path

MODULE_SUMMARIES: dict[str, str] = {
    "args": "Command-line argument helpers over the `Args` capability.",
    "collections": "Slice and collection helpers (sums, extrema, reversal, membership).",
    "core": "Ordering, min/max/clamp, signs, and small text helpers.",
    "encoding": "Hex and base64 encoding over `Bytes` / `Text`.",
    "env": "Environment lookups over the `Env` capability.",
    "fs": "Filesystem helpers over the `Fs` capability.",
    "gpu": "Optional accelerator wrappers behind `Gpu` with deterministic CPU fallback.",
    "gui": "Raster canvas, RGB PNG writer, decorated HiDPI Wayland windows, viewport scaling, and TrueType fonts.",
    "http": "HTTP/1.1 URL, request, header, and fetch model over `Net`.",
    "interop": "Process-level interop helpers over the `Proc` capability.",
    "io": "Print and capability-backed input/output wrappers.",
    "json": "Recursive JSON value type, parser, stringifier, and accessors.",
    "log": "Clock-stamped stderr logging over `Clock`.",
    "math": "Pure Cerulean floating-point math and integer helpers.",
    "media": "Pure software media header inspection and playback state model.",
    "net": "Capability-preserving TCP helpers over `Net`.",
    "path": "Portable path string operations.",
    "platform": "Declared compiler/runtime intrinsic signatures (unsafe boundary).",
    "proc": "Process execution wrappers over `Proc`.",
    "random": "Bounded random values, shuffling, and random bytes over `Rng`.",
    "raw": "Registry-backed low-level intrinsic wrappers behind unsafe contracts.",
    "simd": "Portable scalar reference vector arithmetic and reductions.",
    "sort": "Insertion sort and binary search helpers for common element types.",
    "sys": "Capability-aware wrapper functions for system services.",
    "testing": "Small assertion helpers used by tests.",
    "text": "Text joining, trimming, splitting, padding, and integer parsing.",
    "time": "Duration constructors and clock helpers over `Clock`.",
}

PUB_ITEM_RE = re.compile(
    r"^pub\s+(fn|struct|enum|interface|const|type|static)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
FN_RE = re.compile(r"^pub\s+fn\s+([A-Za-z_][A-Za-z0-9_]*)")
TYPE_RE = re.compile(r"^pub\s+(struct|enum|interface)\s+([A-Za-z_][A-Za-z0-9_]*)")
VALUE_RE = re.compile(r"^pub\s+(const|type|static)\s+([A-Za-z_][A-Za-z0-9_]*)")


def normalize_module_name(name: str) -> str:
    """Accept ``math``, ``std.math``, or ``math.ceru`` and return the stem."""
    value = name.strip()
    if value.endswith(".ceru"):
        value = value[:-5]
    if value.startswith("std."):
        value = value[4:]
    if "/" in value or "\\" in value or not re.fullmatch(r"[a-z_][a-z0-9_]*", value):
        raise ValueError(f"invalid stdlib module name: {name!r}")
    return value


def stdlib_dir(root: Path) -> Path:
    return root / "stdlib" / "src" / "std"


def module_names(root: Path) -> list[str]:
    directory = stdlib_dir(root)
    if not directory.is_dir():
        return []
    return sorted(path.stem for path in directory.glob("*.ceru"))


def module_path(root: Path, module: str) -> Path:
    return stdlib_dir(root) / f"{normalize_module_name(module)}.ceru"


def _doc_above(lines: list[str], index: int) -> str:
    docs: list[str] = []
    cursor = index - 1
    while cursor >= 0:
        stripped = lines[cursor].strip()
        if not stripped.startswith("///"):
            break
        text = stripped[3:]
        if text.startswith(" "):
            text = text[1:]
        docs.append(text)
        cursor -= 1
    docs.reverse()
    return "\n".join(docs).strip()


def _module_summary(lines: list[str], first_item_line: int, module: str) -> str:
    summary: list[str] = []
    started = False
    limit = first_item_line if first_item_line >= 0 else len(lines)
    for line in lines[:limit]:
        stripped = line.strip()
        if stripped.startswith("module "):
            continue
        if stripped.startswith("//") and not stripped.startswith("///"):
            started = True
            text = stripped[2:]
            if text.startswith(" "):
                text = text[1:]
            summary.append(text.rstrip())
        elif started and stripped == "":
            if summary:
                break
        elif started and stripped != "":
            break
    text = "\n".join(summary).strip()
    if text:
        return text
    return MODULE_SUMMARIES.get(module, "")


def _collect_function(lines: list[str], start: int) -> tuple[str, list[str], int]:
    """Return (base_signature, contract_lines, next_index)."""
    parts: list[str] = []
    contracts: list[str] = []
    index = start
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped.startswith("requires ") or stripped.startswith("ensures "):
            contracts.append(stripped)
            index += 1
            continue
        if stripped.endswith("{"):
            parts.append(stripped[:-1].rstrip())
            index += 1
            break
        if stripped.endswith(";"):
            parts.append(stripped[:-1].rstrip())
            index += 1
            break
        parts.append(stripped)
        index += 1
    signature = " ".join(part for part in parts if part)
    signature = re.sub(r"\s+", " ", signature).strip()
    return signature, contracts, index


def _collect_block(lines: list[str], start: int) -> tuple[str, int]:
    """Collect a balanced ``{ ... }`` type definition starting at *start*."""
    collected: list[str] = []
    depth = 0
    seen_open = False
    index = start
    while index < len(lines):
        line = lines[index].rstrip()
        collected.append(line)
        for char in line:
            if char == "{":
                depth += 1
                seen_open = True
            elif char == "}":
                depth -= 1
        index += 1
        if seen_open and depth <= 0:
            break
    return "\n".join(collected), index


def _collect_declaration(lines: list[str], start: int) -> tuple[str, int]:
    collected: list[str] = []
    index = start
    while index < len(lines):
        stripped = lines[index].strip()
        collected.append(stripped)
        index += 1
        if stripped.endswith(";"):
            break
    return " ".join(collected), index


def extract_module(root: Path, module: str) -> dict:
    """Extract public API items from one standard-library module."""
    name = normalize_module_name(module)
    path = module_path(root, name)
    if not path.is_file():
        raise FileNotFoundError(f"unknown stdlib module `{name}`")
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    summary_lines = text.splitlines()
    items: list[dict] = []
    first_item = -1
    index = 0
    in_foreign = False
    while index < len(lines):
        line = lines[index]
        if line.startswith("foreign "):
            in_foreign = True
            index += 1
            continue
        if in_foreign and line.startswith("    pub fn "):
            if first_item < 0:
                first_item = index
            signature = line.strip()
            if signature.endswith(";"):
                signature = signature[:-1].rstrip()
            fn_name_match = FN_RE.match(signature)
            fn_name = fn_name_match.group(1) if fn_name_match else ""
            items.append(
                {
                    "kind": "fn",
                    "name": fn_name,
                    "signature": signature,
                    "contracts": [],
                    "body": "",
                    "docs": "Declared inside a `foreign \"intrinsic\"` block; call only inside `unsafe` after validating its contract.",
                }
            )
            index += 1
            continue
        if in_foreign and line.startswith("}"):
            in_foreign = False
        if line.startswith("pub "):
            match = PUB_ITEM_RE.match(line)
            if match:
                kind = match.group(1)
                item_name = match.group(2)
                doc = _doc_above(lines, index)
                if kind == "fn":
                    if first_item < 0:
                        first_item = index
                    signature, contracts, next_index = _collect_function(lines, index)
                    items.append(
                        {
                            "kind": "fn",
                            "name": item_name,
                            "signature": signature,
                            "contracts": contracts,
                            "body": "",
                            "docs": doc,
                        }
                    )
                    index = next_index
                    continue
                if kind in ("struct", "enum", "interface"):
                    if first_item < 0:
                        first_item = index
                    body, next_index = _collect_block(lines, index)
                    items.append(
                        {
                            "kind": kind,
                            "name": item_name,
                            "signature": line.strip(),
                            "contracts": [],
                            "body": body,
                            "docs": doc,
                        }
                    )
                    index = next_index
                    continue
                if kind in ("const", "type", "static"):
                    if first_item < 0:
                        first_item = index
                    signature, next_index = _collect_declaration(lines, index)
                    items.append(
                        {
                            "kind": kind,
                            "name": item_name,
                            "signature": signature,
                            "contracts": [],
                            "body": "",
                            "docs": doc,
                        }
                    )
                    index = next_index
                    continue
        index += 1
    summary = _module_summary(summary_lines, first_item, name)
    return {
        "module": f"std.{name}",
        "stem": name,
        "path": str(path.relative_to(root)),
        "summary": summary,
        "items": items,
    }


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def render_module(root: Path, module: str, compact: bool = False) -> str:
    """Render one module's public API as Markdown."""
    data = extract_module(root, module)
    out: list[str] = [f"## `{data['module']}`", "", f"Source: `{data['path']}`", ""]
    if data["summary"]:
        out.extend([data["summary"], ""])
    if data["stem"] in ("platform", "raw"):
        out.extend(
            [
                "> Intrinsics are an unsafe, target-specific boundary. Prefer safe",
                "> capability wrappers (`std.fs`, `std.net`, `std.proc`, ...) in application code.",
                "",
            ]
        )
    groups: list[tuple[str, str]] = [
        ("const", "Constants"),
        ("type", "Type aliases"),
        ("static", "Statics"),
        ("struct", "Structs"),
        ("enum", "Enums"),
        ("interface", "Interfaces"),
        ("fn", "Functions"),
    ]
    for kind, heading in groups:
        entries = [item for item in data["items"] if item["kind"] == kind]
        if not entries:
            continue
        if not compact:
            out.extend([f"### {heading}", ""])
        for item in entries:
            if kind in ("struct", "enum", "interface"):
                out.append(f"**`{item['name']}`**")
                if item["docs"]:
                    out.append(f": {_collapse(item['docs'])}")
                out.extend(["", "```cerulean", item["body"], "```", ""])
            elif kind == "fn":
                line = f"- `{item['signature']}`"
                if item["docs"]:
                    line += f" — {_collapse(item['docs'])}"
                out.append(line)
                for contract in item["contracts"]:
                    out.append(f"  - `{contract}`")
            else:
                line = f"- `{item['signature']}`"
                if item["docs"]:
                    line += f" — {_collapse(item['docs'])}"
                out.append(line)
        if not compact:
            out.append("")
    if not data["items"]:
        out.append("_No public items._")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def render_index(root: Path) -> str:
    names = module_names(root)
    lines = [
        "# Cerulean standard library API index",
        "",
        f"Modules: {len(names)} (source under `stdlib/src/std/`).",
        "",
        "| Module | Public items | Summary |",
        "|---|---:|---|",
    ]
    for name in names:
        try:
            data = extract_module(root, name)
        except FileNotFoundError:
            continue
        summary = _collapse(data["summary"])
        lines.append(f"| `std.{name}` | {len(data['items'])} | {summary} |")
    lines.append("")
    return "\n".join(lines)


def render_api_markdown(root: Path) -> str:
    names = module_names(root)
    lines = [
        "# Cerulean standard library API reference",
        "",
        "Generated from `stdlib/src/std/*.ceru` by `python3 mcp/server.py --print-stdlib-api`.",
        "Function entries show the full signature (including contracts); type entries show",
        "the complete definition. Only `pub` items are listed.",
        "",
        "Imports bind the last module segment: `import std.math;` is called as `math.sqrt(x)`.",
        "",
    ]
    for name in names:
        lines.append(render_module(root, name, compact=False))
    return "\n".join(lines).rstrip() + "\n"


def search_api(root: Path, query: str, limit: int = 20) -> list[dict]:
    terms = [term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if term]
    if not terms:
        return []
    matches: list[tuple[int, dict]] = []
    for name in module_names(root):
        try:
            data = extract_module(root, name)
        except FileNotFoundError:
            continue
        module_hit = any(term in data["module"].lower() for term in terms)
        for item in data["items"]:
            haystack = " ".join(
                [
                    data["module"],
                    item["name"],
                    item["kind"],
                    item["signature"],
                    " ".join(item["contracts"]),
                    item["docs"],
                    item["body"],
                ]
            ).lower()
            if not all(term in haystack for term in terms):
                continue
            score = sum(haystack.count(term) for term in terms)
            if any(term == item["name"].lower() for term in terms):
                score += 20
            if module_hit:
                score += 5
            matches.append(
                (
                    -score,
                    {
                        "module": data["module"],
                        "kind": item["kind"],
                        "name": item["name"],
                        "signature": item["signature"],
                        "contracts": item["contracts"],
                        "docs": _collapse(item["docs"]),
                    },
                )
            )
    matches.sort(key=lambda pair: (pair[0], pair[1]["module"], pair[1]["name"]))
    return [item for _, item in matches[: max(1, min(limit, 100))]]
