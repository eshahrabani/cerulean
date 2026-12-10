#!/usr/bin/env python3
"""M2 C-free gate: runnable Cerulean-only examples and contract tests.

Builds every Cerulean-only example with poisoned C/assembler/linker tools,
executes it, and checks the contract test harness. Kinds that deliberately
embed foreign C/C++/Rust/asm or invoke external-language binaries are outside
this gate.

Usage: python3 tests/cfree/run_m2_gate.py [compiler]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
WORK = ROOT / "build" / "cfree" / "m2"
POISON = ROOT / "build" / "cfree" / "poison"
POISONED = ("cc", "gcc", "clang", "as", "ld", "opt", "llc")

CASES = {
    "hello": (b"hello, cerulean\n", 0),
    "proofs": (b"4\n", 0),
    "types": (b"1 0.5 types true\n", 0),
    "overview": (b"balance=70\n", 0),
    "ownership": (b"1 6\n", 0),
}
FIXTURES = {
    "map": (b"5\ntrue\n5\ntrue\n4\n4\n3\n", 0),
    "float": (b"0.5\n1.75\n0.1\n0.5 1.75 0.1\n-0.5\n2.0\n2.5\n2.5\n", 0),
}

CAPABILITIES_CONTENT = "capability-ok\n"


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


def run(args: list[str], env: dict[str, str], cwd: Path = ROOT, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def check_static(binary: Path, env: dict[str, str]) -> None:
    file_info = run([tool("file"), str(binary)], env).stdout.decode(errors="replace")
    if "statically linked" not in file_info:
        fail(f"{binary.name}: not statically linked: {file_info.strip()}")
    dynamic = run([tool("readelf"), "-d", str(binary)], env)
    if b"NEEDED" in dynamic.stdout:
        fail(f"{binary.name}: dynamic NEEDED entry")
    symbols = run([tool("nm"), "-u", str(binary)], env)
    undefined = [
        line
        for line in (symbols.stdout + symbols.stderr).decode(errors="replace").splitlines()
        if " U " in line or "undefined" in line.lower()
    ]
    if undefined:
        fail(f"{binary.name}: undefined symbols: {undefined}")


def main() -> None:
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_COMPILER
    if not compiler.is_file():
        fail(f"compiler not found: {compiler}")
    poison_tools()
    WORK.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = f"{POISON}:{env.get('PATH', '')}"

    for name, (expected, expected_status) in CASES.items():
        binary = WORK / name
        source = WORK / f"{name}.c"
        for path in (binary, source):
            if path.exists():
                path.unlink()
        build = run(
            [str(compiler), "build", str((ROOT / "examples" / f"{name}.ceru").relative_to(ROOT)), "--out", str(binary.relative_to(ROOT))],
            env,
        )
        output = (build.stdout + build.stderr).decode(errors="replace")
        if build.returncode != 0:
            fail(f"{name}: build failed with {build.returncode}:\n{output}")
        if "(machine)" not in output:
            fail(f"{name}: build did not use the machine backend:\n{output}")
        if source.exists():
            fail(f"{name}: emitted a C source file")
        check_static(binary, env)
        executed = run([str(binary)], env)
        if executed.returncode != expected_status:
            fail(f"{name}: exit {executed.returncode} != {expected_status}")
        if executed.stdout != expected:
            fail(f"{name}: stdout {executed.stdout!r} != {expected!r}")

    for name, (expected, expected_status) in FIXTURES.items():
        binary = WORK / name
        source = WORK / f"{name}.c"
        for path in (binary, source):
            if path.exists():
                path.unlink()
        source_file = Path("tests/cfree/fixtures") / f"{name}.ceru"
        build = run(
            [str(compiler), "build", str(source_file), "--out", str(binary.relative_to(ROOT)), "--backend", "machine"],
            env,
        )
        output = (build.stdout + build.stderr).decode(errors="replace")
        if build.returncode != 0:
            fail(f"{name}: build failed with {build.returncode}:\n{output}")
        if source.exists():
            fail(f"{name}: emitted a C source file")
        check_static(binary, env)
        executed = run([str(binary)], env)
        if executed.returncode != expected_status:
            fail(f"{name}: exit {executed.returncode} != {expected_status}")
        if executed.stdout != expected:
            fail(f"{name}: stdout {executed.stdout!r} != {expected!r}")

    # capabilities: missing config must fail, present config must print it.
    cap_bin = WORK / "capabilities"
    build = run(
        [str(compiler), "build", "examples/capabilities.ceru", "--out", str(cap_bin.relative_to(ROOT))],
        env,
    )
    if build.returncode != 0:
        fail(f"capabilities: build failed:\n{(build.stdout + build.stderr).decode(errors='replace')}")
    check_static(cap_bin, env)
    missing_dir = WORK / "cap-missing"
    missing_dir.mkdir(exist_ok=True)
    missing = run([str(cap_bin)], env, cwd=missing_dir)
    if missing.returncode != 1:
        fail(f"capabilities: missing config exit {missing.returncode} != 1")
    present_dir = WORK / "cap-present"
    (present_dir / "config").mkdir(parents=True, exist_ok=True)
    (present_dir / "config" / "app.toml").write_text(CAPABILITIES_CONTENT)
    present = run([str(cap_bin)], env, cwd=present_dir)
    if present.returncode != 0:
        fail(f"capabilities: present config exit {present.returncode} != 0")
    if present.stdout != (CAPABILITIES_CONTENT + "\n").encode():
        fail(f"capabilities: stdout {present.stdout!r}")

    # contracts: C-free test/property harness.
    contracts_out = WORK / "contracts"
    contracts_c = WORK / "contracts.c"
    for path in (contracts_out, contracts_c):
        if path.exists():
            path.unlink()
    tested = run(
        [str(compiler), "test", "examples/contracts.ceru", "--out", str(contracts_out.relative_to(ROOT))],
        env,
    )
    expected_tests = (
        b"passed: withdraw rejects overdraft\n"
        b"passed: withdraw never underflows\n"
        b"2 passed, 0 failed\n"
    )
    if tested.returncode != 0:
        fail(f"contracts: test failed with {tested.returncode}:\n{(tested.stdout + tested.stderr).decode(errors='replace')}")
    if tested.stdout != expected_tests:
        fail(f"contracts: stdout {tested.stdout!r} != {expected_tests!r}")
    if contracts_c.exists():
        fail("contracts: test harness emitted a C source file")
    check_static(contracts_out, env)

    # capabilities unit test: FakeFs path through the machine test harness.
    cap_test = WORK / "capabilities-test"
    cap_test_c = WORK / "capabilities-test.c"
    for path in (cap_test, cap_test_c):
        if path.exists():
            path.unlink()
    cap_tested = run(
        [str(compiler), "test", "examples/capabilities.ceru", "--out", str(cap_test.relative_to(ROOT))],
        env,
    )
    expected_cap = (
        b"passed: read_name is testable with a fake filesystem\n"
        b"1 passed, 0 failed\n"
    )
    if cap_tested.returncode != 0:
        fail(f"capabilities test failed:\n{(cap_tested.stdout + cap_tested.stderr).decode(errors='replace')}")
    if cap_tested.stdout != expected_cap:
        fail(f"capabilities test stdout {cap_tested.stdout!r}")
    if cap_test_c.exists():
        fail("capabilities test emitted a C source file")
    check_static(cap_test, env)

    print("m2 gate: all C-free examples, residuals, and contract tests passed")


if __name__ == "__main__":
    main()
