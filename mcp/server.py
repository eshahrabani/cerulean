#!/usr/bin/env python3
"""Cerulean MCP server: language documentation and compiler tools for AI agents.

This server speaks the Model Context Protocol over stdio (newline-delimited
JSON-RPC 2.0). It has no third-party dependencies: it wraps the repository's
self-hosted ``ceru`` compiler and serves the AI-agent documentation under
``docs/ai/``, the Cerulean source standard library, examples, diagnostics, and
the normative specification.

Run with ``python3 mcp/server.py`` (MCP stdio mode) or
``python3 mcp/server.py --print-stdlib-api`` to regenerate
``docs/ai/STDLIB_API.md``.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import time
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import stdlib_docs  # noqa: E402

SERVER_NAME = "cerulean"
SERVER_VERSION = "0.1.0"
SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
LATEST_PROTOCOL = "2025-06-18"
MAX_OUTPUT_CHARS = 240_000
DEFAULT_TIMEOUT = 60

ROOT = SCRIPT_DIR.parent
WORKSPACE = Path.cwd()
COMPILER: Path | None = None
DEBUG = False
CATALOG: dict[str, dict[str, Any]] = {}

GUIDE_TOPICS: list[tuple[str, str, str]] = [
    ("index", "README.md", "Documentation index, reading order, and conventions"),
    ("cheatsheet", "CHEATSHEET.md", "One-page syntax, semantics, stdlib, and pitfalls"),
    ("quickstart", "QUICKSTART.md", "Compiler commands, file layout, first program, repair loop"),
    ("language", "LANGUAGE.md", "Complete Cerulean language reference for the B0 compiler"),
    ("ownership", "OWNERSHIP.md", "Moves, borrows, parameter modes, Drop, unsafe, concurrency"),
    ("capabilities", "CAPABILITIES.md", "Caps, capability APIs, attenuation, fakes, policy"),
    ("contracts", "CONTRACTS.md", "Contracts, tests, properties, purity analyses, proving"),
    ("stdlib", "STDLIB.md", "Curated standard library guide and recipes"),
    ("stdlib-api", "STDLIB_API.md", "Generated complete public standard library API"),
    ("cookbook", "COOKBOOK.md", "Complete tested programs and patterns"),
    ("diagnostics", "DIAGNOSTICS.md", "Diagnostic format, common errors, and repairs"),
    ("workflow", "WORKFLOW.md", "Expert agent workflow, review, and verification checklist"),
    ("mcp", "MCP.md", "MCP server setup, tools, resources, prompts, troubleshooting"),
    ("prompt", "PROMPT.md", "Drop-in system prompt for agents without MCP"),
]
GUIDE_TOPIC_ALIASES = {
    "docs": "index",
    "overview": "index",
    "syntax": "language",
    "types": "language",
    "grammar": "language",
    "api": "stdlib-api",
    "stdlib_api": "stdlib-api",
    "errors": "diagnostics",
    "error": "diagnostics",
    "tools": "mcp",
    "setup": "mcp",
    "system-prompt": "prompt",
}

CATEGORY_BY_PREFIX = {
    "E0": "syntax",
    "E1": "names",
    "E2": "types",
    "E3": "ownership",
    "E4": "contracts",
    "E5": "capabilities",
    "E6": "unsafe",
    "E7": "concurrency",
    "E8": "backend",
    "E9": "trust",
    "F0": "foreign",
    "W0": "warning",
    "R0": "runtime",
}

MODULE_DECL_RE = re.compile(
    r"(?m)^\s*module\s+([a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*)\s*;"
)
MODULE_ARG_RE = re.compile(r"^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$")
INFO_CODE_RE = re.compile(r"^[A-Za-z][0-9]{4}$")


class ToolError(Exception):
    """An error in tool invocation or environment (reported with isError=true)."""


class RpcError(Exception):
    """A JSON-RPC protocol error with an explicit code."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Configuration and compiler access
# ---------------------------------------------------------------------------


