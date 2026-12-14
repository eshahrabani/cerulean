#!/usr/bin/env python3
"""M4 C-free gate: Cerulean's ELF loader calls a mapped shared object.

The shared object is assembled byte-for-byte by `elf_fixture.py`; no C
compiler, assembler, or linker is available to the build or the loader.

Usage: python3 tests/cfree/run_m4_gate.py [compiler]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
WORK = ROOT / "build" / "cfree" / "m4"
POISON = ROOT / "build" / "cfree" / "poison"
POISONED = ("cc", "gcc", "clang", "as", "ld", "opt", "llc")

sys.path.insert(0, str(ROOT / "tests" / "cfree"))
from elf_fixture import build_demo_shared_object  # noqa: E402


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


def run(args: list[str], env: dict[str, str], cwd: Path = ROOT, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def check_static(binary: Path, env: dict[str, str]) -> None:
    info = run([tool("file"), str(binary)], env).stdout.decode(errors="replace")
    if "statically linked" not in info:
        fail(f"{binary.name}: not statically linked: {info.strip()}")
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

    build_demo_shared_object(WORK / "libceru_demo.so")

    binary = WORK / "ffi-demo"
    c_source = WORK / "ffi-demo.c"
    for path in (binary, c_source):
        if path.exists():
            path.unlink()
    built = run(
        [str(compiler), "build", "tests/cfree/fixtures/ffi_demo.ceru", "--out",
         str(binary.relative_to(ROOT)), "--backend", "machine"],
        env,
    )
    output = (built.stdout + built.stderr).decode(errors="replace")
    if built.returncode != 0:
        fail(f"loader fixture: build failed:\n{output}")
    if c_source.exists():
        fail("loader fixture: emitted a C source file")
    check_static(binary, env)

    executed = run([str(binary)], env, cwd=WORK)
    if executed.returncode != 0:
        fail(f"loader fixture: exit {executed.returncode}\n{executed.stdout!r}\n{executed.stderr!r}")
    if executed.stdout != b"42\n124\n42\n":
        fail(f"loader fixture: stdout {executed.stdout!r} != b'42\\n123\\n'")

    build_demo_shared_object(WORK / "libceru_gnu.so", gnu=True)
    gnu_binary = WORK / "ffi-gnu"
    gnu_source = WORK / "ffi-gnu.c"
    for path in (gnu_binary, gnu_source):
        if path.exists():
            path.unlink()
    built = run(
        [str(compiler), "build", "tests/cfree/fixtures/ffi_gnu.ceru", "--out",
         str(gnu_binary.relative_to(ROOT)), "--backend", "machine"],
        env,
    )
    output = (built.stdout + built.stderr).decode(errors="replace")
    if built.returncode != 0:
        fail(f"GNU-hash fixture: build failed:\n{output}")
    if gnu_source.exists():
        fail("GNU-hash fixture: emitted a C source file")
    check_static(gnu_binary, env)
    executed = run([str(gnu_binary)], env, cwd=WORK)
    if executed.returncode != 0 or executed.stdout != b"42\n124\n":
        fail(f"GNU-hash fixture: exit {executed.returncode}, stdout {executed.stdout!r}")

    from elf_fixture import build_dependency_objects
    build_dependency_objects(WORK / "libceru_dep.so", WORK / "libceru_main.so")
    dep_binary = WORK / "ffi-dep"
    dep_source = WORK / "ffi-dep.c"
    for path in (dep_binary, dep_source):
        if path.exists():
            path.unlink()
    built = run(
        [str(compiler), "build", "tests/cfree/fixtures/ffi_dep.ceru", "--out",
         str(dep_binary.relative_to(ROOT)), "--backend", "machine"],
        env,
    )
    output = (built.stdout + built.stderr).decode(errors="replace")
    if built.returncode != 0:
        fail(f"DT_NEEDED fixture: build failed:\n{output}")
    if dep_source.exists():
        fail("DT_NEEDED fixture: emitted a C source file")
    check_static(dep_binary, env)
    executed = run([str(dep_binary)], env, cwd=WORK)
    if executed.returncode != 0 or executed.stdout != b"88\n":
        fail(f"DT_NEEDED fixture: exit {executed.returncode}, stdout {executed.stdout!r}")

    multi_binary = WORK / "multi"
    multi_source = WORK / "multi.c"
    for path in (multi_binary, multi_source):
        if path.exists():
            path.unlink()
    built = run(
        [str(compiler), "build", "tests/cfree/fixtures/multi", "--out",
         str(multi_binary.relative_to(ROOT)), "--backend", "machine"],
        env,
    )
    output = (built.stdout + built.stderr).decode(errors="replace")
    if built.returncode != 0:
        fail(f"multi-module: build failed:\n{output}")
    if multi_source.exists():
        fail("multi-module: emitted a C source file")
    check_static(multi_binary, env)
    executed = run([str(multi_binary)], env, cwd=WORK)
    if executed.returncode != 0 or executed.stdout != b"42\n":
        fail(f"multi-module: exit {executed.returncode}, stdout {executed.stdout!r}")

    libc = Path("/usr/lib/x86_64-linux-gnu/libc.so.6")
    if libc.exists():
        pid_binary = WORK / "libc-getpid"
        pid_source = WORK / "libc-getpid.c"
        for path in (pid_binary, pid_source):
            if path.exists():
                path.unlink()
        built = run(
            [str(compiler), "build", "tests/cfree/fixtures/libc_getpid.ceru", "--out",
             str(pid_binary.relative_to(ROOT)), "--backend", "machine"],
            env,
        )
        output = (built.stdout + built.stderr).decode(errors="replace")
        if built.returncode != 0:
            fail(f"libc getpid: build failed:\n{output}")
        if pid_source.exists():
            fail("libc getpid: emitted a C source file")
        check_static(pid_binary, env)
        executed = run([str(pid_binary)], env, cwd=WORK)
        if executed.returncode != 0 or executed.stdout != b"pid-ok\n":
            fail(f"libc getpid: exit {executed.returncode}, stdout {executed.stdout!r}")

    print("m4 gate: the Cerulean ELF loader mapped shared objects and called them")


if __name__ == "__main__":
    main()
