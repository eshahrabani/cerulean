#!/usr/bin/env python3
"""M3 C-free gate: threads, process execution, and loopback sockets.

Builds `examples/concurrency.ceru` and the M3 fixtures with poisoned
C/assembler/linker tools, runs them, and checks HTTP loopback over the
Cerulean-owned socket runtime.

Usage: python3 tests/cfree/run_m3_gate.py [compiler]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
WORK = ROOT / "build" / "cfree" / "m3"
POISON = ROOT / "build" / "cfree" / "poison"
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


def build(compiler: Path, source: str, name: str, env: dict[str, str]) -> Path:
    binary = WORK / name
    c_source = WORK / f"{name}.c"
    for path in (binary, c_source):
        if path.exists():
            path.unlink()
    proc = run([str(compiler), "build", source, "--out", str(binary.relative_to(ROOT)), "--backend", "machine"], env)
    output = (proc.stdout + proc.stderr).decode(errors="replace")
    if proc.returncode != 0:
        fail(f"{name}: build failed:\n{output}")
    if c_source.exists():
        fail(f"{name}: emitted a C source file")
    check_static(binary, env)
    return binary


def expect(binary: Path, expected: bytes, argv: list[str], env: dict[str, str], timeout: int = 30) -> None:
    proc = run([str(binary), *argv], env, timeout=timeout)
    if proc.returncode != 0:
        fail(f"{binary.name}: exit {proc.returncode}\n{proc.stdout!r}\n{proc.stderr!r}")
    if proc.stdout != expected:
        fail(f"{binary.name}: stdout {proc.stdout!r} != {expected!r}")


def main() -> None:
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_COMPILER
    if not compiler.is_file():
        fail(f"compiler not found: {compiler}")
    poison_tools()
    WORK.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = f"{POISON}:{env.get('PATH', '')}"

    concurrency = build(compiler, "examples/concurrency.ceru", "concurrency", env)
    expect(concurrency, b"10\n", [], env, timeout=60)

    args = build(compiler, "tests/cfree/fixtures/args.ceru", "args", env)
    expect(args, b"alpha\ntrue\n2\n", ["alpha", "beta"], env)

    proc_bin = build(compiler, "tests/cfree/fixtures/proc.ceru", "proc", env)
    expect(proc_bin, b"0\nhello world\n\n", [], env)

    server = build(compiler, "tests/cfree/fixtures/server.ceru", "server", env)
    client = build(compiler, "tests/cfree/fixtures/client.ceru", "client", env)
    server_proc = subprocess.Popen(
        [str(server)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        time.sleep(0.5)
        client_proc = run([str(client)], env, timeout=20)
        expected = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Length: 2\r\n"
            b"Connection: close\r\n"
            b"\r\n"
            b"hi\n"
        )
        if client_proc.returncode != 0:
            fail(f"client: exit {client_proc.returncode}\n{client_proc.stdout!r}\n{client_proc.stderr!r}")
        if client_proc.stdout != expected:
            fail(f"client: stdout {client_proc.stdout!r} != {expected!r}")
        try:
            server_stdout, server_stderr = server_proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            fail("server: timed out")
        if server_proc.returncode != 0:
            fail(f"server: exit {server_proc.returncode}\n{server_stdout!r}\n{server_stderr!r}")
        if b"GET / HTTP/1.1" not in server_stdout:
            fail(f"server: request not observed: {server_stdout!r}")
    finally:
        if server_proc.poll() is None:
            server_proc.kill()
            server_proc.wait()

    print("m3 gate: threads, process execution, and HTTP loopback are C-free")


if __name__ == "__main__":
    main()
