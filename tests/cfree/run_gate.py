#!/usr/bin/env python3
"""C-free native gate for the machine-code backend.

Builds ``examples/hello.ceru`` with a PATH whose C/assembler/linker tools are
poisoned, then checks that the result is a static ELF produced without any C
source or external code-generation tool.

Usage: python3 tests/cfree/run_gate.py [compiler]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
WORK = ROOT / "build" / "cfree"
POISON = WORK / "poison"
HELLO = ROOT / "examples" / "hello.ceru"
EXPECTED = b"hello, cerulean\n"
POISONED = ("cc", "gcc", "clang", "as", "ld", "opt", "llc")


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def poison_tools() -> None:
    POISON.mkdir(parents=True, exist_ok=True)
    for name in POISONED:
        path = POISON / name
        path.write_text(
            "#!/bin/sh\n"
            f"echo 'cfree gate: {name} is unavailable' >&2\n"
            "exit 127\n"
        )
        path.chmod(0o755)


def tool(name: str) -> str:
    resolved = shutil.which(name)
    if resolved is None:
        fail(f"required inspection tool `{name}` is not installed")
    return resolved


def run(args: list[str], env: dict[str, str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def main() -> None:
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_COMPILER
    if not compiler.is_file():
        fail(f"compiler not found: {compiler}")
    poison_tools()
    WORK.mkdir(parents=True, exist_ok=True)
    binary = WORK / "hello"
    binary_arg = binary.relative_to(ROOT)
    c_source = WORK / "hello.c"
    for path in (binary, c_source):
        if path.exists():
            path.unlink()

    env = dict(os.environ)
    env["PATH"] = f"{POISON}:{env.get('PATH', '')}"
    build = run([str(compiler), "build", str(HELLO.relative_to(ROOT)), "--out", str(binary_arg)], env)
    output = build.stdout + build.stderr
    if build.returncode != 0:
        fail(f"build failed with {build.returncode}:\n{output.decode(errors='replace')}")
    if "(machine)" not in output.decode(errors="replace"):
        fail(f"build did not use the machine backend:\n{output.decode(errors='replace')}")
    if not binary.is_file():
        fail("compiler reported success but produced no executable")
    if c_source.exists():
        fail("compiler emitted a C source file")

    executed = run([str(binary)], env)
    if executed.returncode != 0:
        fail(f"hello exited {executed.returncode}: {executed.stderr!r}")
    if executed.stdout != EXPECTED:
        fail(f"hello stdout {executed.stdout!r} != {EXPECTED!r}")

    file_info = run([tool("file"), str(binary)], env).stdout.decode(errors="replace")
    if "statically linked" not in file_info:
        fail(f"not statically linked: {file_info.strip()}")
    dynamic = run([tool("readelf"), "-d", str(binary)], env)
    if b"NEEDED" in dynamic.stdout:
        fail("ELF has a dynamic NEEDED entry")
    if dynamic.returncode != 0 and b"There is no dynamic section" not in dynamic.stdout + dynamic.stderr:
        fail(f"readelf -d failed unexpectedly: {dynamic.stderr!r}")
    symbols = run([tool("nm"), "-u", str(binary)], env)
    undefined = [
        line
        for line in (symbols.stdout + symbols.stderr).decode(errors="replace").splitlines()
        if " U " in line or "undefined" in line.lower()
    ]
    if undefined:
        fail(f"undefined symbols: {undefined}")

    print("cfree gate: hello is a C-free static ELF and runs with poisoned toolchain")


if __name__ == "__main__":
    main()