def detect_root(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("CERULEAN_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    candidate = SCRIPT_DIR.parent
    if (candidate / "stdlib" / "src" / "std").is_dir():
        return candidate
    return Path.cwd().resolve()


def detect_compiler(root: Path, explicit: str | None = None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return path
    env = os.environ.get("CERULEAN_BIN")
    if env:
        path = Path(env).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return path
    for relative in (
        "ceru",
        "build/selfhost/ceru-self",
        "bootstrap/build/ceru-self",
        "build/bootstrap/ceru-self0",
    ):
        candidate = root / relative
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    return None


def configure(root: Path, compiler: Path | None, workspace: Path, debug: bool = False) -> None:
    global ROOT, COMPILER, WORKSPACE, DEBUG, CATALOG
    ROOT = root.resolve()
    COMPILER = compiler
    WORKSPACE = workspace.resolve()
    DEBUG = debug
    CATALOG = load_catalog()


def debug_log(message: str) -> None:
    if DEBUG:
        print(f"[cerulean-mcp] {message}", file=sys.stderr, flush=True)


def run_ceru(args: list[str], timeout: int = DEFAULT_TIMEOUT) -> subprocess.CompletedProcess[str]:
    if COMPILER is None or not COMPILER.is_file():
        raise ToolError(
            "Cerulean compiler is not built or not found. Run "
            "`bootstrap/bootstrap.sh` in the Cerulean repository, or set "
            "CERULEAN_BIN to the compiler executable."
        )
    command = [str(COMPILER), *args]
    debug_log(f"run: {' '.join(command)}")
    env = os.environ.copy()
    env["CERULEAN_ROOT"] = str(ROOT)
    env["CERULEAN_STDLIB"] = str(ROOT / "stdlib")
    env["CERULEAN_RUNTIME"] = str(ROOT / "runtime")
    work_cwd = WORKSPACE if WORKSPACE.is_dir() else ROOT
    try:
        return subprocess.run(
            command,
            cwd=str(work_cwd),
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"compiler command timed out after {timeout}s") from exc
    except OSError as exc:
        raise ToolError(f"cannot execute compiler `{COMPILER}`: {exc}") from exc


def parse_json_stdout(cp: subprocess.CompletedProcess[str]) -> Any | None:
    text = cp.stdout.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Some commands may print a notice before JSON; try the last JSON value
        # starting at a line beginning with ``{`` or ``[``.
        for marker in ("\n{", "\n["):
            index = text.rfind(marker)
            if index >= 0:
                try:
                    return json.loads(text[index + 1 :])
                except json.JSONDecodeError:
                    pass
        return None


def resolve_user_path(value: str) -> Path:
    raw = Path(os.path.expanduser(str(value)))
    if raw.is_absolute():
        return raw.resolve()
    return (WORKSPACE / raw).resolve()


def display_path(path: Path) -> str:
    for base in (ROOT, WORKSPACE):
        try:
            return str(path.resolve().relative_to(base))
        except ValueError:
            continue
    return str(path)


def require_existing(value: str, label: str = "path") -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"{label} must be a non-empty string")
    path = resolve_user_path(value)
    if not path.exists():
        raise ToolError(f"{label} does not exist: {value} (resolved to {path})")
    return path


def clamp_text(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} characters]"


# ---------------------------------------------------------------------------
# Catalog / diagnostics helpers
# ---------------------------------------------------------------------------


def load_catalog() -> dict[str, dict[str, Any]]:
    catalog_path = ROOT / "spec" / "diagnostics" / "catalog.md"
    result: dict[str, dict[str, Any]] = {}
    if not catalog_path.is_file():
        return result
    for line in catalog_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        match = re.fullmatch(r"`([EFRW][0-9]{4})`", cells[0])
        if not match:
            continue
        code = match.group(1)
        fixable: bool | None = None
        if len(cells) >= 3:
            if cells[2].lower() == "yes":
                fixable = True
            elif cells[2].lower() == "no":
                fixable = False
        result[code] = {
            "code": code,
            "meaning": cells[1],
            "fixable": fixable,
            "category": CATEGORY_BY_PREFIX.get(code[:2], "compiler"),
            "docs": f"ceru://diagnostics/{code}",
        }
    return result


def explain_code(code: str) -> dict[str, Any]:
    normalized = code.strip().upper()
    cp = run_ceru(["explain", normalized, "--json"], timeout=15)
    data = parse_json_stdout(cp)
    if cp.returncode == 0 and isinstance(data, dict):
        return data
    info = CATALOG.get(normalized)
    if info is not None:
        return dict(info)
    raise ToolError(f"unknown diagnostic code `{code}`")


def attach_diagnostics_help(obj: Any, source_overrides: dict[str, str] | None = None) -> Any:
    """Add ``meaning`` and ``source_line`` to diagnostics in compiler reports."""
    if not isinstance(obj, dict):
        return obj
    overrides = source_overrides or {}
    lines_cache: dict[str, list[str]] = {}

    def source_lines(file_value: str) -> list[str]:
        if not file_value:
            return []
        if file_value in lines_cache:
            return lines_cache[file_value]
        lines: list[str] = []
        if file_value in overrides:
            lines = overrides[file_value].splitlines()
        else:
            candidate = Path(file_value)
            if not candidate.is_absolute():
                for base in (WORKSPACE, ROOT):
                    trial = base / candidate
                    if trial.is_file():
                        candidate = trial
                        break
            try:
                if candidate.is_file():
                    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lines = []
        lines_cache[file_value] = lines
        return lines

    def enrich(diag: dict[str, Any]) -> None:
        code = diag.get("code")
        info = CATALOG.get(str(code)) if code else None
        if info:
            diag.setdefault("meaning", info.get("meaning"))
            if info.get("fixable") is not None:
                diag.setdefault("fixable", info.get("fixable"))
            diag.setdefault("category", info.get("category"))
        primary = diag.get("primary")
        if isinstance(primary, dict):
            line_no = primary.get("line")
            file_value = primary.get("file", "")
            if isinstance(line_no, int) and line_no > 0 and isinstance(file_value, str):
                lines = source_lines(file_value)
                if line_no <= len(lines):
                    text = lines[line_no - 1].strip()
                    if len(text) > 300:
                        text = text[:297] + "..."
                    diag["source_line"] = text

    if isinstance(obj.get("diagnostics"), list):
        for diag in obj["diagnostics"]:
            if isinstance(diag, dict):
                enrich(diag)
    if isinstance(obj.get("reports"), list):
        for item in obj["reports"]:
            if isinstance(item, dict) and isinstance(item.get("report"), dict):
                attach_diagnostics_help(item["report"], overrides)
    return obj


# ---------------------------------------------------------------------------
# Snippet and temporary project helpers
# ---------------------------------------------------------------------------


def sanitize_module(module: str) -> str:
    value = module.strip()
    if not MODULE_ARG_RE.fullmatch(value):
        raise ToolError(
            f"invalid module name `{module}`: use lowercase snake_case segments separated by dots"
        )
    return value


@contextlib.contextmanager
def temp_workdir(prefix: str = "mcp-") -> Iterable[Path]:
    build = ROOT / "build"
    base: str | None = None
    try:
        build.mkdir(parents=True, exist_ok=True)
        base = str(build)
    except OSError:
        base = None
    try:
        directory = tempfile.TemporaryDirectory(prefix=prefix, dir=base)
    except OSError:
        directory = tempfile.TemporaryDirectory(prefix=prefix, dir=None)
    with directory as name:
        yield Path(name)


def write_snippet(
    workdir: Path, source: str, module: str | None = None
) -> tuple[Path, str, bool, str]:
    if not isinstance(source, str):
        raise ToolError("source must be a string")
    detected = MODULE_DECL_RE.search(source)
    simple_match = re.search(
        r"^\s*module\s+([A-Za-z_][A-Za-z0-9_.]*)\s*;", source, re.MULTILINE
    )
    if detected:
        module_path = detected.group(1)
        content = source if source.endswith("\n") else source + "\n"
        added = False
    elif simple_match:
        # Let the compiler report invalid module names/paths instead of adding a
        # second declaration.
        module_path = simple_match.group(1)
        content = source if source.endswith("\n") else source + "\n"
        added = False
    else:
        module_path = sanitize_module(module or "main")
        body = source.rstrip("\n")
        content = f"module {module_path};\n" + (f"\n{body}\n" if body else "")
        added = True
    parts = module_path.split(".") if MODULE_ARG_RE.fullmatch(module_path) else [module_path]
    target = workdir / "src" / Path(*parts).with_suffix(".ceru")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target, content, added, module_path


def common_flags(args: dict[str, Any], *, allow_check_flags: bool = True) -> list[str]:
    flags: list[str] = []
    if allow_check_flags:
        max_errors = args.get("max_errors")
        if max_errors is not None:
            try:
                value = int(max_errors)
            except (TypeError, ValueError) as exc:
                raise ToolError("max_errors must be an integer") from exc
            if value > 0:
                flags.extend(["--max-errors", str(value)])
        if args.get("least_authority"):
            flags.append("--least-authority")
        deny = args.get("deny")
        if deny:
            if isinstance(deny, list):
                joined = ",".join(str(item).strip() for item in deny if str(item).strip())
            else:
                joined = str(deny).strip()
            if joined:
                flags.extend(["--deny", joined])
    for key, flag in (
        ("manifest", "--manifest"),
        ("target", "--target"),
        ("runtime_profile", "--runtime-profile"),
    ):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            flags.extend([flag, value.strip()])
    features = args.get("features", args.get("feature"))
    if isinstance(features, str) and features.strip():
        for item in features.split(","):
            if item.strip():
                flags.extend(["--feature", item.strip()])
    elif isinstance(features, list):
        for item in features:
            if str(item).strip():
                flags.extend(["--feature", str(item).strip()])
    return flags


# ---------------------------------------------------------------------------
# Tool result helpers
# ---------------------------------------------------------------------------


def text_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    payload = clamp_text(text)
    return {
        "content": [{"type": "text", "text": payload}],
        "isError": is_error,
    }


def json_result(obj: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    result: dict[str, Any] = {
        "content": [{"type": "text", "text": clamp_text(text)}],
        "isError": is_error,
    }
    if isinstance(obj, dict):
        result["structuredContent"] = obj
    return result


def markdown_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return text_result(text, is_error=is_error)


# ---------------------------------------------------------------------------
# Documentation tools
# ---------------------------------------------------------------------------


def guide_file(topic: str | None) -> tuple[str, Path]:
    if not topic:
        topic = "index"
    key = str(topic).strip().lower()
    key = GUIDE_TOPIC_ALIASES.get(key, key)
    for name, filename, _ in GUIDE_TOPICS:
        if name == key:
            return name, ROOT / "docs" / "ai" / filename
    available = ", ".join(name for name, _, _ in GUIDE_TOPICS)
    raise ToolError(f"unknown guide topic `{topic}`. Available topics: {available}")


def tool_guide(args: dict[str, Any]) -> dict[str, Any]:
    topic = args.get("topic")
    name, path = guide_file(topic if isinstance(topic, str) else None)
    if not path.is_file():
        raise ToolError(f"documentation file missing for topic `{name}`: {path}")
    return markdown_result(path.read_text(encoding="utf-8"))


SEARCH_SCOPES: dict[str, list[str]] = {
    "all": [
        "docs/ai",
        "docs",
        "spec",
        "stdlib/src/std",
        "examples",
    ],
    "docs": ["docs/ai", "docs"],
    "spec": ["spec"],
    "stdlib": ["stdlib/src/std", "docs/ai/STDLIB.md", "docs/ai/STDLIB_API.md"],
    "examples": ["examples"],
    "diagnostics": ["spec/diagnostics/catalog.md", "docs/ai/DIAGNOSTICS.md"],
}

SEARCH_SUFFIXES = {".md", ".ceru", ".ebnf", ".json", ".txt"}


def search_files(scope: str) -> list[Path]:
    scope_key = scope if scope in SEARCH_SCOPES else "all"
    files: list[Path] = []
    seen: set[Path] = set()
    for relative in SEARCH_SCOPES[scope_key]:
        base = ROOT / relative
        if base.is_file():
            candidates = [base]
        elif base.is_dir():
            candidates = [
                path
                for path in base.rglob("*")
                if path.is_file() and path.suffix.lower() in SEARCH_SUFFIXES
            ]
        else:
            continue
        for path in candidates:
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            files.append(resolved)
    return sorted(files)


def tool_search(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ToolError("query must be a non-empty string")
    scope = str(args.get("scope") or "all").lower()
    if scope not in SEARCH_SCOPES:
        raise ToolError(
            f"unknown scope `{scope}`; use one of: {', '.join(sorted(SEARCH_SCOPES))}"
        )
    try:
        limit = int(args.get("limit", 8))
    except (TypeError, ValueError) as exc:
        raise ToolError("limit must be an integer") from exc
    limit = max(1, min(limit, 30))
    terms = [term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if term]
    if not terms:
        raise ToolError("query must contain at least one letter or digit")
    matches: list[dict[str, Any]] = []
    for path in search_files(scope):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = text.splitlines()
        heading = ""
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
            lowered = line.lower()
            hits = sum(lowered.count(term) for term in terms)
            if hits == 0:
                continue
            if not all(term in lowered for term in terms):
                # Still allow partial matches at lower rank; require at least
                # half the terms (or one term for one-term queries).
                present = sum(1 for term in terms if term in lowered)
                if len(terms) > 1 and present < max(1, (len(terms) + 1) // 2):
                    continue
            score = hits * 4
            if all(term in lowered for term in terms):
                score += 10
            if any(term in path.name.lower() for term in terms):
                score += 6
            if heading and any(term in heading.lower() for term in terms):
                score += 4
            snippet = stripped
            if len(snippet) > 260:
                snippet = snippet[:257] + "..."
            try:
                shown = str(path.relative_to(ROOT))
            except ValueError:
                shown = str(path)
            matches.append(
                {
                    "score": score,
                    "file": shown,
                    "line": index + 1,
                    "context": heading,
                    "text": snippet,
                }
            )
    matches.sort(key=lambda item: (-item["score"], item["file"], item["line"]))
    top = matches[:limit]
    for item in top:
        del item["score"]
    result = {
        "query": query,
        "scope": scope,
        "matches": top,
        "note": (
            "No matches; try broader terms or call cerulean_guide with topic 'cheatsheet'."
            if not top
            else "Matches are line-oriented; open the file with the resources or your file tools for full context."
        ),
    }
    return json_result(result)


def tool_stdlib(args: dict[str, Any]) -> dict[str, Any]:
    module = args.get("module")
    query = args.get("query")
    full = bool(args.get("full"))
    if isinstance(module, str) and module.strip():
        try:
            name = stdlib_docs.normalize_module_name(module)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        path = stdlib_docs.module_path(ROOT, name)
        if not path.is_file():
            names = ", ".join(stdlib_docs.module_names(ROOT))
            raise ToolError(f"unknown stdlib module `{module}`. Available: {names}")
        if full:
            return text_result(path.read_text(encoding="utf-8"))
        return markdown_result(stdlib_docs.render_module(ROOT, name))
    if isinstance(query, str) and query.strip():
        try:
            limit = int(args.get("limit", 20))
        except (TypeError, ValueError) as exc:
            raise ToolError("limit must be an integer") from exc
        results = stdlib_docs.search_api(ROOT, query, limit=max(1, min(limit, 100)))
        lines = [f"# Standard library matches for `{query}`", ""]
        if not results:
            lines.append("No matching public items. Try a shorter name or call `cerulean_stdlib` with no arguments for the module index.")
        for item in results:
            line = f"- `{item['module']}` `{item['signature']}`"
            if item["docs"]:
                line += f" — {item['docs']}"
            lines.append(line)
        return markdown_result("\n".join(lines) + "\n")
    return markdown_result(stdlib_docs.render_index(ROOT))


def tool_examples(args: dict[str, Any]) -> dict[str, Any]:
    examples_dir = (ROOT / "examples").resolve()
    name = args.get("name")
    if not isinstance(name, str) or not name.strip():
        readme = examples_dir / "README.md"
        if not readme.is_file():
            raise ToolError("examples/README.md is missing")
        listing = [
            f"- `{path.relative_to(examples_dir)}`"
            for path in sorted(examples_dir.rglob("*.ceru"))
        ]
        return markdown_result(
            readme.read_text(encoding="utf-8")
            + "\n\n## Example source files\n\n"
            + "\n".join(listing)
            + "\n"
        )
    value = name.strip()
    if value.startswith("examples/"):
        value = value[len("examples/") :]
    candidate = (examples_dir / value).resolve()
    try:
        candidate.relative_to(examples_dir)
    except ValueError as exc:
        raise ToolError("example name must stay inside the examples/ directory") from exc
    if not candidate.exists():
        raise ToolError(f"unknown example `{name}`")
    if candidate.is_dir():
        parts: list[str] = [f"# Example directory `{value}`", ""]
        readme = candidate / "README.md"
        if readme.is_file():
            parts.append(readme.read_text(encoding="utf-8"))
        files = sorted(str(path.relative_to(examples_dir)) for path in candidate.rglob("*.ceru"))
        parts.append("")
        parts.append("## Cerulean source files")
        parts.append("")
        parts.extend(f"- `{item}`" for item in files)
        return markdown_result("\n".join(parts).rstrip() + "\n")
    if candidate.suffix == ".ceru":
        return text_result(candidate.read_text(encoding="utf-8"))
    return text_result(candidate.read_text(encoding="utf-8", errors="replace"))



# ---------------------------------------------------------------------------
# Compiler tools
# ---------------------------------------------------------------------------


def run_check_target(
    target: Path,
    args: dict[str, Any],
    *,
    source_override: str | None = None,
) -> tuple[dict[str, Any], Path]:
    argv = ["check", str(target), "--json", *common_flags(args)]
    cp = run_ceru(argv, timeout=DEFAULT_TIMEOUT)
    report = parse_json_stdout(cp)
    if not isinstance(report, dict):
        report = {
            "schema": "cerulean.diagnostics.v1",
            "ok": False,
            "error": "compiler did not emit a JSON diagnostics report",
            "exit_code": cp.returncode,
            "stdout": cp.stdout,
            "stderr": cp.stderr,
        }
    else:
        report.setdefault("exit_code", cp.returncode)
    overrides = {str(target): source_override} if source_override is not None else None
    attach_diagnostics_help(report, overrides)
    return report, target


def tool_check(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    if isinstance(source, str):
        if args.get("paths") or args.get("path"):
            raise ToolError("provide either `source` or `path`/`paths`, not both")
        with temp_workdir() as workdir:
            file_path, content, _, _ = write_snippet(workdir, source, args.get("module"))
            report, _ = run_check_target(file_path, args, source_override=content)
        return json_result(report)
    raw_paths = args.get("paths")
    if raw_paths is None:
        single = args.get("path")
        raw_paths = [single] if isinstance(single, str) and single.strip() else []
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("provide `source` or `path` (a file or directory) or `paths`")
    if len(raw_paths) == 1:
        target = require_existing(str(raw_paths[0]))
        report, _ = run_check_target(target, args)
        return json_result(report)
    reports: list[dict[str, Any]] = []
    all_ok = True
    for index, value in enumerate(raw_paths):
        target = require_existing(str(value), label=f"paths[{index}]")
        report, _ = run_check_target(target, args)
        if not report.get("ok"):
            all_ok = False
        reports.append({"path": str(value), "report": report})
    return json_result(
        {"schema": "cerulean.mcp.check.v1", "ok": all_ok, "reports": reports}
    )


def tool_format(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    write = bool(args.get("write"))
    if isinstance(source, str):
        if args.get("paths") or args.get("path"):
            raise ToolError("provide either `source` or `path`/`paths`, not both")
        with temp_workdir() as workdir:
            file_path, content, added, _ = write_snippet(workdir, source, args.get("module"))
            cp = run_ceru(["fmt", str(file_path)], timeout=DEFAULT_TIMEOUT)
            if cp.returncode != 0:
                return json_result(
                    {
                        "ok": False,
                        "exit_code": cp.returncode,
                        "stdout": cp.stdout,
                        "stderr": cp.stderr,
                        "note": "Formatting failed (usually a parse error); call cerulean_check for structured diagnostics.",
                    }
                )
            formatted = file_path.read_text(encoding="utf-8")
            return json_result(
                {
                    "ok": True,
                    "changed": formatted != content,
                    "module_added": added,
                    "formatted_source": formatted,
                }
            )
    raw_paths = args.get("paths")
    if raw_paths is None:
        single = args.get("path")
        raw_paths = [single] if isinstance(single, str) and single.strip() else []
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("provide `source`, `path`, or `paths`")
    targets = [require_existing(str(value), label=f"paths[{index}]") for index, value in enumerate(raw_paths)]
    target_args = [str(path) for path in targets]
    if write:
        cp = run_ceru(["fmt", *target_args], timeout=DEFAULT_TIMEOUT)
        return json_result(
            {
                "ok": cp.returncode == 0,
                "exit_code": cp.returncode,
                "stdout": cp.stdout,
                "stderr": cp.stderr,
                "applied": cp.returncode == 0,
            }
        )
    cp = run_ceru(["fmt", "--check", "--json", *target_args], timeout=DEFAULT_TIMEOUT)
    report = parse_json_stdout(cp)
    if isinstance(report, dict):
        return json_result(report)
    return json_result(
        {
            "ok": cp.returncode == 0,
            "exit_code": cp.returncode,
            "stdout": cp.stdout,
            "stderr": cp.stderr,
        }
    )


def tool_run(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_path = args.get("path")
    if isinstance(source, str):
        if isinstance(raw_path, str) and raw_path.strip():
            raise ToolError("provide either `source` or `path`, not both")
    elif not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("provide `source` or `path`")
    try:
        timeout = int(args.get("timeout_seconds", 30))
    except (TypeError, ValueError) as exc:
        raise ToolError("timeout_seconds must be an integer") from exc
    timeout = max(1, min(timeout, 240))
    program_args = args.get("args") or []
    if not isinstance(program_args, list):
        raise ToolError("args must be an array of strings")
    program_args = [str(item) for item in program_args]
    backend = args.get("backend")
    if backend is not None and backend not in ("machine", "c", "llvm", "wasm"):
        raise ToolError("backend must be one of: machine, c, llvm, wasm")
    link_c = bool(args.get("link_c"))
    sandbox = bool(args.get("sandbox"))
    with temp_workdir("mcp-run-") as workdir:
        if isinstance(source, str):
            file_path, content, _, _ = write_snippet(workdir, source, args.get("module"))
            source_override: str | None = content
        else:
            file_path = require_existing(raw_path, label="path")
            source_override = None
        if backend == "wasm":
            wasm_out = workdir / "program.wasm"
            argv = ["run", str(file_path), "--backend", "wasm", "--out", str(wasm_out)]
            if link_c:
                argv.append("--link-c")
            if sandbox:
                argv.append("--sandbox")
            argv.extend(common_flags(args))
            cp = run_ceru(argv, timeout=max(DEFAULT_TIMEOUT, timeout))
            return json_result(
                {
                    "ok": cp.returncode == 0,
                    "exit_code": cp.returncode,
                    "stdout": cp.stdout,
                    "stderr": cp.stderr,
                    "backend": "wasm",
                    "note": "WASM execution uses the compiler's Node.js harness; Node.js is required.",
                }
            )
        out = workdir / "program"
        build_argv = ["build", str(file_path), "--out", str(out)]
        if backend:
            build_argv.extend(["--backend", str(backend)])
        if link_c:
            build_argv.append("--link-c")
        if sandbox:
            build_argv.append("--sandbox")
        build_argv.extend(common_flags(args))
        build = run_ceru(build_argv, timeout=max(DEFAULT_TIMEOUT, timeout))
        if build.returncode != 0:
            check_argv = ["check", str(file_path), "--json", *common_flags(args)]
            if sandbox:
                check_argv.append("--sandbox")
            check = run_ceru(check_argv, timeout=DEFAULT_TIMEOUT)
            report = parse_json_stdout(check)
            if not isinstance(report, dict):
                report = None
            else:
                overrides = {str(file_path): source_override} if source_override is not None else None
                attach_diagnostics_help(report, overrides)
            return json_result(
                {
                    "ok": False,
                    "phase": "build",
                    "exit_code": build.returncode,
                    "diagnostics": report.get("diagnostics", []) if report else [],
                    "check_report": report,
                    "build_stdout": build.stdout,
                    "build_stderr": build.stderr,
                }
            )
        try:
            program = subprocess.run(
                [str(out), *program_args],
                cwd=str(WORKSPACE),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return json_result(
                {
                    "ok": False,
                    "phase": "run",
                    "timed_out": True,
                    "timeout_seconds": timeout,
                    "stdout": "",
                    "stderr": "",
                    "note": "The compiled program exceeded the timeout and was terminated.",
                }
            )
        except OSError as exc:
            raise ToolError(f"cannot execute built program: {exc}") from exc
        build_notes = (build.stdout + build.stderr).strip()
        result: dict[str, Any] = {
            "ok": program.returncode == 0,
            "exit_code": program.returncode,
            "stdout": program.stdout,
            "stderr": program.stderr,
            "timed_out": False,
        }
        if build_notes:
            result["build_output"] = build_notes
        return json_result(result)


def tool_test(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_path = args.get("path")
    if isinstance(source, str):
        if isinstance(raw_path, str) and raw_path.strip():
            raise ToolError("provide either `source` or `path`, not both")
    elif not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("provide `source` or `path`")
    try:
        timeout = int(args.get("timeout_seconds", 90))
    except (TypeError, ValueError) as exc:
        raise ToolError("timeout_seconds must be an integer") from exc
    timeout = max(1, min(timeout, 300))
    with temp_workdir("mcp-test-") as workdir:
        if isinstance(source, str):
            file_path, content, _, _ = write_snippet(workdir, source, args.get("module"))
            source_override: str | None = content
        else:
            file_path = require_existing(raw_path, label="path")
            source_override = None
        out = workdir / "testbin"
        argv = ["test", str(file_path), "--json", "--out", str(out)]
        seed = args.get("seed")
        if seed is not None:
            try:
                argv.extend(["--seed", str(int(seed))])
            except (TypeError, ValueError) as exc:
                raise ToolError("seed must be an integer") from exc
        argv.extend(common_flags(args))
        cp = run_ceru(argv, timeout=timeout)
        report = parse_json_stdout(cp)
        if not isinstance(report, dict):
            return json_result(
                {
                    "ok": False,
                    "exit_code": cp.returncode,
                    "stdout": cp.stdout,
                    "stderr": cp.stderr,
                    "error": "compiler did not emit a JSON test report",
                }
            )
        report.setdefault("exit_code", cp.returncode)
        overrides = {str(file_path): source_override} if source_override is not None else None
        attach_diagnostics_help(report, overrides)
        return json_result(report)


def tool_verify(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_paths = args.get("paths")
    if raw_paths is None:
        single = args.get("path")
        raw_paths = [single] if isinstance(single, str) and single.strip() else []
    if isinstance(source, str):
        if raw_paths:
            raise ToolError("provide either `source` or `path`/`paths`, not both")
        with temp_workdir("mcp-verify-") as workdir:
            file_path, content, _, _ = write_snippet(workdir, source, args.get("module"))
            targets = [file_path]
            overrides: dict[str, str] | None = {str(file_path): content}
            return _verify_targets(targets, args, overrides, workdir)
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("provide `source`, `path`, or `paths`")
    targets = [
        require_existing(str(value), label=f"paths[{index}]")
        for index, value in enumerate(raw_paths)
    ]
    with temp_workdir("mcp-verify-out-") as workdir:
        return _verify_targets(targets, args, None, workdir)


def _verify_targets(
    targets: list[Path],
    args: dict[str, Any],
    overrides: dict[str, str] | None,
    workdir: Path,
) -> dict[str, Any]:
    # (workdir is accepted so callers can keep the temporary directory alive
    # while verification reads files; it is not otherwise needed here.)
    argv = ["verify", *[str(target) for target in targets], "--json"]
    seed = args.get("seed")
    if seed is not None:
        try:
            argv.extend(["--seed", str(int(seed))])
        except (TypeError, ValueError) as exc:
            raise ToolError("seed must be an integer") from exc
    argv.extend(common_flags(args))
    certificate = args.get("certificate")
    if isinstance(certificate, str) and certificate.strip():
        cert_path = resolve_user_path(certificate)
        cert_path.parent.mkdir(parents=True, exist_ok=True)
        argv.extend(["--certificate", str(cert_path)])
    cp = run_ceru(argv, timeout=max(DEFAULT_TIMEOUT, 120))
    report = parse_json_stdout(cp)
    if not isinstance(report, dict):
        return json_result(
            {
                "ok": False,
                "exit_code": cp.returncode,
                "stdout": cp.stdout,
                "stderr": cp.stderr,
                "error": "compiler did not emit a JSON verify report",
            }
        )
    report.setdefault("exit_code", cp.returncode)
    attach_diagnostics_help(report, overrides)
    return json_result(report)



def tool_fix(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    apply_fixes = bool(args.get("apply"))
    if isinstance(source, str):
        if args.get("paths") or args.get("path"):
            raise ToolError("provide either `source` or `path`/`paths`, not both")
        with temp_workdir("mcp-fix-") as workdir:
            file_path, content, added, _ = write_snippet(workdir, source, args.get("module"))
            report, _ = run_check_target(file_path, args, source_override=content)
            fixes, edits_by_file, applied_count, skipped = plan_fixes(
                [(file_path, content, report)]
            )
            result: dict[str, Any] = {
                "schema": "cerulean.mcp.fix.v1",
                "applied": False,
                "applied_count": 0,
                "skipped_count": skipped,
                "fixes": fixes,
                "module_added": added,
            }
            if apply_fixes:
                fixed_bytes = apply_edits_to_bytes(
                    content.encode("utf-8"), edits_by_file.get(str(file_path), [])
                )
                fixed_source = fixed_bytes.decode("utf-8", errors="replace")
                result["applied"] = applied_count > 0
                result["applied_count"] = applied_count
                result["fixed_source"] = fixed_source
                result["changed"] = fixed_source != content
            return json_result(result)
    raw_paths = args.get("paths")
    if raw_paths is None:
        single = args.get("path")
        raw_paths = [single] if isinstance(single, str) and single.strip() else []
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("provide `source`, `path`, or `paths`")
    targets = [
        require_existing(str(value), label=f"paths[{index}]")
        for index, value in enumerate(raw_paths)
    ]
    entries: list[tuple[Path, str, dict[str, Any]]] = []
    for target in targets:
        report, _ = run_check_target(target, args)
        if target.is_dir():
            # Directory checks report per-file diagnostics; load the files
            # referenced by those diagnostics.
            pass
        if target.is_file():
            content = target.read_text(encoding="utf-8", errors="replace")
            entries.append((target, content, report))
        else:
            entries.append((target, "", report))
    fixes, edits_by_file, applied_count, skipped = plan_fixes(entries)
    result = {
        "schema": "cerulean.mcp.fix.v1",
        "applied": False,
        "applied_count": 0,
        "skipped_count": skipped,
        "fixes": fixes,
    }
    if apply_fixes and edits_by_file:
        changed_files: list[str] = []
        workspace_root = WORKSPACE.resolve()
        for file_name, edits in edits_by_file.items():
            path = Path(file_name).resolve()
            try:
                path.relative_to(workspace_root)
            except ValueError:
                raise ToolError(f"refusing to write outside the workspace: {file_name}")
            if not path.is_file():
                continue
            original = path.read_bytes()
            updated = apply_edits_to_bytes(original, edits)
            if updated != original and atomic_write_bytes(path, updated):
                changed_files.append(display_path(path))
        result["applied"] = bool(changed_files)
        result["applied_count"] = applied_count
        result["files_changed"] = sorted(changed_files)
    return json_result(result)


def choose_fix(diag: dict[str, Any]) -> dict[str, Any] | None:
    fixes = diag.get("fixes")
    if not isinstance(fixes, list) or not fixes:
        return None
    for fix in fixes:
        if (
            isinstance(fix, dict)
            and fix.get("semantics_preserving") is True
            and float(fix.get("confidence", 0.0)) >= 0.9
        ):
            return fix
    for fix in fixes:
        if isinstance(fix, dict):
            return fix
    return None


def plan_fixes(
    entries: list[tuple[Path, str, dict[str, Any]]]
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], int, int]:
    """Choose one fix per diagnostic and drop overlapping edits."""
    planned: list[dict[str, Any]] = []
    raw_edits: list[tuple[str, dict[str, Any]]] = []
    skipped = 0
    for _, _, report in entries:
        diagnostics = report.get("diagnostics") or []
        for diag in diagnostics:
            if not isinstance(diag, dict):
                continue
            fix = choose_fix(diag)
            if not fix:
                continue
            edits = fix.get("edits")
            if not isinstance(edits, list) or not edits:
                continue
            entry = {
                "code": diag.get("code", ""),
                "title": fix.get("title", ""),
                "confidence": fix.get("confidence", 0.0),
                "semantics_preserving": bool(fix.get("semantics_preserving")),
                "edits": edits,
            }
            planned.append(entry)
            if not bool(fix.get("semantics_preserving")):
                # Return behavior-changing fixes in `fixes` for inspection, but
                # never apply them automatically.
                skipped += 1
                continue
            for edit in edits:
                if isinstance(edit, dict):
                    raw_edits.append((str(diag.get("code", "")), edit))
    accepted: dict[str, list[dict[str, Any]]] = {}
    for _, edit in raw_edits:
        file_name = edit.get("file")
        if not isinstance(file_name, str):
            skipped += 1
            continue
        try:
            start = int(edit.get("start"))
            end = int(edit.get("end"))
        except (TypeError, ValueError):
            skipped += 1
            continue
        replacement = edit.get("replacement", "")
        if not isinstance(replacement, str) or start < 0 or end < start:
            skipped += 1
            continue
        bucket = accepted.setdefault(file_name, [])
        overlap = False
        for existing in bucket:
            if start < existing["end"] and existing["start"] < end:
                overlap = True
                break
            if start == end and existing["start"] == existing["end"] and start == existing["start"]:
                overlap = True
                break
        if overlap:
            skipped += 1
            continue
        bucket.append(
            {
                "start": start,
                "end": end,
                "replacement": replacement,
            }
        )
    applied_count = sum(len(edits) for edits in accepted.values())
    return planned, accepted, applied_count, skipped


def atomic_write_bytes(path: Path, data: bytes) -> bool:
    temp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time.time_ns()}")
    try:
        fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path.read_bytes() == data:
            temp.unlink(missing_ok=True)
            return True
        os.replace(temp, path)
        return path.read_bytes() == data
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        return False

def apply_edits_to_bytes(data: bytes, edits: list[dict[str, Any]]) -> bytes:
    if not edits:
        return data
    ordered = sorted(edits, key=lambda item: (item["start"], item["end"]), reverse=True)
    out = data
    for edit in ordered:
        start = int(edit["start"])
        end = int(edit["end"])
        if start < 0 or end < start or end > len(out):
            continue
        replacement = str(edit["replacement"]).encode("utf-8")
        out = out[:start] + replacement + out[end:]
    return out


def tool_explain(args: dict[str, Any]) -> dict[str, Any]:
    code = args.get("code")
    if isinstance(code, str) and code.strip():
        normalized = code.strip().upper()
        if not INFO_CODE_RE.fullmatch(normalized):
            raise ToolError("code must look like E0301, W0103, or R0002")
        return json_result(explain_code(normalized))
    cp = run_ceru(["explain", "--json"], timeout=30)
    data = parse_json_stdout(cp)
    if isinstance(data, (dict, list)):
        return json_result(data)
    if CATALOG:
        return json_result({"entries": CATALOG})
    raise ToolError("cannot read diagnostic catalog")


def tool_context(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_path = args.get("path")
    symbol = args.get("symbol")
    task = args.get("task")
    if not isinstance(symbol, str) or not symbol.strip():
        if not isinstance(task, str) or not task.strip():
            raise ToolError(
                "context requires `symbol` (e.g. `overview.withdraw`) or `task` (plain-language search)"
            )
    if isinstance(source, str):
        if isinstance(raw_path, str) and raw_path.strip():
            raise ToolError("provide either `source` or `path`, not both")
        with temp_workdir("mcp-context-") as workdir:
            file_path, _, _, _ = write_snippet(workdir, source, args.get("module"))
            return _run_context(file_path, args)
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("provide `path` or `source`")
    target = require_existing(raw_path, label="path")
    return _run_context(target, args)


def _run_context(entry: Path, args: dict[str, Any]) -> dict[str, Any]:
    argv = ["context", str(entry), "--format", "json"]
    symbol = args.get("symbol")
    task = args.get("task")
    if isinstance(symbol, str) and symbol.strip():
        argv.extend(["--for", symbol.strip()])
    elif isinstance(task, str) and task.strip():
        argv.extend(["--task", task.strip()])
    budget = args.get("budget")
    if budget is not None:
        try:
            value = int(budget)
        except (TypeError, ValueError) as exc:
            raise ToolError("budget must be an integer token budget") from exc
        if value > 0:
            argv.extend(["--budget", str(value)])
    cp = run_ceru(argv, timeout=DEFAULT_TIMEOUT)
    data = parse_json_stdout(cp)
    if isinstance(data, dict) and cp.returncode == 0:
        return json_result(data)
    detail = (cp.stderr + cp.stdout).strip()
    hint = ""
    if "unknown symbol" in detail.lower():
        hint = (
            " Symbol names are `<module>.<function>` (for example `overview.withdraw` "
            "for `examples/overview.ceru`), or use `task` instead."
        )
    raise ToolError(f"context lookup failed: {detail or 'no output'}{hint}")


def tool_capabilities(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_path = args.get("path")
    if isinstance(source, str):
        if isinstance(raw_path, str) and raw_path.strip():
            raise ToolError("provide either `source` or `path`, not both")
        with temp_workdir("mcp-caps-") as workdir:
            file_path, _, _, _ = write_snippet(workdir, source, args.get("module"))
            return _run_caps(file_path, args)
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("provide `path` or `source`")
    return _run_caps(require_existing(raw_path, label="path"), args)


def _run_caps(entry: Path, args: dict[str, Any]) -> dict[str, Any]:
    argv = ["caps", str(entry), "--json"]
    if args.get("deny"):
        deny = args.get("deny")
        joined = ",".join(deny) if isinstance(deny, list) else str(deny)
        if joined.strip():
            argv.extend(["--deny", joined.strip()])
    for key, flag in (("manifest", "--manifest"), ("target", "--target"), ("runtime_profile", "--runtime-profile")):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            argv.extend([flag, value.strip()])
    cp = run_ceru(argv, timeout=DEFAULT_TIMEOUT)
    data = parse_json_stdout(cp)
    if isinstance(data, (list, dict)):
        return json_result(data)
    raise ToolError(f"caps analysis failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")


def tool_impact(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = args.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("impact requires `path` (a .ceru file or project directory)")
    entry = require_existing(raw_path, label="path")
    since = args.get("since") or "HEAD"
    cp = run_ceru(["impact", "--since", str(since), "--json", str(entry)], timeout=DEFAULT_TIMEOUT)
    data = parse_json_stdout(cp)
    if isinstance(data, dict):
        return json_result(data)
    raise ToolError(f"impact analysis failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")


def tool_audit(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_path = args.get("path")
    if isinstance(source, str):
        if isinstance(raw_path, str) and raw_path.strip():
            raise ToolError("provide either `source` or `path`, not both")
        with temp_workdir("mcp-audit-") as workdir:
            file_path, _, _, _ = write_snippet(workdir, source, args.get("module"))
            return _run_audit(file_path, args)
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError("provide `path` or `source`")
    return _run_audit(require_existing(raw_path, label="path"), args)


def _run_audit(entry: Path, args: dict[str, Any]) -> dict[str, Any]:
    argv = ["audit", str(entry), "--json"]
    if args.get("least_authority"):
        argv.append("--least-authority")
    if args.get("deny"):
        deny = args.get("deny")
        joined = ",".join(deny) if isinstance(deny, list) else str(deny)
        if joined.strip():
            argv.extend(["--deny", joined.strip()])
    for key, flag in (("manifest", "--manifest"), ("target", "--target"), ("runtime_profile", "--runtime-profile")):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            argv.extend([flag, value.strip()])
    cp = run_ceru(argv, timeout=DEFAULT_TIMEOUT)
    data = parse_json_stdout(cp)
    if isinstance(data, dict):
        return json_result(data)
    raise ToolError(f"audit failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")


def tool_doc(args: dict[str, Any]) -> dict[str, Any]:
    source = args.get("source")
    raw_paths = args.get("paths")
    if raw_paths is None:
        single = args.get("path")
        raw_paths = [single] if isinstance(single, str) and single.strip() else []
    if isinstance(source, str):
        if raw_paths:
            raise ToolError("provide either `source` or `path`/`paths`, not both")
        with temp_workdir("mcp-doc-") as workdir:
            file_path, _, _, _ = write_snippet(workdir, source, args.get("module"))
            cp = run_ceru(["doc", str(file_path), "--agent", "--json"], timeout=DEFAULT_TIMEOUT)
            data = parse_json_stdout(cp)
            if isinstance(data, (dict, list)):
                return json_result(data)
            raise ToolError(f"doc failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("provide `path`, `paths`, or `source`")
    targets = [
        require_existing(str(value), label=f"paths[{index}]")
        for index, value in enumerate(raw_paths)
    ]
    if len(targets) == 1:
        cp = run_ceru(["doc", str(targets[0]), "--agent", "--json"], timeout=DEFAULT_TIMEOUT)
        data = parse_json_stdout(cp)
        if isinstance(data, (dict, list)):
            return json_result(data)
        raise ToolError(f"doc failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")
    merged_items: list[Any] = []
    for target in targets:
        cp = run_ceru(["doc", str(target), "--agent", "--json"], timeout=DEFAULT_TIMEOUT)
        data = parse_json_stdout(cp)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            merged_items.extend(data["items"])
        elif isinstance(data, list):
            merged_items.extend(data)
        else:
            raise ToolError(
                f"doc failed for `{display_path(target)}`: "
                f"{(cp.stderr + cp.stdout).strip() or 'no output'}"
            )
    return json_result({"schema": "cerulean.doc.v1", "items": merged_items})


def tool_intrinsics(args: dict[str, Any]) -> dict[str, Any]:
    argv = ["intrinsics", "--json"]
    target = args.get("target")
    if isinstance(target, str) and target.strip():
        argv.extend(["--target", target.strip()])
    cp = run_ceru(argv, timeout=DEFAULT_TIMEOUT)
    data = parse_json_stdout(cp)
    if not isinstance(data, list):
        raise ToolError(f"intrinsics failed: {(cp.stderr + cp.stdout).strip() or 'no output'}")
    namespace = args.get("namespace")
    query = args.get("query")
    filtered = data
    if isinstance(namespace, str) and namespace.strip():
        filtered = [item for item in filtered if item.get("namespace") == namespace.strip()]
    if isinstance(query, str) and query.strip():
        terms = [term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if term]
        filtered = [
            item
            for item in filtered
            if all(term in json.dumps(item).lower() for term in terms)
        ]
    return json_result(filtered)


def tool_doctor(args: dict[str, Any]) -> dict[str, Any]:
    cp = run_ceru(["doctor"], timeout=30)
    return json_result(
        {
            "ok": cp.returncode == 0,
            "exit_code": cp.returncode,
            "stdout": cp.stdout,
            "stderr": cp.stderr,
        }
    )


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------


def tool_schemas() -> list[dict[str, Any]]:
    path_or_source = {
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Cerulean source text. If it has no `module ...;` declaration, the server prepends `module main;` before invoking the compiler.",
            },
            "path": {
                "type": "string",
                "description": "File or directory path, resolved relative to the workspace directory.",
            },
            "paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Multiple file or directory paths (where supported).",
            },
            "module": {
                "type": "string",
                "description": "Module name to use when wrapping source without a module declaration (default: main).",
            },
            "deny": {
                "type": ["string", "array"],
                "items": {"type": "string"},
                "description": "Capability names to deny, e.g. `net` or `[\"net\", \"proc\"]`.",
            },
            "least_authority": {"type": "boolean", "description": "Enable least-authority checks."},
        },
    }
    return [
        {
            "name": "cerulean_guide",
            "description": (
                "Read the Cerulean AI-agent documentation. Start with topic `cheatsheet` "
                "to learn the whole language quickly, then read `workflow`, `language`, "
                "`ownership`, `capabilities`, `contracts`, `stdlib`, `cookbook`, `diagnostics`, "
                "or `stdlib-api`. With no topic, returns the documentation index."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "Guide topic: index, cheatsheet, quickstart, language, ownership, capabilities, contracts, stdlib, stdlib-api, cookbook, diagnostics, workflow, mcp, prompt. Aliases: syntax, types, api, errors.",
                    }
                },
            },
        },
        {
            "name": "cerulean_search",
            "description": (
                "Full-text search the Cerulean AI docs, specification, standard library, "
                "examples, and diagnostic catalog. Use this to discover APIs, syntax, and "
                "error guidance before guessing."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Words or identifier to search for."},
                    "scope": {
                        "type": "string",
                        "enum": list(SEARCH_SCOPES.keys()),
                        "description": "Corpus to search (default: all).",
                    },
                    "limit": {"type": "integer", "description": "Maximum matches (1-30, default 8)."},
                },
                "required": ["query"],
            },
        },
        {
            "name": "cerulean_stdlib",
            "description": (
                "Inspect the Cerulean source standard library (`std.*`). With `module`, "
                "returns exact signatures, contracts, doc comments, and type definitions. "
                "With `query`, searches public API items. With no arguments, lists all "
                "27 modules."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "module": {
                        "type": "string",
                        "description": "Module name such as `std.math`, `math`, or `std.json`.",
                    },
                    "query": {"type": "string", "description": "Search public items by name, signature, or docs."},
                    "full": {"type": "boolean", "description": "Return the module's complete source instead of extracted API."},
                    "limit": {"type": "integer", "description": "Maximum matches for `query` (default 20)."},
                },
            },
        },
        {
            "name": "cerulean_examples",
            "description": (
                "Browse the illustrative Cerulean programs under `examples/`. With no "
                "argument, returns the examples README and source list. With `name`, "
                "returns a file's source or a directory's README and file list."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Example file or directory name, e.g. `hello.ceru`, `overview.ceru`, or `gui_studio`.",
                    }
                },
            },
        },
        {
            "name": "cerulean_check",
            "description": (
                "Run the Cerulean compiler's parser/name/type/ownership/capability/contract "
                "checker and return `cerulean.diagnostics.v1` JSON. Accepts `source` or "
                "`path`/`paths` (a directory checks all .ceru files under it). Diagnostics "
                "include codes, byte spans, line/column, structured fixes, catalog meanings, "
                "and source lines. A failing check is a normal result (isError=false)."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    **path_or_source["properties"],
                    "max_errors": {"type": "integer", "description": "Cap diagnostics (compiler default 20)."},
                    "deny": {
                        "type": ["string", "array"],
                        "items": {"type": "string"},
                        "description": "Capability names to deny, e.g. `net` or `[\"net\", \"proc\"]`.",
                    },
                    "least_authority": {"type": "boolean", "description": "Enable least-authority checks."},
                    "manifest": {"type": "string", "description": "Path to a cerulean.toml manifest."},
                    "target": {"type": "string", "description": "Target triple, e.g. x86_64-unknown-linux-gnu."},
                    "runtime_profile": {"type": "string", "enum": ["freestanding", "host"]},
                    "feature": {"type": ["string", "array"], "items": {"type": "string"}},
                },
            },
        },
        {
            "name": "cerulean_format",
            "description": (
                "Format Cerulean source canonically. With `source`, returns the formatted "
                "text (and adds `module main;` if missing). With `path`/`paths`, checks "
                "formatting by default and reports `cerulean.fmt.v1` JSON; set `write: true` "
                "to rewrite files in place. Run `cerulean_format` before `cerulean_verify`, "
                "because verify enforces canonical formatting."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    **path_or_source["properties"],
                    "write": {
                        "type": "boolean",
                        "description": "For path/paths only: rewrite files in place when true (default false = check only).",
                    },
                },
            },
        },
        {
            "name": "cerulean_run",
            "description": (
                "Compile and run a Cerulean program from `source` or `path`, with optional "
                "program arguments. Returns stdout, stderr, exit code, timeout status, and "
                "build notes. Use `link_c: true` for host-runtime features such as process "
                "output capture (`Proc.run`); default builds use the C-free machine backend "
                "and fall back to the portable C backend when needed."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "source": path_or_source["properties"]["source"],
                    "path": path_or_source["properties"]["path"],
                    "module": path_or_source["properties"]["module"],
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Arguments passed to the compiled program.",
                    },
                    "backend": {
                        "type": "string",
                        "enum": ["machine", "c", "llvm", "wasm"],
                        "description": "Optional backend selection.",
                    },
                    "link_c": {"type": "boolean", "description": "Opt into the host C runtime (`--link-c`)."},
                    "sandbox": {"type": "boolean", "description": "Apply the compiler's static capability deny list (`--sandbox`)."},
                    "deny": path_or_source["properties"]["deny"],
                    "timeout_seconds": {"type": "integer", "description": "Program timeout in seconds (default 30)."},
                },
            },
        },
        {
            "name": "cerulean_test",
            "description": (
                "Run unit tests and property tests declared with `test \"...\" { ... }` and "
                "`property \"...\" forall (...) { ... }`. Returns `cerulean.verify.v1` JSON "
                "with per-test status, seeds, and diagnostics. Use `seed` for reproducible "
                "property sampling."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "source": path_or_source["properties"]["source"],
                    "path": path_or_source["properties"]["path"],
                    "module": path_or_source["properties"]["module"],
                    "seed": {"type": "integer", "description": "Property-test seed."},
                    "timeout_seconds": {"type": "integer", "description": "Timeout in seconds (default 90)."},
                    "deny": path_or_source["properties"]["deny"],
                    "least_authority": {"type": "boolean"},
                },
            },
        },
        {
            "name": "cerulean_verify",
            "description": (
                "Run the full verification gate (`fmt`, parse, names, types, ownership, "
                "capabilities, contracts, tests, policy) and return `cerulean.verify.v1` JSON. "
                "Accepts multiple paths. Canonical formatting is required; use cerulean_format "
                "first on new source. Use this as the final check before reporting completion."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    **path_or_source["properties"],
                    "seed": {"type": "integer", "description": "Property-test seed."},
                    "deny": path_or_source["properties"]["deny"],
                    "least_authority": {"type": "boolean"},
                    "manifest": {"type": "string"},
                    "target": {"type": "string"},
                    "runtime_profile": {"type": "string", "enum": ["freestanding", "host"]},
                    "feature": {"type": ["string", "array"], "items": {"type": "string"}},
                    "certificate": {
                        "type": "string",
                        "description": "Optional path where the compiler writes a verification certificate JSON.",
                    },
                },
            },
        },
        {
            "name": "cerulean_fix",
            "description": (
                "Return structured compiler fixes from `ceru check --json`. Set `apply: true` "
                "to apply non-overlapping semantics-preserving fixes (the first such fix per "
                "diagnostic): for `source`, returns `fixed_source`; for files, rewrites them in "
                "place. Dry-run is the default. Only apply fixes you understand and re-check after."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    **path_or_source["properties"],
                    "apply": {"type": "boolean", "description": "Apply selected fixes (default false)."},
                },
            },
        },
        {
            "name": "cerulean_explain",
            "description": (
                "Explain a diagnostic code (e.g. E0301, E0217, W0103, R0002) with its meaning, "
                "rule, category, and fixability. With no code, returns the whole catalog. Use "
                "this whenever cerulean_check reports a code you do not recognize."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Diagnostic code such as E0301."}
                },
            },
        },
        {
            "name": "cerulean_context",
            "description": (
                "Emit a token-budgeted compiler context packet for one symbol (`symbol` as "
                "`<module>.<function>`, e.g. `overview.withdraw`) or select a symbol from a "
                "plain-language `task`. Includes signature, contracts, capabilities, callers, "
                "callees, tests, and hashes."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": path_or_source["properties"]["path"],
                    "source": path_or_source["properties"]["source"],
                    "module": path_or_source["properties"]["module"],
                    "symbol": {"type": "string", "description": "Symbol `<module>.<name>`."},
                    "task": {"type": "string", "description": "Natural-language description to select a symbol."},
                    "budget": {"type": "integer", "description": "Token budget hint."},
                },
            },
        },
        {
            "name": "cerulean_capabilities",
            "description": (
                "Return the per-public-function capability graph as JSON (`ceru caps --json`): "
                "each row lists required capabilities and whether authority is broad. Use it to "
                "audit authority and verify least-privilege design."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": path_or_source["properties"]["path"],
                    "source": path_or_source["properties"]["source"],
                    "module": path_or_source["properties"]["module"],
                    "deny": path_or_source["properties"]["deny"],
                    "manifest": {"type": "string"},
                    "target": {"type": "string"},
                    "runtime_profile": {"type": "string"},
                },
            },
        },
        {
            "name": "cerulean_impact",
            "description": (
                "Compute the semantic impact set since a git revision (`ceru impact --since "
                "REV --json <path>`): changed modules/symbols, callers, and affected tests. "
                "The repository must be a git worktree with the given revision."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Entry .ceru file or directory."},
                    "since": {"type": "string", "description": "Git revision (default HEAD)."},
                },
                "required": ["path"],
            },
        },
        {
            "name": "cerulean_audit",
            "description": (
                "Return the compiler audit inventory as JSON (`ceru audit --json`): unsafe "
                "blocks and reasons, foreign declarations, asm sites, capability graph, and "
                "policy findings. Use after adding unsafe/foreign code or before review."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": path_or_source["properties"]["path"],
                    "source": path_or_source["properties"]["source"],
                    "module": path_or_source["properties"]["module"],
                    "deny": path_or_source["properties"]["deny"],
                    "least_authority": {"type": "boolean"},
                    "manifest": {"type": "string"},
                    "target": {"type": "string"},
                    "runtime_profile": {"type": "string"},
                },
            },
        },
        {
            "name": "cerulean_doc",
            "description": (
                "Extract compact API documentation as JSON (`ceru doc --agent --json`): "
                "symbols, signatures, doc comments (`///`), contracts, capabilities, and "
                "examples. Useful for understanding an existing module or verifying public API."
            ),
            "inputSchema": {
                "type": "object",
                "properties": path_or_source["properties"],
            },
        },
        {
            "name": "cerulean_intrinsics",
            "description": (
                "List the compiler/runtime intrinsic registry (`ceru intrinsics --json`), "
                "optionally filtered by target, namespace (e.g. `raw`, `machine`), or query. "
                "Intrinsics are an unsafe boundary; prefer safe stdlib wrappers."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target filter such as x86_64 or wasm32."},
                    "namespace": {"type": "string", "description": "Intrinsic namespace filter."},
                    "query": {"type": "string", "description": "Substring/term filter across entries."},
                },
            },
        },
        {
            "name": "cerulean_doctor",
            "description": (
                "Inspect the local toolchain (`ceru doctor`): compiler/backend versions, "
                "host compilers, runtime profiles, intrinsic count, and accelerator status. "
                "Run when builds fail for environment reasons."
            ),
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


TOOL_HANDLERS = {
    "cerulean_guide": tool_guide,
    "cerulean_search": tool_search,
    "cerulean_stdlib": tool_stdlib,
    "cerulean_examples": tool_examples,
    "cerulean_check": tool_check,
    "cerulean_format": tool_format,
    "cerulean_run": tool_run,
    "cerulean_test": tool_test,
    "cerulean_verify": tool_verify,
    "cerulean_fix": tool_fix,
    "cerulean_explain": tool_explain,
    "cerulean_context": tool_context,
    "cerulean_capabilities": tool_capabilities,
    "cerulean_impact": tool_impact,
    "cerulean_audit": tool_audit,
    "cerulean_doc": tool_doc,
    "cerulean_intrinsics": tool_intrinsics,
    "cerulean_doctor": tool_doctor,
}


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


def docs_resources() -> list[dict[str, Any]]:
    resources = []
    for topic, filename, description in GUIDE_TOPICS:
        if topic == "index":
            uri = "cerulean://docs"
            name = "Cerulean AI guide index"
        else:
            uri = f"cerulean://docs/{topic}"
            name = f"Cerulean AI guide: {topic}"
        if (ROOT / "docs" / "ai" / filename).is_file():
            resources.append(
                {
                    "uri": uri,
                    "name": name,
                    "description": description,
                    "mimeType": "text/markdown",
                }
            )
    static_resources = [
        {
            "uri": "cerulean://examples",
            "name": "Cerulean examples index",
            "description": "README and source list for the illustrative programs under examples/.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "cerulean://stdlib",
            "name": "Cerulean standard library index",
            "description": "All source standard library modules with public item counts and summaries.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "cerulean://diagnostics",
            "name": "Cerulean diagnostic catalog",
            "description": "Stable diagnostic codes, meanings, categories, and fixability.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "cerulean://spec/grammar",
            "name": "Cerulean normative grammar",
            "description": "The normative EBNF grammar (spec/grammar.ebnf).",
            "mimeType": "text/plain",
        },
        {
            "uri": "cerulean://spec/diagnostics-catalog",
            "name": "Cerulean normative diagnostic catalog",
            "description": "spec/diagnostics/catalog.md.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "cerulean://spec/agent-interface",
            "name": "Cerulean agent interface specification",
            "description": "spec/11-agent-interface.md: CLI, diagnostics JSON, context, impact, RPC.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "cerulean://spec/trust-protocol",
            "name": "Cerulean agent trust protocol",
            "description": "spec/18-agent-trust.md: identity, slice, patch, attest.",
            "mimeType": "text/markdown",
        },
    ]
    return resources + static_resources


def resource_templates() -> list[dict[str, Any]]:
    return [
        {
            "uriTemplate": "cerulean://docs/{topic}",
            "name": "Cerulean AI guide topic",
            "description": "Guide topic: cheatsheet, quickstart, language, ownership, capabilities, contracts, stdlib, stdlib-api, cookbook, diagnostics, workflow, mcp, prompt.",
            "mimeType": "text/markdown",
        },
        {
            "uriTemplate": "cerulean://examples/{name}",
            "name": "Cerulean example",
            "description": "Example file (e.g. hello.ceru) or application directory (e.g. gui_studio) under examples/.",
            "mimeType": "text/plain",
        },
        {
            "uriTemplate": "cerulean://stdlib/{module}",
            "name": "Cerulean stdlib module API",
            "description": "Extracted public API of one standard-library module (e.g. std.math or math).",
            "mimeType": "text/markdown",
        },
        {
            "uriTemplate": "cerulean://diagnostics/{code}",
            "name": "Cerulean diagnostic code",
            "description": "Explanation JSON for a diagnostic code such as E0301.",
            "mimeType": "application/json",
        },
        {
            "uriTemplate": "cerulean://spec/{chapter}",
            "name": "Cerulean specification chapter",
            "description": "Normative spec resource by name, e.g. grammar, diagnostics-catalog, types, ownership, errors-contracts, capabilities, modules-builds, foreign-asm, agent-interface, trust-protocol, conformance.",
            "mimeType": "text/markdown",
        },
    ]


def parse_cerulean_uri(uri: str) -> tuple[str, str]:
    if not uri.startswith("cerulean://"):
        raise ToolError(f"unsupported resource URI: {uri}")
    rest = uri[len("cerulean://") :]
    if "/" in rest:
        head, tail = rest.split("/", 1)
    else:
        head, tail = rest, ""
    return head, tail.strip("/")


def read_resource_text(uri: str) -> dict[str, Any]:
    head, tail = parse_cerulean_uri(uri)
    if head == "docs":
        topic = tail or "index"
        name, path = guide_file(topic)
        if not path.is_file():
            raise ToolError(f"missing documentation file for topic `{name}`")
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/markdown",
                    "text": clamp_text(path.read_text(encoding="utf-8")),
                }
            ]
        }
    if head == "examples":
        if not tail:
            return markdown_uri_contents(uri, tool_examples({}))
        candidate = (ROOT / "examples" / tail).resolve()
        examples_dir = (ROOT / "examples").resolve()
        try:
            candidate.relative_to(examples_dir)
        except ValueError as exc:
            raise ToolError("example resource must stay under examples/") from exc
        if not candidate.exists():
            raise ToolError(f"unknown example resource `{tail}`")
        if candidate.is_dir():
            result = tool_examples({"name": tail})
            return markdown_uri_contents(uri, result)
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/x-cerulean" if candidate.suffix == ".ceru" else "text/plain",
                    "text": clamp_text(candidate.read_text(encoding="utf-8", errors="replace")),
                }
            ]
        }
    if head == "stdlib":
        if not tail:
            return markdown_uri_contents(
                uri, markdown_result(stdlib_docs.render_index(ROOT))
            )
        try:
            module = stdlib_docs.normalize_module_name(tail)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        if not stdlib_docs.module_path(ROOT, module).is_file():
            raise ToolError(f"unknown stdlib module `{tail}`")
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/markdown",
                    "text": stdlib_docs.render_module(ROOT, module),
                }
            ]
        }
    if head == "diagnostics":
        if not tail:
            path = ROOT / "spec" / "diagnostics" / "catalog.md"
            if not path.is_file():
                raise ToolError("diagnostic catalog is missing")
            return {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": path.read_text(encoding="utf-8"),
                    }
                ]
            }
        code = tail.upper()
        if not INFO_CODE_RE.fullmatch(code):
            raise ToolError("diagnostic resource must be a code such as E0301")
        info = explain_code(code)
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(info, indent=2),
                }
            ]
        }
    if head == "spec":
        if not tail:
            ids = SPEC_RESOURCES
            text = "\n".join(f"- `cerulean://spec/{key}` — {desc}" for key, desc in ids.items())
            return {
                "contents": [{"uri": uri, "mimeType": "text/markdown", "text": text + "\n"}]
            }
        mapping = SPEC_RESOURCE_FILES
        if tail not in mapping:
            raise ToolError(
                f"unknown spec resource `{tail}`; use one of: {', '.join(sorted(mapping))}"
            )
        path = ROOT / mapping[tail]
        if not path.is_file():
            raise ToolError(f"missing spec file: {mapping[tail]}")
        mime = "text/plain" if path.suffix == ".ebnf" else "text/markdown"
        return {
            "contents": [
                {"uri": uri, "mimeType": mime, "text": clamp_text(path.read_text(encoding="utf-8"))}
            ]
        }
    raise ToolError(f"unknown resource namespace `{head}`")


