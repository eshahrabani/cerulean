#!/usr/bin/env python3
"""Benchmark the self-hosted Cerulean compiler.

The measured compiler is a native `ceru-self` binary built from
`bootstrap/src/main.ceru`.  The runner executes real check, emit, build, test,
fixpoint, and runtime-kernel workloads; it never substitutes mocks.  It is
descriptive infrastructure for compiler work, not the runtime-dominance
contract in `spec/13-evaluation.md`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "compiler-bench"
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
IO_PATH = ROOT / "build" / "native" / "io.txt"

DOMAINS = {
    "integer": 999999000045,
    "float": 1498499500,
    "memory": 43823326472,
    "sort": 942903744,
    "text": 752565202,
    "map": 49995000,
    "concurrency": 19199034,
    "io": 805670409,
}

TIME_RE = re.compile(r"Maximum resident set size \(kbytes\): (\d+)")


def command_display(argv: list[str]) -> str:
    import shlex

    return shlex.join(argv)


def rel(path: Path) -> str:
    return str(Path(path).resolve().relative_to(ROOT))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def io_fixture() -> None:
    IO_PATH.parent.mkdir(parents=True, exist_ok=True)
    pattern = bytes(((i * 31 + 7) % 95) + 32 for i in range(1024))
    IO_PATH.write_bytes((pattern * 64)[:65536])


def run_timed(argv: list[str], *, timeout: int = 600) -> tuple[int, float, int | None, str]:
    start = time.perf_counter()
    time_bin = shutil.which("time")
    wrapper = [time_bin, "-v"] if time_bin else []
    proc = subprocess.run(
        [*wrapper, *argv],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    elapsed = (time.perf_counter() - start) * 1000.0
    peak = None
    if time_bin:
        match = TIME_RE.search(proc.stderr)
        if match:
            peak = int(match.group(1))
    detail = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, elapsed, peak, detail


def compiler_binary(path: Path) -> Path:
    if path.is_file():
        return path
    raise SystemExit(
        f"missing self-hosted compiler `{path}`; build it with:\n"
        "  ./ceru build bootstrap/src/main.ceru --backend c --out build/bootstrap/ceru-self0\n"
        "  cp build/bootstrap/ceru-self0 build/compiler-bench/ceru-self"
    )


def make_domains(compiler: Path, samples: int, quick: bool) -> list[dict]:
    BUILD.mkdir(parents=True, exist_ok=True)
    work = BUILD / "work"
    work.mkdir(parents=True, exist_ok=True)
    io_fixture()
    domains: list[dict] = []

    def measure(name: str, kind: str, argv: list[str], *, output: Path | None = None,
                repeated: int = samples, timeout: int = 600, validate=None) -> dict:
        times: list[float] = []
        peak: int | None = None
        ok = True
        detail = ""
        for _ in range(repeated):
            code, elapsed, rss, text = run_timed(argv, timeout=timeout)
            times.append(elapsed)
            if rss is not None:
                peak = rss if peak is None else max(peak, rss)
            if code != 0:
                ok = False
                detail = text.strip()[-4000:]
                break
        if ok and validate is not None:
            try:
                validate()
            except Exception as exc:  # noqa: BLE001 - report, never fabricate success
                ok = False
                detail = f"validation failed: {exc}"
        size = output.stat().st_size if output is not None and output.exists() else None
        domain = {
            "name": name,
            "kind": kind,
            "samples_ms": [round(value, 3) for value in times],
            "median_ms": round(statistics.median(times), 3) if times else 0.0,
            "min_ms": round(min(times), 3) if times else 0.0,
            "max_ms": round(max(times), 3) if times else 0.0,
            "peak_rss_kib": peak,
            "output_bytes": size,
            "ok": ok,
            "detail": detail,
        }
        domains.append(domain)
        status = "ok" if ok else "FAIL"
        print(f"{name:24} {status:4} median={domain['median_ms']:9.2f} ms"
              f" rss={peak if peak is not None else '?'} KiB", flush=True)
        if not ok:
            raise SystemExit(f"{name} failed:\n{detail}")
        return domain

    measure("check-self", "check", [str(compiler), "check", "bootstrap/src/main.ceru"])
    self_c = work / "self.c"
    emit_cmd = [str(compiler), "emit", "bootstrap/src/main.ceru", "--out", rel(self_c)]
    emit_domain = measure("emit-self", "emit", emit_cmd, output=self_c)

    # C emission must be deterministic across repeated runs.
    baseline_hash = sha256(self_c)
    code, _, _, text = run_timed(emit_cmd, timeout=600)
    if code != 0 or sha256(self_c) != baseline_hash:
        emit_domain["ok"] = False
        emit_domain["detail"] = "emitted C differs between runs" if code == 0 else text[-4000:]
        raise SystemExit(f"emit-self determinism failed:\n{emit_domain['detail']}")

    measure("check-examples", "check", [str(compiler), "check", "examples"])
    kernel_src = ROOT / "benchmark/native/kernels/systems.ceru"
    kernel_exe = BUILD / "kernel"
    measure("build-kernel", "build", [str(compiler), "build", rel(kernel_src), "--out", rel(kernel_exe)], output=kernel_exe)

    def validate_runtime() -> None:
        for name, expected in DOMAINS.items():
            proc = subprocess.run([str(kernel_exe), name], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
            if proc.returncode != 0:
                raise AssertionError(f"{name} exited {proc.returncode}: {proc.stderr}")
            match = re.search(r"^RESULT (-?\d+) (\d+)$", proc.stdout, re.MULTILINE)
            if not match:
                raise AssertionError(f"{name} did not print RESULT: {proc.stdout}")
            actual = int(match.group(1))
            if actual != expected:
                raise AssertionError(f"{name} checksum {actual} != {expected}")

    runtime_times: list[float] = []
    for name in DOMAINS:
        start = time.perf_counter()
        proc = subprocess.run([str(kernel_exe), name], cwd=str(ROOT), capture_output=True, text=True, timeout=180)
        elapsed = (time.perf_counter() - start) * 1000.0
        if proc.returncode != 0:
            raise SystemExit(f"runtime {name} exited {proc.returncode}: {proc.stderr}")
        match = re.search(r"^RESULT (-?\d+) (\d+)$", proc.stdout, re.MULTILINE)
        if not match or int(match.group(1)) != DOMAINS[name]:
            raise SystemExit(f"runtime {name} checksum mismatch: {proc.stdout!r}")
        runtime_times.append(elapsed)
    domains.append({
        "name": "runtime-kernels",
        "kind": "runtime",
        "samples_ms": [round(value, 3) for value in runtime_times],
        "median_ms": round(statistics.median(runtime_times), 3),
        "min_ms": round(min(runtime_times), 3),
        "max_ms": round(max(runtime_times), 3),
        "peak_rss_kib": None,
        "output_bytes": None,
        "ok": True,
        "detail": "external wall time for the nine validated runtime domains",
    })
    print(f"{'runtime-kernels':24} ok   median={domains[-1]['median_ms']:9.2f} ms", flush=True)

    if not quick:
        gui = BUILD / "gui-studio"
        measure("build-gui", "build", [str(compiler), "build", "examples/gui_studio", "--out", rel(gui)], output=gui, timeout=900)
        vlc = BUILD / "vlc"
        measure("build-vlc", "build", [str(compiler), "build", "examples/vlc_cerulean", "--out", rel(vlc)], output=vlc, timeout=900)

    contracts = BUILD / "contracts-test"
    measure("test-contracts", "test",
            [str(compiler), "test", "examples/contracts.ceru", "--out", rel(contracts)],
            output=contracts)

    # Self-host fixpoint: stage 1 builds the compiler and stage 2 must emit
    # byte-identical C.  This is the correctness anchor for the benchmark.
    stage1 = BUILD / "stage1"
    stage2 = BUILD / "stage2"
    def fixpoint() -> None:
        code, _, _, detail = run_timed([str(compiler), "build", "bootstrap/src/main.ceru", "--out", rel(stage1)], timeout=900)
        if code != 0:
            raise AssertionError(detail)
        code, _, _, detail = run_timed([str(stage1), "build", "bootstrap/src/main.ceru", "--out", rel(stage2)], timeout=900)
        if code != 0:
            raise AssertionError(detail)
        if Path(str(stage1) + ".c").read_bytes() != Path(str(stage2) + ".c").read_bytes():
            raise AssertionError("stage1.c != stage2.c")
    start = time.perf_counter()
    fixpoint()
    elapsed = (time.perf_counter() - start) * 1000.0
    domains.append({
        "name": "self-fixpoint",
        "kind": "fixpoint",
        "samples_ms": [round(elapsed, 3)],
        "median_ms": round(elapsed, 3),
        "min_ms": round(elapsed, 3),
        "max_ms": round(elapsed, 3),
        "peak_rss_kib": None,
        "output_bytes": Path(str(stage1) + ".c").stat().st_size if Path(str(stage1) + ".c").exists() else None,
        "ok": True,
        "detail": "stage 1 and stage 2 generated C compared byte-for-byte",
    })
    print(f"{'self-fixpoint':24} ok   median={elapsed:9.2f} ms", flush=True)
    return domains


def environment(compiler: Path) -> dict:
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    try:
        version = subprocess.run([str(compiler), "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        version = ""
    git = None
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True, timeout=10)
        if proc.returncode == 0:
            git = proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "host": platform.node(),
        "os": platform.platform(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "git": git,
        "compiler_version": version,
        "compiler_flags": "-std=gnu11 -O2 -fno-ident (generated C), cc through Proc",
    }


def markdown(report: dict) -> str:
    lines = [
        "# Self-hosted compiler benchmarks",
        "",
        "These measurements exercise the compiler written in Cerulean. They are descriptive,",
        "not the runtime-dominance contract in `spec/13-evaluation.md`.",
        "",
        f"- Compiler: `{report['compiler']['path']}` ({report['compiler']['version']})",
        f"- SHA-256: `{report['compiler']['sha256']}`",
        f"- Git: `{report['environment'].get('git')}`",
        f"- Samples per repeated domain: {report['samples']}",
        f"- CPU: {report['environment'].get('cpu')}",
        f"- OS: {report['environment'].get('os')}",
        "",
        "| Domain | Kind | Median ms | Min ms | Max ms | Peak RSS KiB | Output bytes | Status |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for domain in report["domains"]:
        lines.append(
            f"| {domain['name']} | {domain['kind']} | {domain['median_ms']:.2f} | "
            f"{domain['min_ms']:.2f} | {domain['max_ms']:.2f} | "
            f"{domain.get('peak_rss_kib') if domain.get('peak_rss_kib') is not None else ''} | "
            f"{domain.get('output_bytes') if domain.get('output_bytes') is not None else ''} | "
            f"{'ok' if domain['ok'] else 'FAIL'} |"
        )
    lines += [
        "",
        "`emit-self` hashes the generated C and fails if repeated runs differ. `self-fixpoint`",
        "builds stage 1 with the measured compiler, builds stage 2 with stage 1, and compares",
        "`stage1.c` with `stage2.c` byte-for-byte. `runtime-kernels` validates every checksum",
        "before reporting external wall time.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default=os.environ.get("CERULEAN_CERU", str(DEFAULT_COMPILER)))
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--quick", action="store_true", help="one sample and skip GUI/VLC builds")
    parser.add_argument("--output", default=str(BENCH / "results" / "latest.json"))
    parser.add_argument("--markdown", default=str(BENCH / "results" / "latest.md"))
    parser.add_argument("--validate-only", action="store_true", help="run checks with one sample, write no report")
    args = parser.parse_args()
    samples = 1 if args.quick or args.validate_only else max(1, args.samples)
    compiler = compiler_binary(Path(args.compiler))
    env = environment(compiler)
    print(f"compiler: {compiler}")
    domains = make_domains(compiler, samples, args.quick or args.validate_only)
    report = {
        "schema": "cerulean.compiler-benchmark.v1",
        "ok": all(domain["ok"] for domain in domains),
        "compiler": {"path": str(compiler), "version": env["compiler_version"], "sha256": sha256(compiler)},
        "environment": env,
        "domains": domains,
        "samples": samples,
        "quick": bool(args.quick or args.validate_only),
    }
    if args.validate_only:
        print("validation: ok")
        return 0 if report["ok"] else 1
    output = Path(args.output)
    markdown_path = Path(args.markdown)
    output.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(markdown(report) + "\n", encoding="utf-8")
    print(f"wrote {output}")
    print(f"wrote {markdown_path}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
