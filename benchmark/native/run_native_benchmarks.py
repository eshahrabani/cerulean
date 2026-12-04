#!/usr/bin/env python3
"""Run the Cerulean-native comprehensive benchmark suite.

Every measured program is implemented in Cerulean and compiled by the
self-hosted Cerulean compiler.  No C, C++, Rust, or other-language benchmark
source participates in this suite; the host C compiler is only the link step
used by the self-hosted C backend, exactly as for any self-hosted build.

The suite combines the ten core Computer Language Benchmarks Game tasks with
the systems workloads (startup, arithmetic, allocation, sorting, text, maps,
structured concurrency, and file I/O) and a small set of compiler workloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "native-bench"
DEFAULT_COMPILER = ROOT / "build" / "selfhost" / "ceru-self"
IO_PATH = BUILD / "io.txt"
RESULT_RE = re.compile(r"^RESULT (-?\d+) (\d+)$", re.MULTILINE)
RSS_RE = re.compile(r"Maximum resident set size \(kbytes\): (\d+)")
SCHEMA = "cerulean.native-benchmark.v1"
SUITE = "cerulean-native-comprehensive-v1"
CONFIDENCE = 0.95
BOOTSTRAP_ROUNDS = 5000

# Expected checksums are independently computed reference values, not values
# copied from the compiler output.  Each kernel prints RESULT <checksum> <ns>.
CLBG = {
    "binary_trees": {
        "category": "allocation/tree",
        "description": "build, traverse, and release 8 arena-backed binary trees",
        "workload": "depth 14, 8 rounds",
        "expected": 14272324,
        "source": "binary_trees.ceru",
    },
    "fannkuch_redux": {
        "category": "integer/permutation",
        "description": "pancake-flip checksum over all permutations",
        "workload": "N=8",
        "expected": 1616,
        "source": "fannkuch_redux.ceru",
    },
    "fasta": {
        "category": "text/random-generation",
        "description": "LCG DNA generation with weighted nucleotides",
        "workload": "500,000 bases",
        "expected": 558746800,
        "source": "fasta.ceru",
    },
    "k_nucleotide": {
        "category": "associative-map/text",
        "description": "all 2-mer and 4-mer counts over generated DNA",
        "workload": "100,000 bases",
        "expected": 599254204,
        "source": "k_nucleotide.ceru",
    },
    "mandelbrot": {
        "category": "floating-point",
        "description": "escape-time bitmap over the standard cardioid view",
        "workload": "400x400, 50 iterations",
        "expected": 222912727,
        "source": "mandelbrot.ceru",
    },
    "nbody": {
        "category": "floating-point",
        "description": "symplectic five-body solar-system integration",
        "workload": "100,000 steps",
        "expected": -169079859,
        "source": "nbody.ceru",
    },
    "pidigits": {
        "category": "big-integer",
        "description": "spigot expansion of pi using a fixed integer array",
        "workload": "500 decimal digits",
        "expected": 992944354,
        "source": "pidigits.ceru",
    },
    "regex_redux": {
        "category": "regex/text",
        "description": "nine alternation/character-class patterns plus substitution",
        "workload": "100,000-base DNA sequence",
        "expected": 118192453639518276,
        "source": "regex_redux.ceru",
    },
    "reverse_complement": {
        "category": "text/bytes",
        "description": "reverse complement of generated DNA",
        "workload": "500,000 bases",
        "expected": 258231837,
        "source": "reverse_complement.ceru",
    },
    "spectral_norm": {
        "category": "floating-point",
        "description": "power iteration on the implicit spectral-norm matrix",
        "workload": "N=100, 10 iterations",
        "expected": 1123044485,
        "source": "spectral_norm.ceru",
    },
}

SYSTEMS = {
    "startup": {
        "category": "process-startup",
        "description": "launch, construct capabilities, dispatch, and exit",
        "workload": "single dispatch",
        "expected": 0,
    },
    "integer": {
        "category": "integer",
        "description": "dependent 64-bit arithmetic and modulo",
        "workload": "2,000,000 iterations",
        "expected": 999999000045,
    },
    "float": {
        "category": "floating-point",
        "description": "dependent f64 arithmetic",
        "workload": "1,000,000 iterations",
        "expected": 1498499500,
    },
    "memory": {
        "category": "allocation",
        "description": "allocate, initialize, mutate, and sum i64 values",
        "workload": "100,000 elements",
        "expected": 43823326472,
    },
    "sort": {
        "category": "sorting",
        "description": "heap-sort deterministically generated i64 values",
        "workload": "20,000 elements",
        "expected": 942903744,
    },
    "text": {
        "category": "text/bytes",
        "description": "FNV-style hash over a 64-byte ASCII pattern",
        "workload": "1,024 rounds",
        "expected": 752565202,
    },
    "map": {
        "category": "associative-map",
        "description": "insert/update and look up integer-keyed entries",
        "workload": "10,000 entries",
        "expected": 49995000,
    },
    "concurrency": {
        "category": "concurrency",
        "description": "four independent sums joined through structured tasks",
        "workload": "4 x 100,000 iterations",
        "expected": 19199034,
    },
    "io": {
        "category": "file-io",
        "description": "read a deterministic 64 KiB ASCII file and hash its bytes",
        "workload": "65,536 bytes",
        "expected": None,
    },
}


class BenchmarkError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def io_fixture() -> None:
    pattern = bytes(((i * 31 + 7) % 95) + 32 for i in range(1024))
    payload = (pattern * 64)[:65536]
    IO_PATH.parent.mkdir(parents=True, exist_ok=True)
    IO_PATH.write_bytes(payload)
    value = 0
    for byte in payload:
        value = (value * 31 + byte) % 1_000_000_007
    SYSTEMS["io"]["expected"] = value


def tool_version(argv: list[str]) -> str | None:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=15)
        text = (proc.stdout or proc.stderr or "").strip().splitlines()
        return text[0] if text else None
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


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
        affinity = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity = []
    git = None
    try:
        git = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=10,
        ).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "os": platform.system(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        "cpus": os.cpu_count(),
        "affinity": affinity,
        "python": platform.python_version(),
        "git": git,
        "toolchains": {
            "cc": tool_version(["cc", "--version"]),
            "clang": tool_version(["clang", "--version"]),
            "selfhost": tool_version([str(compiler), "--version"]),
            "selfhost_sha256": sha256(compiler),
        },
    }


def percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    index = q * (len(sorted_values) - 1)
    lower = int(math.floor(index))
    upper = int(math.ceil(index))
    if lower == upper:
        return sorted_values[lower]
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * (index - lower)


def bootstrap_ci(values: list[float], seed: int = 20261204) -> list[float]:
    if len(values) < 2:
        return [round(values[0], 6), round(values[0], 6)] if values else [0.0, 0.0]
    rng = random.Random(seed)
    medians = []
    for _ in range(BOOTSTRAP_ROUNDS):
        sample = [values[rng.randrange(len(values))] for _ in values]
        medians.append(statistics.median(sample))
    medians.sort()
    lo = percentile(medians, (1.0 - CONFIDENCE) / 2.0)
    hi = percentile(medians, 1.0 - (1.0 - CONFIDENCE) / 2.0)
    return [round(lo, 6), round(hi, 6)]


def describe(samples_ms: list[float]) -> dict:
    values = sorted(samples_ms)
    med = statistics.median(values)
    mean = statistics.fmean(values)
    stdev = statistics.stdev(values) if len(values) > 1 else 0.0
    abs_dev = sorted(abs(value - med) for value in values)
    q1 = percentile(values, 0.25)
    q3 = percentile(values, 0.75)
    return {
        "samples_ms": [round(value, 6) for value in samples_ms],
        "median_ms": round(med, 6),
        "mean_ms": round(mean, 6),
        "min_ms": round(values[0], 6),
        "max_ms": round(values[-1], 6),
        "stdev_ms": round(stdev, 6),
        "cv": round(stdev / mean, 6) if mean else 0.0,
        "iqr_ms": round(q3 - q1, 6),
        "mad_ms": round(statistics.median(abs_dev), 6),
        "bootstrap_95_ci_ms": bootstrap_ci(values),
    }


def run_timed(argv: list[str], *, timeout: int = 900) -> tuple[int, float, int | None, str]:
    time_bin = shutil.which("time")
    wrapper = [time_bin, "-v"] if time_bin else []
    start = time.perf_counter()
    proc = subprocess.run(
        [*wrapper, *argv],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    peak = None
    if time_bin:
        match = RSS_RE.search(proc.stderr)
        if match:
            peak = int(match.group(1))
    return proc.returncode, elapsed_ms, peak, (proc.stdout or "") + (proc.stderr or "")


def clean_build_outputs(source: Path, binary: Path, backend: str) -> None:
    for path in (binary, Path(f"{binary}.c"), Path(f"{binary}.ll"), Path(f"{binary}.build.sh")):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def build_one(compiler: Path, source: Path, binary: Path, backend: str,
              timeout: int = 900) -> tuple[float, int, int | None]:
    clean_build_outputs(source, binary, backend)
    binary.parent.mkdir(parents=True, exist_ok=True)
    argv = [str(compiler), "build", str(source.relative_to(ROOT)),
            "--out", str(binary.relative_to(ROOT)), "--release"]
    if backend != "c":
        argv.extend(["--backend", backend])
    code, elapsed_ms, peak, output = run_timed(argv, timeout=timeout)
    if code != 0 or not binary.is_file():
        raise BenchmarkError(f"build failed for {source}:\n{output[-4000:]}")
    return elapsed_ms, binary.stat().st_size, peak


def parse_result(stdout: str) -> tuple[int, int]:
    match = RESULT_RE.search(stdout)
    if not match:
        raise BenchmarkError(f"missing RESULT line in:\n{stdout[-2000:]}")
    return int(match.group(1)), int(match.group(2))


def run_domain(binary: Path, domain: str | None, expected: int,
               cpu_set: list[int] | None, timeout: int = 900) -> tuple[int, float, int | None, int]:
    argv = [str(binary)]
    if domain is not None:
        argv.append(domain)
    if cpu_set:
        taskset = shutil.which("taskset")
        if taskset:
            argv = [taskset, "-c", ",".join(str(cpu) for cpu in cpu_set), *argv]
    code, elapsed_ms, peak, output = run_timed(argv, timeout=timeout)
    if code != 0:
        raise BenchmarkError(f"{binary.name} {domain or ''} exited {code}:\n{output[-2000:]}")
    checksum, internal_ns = parse_result(output)
    if checksum != expected:
        raise BenchmarkError(
            f"{binary.name} {domain or ''} checksum {checksum} != {expected}"
        )
    return checksum, elapsed_ms, peak, internal_ns


def compiler_workloads(compiler: Path, repetitions: int) -> list[dict]:
    workloads = []
    jobs = [
        ("check-self", "check", ["check", "bootstrap/src/main.ceru"]),
        ("check-examples", "check", ["check", "examples"]),
        ("emit-self", "emit", ["emit", "bootstrap/src/main.ceru",
                              "--out", str((BUILD / "self.c").relative_to(ROOT))]),
    ]
    for name, kind, args in jobs:
        samples = []
        peak = None
        for _ in range(repetitions):
            code, elapsed_ms, rss, output = run_timed([str(compiler), *args])
            if code != 0:
                raise BenchmarkError(f"compiler workload {name} failed:\n{output[-4000:]}")
            samples.append(elapsed_ms)
            peak = rss if rss is None else (max(peak, rss) if peak is not None else rss)
        entry = {
            "name": name,
            "kind": kind,
            "peak_rss_kib": peak,
            **describe(samples),
        }
        workloads.append(entry)
        print(f"compiler {name:16} {entry['median_ms']:9.2f} ms", flush=True)
    return workloads


def build_report(args, compiler: Path) -> dict:
    if not compiler.is_file():
        raise BenchmarkError(
            f"missing self-hosted compiler `{compiler}`; build it with "
            "`bootstrap/bootstrap.sh` or pass --compiler"
        )
    BUILD.mkdir(parents=True, exist_ok=True)
    io_fixture()

    sources = {}
    for name, spec in CLBG.items():
        sources.setdefault(spec["source"], []).append((name, None))
    sources.setdefault("systems.ceru", [])
    for name in SYSTEMS:
        sources["systems.ceru"].append((name, name))

    source_paths = {name: BENCH / "kernels" / name for name in sources}
    binaries = {}
    build_records = {}
    for source_name, source in source_paths.items():
        stem = Path(source_name).stem
        binaries[source_name] = BUILD / stem
        samples = []
        size = 0
        peak = None
        for _ in range(args.build_repetitions):
            elapsed_ms, size, rss = build_one(compiler, source, binaries[source_name], args.backend)
            samples.append(elapsed_ms)
            peak = rss if peak is None else (max(peak, rss) if peak is not None else rss)
        record = {
            "source": str(source.relative_to(ROOT)),
            "binary": str(binaries[source_name].relative_to(ROOT)),
            "backend": args.backend,
            "binary_bytes": size,
            "source_sha256": sha256(source),
            "peak_rss_kib": peak,
            **describe(samples),
        }
        build_records[source_name] = record
        print(f"build {source_name:24} {record['median_ms']:9.2f} ms  {size:8d} B", flush=True)

    domains: list[tuple[str, str, str, int, list[int] | None]] = []
    for name, spec in CLBG.items():
        domains.append((name, spec["source"], spec["category"], spec["expected"], None))
    for name, spec in SYSTEMS.items():
        domains.append((name, "systems.ceru", spec["category"], spec["expected"], None))

    # Validate before timing.
    for name, source_name, _, expected, _ in domains:
        run_domain(binaries[source_name], name if source_name == "systems.ceru" else None,
                   expected, None)

    if args.validate_only:
        report = {
            "schema": SCHEMA,
            "suite": SUITE,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "environment": environment(compiler),
            "compiler": {
                "path": str(compiler.relative_to(ROOT)),
                "sha256": sha256(compiler),
                "backend": args.backend,
            },
            "methodology": methodology(args),
            "builds": build_records,
            "benchmarks": [
                {
                    "name": name,
                    "source": source_name,
                    "category": category,
                    "expected": expected,
                    "validated": True,
                }
                for name, source_name, category, expected, _ in domains
            ],
            "compiler_workloads": [],
            "summary": {
                "validated": True,
                "benchmark_count": len(domains),
                "build_count": len(build_records),
            },
        }
        return report

    samples: dict[str, dict] = {
        name: {"internal": [], "external": [], "peak": None}
        for name, _, _, _, _ in domains
    }
    for _ in range(args.warmups):
        for name, source_name, _, expected, _ in domains:
            run_domain(binaries[source_name], name if source_name == "systems.ceru" else None,
                       expected, None)
    for round_index in range(args.repetitions):
        order = domains[round_index % len(domains):] + domains[:round_index % len(domains)]
        for name, source_name, _, expected, _ in order:
            cpu_set = None
            if not args.no_pin:
                try:
                    allowed = sorted(os.sched_getaffinity(0))
                except (AttributeError, OSError):
                    allowed = []
                if len(allowed) > 1:
                    cpu_set = allowed[:4] if name == "concurrency" else allowed[:1]
            _, external_ms, peak, internal_ns = run_domain(
                binaries[source_name], name if source_name == "systems.ceru" else None,
                expected, cpu_set,
            )
            entry = samples[name]
            entry["internal"].append(internal_ns / 1_000_000.0)
            entry["external"].append(external_ms)
            if peak is not None:
                entry["peak"] = peak if entry["peak"] is None else max(entry["peak"], peak)
        print(f"round {round_index + 1}/{args.repetitions} complete", flush=True)

    benchmarks = []
    for name, source_name, category, expected, _ in domains:
        spec = CLBG.get(name) or SYSTEMS[name]
        internal = describe(samples[name]["internal"])
        external = describe(samples[name]["external"])
        benchmarks.append({
            "name": name,
            "source": source_name,
            "category": category,
            "description": spec["description"],
            "workload": spec["workload"],
            "expected": expected,
            "validated": True,
            "peak_rss_kib": samples[name]["peak"],
            "internal": internal,
            "external": external,
        })
        print(f"{name:20} internal={internal['median_ms']:9.3f} ms "
              f"external={external['median_ms']:9.3f} ms", flush=True)

    compiler_jobs = compiler_workloads(compiler, args.build_repetitions)
    total_internal = sum(
        item["internal"]["median_ms"] for item in benchmarks
    )
    total_external = sum(
        item["external"]["median_ms"] for item in benchmarks
    )
    summary = {
        "validated": True,
        "benchmark_count": len(benchmarks),
        "build_count": len(build_records),
        "total_internal_ms": round(total_internal, 3),
        "total_external_ms": round(total_external, 3),
        "median_build_ms": round(statistics.median(
            record["median_ms"] for record in build_records.values()
        ), 3),
        "total_binary_bytes": sum(record["binary_bytes"] for record in build_records.values()),
        "fastest_internal": min(benchmarks, key=lambda item: item["internal"]["median_ms"])["name"],
        "slowest_internal": max(benchmarks, key=lambda item: item["internal"]["median_ms"])["name"],
    }
    return {
        "schema": SCHEMA,
        "suite": SUITE,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": environment(compiler),
        "compiler": {
            "path": str(compiler.relative_to(ROOT)),
            "sha256": sha256(compiler),
            "backend": args.backend,
        },
        "methodology": methodology(args),
        "builds": build_records,
        "benchmarks": benchmarks,
        "compiler_workloads": compiler_jobs,
        "summary": summary,
    }


def methodology(args) -> dict:
    return {
        "suite": SUITE,
        "languages": ["cerulean"],
        "standard_sources": [
            "Computer Language Benchmarks Game core tasks (2026-12 snapshot)",
            "Cerulean systems kernels (startup, integer, float, memory, sort, text, map, concurrency, io)",
        ],
        "implementation_policy": "all measured kernels are Cerulean source; no other-language benchmark code or binaries are linked",
        "build": "self-hosted Cerulean compiler, --release, C backend"
            if args.backend == "c" else
            "self-hosted Cerulean compiler, --release, LLVM backend",
        "warmups": args.warmups,
        "repetitions": args.repetitions,
        "build_repetitions": args.build_repetitions,
        "measurement_order": "round-robin across benchmarks; each round runs every benchmark once",
        "internal_timing": "CLOCK_MONOTONIC around the kernel body; printed as RESULT <checksum> <nanoseconds>",
        "external_timing": "wall time for the complete process, including startup and dispatch",
        "checksum_validation": "every benchmark output is compared to an independently computed reference value before timing",
        "confidence_level": CONFIDENCE,
        "bootstrap_rounds": BOOTSTRAP_ROUNDS,
        "affinity": "single CPU for single-threaded kernels; up to four CPUs for concurrency"
            if not args.no_pin else "disabled",
        "statistics": "median, mean, min, max, stdev, CV, IQR, MAD, and percentile-bootstrap CI for the median",
        "compiler_workloads": "self-check, check-examples, and self-emission with the measured compiler",
    }


def markdown(report: dict) -> str:
    lines = []
    lines.append("# Cerulean native comprehensive benchmark")
    lines.append("")
    if report["summary"].get("validated") and "total_internal_ms" not in report["summary"]:
        lines.append("Validation-only run; no timing samples.")
        lines.append("")
        lines.append("| Benchmark | Category | Expected |")
        lines.append("|---|---|---:|")
        for item in report["benchmarks"]:
            lines.append(f"| {item['name']} | {item['category']} | {item['expected']} |")
        return "\n".join(lines) + "\n"
    env = report["environment"]
    lines.append(f"- Generated: {report['generated_at']}")
    lines.append(f"- Compiler: `{report['compiler']['path']}` "
                 f"({report['compiler']['backend']} backend, sha256 `{report['compiler']['sha256'][:16]}`)")
    lines.append(f"- Host: {env['cpu']} / {env['os']} {env['kernel']} / {env['machine']}")
    lines.append(f"- Method: {report['methodology']['warmups']} warmups, "
                 f"{report['methodology']['repetitions']} timed rounds, "
                 f"{report['methodology']['build_repetitions']} builds per source.")
    lines.append("")
    lines.append("| Benchmark | Category | Internal median (ms) | 95% CI | External median (ms) | Build median (ms) | Binary (B) | Peak RSS (KiB) |")
    lines.append("|---|---|---:|---|---:|---:|---:|---:|")
    for item in report["benchmarks"]:
        build = report["builds"][item["source"]]
        ci = item["internal"]["bootstrap_95_ci_ms"]
        lines.append(
            f"| {item['name']} | {item['category']} | {item['internal']['median_ms']:.3f} | "
            f"[{ci[0]:.3f}, {ci[1]:.3f}] | {item['external']['median_ms']:.3f} | "
            f"{build['median_ms']:.3f} | {build['binary_bytes']} | "
            f"{item['peak_rss_kib'] if item['peak_rss_kib'] is not None else '-'} |"
        )
    lines.append("")
    summary = report["summary"]
    lines.append(f"Total internal kernel time: **{summary['total_internal_ms']:.3f} ms**; "
                 f"total external wall time: **{summary['total_external_ms']:.3f} ms**.")
    lines.append("")
    lines.append("## Compiler workloads")
    lines.append("")
    lines.append("| Workload | Kind | Median (ms) | 95% CI | Peak RSS (KiB) |")
    lines.append("|---|---|---:|---|---:|")
    for item in report["compiler_workloads"]:
        ci = item["bootstrap_95_ci_ms"]
        lines.append(f"| {item['name']} | {item['kind']} | {item['median_ms']:.3f} | "
                     f"[{ci[0]:.3f}, {ci[1]:.3f}] | {item['peak_rss_kib'] if item['peak_rss_kib'] is not None else '-'} |")
    lines.append("")
    lines.append("All measured benchmark programs are Cerulean source compiled by the self-hosted compiler. "
                 "No other-language benchmark source or binary is included.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default=str(DEFAULT_COMPILER))
    parser.add_argument("--backend", choices=["c", "llvm"], default="c")
    parser.add_argument("--repetitions", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--build-repetitions", type=int, default=3)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--quick", action="store_true", help="one build and two timed rounds")
    parser.add_argument("--no-pin", action="store_true")
    parser.add_argument("--output", default=str(BENCH / "results" / "latest.json"))
    parser.add_argument("--markdown", default=str(BENCH / "results" / "latest.md"))
    args = parser.parse_args(argv)
    if args.quick:
        args.repetitions = 2
        args.warmups = 1
        args.build_repetitions = 1
    compiler = Path(args.compiler)
    if not compiler.is_absolute():
        compiler = ROOT / compiler
    try:
        report = build_report(args, compiler)
    except BenchmarkError as error:
        print(f"native benchmark: {error}", file=sys.stderr)
        return 1
    output = Path(args.output)
    markdown_path = Path(args.markdown)
    if not output.is_absolute():
        output = ROOT / output
    if not markdown_path.is_absolute():
        markdown_path = ROOT / markdown_path
    output.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(markdown(report), encoding="utf-8")
    print(f"wrote {output}")
    print(f"wrote {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