def markdown_uri_contents(uri: str, result: dict[str, Any]) -> dict[str, Any]:
    text = ""
    for item in result.get("content", []):
        if item.get("type") == "text":
            text += item.get("text", "")
    return {
        "contents": [
            {
                "uri": uri,
                "mimeType": "text/markdown",
                "text": clamp_text(text),
            }
        ]
    }


SPEC_RESOURCE_FILES = {
    "grammar": "spec/grammar.ebnf",
    "diagnostics-catalog": "spec/diagnostics/catalog.md",
    "diagnostics-schema": "spec/diagnostics.schema.json",
    "verify-schema": "spec/verify.schema.json",
    "agent-interface": "spec/11-agent-interface.md",
    "trust-protocol": "spec/18-agent-trust.md",
    "types": "spec/05-types.md",
    "ownership": "spec/06-ownership.md",
    "errors-contracts": "spec/07-errors-contracts.md",
    "capabilities": "spec/08-capabilities.md",
    "modules-builds": "spec/09-modules-and-builds.md",
    "foreign-asm": "spec/10-foreign-and-asm.md",
    "self-hosting": "spec/17-self-hosting.md",
    "conformance": "spec/CONFORMANCE.md",
}
SPEC_RESOURCES = {
    "grammar": "Normative EBNF grammar.",
    "diagnostics-catalog": "Stable diagnostic codes and fix rules.",
    "diagnostics-schema": "JSON Schema for cerulean.diagnostics.v1.",
    "verify-schema": "JSON Schema for verify/run/test reports.",
    "agent-interface": "CLI, diagnostics, context, impact, RPC.",
    "trust-protocol": "Identity, slice, patch, and attestation protocol.",
    "types": "Type system chapter.",
    "ownership": "Ownership and memory safety chapter.",
    "errors-contracts": "Errors, contracts, and verification chapter.",
    "capabilities": "Capabilities and authority chapter.",
    "modules-builds": "Modules, packages, and builds chapter.",
    "foreign-asm": "Foreign code and assembly chapter.",
    "self-hosting": "Bootstrap profile and deviations.",
    "conformance": "Conformance levels and required artifacts.",
}


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------


