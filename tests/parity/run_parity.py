#!/usr/bin/env python3
"""Differential parity gate for the self-hosted Cerulean compiler.

Runs a pinned corpus through the self-hosted binary and the legacy Python
reference compiler and compares the observable compiler contract:

- check: exit status and diagnostics (code, severity, file, byte start/end,
  line, column, and structured fixes; schema-validated when jsonschema is
  installed)
- fmt --check: exit status; fmt: resulting bytes
- run/build: program stdout and exit status (C backend)
- test: pass/fail output with generated property seeds normalized
- verify: the complete `cerulean.verify.v1` document (checks, tests, diagnostics)

"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "build" / "parity"
CODE_RE = re.compile(r"\b([EWR]\d{4})\b")
SEED_RE = re.compile(r" seed=\d+")
ORACLE_MAIN = (
    "import sys; sys.path.insert(0, {path!r}); "
    "from ceru.cli import main; raise SystemExit(main(sys.argv[1:]))"
)


def rel(path: Path | str) -> str:
    return str(Path(path).resolve().relative_to(ROOT))


def run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def codes(text: str) -> list[str]:
    return sorted(CODE_RE.findall(text))


def diag_projection(doc: dict) -> list[tuple]:
    out = []
    for item in doc.get("diagnostics", []):
        primary = item.get("primary", {})
        fixes = tuple(
            (
                fix.get("title"),
                fix.get("confidence"),
                fix.get("semantics_preserving"),
                tuple(
                    (edit.get("file"), edit.get("start"), edit.get("end"), edit.get("replacement"))
                    for edit in fix.get("edits", [])
                ),
            )
            for fix in item.get("fixes", [])
        )
        out.append(
            (
                item.get("code"),
                item.get("severity"),
                primary.get("file"),
                primary.get("start"),
                primary.get("end"),
                primary.get("line"),
                primary.get("column"),
                fixes,
            )
        )
    return sorted(out)


def validate_diagnostics(doc: dict) -> list[str]:
    errors = []
    try:
        import jsonschema
    except ImportError:
        return errors
    schema = json.loads((ROOT / "spec" / "diagnostics.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema)
    for error in validator.iter_errors(doc):
        errors.append(error.message)
    return errors


def validate_verify(doc: dict) -> list[str]:
    errors = []
    try:
        import jsonschema
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT202012
    except ImportError:
        return errors
    diag_schema = json.loads((ROOT / "spec" / "diagnostics.schema.json").read_text())
    verify_schema = json.loads((ROOT / "spec" / "verify.schema.json").read_text())
    registry = Registry().with_resource(
        "https://cerulean.dev/schemas/diagnostics-v1.json",
        Resource.from_contents(diag_schema, default_specification=DRAFT202012),
    )
    validator = jsonschema.Draft202012Validator(verify_schema, registry=registry)
    for error in validator.iter_errors(doc):
        errors.append(error.message)
    return errors


class Parity:
    def __init__(self, self_bin: Path, oracle_cmd: list[str], verbose: bool):
        self.self_bin = self_bin
        self.oracle_cmd = oracle_cmd
        self.verbose = verbose
        WORK.mkdir(parents=True, exist_ok=True)

    def self_run(self, args: list[str], timeout: int = 600):
        return run([str(self.self_bin), *args], timeout=timeout)

    def oracle(self, args: list[str], timeout: int = 600):
        return run([*self.oracle_cmd, *args], timeout=timeout)

    def work_path(self, case: str, suffix: str) -> str:
        return rel(WORK / f"{case}{suffix}")

    def compare_check(self, case: dict, json_mode: bool) -> list[str]:
        args = ["check"]
        if json_mode:
            args.append("--json")
        args.append(case["file"])
        mine = self.self_run(args)
        theirs = self.oracle(args)
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        if json_mode:
            try:
                mine_doc = json.loads(mine.stdout)
                theirs_doc = json.loads(theirs.stdout)
            except json.JSONDecodeError as exc:
                return problems + [f"invalid JSON: {exc}"]
            if mine_doc.get("ok") != theirs_doc.get("ok"):
                problems.append(f"ok {mine_doc.get('ok')} != {theirs_doc.get('ok')}")
            mine_diags = diag_projection(mine_doc)
            theirs_diags = diag_projection(theirs_doc)
            if mine_diags != theirs_diags:
                problems.append(f"diagnostics {mine_diags} != {theirs_diags}")
            problems.extend(f"self schema: {e}" for e in validate_diagnostics(mine_doc))
            problems.extend(f"oracle schema: {e}" for e in validate_diagnostics(theirs_doc))
        else:
            mine_codes = codes(mine.stdout + mine.stderr)
            theirs_codes = codes(theirs.stdout + theirs.stderr)
            if mine_codes != theirs_codes:
                problems.append(f"codes {mine_codes} != {theirs_codes}")
        return problems

    def compare_fmt_check(self, case: dict) -> list[str]:
        args = ["fmt", "--check", case["file"]]
        mine = self.self_run(args)
        theirs = self.oracle(args)
        if mine.returncode != theirs.returncode:
            return [f"exit {mine.returncode} != {theirs.returncode}"]
        return []

    def compare_fmt_bytes(self, case: dict) -> list[str]:
        source = (ROOT / case["file"]).read_bytes()
        folder = WORK / "fmt" / case["name"]
        folder.mkdir(parents=True, exist_ok=True)
        mine_path = folder / "self.ceru"
        theirs_path = folder / "oracle.ceru"
        mine_path.write_bytes(source)
        theirs_path.write_bytes(source)
        mine = self.self_run(["fmt", rel(mine_path)])
        theirs = self.oracle(["fmt", rel(theirs_path)])
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        if mine_path.read_bytes() != theirs_path.read_bytes():
            problems.append("formatted bytes differ")
        return problems

    def compare_run(self, case: dict) -> list[str]:
        mine_out = self.work_path(case["name"], "-self")
        mine_args = ["run", case["file"], "--backend", "c"]
        if case.get("link_c"):
            mine_args.append("--link-c")
        mine_args.extend(["--out", mine_out])
        mine = self.self_run(mine_args)
        theirs = self.oracle(["run", case["file"], "--backend", "c"])
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        if mine.stdout != theirs.stdout:
            problems.append(f"stdout {mine.stdout!r} != {theirs.stdout!r}")
        return problems

    def compare_test(self, case: dict) -> list[str]:
        mine_out = self.work_path(case["name"], "-self")
        mine = self.self_run(["test", case["file"], "--out", mine_out])
        theirs = self.oracle(["test", case["file"]])
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        mine_text = SEED_RE.sub("", mine.stdout)
        theirs_text = SEED_RE.sub("", theirs.stdout)
        if mine_text != theirs_text:
            problems.append(f"test output {mine_text!r} != {theirs_text!r}")
        return problems

    def compare_verify(self, case: dict) -> list[str]:
        args = ["verify", "--json"]
        if "seed" in case:
            args.extend(["--seed", str(case["seed"])])
        args.extend(case["paths"])
        mine = self.self_run(args, timeout=900)
        theirs = self.oracle(args, timeout=900)
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        try:
            mine_doc = json.loads(mine.stdout)
            theirs_doc = json.loads(theirs.stdout)
        except json.JSONDecodeError as exc:
            return problems + [f"invalid JSON: {exc}"]
        if mine_doc != theirs_doc:
            problems.append("verify document differs")
        problems.extend(f"self schema: {e}" for e in validate_verify(mine_doc))
        problems.extend(f"oracle schema: {e}" for e in validate_verify(theirs_doc))
        return problems


    def compare_patch_apply(self, case: dict) -> list[str]:
        base = WORK / "patch-apply" / case["name"]
        results = {}
        for side in ("self", "oracle"):
            folder = base / side
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            source = ROOT / case["file"]
            target = folder / source.name
            target.write_bytes(source.read_bytes())
            args = ["patch", "--json", "--apply"]
            certificate = folder / "cert.json"
            if case.get("certificate"):
                args.extend(["--certificate", rel(certificate)])
            args.extend(["--patch", case["patch"], rel(target)])
            proc = self.self_run(args) if side == "self" else self.oracle(args)
            results[side] = (proc, target, certificate)
        problems = []
        mine, mine_file, mine_cert = results["self"]
        theirs, theirs_file, theirs_cert = results["oracle"]
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        if mine.stdout != theirs.stdout:
            problems.append("patch apply stdout differs")
        if mine_file.read_bytes() != theirs_file.read_bytes():
            problems.append("patched file bytes differ")
        if case.get("certificate"):
            if mine_cert.read_bytes() != theirs_cert.read_bytes():
                problems.append("certificate bytes differ")
        return problems

    def compare_cli(self, case: dict) -> list[str]:
        mine = self.self_run(list(case["args"]))
        theirs = self.oracle(list(case["args"]))
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"exit {mine.returncode} != {theirs.returncode}")
        if mine.stdout != theirs.stdout:
            problems.append(f"stdout {mine.stdout!r} != {theirs.stdout!r}")
        return problems

    def compare_build(self, case: dict) -> list[str]:
        mine_bin = self.work_path(case["name"], "-self")
        theirs_bin = self.work_path(case["name"], "-oracle")
        mine = self.self_run(
            ["build", case["file"], "--backend", "c", "--out", mine_bin]
        )
        theirs = self.oracle(
            ["build", case["file"], "--backend", "c", "--out", theirs_bin]
        )
        problems = []
        if mine.returncode != theirs.returncode:
            problems.append(f"build exit {mine.returncode} != {theirs.returncode}")
        if mine.returncode == 0 and theirs.returncode == 0:
            mine_prog = run([str(ROOT / mine_bin)])
            theirs_prog = run([str(ROOT / theirs_bin)])
            if mine_prog.stdout != theirs_prog.stdout:
                problems.append(
                    f"program stdout {mine_prog.stdout!r} != {theirs_prog.stdout!r}"
                )
            if mine_prog.returncode != theirs_prog.returncode:
                problems.append(
                    f"program exit {mine_prog.returncode} != {theirs_prog.returncode}"
                )
        return problems

    def compare(self, case: dict) -> list[str]:
        kind = case["kind"]
        if kind == "check":
            return self.compare_check(case, json_mode=False)
        if kind == "check_json":
            return self.compare_check(case, json_mode=True)
        if kind == "fmt_check":
            return self.compare_fmt_check(case)
        if kind == "fmt_bytes":
            return self.compare_fmt_bytes(case)
        if kind == "run":
            return self.compare_run(case)
        if kind == "test":
            return self.compare_test(case)
        if kind == "verify":
            return self.compare_verify(case)
        if kind == "cli":
            return self.compare_cli(case)
        if kind == "patch_apply":
            return self.compare_patch_apply(case)
        if kind == "build":
            return self.compare_build(case)
        return [f"unknown kind {kind}"]


def oracle_command(override: str | None) -> list[str]:
    if override:
        target = (ROOT / override).resolve()
        if target.is_dir():
            directory = target
        else:
            return override.split()
    elif (ROOT / "legacy" / "compiler" / "ceru" / "cli.py").exists():
        directory = ROOT / "legacy" / "compiler"
    else:
        directory = ROOT / "compiler"
    return [sys.executable, "-c", ORACLE_MAIN.format(path=str(directory))]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self", default=str(ROOT / "build" / "selfhost" / "ceru-self"))
    parser.add_argument("--oracle", default=None, help="legacy launcher or compiler directory")
    parser.add_argument("--corpus", default=str(ROOT / "tests" / "parity" / "corpus.json"))
    parser.add_argument("--strict", action="store_true", default=True)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    self_bin = Path(args.self)
    if not self_bin.is_file():
        print(f"parity: self-hosted binary missing: {self_bin}", file=sys.stderr)
        return 2
    corpus = json.loads(Path(args.corpus).read_text())
    parity = Parity(self_bin, oracle_command(args.oracle), args.verbose)
    shutil.rmtree(WORK, ignore_errors=True)
    parity.self_run(["--version"])
    failures = 0
    for case in corpus["cases"]:
        start = time.monotonic()
        problems = parity.compare(case)
        elapsed = time.monotonic() - start
        if problems:
            failures += 1
            print(f"FAIL {case['name']} ({elapsed:.2f}s)")
            for problem in problems:
                print(f"  {problem}")
        else:
            print(f"PASS {case['name']} ({elapsed:.2f}s)")
    total = len(corpus["cases"])
    print(f"parity: {total - failures}/{total} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
