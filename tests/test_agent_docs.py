#!/usr/bin/env python3
"""Compile complete Cerulean programs embedded in the AI-agent documentation.

Conventions (documented in docs/ai/README.md):
- A fenced ``cerulean`` block whose first non-empty line starts with ``module``
  is checked as a standalone module at ``src/<module path>.ceru``.
- A block immediately preceded by ``<!-- project: NAME -->`` starts with
  ``// file: relative/path`` and is written into that project tree; the project's
  ``src/main.ceru`` is then checked as one unit.
- Other blocks (fragments, intentionally invalid ``cerulean-bad`` examples) are
  ignored.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "ai"
SELF = ROOT / "build" / "selfhost" / "ceru-self"
FENCE_RE = re.compile(
    r"^(?P<prefix>(?:<!--[^\n]*-->\n\s*)?)```(?P<info>cerulean[ \t]*)\n(?P<body>.*?)^```[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
PROJECT_RE = re.compile(r"<!--\s*project:\s*([A-Za-z0-9_.-]+)\s*-->")
MODULE_RE = re.compile(
    r"^\s*module\s+([a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*)\s*;", re.MULTILINE
)
FILE_RE = re.compile(r"^\s*//\s*file:\s*(\S+)\s*$", re.MULTILINE)


def compiler() -> Path | None:
    if SELF.is_file():
        return SELF
    launcher = ROOT / "ceru"
    if launcher.is_file():
        return launcher
    return None


def extract_blocks() -> tuple[list[tuple[str, str]], dict[str, dict[str, str]]]:
    """Return (standalone (doc, body) list, projects[name][path] = content)."""
    standalone: list[tuple[str, str]] = []
    projects: dict[str, dict[str, str]] = {}
    files = sorted(DOCS.glob("*.md"))
    for doc in files:
        text = doc.read_text(encoding="utf-8")
        for match in FENCE_RE.finditer(text):
            if match.group("info").strip() != "cerulean":
                continue
            prefix = match.group("prefix") or ""
            body = match.group("body")
            project_match = PROJECT_RE.search(prefix)
            if project_match:
                project = project_match.group(1)
                file_match = FILE_RE.search(body)
                if not file_match:
                    raise AssertionError(
                        f"{doc.relative_to(ROOT)}: project block missing `// file: path`"
                    )
                relative = file_match.group(1)
                content = body[file_match.end() :].lstrip("\n")
                if not content.endswith("\n"):
                    content += "\n"
                projects.setdefault(project, {})[relative] = content
            else:
                standalone.append((str(doc.relative_to(ROOT)), body))
    return standalone, projects


@unittest.skipUnless(compiler() is not None, "self-hosted compiler is not built")
class AgentDocsTests(unittest.TestCase):
    def run_check(self, entry: Path) -> None:
        exe = compiler()
        assert exe is not None
        proc = subprocess.run(
            [str(exe), "check", str(entry), "--json"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        try:
            report = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            self.fail(
                f"{entry.relative_to(ROOT) if entry.is_relative_to(ROOT) else entry}: "
                f"compiler did not return JSON (exit {proc.returncode}): "
                f"{proc.stdout[:500]}{proc.stderr[:500]} ({exc})"
            )
        if not report.get("ok"):
            messages = "\n".join(
                f"  {item.get('code')}: {item.get('message')} "
                f"(line {item.get('primary', {}).get('line')})"
                for item in report.get("diagnostics", [])
            )
            self.fail(
                f"{entry.relative_to(ROOT) if entry.is_relative_to(ROOT) else entry} "
                f"failed check:\n{messages}"
            )

    def test_standalone_doc_programs_compile(self) -> None:
        standalone, _ = extract_blocks()
        self.assertGreater(len(standalone), 10)
        checked = 0
        with tempfile.TemporaryDirectory(prefix="agent-docs-", dir=str(ROOT / "build")) as temp:
            base = Path(temp)
            for index, (doc_name, body) in enumerate(standalone):
                module_match = MODULE_RE.search(body)
                if not module_match:
                    continue
                module_path = module_match.group(1)
                target = base / f"prog{index}" / "src" / Path(*module_path.split(".")).with_suffix(".ceru")
                target.parent.mkdir(parents=True, exist_ok=True)
                content = body if body.endswith("\n") else body + "\n"
                target.write_text(content, encoding="utf-8")
                with self.subTest(doc=doc_name, module=module_path):
                    self.run_check(target)
                checked += 1
        self.assertGreaterEqual(checked, 10, "expected many complete documentation programs")

    def test_doc_program_tests_pass(self) -> None:
        standalone, _ = extract_blocks()
        with tempfile.TemporaryDirectory(prefix="agent-docs-tests-", dir=str(ROOT / "build")) as temp:
            base = Path(temp)
            tested = 0
            for index, (doc_name, body) in enumerate(standalone):
                module_match = MODULE_RE.search(body)
                if not module_match:
                    continue
                if '\ntest "' not in body and '\nproperty "' not in body:
                    continue
                module_path = module_match.group(1)
                target = base / f"prog{index}" / "src" / Path(*module_path.split(".")).with_suffix(".ceru")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body if body.endswith("\n") else body + "\n", encoding="utf-8")
                exe = compiler()
                assert exe is not None
                proc = subprocess.run(
                    [str(exe), "test", str(target), "--out", str(base / f"testbin{index}")],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"{doc_name} {module_path} tests failed:\n{proc.stdout}\n{proc.stderr}",
                )
                tested += 1
            self.assertGreaterEqual(tested, 4)

    def test_project_doc_programs_compile(self) -> None:
        _, projects = extract_blocks()
        self.assertIn("quickstart-greeting", projects)
        self.assertIn("cookbook-project", projects)
        self.assertIn("cookbook-project", projects)
        with tempfile.TemporaryDirectory(prefix="agent-docs-projects-", dir=str(ROOT / "build")) as temp:
            base = Path(temp)
            for name, files in projects.items():
                project_dir = base / name
                for relative, content in files.items():
                    target = project_dir / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
                entry = project_dir / "src" / "main.ceru"
                if not entry.is_file():
                    entries = sorted(project_dir.rglob("*.ceru"))
                    self.assertTrue(entries, f"project {name} has no .ceru files")
                    entry = entries[0]
                with self.subTest(project=name):
                    self.run_check(entry)

    def test_stdlib_api_reference_is_current(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "mcp" / "server.py"), "--print-stdlib-api"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        generated = proc.stdout
        current = (DOCS / "STDLIB_API.md").read_text(encoding="utf-8")
        self.assertEqual(
            current,
            generated,
            "docs/ai/STDLIB_API.md is stale; run "
            "`python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md`",
        )

    def test_markdown_links_resolve(self) -> None:
        docs = [
            *sorted(DOCS.glob("*.md")),
            ROOT / "README.md",
            ROOT / "mcp" / "README.md",
        ]
        missing: list[str] = []
        for doc in docs:
            text = doc.read_text(encoding="utf-8")
            text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
            text = re.sub(r"`[^`\n]*`", "", text)
            for match in re.finditer(r"\]\(([^)]+)\)", text):
                target = match.group(1).strip()
                if not target or target.startswith(("#", "http://", "https://", "mailto:", "ceru://")):
                    continue
                path_part = target.split("#", 1)[0]
                if not path_part:
                    continue
                resolved = (doc.parent / path_part).resolve()
                if not resolved.exists():
                    missing.append(f"{doc.relative_to(ROOT)} -> {target}")
        self.assertEqual(missing, [], f"broken relative links: {missing}")

    def test_docs_have_no_local_absolute_paths(self) -> None:
        for doc in sorted(DOCS.glob("*.md")):
            text = doc.read_text(encoding="utf-8")
            self.assertNotIn("/home/", text, f"{doc.name} contains a local absolute path")
            self.assertNotIn("/Users/", text, f"{doc.name} contains a local absolute path")

    def test_guide_files_exist_and_are_linked(self) -> None:
        expected = {
            "README.md",
            "CHEATSHEET.md",
            "QUICKSTART.md",
            "LANGUAGE.md",
            "OWNERSHIP.md",
            "CAPABILITIES.md",
            "CONTRACTS.md",
            "STDLIB.md",
            "STDLIB_API.md",
            "COOKBOOK.md",
            "DIAGNOSTICS.md",
            "WORKFLOW.md",
            "MCP.md",
            "PROMPT.md",
        }
        actual = {path.name for path in DOCS.glob("*.md")}
        self.assertTrue(expected <= actual, f"missing docs: {sorted(expected - actual)}")
        index = (DOCS / "README.md").read_text(encoding="utf-8")
        for name in expected - {"README.md"}:
            self.assertIn(name, index, f"{name} is not linked from docs/ai/README.md")


if __name__ == "__main__":
    unittest.main()