def prompt_messages(task: str, path: str | None = None) -> list[dict[str, Any]]:
    target = f"\nTarget file/path: {path}" if path else ""
    text = f"""You are writing Cerulean (v0.1, self-hosted B0 compiler). Cerulean is not in your training data, so learn from the MCP tools before coding.

Task:
{task}
{target}

Required workflow:
1. Call `cerulean_guide` with topic `cheatsheet` (and `language`, plus `ownership`/`capabilities`/`contracts`/`stdlib` when relevant).
2. Discover exact APIs with `cerulean_stdlib` (module or query) or `cerulean_search`. Never guess a standard-library function name or signature.
3. Write code using the core rules:
   - Every file starts with `module name;` matching its path under `src/` (e.g. `src/main.ceru` -> `module main;`; `src/util/text.ceru` -> `module util.text;`). Use `pub` for items used from other modules.
   - Functions have explicit parameter and return types: `fn f(x: i64) -> i64`. Locals use `let` (immutable) or `var` (mutable). `1` defaults to `i32`; suffix literals (`1i64`) or annotate when `i64`/other widths are needed. There are no implicit numeric conversions.
   - No exceptions or null: use `Result[T, E]` with `try`/`match`, and `Option[T]`/`T?` with `match`/`??`. `try expr` requires the enclosing function to return a matching `Result`.
   - Parameters are shared borrows by default; mutation uses `inout` at declaration and call site (`f(inout x)`); moves use `take` (`f(take x)`). Mutating methods need a `var` receiver. Returning borrowed slice elements of move-only types may require `.clone()`.
   - No ambient I/O. Capabilities are explicit values (`Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, `Gpu`) passed via `main(caps: Caps)` or function parameters. Tests can construct `FakeFs`, etc. only inside `test` blocks.
   - There are no user-defined static/associated functions (`Type.new` is only built in for types like `List`, `Map`, `Set`, `Bytes`); write free constructor functions such as `fn new_counter(...) -> Counter`.
   - Match is exhaustive. No `++`/`--` (use `+= 1`). No truthiness. No shadowing. Unused locals/params/imports and unused private items are errors; prefix intentionally unused bindings with `_`.
   - Canonical formatting is enforced by `ceru verify`; call the format tool before verify.
4. Validate: `cerulean_check` until clean; use `cerulean_explain` for unfamiliar codes; use `cerulean_fix` to inspect or apply structured fixes; format with `cerulean_format`; run tests with `cerulean_test`; run with `cerulean_run` when behavior matters; finish with `cerulean_verify`.
5. Report the final code and the exact verification results. Do not weaken tests/contracts or add `unsafe` to silence errors."""
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def prompt_fix(path: str | None, diagnostics: str | None) -> list[dict[str, Any]]:
    target = f"Path: {path}\n" if path else ""
    diag = f"Diagnostics to address:\n{diagnostics}\n" if diagnostics else ""
    text = f"""Repair Cerulean compiler diagnostics with a minimal, root-cause fix.
{target}{diag}
Workflow:
1. Call `cerulean_guide` topic `workflow` (and `diagnostics`/`language` as needed).
2. Call `cerulean_check` on the path or source to get current diagnostics (codes, spans, fixes, `source_line`).
3. For each unfamiliar code call `cerulean_explain` with the code. Read the rendered source line and fix spans carefully; byte offsets are UTF-8.
4. Fix root causes in source. Do not hide errors with `unsafe`, `unwrap_or`, deleted tests, or violated contracts. Remember numeric literal defaults (`i32` vs `i64`), mutation via `var`/`inout`, and no shadowing.
5. Re-run `cerulean_check`; optionally `cerulean_fix` dry-run to inspect structured fixes.
6. Format with `cerulean_format`, run relevant tests with `cerulean_test`, and finish with `cerulean_verify`.
Report what changed and the final verify status."""
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def prompt_review(args: dict[str, Any]) -> list[dict[str, Any]]:
    target = args.get("path") or args.get("source") or ""
    text = f"""Review this Cerulean code as an expert compiler-aware reviewer.

Target:
{target}

Checklist:
- Read `cerulean_guide` topic `workflow` and skim `cheatsheet`.
- Run `cerulean_check`, `cerulean_test`, and `cerulean_verify` (or inspect the supplied source with those tools).
- Ownership: unnecessary clones, moves (`take`), borrow extents, `inout` purity, mutating `var` places.
- Authority: least privilege capabilities, attenuation scopes, broad `Caps` use, missing fakes in tests, policy denies.
- Errors/contracts: proper typed error enums instead of strings, `try`/`?`-free paths, contract clauses (`requires`/`ensures`), runtime contract checks, tests/properties.
- Safety: `unsafe` reasons and boundaries, FFI wrappers, unchecked casts (`as!`), raw intrinsics; flag any `unsafe` not justified by a validated contract.
- Language/B0: no static `Type.new` on user types, no shadowing, exhaustive match, explicit numeric types, canonical formatting, no dead code.
- Output: concrete findings with file/line, severity (blocker/should-fix/nit), and a minimal patch or command to verify."""
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def prompt_learn(topic: str | None) -> list[dict[str, Any]]:
    focus = topic or "the whole language"
    text = f"""Teach yourself Cerulean ({focus}) using the MCP server.

Cerulean is not in your training data. Do not rely on C/Rust/TypeScript habits; verify each rule against the tools.
1. Read `cerulean_guide` topics in order: `cheatsheet`, `quickstart`, `language`, `ownership`, `capabilities`, `contracts`, `workflow`.
2. Read `stdlib` and query `cerulean_stdlib` for exact APIs.
3. Read tested programs in `cookbook` and `examples`; run one with `cerulean_run`.
4. Write a small program with a `test` block, check it with `cerulean_check`, format with `cerulean_format`, run tests with `cerulean_test`, and verify with `cerulean_verify`.
5. Summarize the key rules you verified and any B0 limitations you encountered."""
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def prompt_test(path: str | None) -> list[dict[str, Any]]:
    target = f"Path: {path}\n" if path else ""
    text = f"""Add or repair Cerulean tests and property tests.
{target}
1. Read `cerulean_guide` topics `contracts` and `workflow`.
2. Inspect existing symbols with `cerulean_doc` and `cerulean_stdlib` as needed.
3. Write deterministic `test "..." {{ ... }}` blocks using `assert` and fakes (`FakeFs`, `FakeClock`, `FakeRng`, `FakeEnv`, `FakeArgs`, `FakeNet`, `FakeProc`, `FakeStdin`, `FakeGpu`) only inside tests. For `property "..." forall (a: i64, b: i64) {{ ... }}` tests, constrain inputs with `assume`.
4. Run `cerulean_test` and `cerulean_verify`; use `seed` to reproduce property failures.
5. Do not add ambient I/O or weaken assertions to pass."""
    return [{"role": "user", "content": {"type": "text", "text": text}}]


def prompt_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "write_cerulean",
            "description": "Guided workflow and rules for implementing a Cerulean feature or program from scratch.",
            "arguments": [
                {"name": "task", "description": "What to implement.", "required": True},
                {"name": "path", "description": "Optional target file or directory.", "required": False},
            ],
        },
        {
            "name": "fix_cerulean",
            "description": "Repair Cerulean diagnostics with a minimal root-cause fix and verify.",
            "arguments": [
                {"name": "path", "description": "Optional target file or directory.", "required": False},
                {"name": "diagnostics", "description": "Optional diagnostics text to address.", "required": False},
            ],
        },
        {
            "name": "review_cerulean",
            "description": "Expert Cerulean review checklist for ownership, capabilities, contracts, and safety.",
            "arguments": [
                {"name": "path", "description": "Optional path to review.", "required": False},
                {"name": "source", "description": "Optional source text to review.", "required": False},
            ],
        },
        {
            "name": "learn_cerulean",
            "description": "Self-study plan that teaches Cerulean through the MCP docs and compiler.",
            "arguments": [
                {"name": "topic", "description": "Optional focus topic.", "required": False}
            ],
        },
        {
            "name": "test_cerulean",
            "description": "Guide for writing unit/property tests and capability fakes.",
            "arguments": [
                {"name": "path", "description": "Optional target path.", "required": False}
            ],
        },
    ]


def get_prompt(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "write_cerulean":
        task = args.get("task")
        if not isinstance(task, str) or not task.strip():
            raise ToolError("write_cerulean requires a `task` argument")
        messages = prompt_messages(task, args.get("path") if isinstance(args.get("path"), str) else None)
        description = "Implement the requested Cerulean task using docs, compiler checks, format, tests, and verify."
    elif name == "fix_cerulean":
        messages = prompt_fix(
            args.get("path") if isinstance(args.get("path"), str) else None,
            args.get("diagnostics") if isinstance(args.get("diagnostics"), str) else None,
        )
        description = "Repair Cerulean diagnostics with root-cause fixes and verification."
    elif name == "review_cerulean":
        messages = prompt_review(args)
        description = "Review Cerulean code with a compiler-aware checklist."
    elif name == "learn_cerulean":
        messages = prompt_learn(args.get("topic") if isinstance(args.get("topic"), str) else None)
        description = "Learn Cerulean through guided reading and compiler practice."
    elif name == "test_cerulean":
        messages = prompt_test(args.get("path") if isinstance(args.get("path"), str) else None)
        description = "Write Cerulean tests, properties, and fakes."
    else:
        raise ToolError(f"unknown prompt `{name}`")
    return {"description": description, "messages": messages}


# ---------------------------------------------------------------------------
# JSON-RPC / MCP server loop
# ---------------------------------------------------------------------------


def jsonrpc_result(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def jsonrpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


SERVER_INSTRUCTIONS = (
    "Cerulean is not in your training data. Start with `cerulean_guide` topic "
    "`cheatsheet`, discover exact APIs with `cerulean_stdlib`/`cerulean_search`, "
    "validate with `cerulean_check`, format with `cerulean_format`, run tests with "
    "`cerulean_test`, and finish with `cerulean_verify`. Use `cerulean_explain` for "
    "unknown diagnostic codes and `cerulean_context` for symbol-level context. "
    "Resources under `cerulean://` serve the same docs, examples, stdlib API, and spec."
)


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(message, dict):
        return jsonrpc_error(None, -32600, "invalid request: expected an object")
    method = message.get("method")
    request_id = message.get("id")
    is_notification = "id" not in message
    if not isinstance(method, str):
        if is_notification:
            return None
        return jsonrpc_error(request_id, -32600, "invalid request: missing method")
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict) and method not in ("ping",):
        if not is_notification:
            return jsonrpc_error(request_id, -32602, "params must be an object")
        return None
    try:
        result = dispatch_method(method, params if isinstance(params, dict) else {})
    except RpcError as exc:
        if is_notification:
            return None
        return jsonrpc_error(request_id, exc.code, exc.message)
    except ToolError as exc:
        if is_notification:
            return None
        if method in ("resources/read",):
            return jsonrpc_error(request_id, -32002, str(exc))
        return jsonrpc_error(request_id, -32602, str(exc))
    except Exception as exc:  # pragma: no cover - defensive server boundary
        debug_log(f"unhandled error in {method}: {type(exc).__name__}: {exc}")
        if is_notification:
            return None
        return jsonrpc_error(request_id, -32603, f"internal error: {type(exc).__name__}: {exc}")
    if is_notification:
        return None
    return jsonrpc_result(request_id, result)


def dispatch_method(method: str, params: dict[str, Any]) -> Any:
    if method == "initialize":
        requested = params.get("protocolVersion")
        protocol = requested if requested in SUPPORTED_PROTOCOLS else LATEST_PROTOCOL
        return {
            "protocolVersion": protocol,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
                "logging": {},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "title": "Cerulean Language & Compiler",
                "version": SERVER_VERSION,
            },
            "instructions": SERVER_INSTRUCTIONS,
        }
    if method == "ping":
        return {}
    if method in ("notifications/initialized", "notifications/cancelled", "notifications/roots/list_changed"):
        return {}
    if method == "logging/setLevel":
        return {}
    if method == "tools/list":
        return {"tools": tool_schemas()}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not name:
            raise ToolError("tools/call requires a tool `name`")
        if not isinstance(arguments, dict):
            return text_result("tools/call `arguments` must be an object", is_error=True)
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return text_result(
                f"unknown tool `{name}`. Available tools: {', '.join(sorted(TOOL_HANDLERS))}",
                is_error=True,
            )
        try:
            return handler(arguments)
        except ToolError as exc:
            return text_result(f"Error: {exc}", is_error=True)
        except Exception as exc:  # pragma: no cover - defensive boundary
            debug_log(f"tool {name} failed: {type(exc).__name__}: {exc}")
            return text_result(f"Internal error in {name}: {type(exc).__name__}: {exc}", is_error=True)
    if method == "resources/list":
        return {"resources": docs_resources()}
    if method == "resources/templates/list":
        return {"resourceTemplates": resource_templates()}
    if method == "resources/read":
        uri = params.get("uri")
        if not isinstance(uri, str):
            raise ToolError("resources/read requires a `uri` string")
        return read_resource_text(uri)
    if method == "prompts/list":
        return {"prompts": prompt_definitions()}
    if method == "prompts/get":
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ToolError("prompts/get requires a prompt `name`")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise ToolError("prompt arguments must be an object")
        return get_prompt(name, arguments)
    if method == "completion/complete":
        return {"completion": {"values": [], "total": 0, "hasMore": False}}
    if method.startswith("notifications/"):
        return {}
    raise RpcError(-32601, f"Method not found: {method}")


def send_message(message: dict[str, Any]) -> None:
    line = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def serve() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            send_message(jsonrpc_error(None, -32700, f"parse error: {exc.msg}"))
            continue
        if isinstance(message, list):
            responses = []
            for item in message:
                response = handle_request(item)
                if response is not None:
                    responses.append(response)
            if responses:
                send_message(responses)  # type: ignore[arg-type]
            continue
        response = handle_request(message)
        if response is not None:
            send_message(response)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Cerulean MCP server (stdlib docs + compiler tools over stdio)"
    )
    parser.add_argument("--root", help="Cerulean repository root (default: auto-detected)")
    parser.add_argument("--workspace", help="Workspace for resolving relative paths (default: cwd)")
    parser.add_argument("--compiler", help="Path to the ceru compiler executable")
    parser.add_argument(
        "--print-stdlib-api",
        action="store_true",
        help="Print docs/ai/STDLIB_API.md content generated from stdlib/src/std and exit",
    )
    parser.add_argument("--version", action="store_true", help="Print server version and exit")
    parser.add_argument("--debug", action="store_true", help="Log debug messages to stderr")
    args = parser.parse_args(argv)
    root = detect_root(args.root)
    if args.print_stdlib_api:
        sys.stdout.write(stdlib_docs.render_api_markdown(root))
        return 0
    if args.version:
        print(f"{SERVER_NAME} {SERVER_VERSION}")
        return 0
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else Path.cwd().resolve()
    compiler = detect_compiler(root, args.compiler)
    configure(root, compiler, workspace, debug=args.debug)
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
