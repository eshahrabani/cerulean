#!/usr/bin/env python3
"""Run the standardized Cerulean/C/C++/Rust performance benchmark suite.

The runner builds one native executable per language, validates that every
kernel produces the same checksum, then measures the kernel's own
CLOCK_MONOTONIC / Instant / Clock timing and the external process wall time.
Warmups are discarded. Medians and bootstrap confidence intervals are reported.

This is a microbenchmark suite for runtime/toolchain performance, not the CADS
agent-dominance evaluation in spec/13-evaluation.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "bench"
IO_PATH = BUILD / "io.txt"
RESULT_RE = re.compile(r"^RESULT (-?\d+) (\d+)$", re.MULTILINE)

LANGUAGES = ("cerulean", "c", "cpp", "rust")
SOURCE_PATHS = {
    "cerulean": BENCH / "kernels/cerulean/all.ceru",
    "c": BENCH / "kernels/c/all.c",
    "cpp": BENCH / "kernels/cpp/all.cpp",
    "rust": BENCH / "kernels/rust/all.rs",
}
EXE_PATHS = {
    "cerulean": BUILD / "cerulean-bench",
    "c": BUILD / "c-bench",
    "cpp": BUILD / "cpp-bench",
    "rust": BUILD / "rust-bench",
}

# The IO fixture is intentionally deterministic and ASCII so Cerulean's
# Fs.read_text capability and the byte-oriented baselines read the same bytes.
IO_PATTERN = bytes(((i * 31 + 7) % 95) + 32 for i in range(1024))
IO_DATA = (IO_PATTERN * 64)[:65536]

DOMAINS = {
    "startup": {
        "category": "startup",
        "description": "process launch, capability construction, argument dispatch, and exit",
        "expected": 0,
        "internal_timing": False,
        "repetitions": 21,
    },
    "integer": {
        "internal_timing": True,
        "category": "cpu-integer",
        "description": "dependent 64-bit integer arithmetic and modulo in a 2M-iteration loop",
        "expected": 999999000045,
    },
    "float": {
        "internal_timing": True,
        "category": "cpu-floating-point",
        "description": "dependent f64 arithmetic in a 1M-iteration loop",
        "expected": 1498499500,
    },
    "memory": {
        "internal_timing": True,
        "category": "memory-allocation",
        "description": "allocate, initialize, mutate, and sum a 100k-element i64 sequence",
        "expected": 43823326472,
    },
    "sort": {
        "internal_timing": True,
        "category": "sorting",
        "description": "heapsort 20k deterministically generated i64 values",
        "expected": 942903744,
    },
    "text": {
        "internal_timing": True,
        "category": "text-bytes",
        "description": "FNV-style hash over a 64-byte ASCII pattern for 1024 rounds",
        "expected": 752565202,
    },
    "map": {
        "internal_timing": True,
        "category": "associative-map",
        "description": "insert/update and lookup 10k integer-keyed entries",
        "expected": 49995000,
    },
    "concurrency": {
        "internal_timing": True,
        "category": "concurrency",
        "description": "four independent 100k-iteration sums joined through structured tasks/threads",
        "expected": 19199034,
    },
    "io": {
        "internal_timing": True,
        "category": "file-io",
        "description": "read the 64 KiB deterministic ASCII fixture and hash its bytes",
        "expected": None,  # computed from IO_DATA after it is written
    },
}


class BenchmarkError(Exception):
    pass


def hash_bytes(data: bytes) -> int:
    value = 0
    for byte in data:
        value = (value * 31 + byte) % 1_000_000_007
    return value


DOMAINS["io"]["expected"] = hash_bytes(IO_DATA)


def command_display(cmd: list[str]) -> str:
    return shlex.join(cmd)


def tool_path(name: str, env: dict[str, str]) -> str | None:
    return shutil.which(name, path=env.get("PATH", ""))


def environment() -> dict:
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    toolchains = {}
    for name in ("gcc", "g++", "rustc", "llc"):
        path = tool_path(name, RUNTIME_ENV)
        if not path:
            toolchains[name] = None
            continue
        try:
            version = subprocess.run(
                [path, "--version"], capture_output=True, text=True, timeout=10
            ).stdout.splitlines()[0]
        except (OSError, subprocess.SubprocessError, IndexError):
            version = path
        toolchains[name] = version
    doctor = None
    try:
        proc = subprocess.run(
            [str(ROOT / "ceru"), "doctor", "--json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            env=RUNTIME_ENV,
        )
        if proc.returncode == 0:
            doctor = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    git = None
    try:
        git = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "os": platform.platform(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        "cpus": os.cpu_count(),
        "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else [],
        "python": platform.python_version(),
        "git": git,
        "toolchains": toolchains,
        "cerulean_doctor": doctor,
    }


def prepare_environment() -> dict[str, str]:
    env = os.environ.copy()
    cargo_bin = str(Path.home() / ".cargo" / "bin")
    env["PATH"] = cargo_bin + os.pathsep + env.get("PATH", "")
    env.setdefault("LC_ALL", "C")
    env.setdefault("LANG", "C")
    return env


RUNTIME_ENV = prepare_environment()


def toolchain(language: str) -> str:
    override = {
        "c": RUNTIME_ENV.get("CC"),
        "cpp": RUNTIME_ENV.get("CXX"),
        "rust": RUNTIME_ENV.get("RUSTC"),
    }.get(language)
    if override:
        return override
    names = {"c": ("gcc", "cc"), "cpp": ("g++", "c++"), "rust": ("rustc",)}
    for name in names.get(language, ()):
        path = tool_path(name, RUNTIME_ENV)
        if path:
            return path
    raise BenchmarkError(
        f"missing toolchain for {language}; install {names.get(language, (language,))[0]} "
        "or set the corresponding environment variable"
    )


def build_spec(language: str) -> tuple[list[str], str]:
    if language == "cerulean":
        return (
            [
                str(ROOT / "ceru"),
                "build",
                "--release",
                "benchmark/kernels/cerulean/all.ceru",
                "--out",
                "build/bench/cerulean-bench",
            ],
            "ceru build --release benchmark/kernels/cerulean/all.ceru --out build/bench/cerulean-bench",
        )
    if language == "c":
        cc = toolchain("c")
        return (
            [
                cc,
                "-O2",
                "-std=gnu11",
                "-pthread",
                "-DNDEBUG",
                "benchmark/kernels/c/all.c",
                "-o",
                "build/bench/c-bench",
                "-lm",
            ],
            "gcc -O2 -std=gnu11 -pthread -DNDEBUG benchmark/kernels/c/all.c -o build/bench/c-bench -lm",
        )
    if language == "cpp":
        cxx = toolchain("cpp")
        return (
            [
                cxx,
                "-O2",
                "-std=c++20",
                "-pthread",
                "-DNDEBUG",
                "benchmark/kernels/cpp/all.cpp",
                "-o",
                "build/bench/cpp-bench",
            ],
            "g++ -O2 -std=c++20 -pthread -DNDEBUG benchmark/kernels/cpp/all.cpp -o build/bench/cpp-bench",
        )
    rustc = toolchain("rust")
    return (
        [
            rustc,
            "-O",
            "-C",
            "opt-level=2",
            "-C",
            "panic=abort",
            "--edition",
            "2021",
            "benchmark/kernels/rust/all.rs",
            "-o",
            "build/bench/rust-bench",
        ],
        "rustc -O -C opt-level=2 -C panic=abort --edition 2021 "
        "benchmark/kernels/rust/all.rs -o build/bench/rust-bench",
    )


def build_one(language: str, reps: int) -> dict:
    cmd, display = build_spec(language)
    durations: list[float] = []
    for _ in range(reps):
        exe = EXE_PATHS[language]
        if exe.exists():
            exe.unlink()
        started = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            env=RUNTIME_ENV,
            capture_output=True,
            text=True,
            timeout=120,
        )
        elapsed = (time.perf_counter() - started) * 1000.0
        if proc.returncode != 0:
            raise BenchmarkError(
                f"{language} build failed with exit {proc.returncode}\n"
                f"command: {display}\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )
        if not exe.is_file():
            raise BenchmarkError(f"{language} build did not produce {exe}")
        durations.append(elapsed)
    return {
        "command": display,
        "durations_ms": durations,
        "median_ms": statistics.median(durations),
        "binary_bytes": EXE_PATHS[language].stat().st_size,
        "artifact": str(EXE_PATHS[language].relative_to(ROOT)),
    }


def cpu_prefix(cpu: str | None) -> list[str]:
    if not cpu or cpu == "none":
        return []
    executable = shutil.which("taskset", path=RUNTIME_ENV.get("PATH", ""))
    if not executable:
        return []
    return [executable, "-c", cpu]


def domain_affinity(name: str, no_pin: bool) -> str | None:
    if no_pin:
        return None
    if not shutil.which("taskset", path=RUNTIME_ENV.get("PATH", "")):
        return None
    cpus = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []
    if not cpus:
        return None
    if name == "concurrency":
        physical: list[int] = []
        for cpu in cpus:
            sibling_path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list")
            try:
                siblings = sibling_path.read_text().strip()
            except OSError:
                physical.append(cpu)
                continue
            first = siblings.split(",")[0].split("-")[0]
            if first == str(cpu):
                physical.append(cpu)
            if len(physical) == 4:
                break
        return ",".join(str(cpu) for cpu in (physical or cpus[:4]))
    return str(cpus[0])


def run_once(language: str, domain: str, affinity: str | None) -> tuple[int, int, float]:
    cmd = [*cpu_prefix(affinity), str(EXE_PATHS[language]), domain]
    started = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        env=RUNTIME_ENV,
        capture_output=True,
        text=True,
        timeout=120,
    )
    external_ms = (time.perf_counter() - started) * 1000.0
    if proc.returncode != 0:
        raise BenchmarkError(
            f"{language}/{domain} failed with exit {proc.returncode}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    match = RESULT_RE.search(proc.stdout)
    if not match:
        raise BenchmarkError(
            f"{language}/{domain} did not emit a RESULT line\nstdout:\n{proc.stdout}"
        )
    checksum, internal_ns = int(match.group(1)), int(match.group(2))
    expected = DOMAINS[domain]["expected"]
    if checksum != expected:
        raise BenchmarkError(
            f"{language}/{domain} checksum mismatch: got {checksum}, expected {expected}"
        )
    return checksum, internal_ns, external_ms


def validate_all(languages: list[str], domains: list[str], no_pin: bool) -> list[dict]:
    rows = []
    for domain in domains:
        affinity = domain_affinity(domain, no_pin)
        for language in languages:
            checksum, internal_ns, external_ms = run_once(language, domain, affinity)
            rows.append(
                {
                    "domain": domain,
                    "language": language,
                    "checksum": checksum,
                    "internal_ns": internal_ns,
                    "external_ms": external_ms,
                }
            )
    return rows


def bootstrap_ci(samples: list[float], seed: int = 20261203, rounds: int = 2000) -> list[float]:
    if len(samples) < 2:
        return [float(samples[0]), float(samples[0])] if samples else [0.0, 0.0]
    rng = random.Random(seed)
    medians = []
    for _ in range(rounds):
        medians.append(statistics.median(rng.choices(samples, k=len(samples))))
    medians.sort()
    low = medians[int(rounds * 0.025)]
    high = medians[min(rounds - 1, int(rounds * 0.975))]
    return [low, high]


def summarize(samples: list[float], seed: int) -> dict:
    return {
        "median": statistics.median(samples),
        "mean": statistics.mean(samples),
        "min": min(samples),
        "max": max(samples),
        "stdev": statistics.stdev(samples) if len(samples) > 1 else 0.0,
        "ci95": bootstrap_ci(samples, seed=seed),
        "samples": samples,
    }


def measure_all(languages: list[str], domain: str, reps: int, warmups: int, no_pin: bool) -> dict[str, dict]:
    """Measure all languages in interleaved, rotating order.

    Measuring one language's entire repetition set back-to-back biases results
    through CPU frequency, scheduler, and filesystem cache state. Rotating the
    language order each round spreads those effects across all participants.
    """
    affinity = domain_affinity(domain, no_pin)
    samples: dict[str, dict[str, list]] = {
        language: {"internal": [], "external": [], "checksum": None}
        for language in languages
    }
    total_rounds = max(0, warmups) + reps
    for round_index in range(total_rounds):
        offset = round_index % len(languages)
        order = languages[offset:] + languages[:offset]
        for language in order:
            checksum, internal_ns, external_ms = run_once(language, domain, affinity)
            row = samples[language]
            row["checksum"] = checksum
            if round_index >= warmups:
                row["internal"].append(float(internal_ns))
                row["external"].append(external_ms)
    out: dict[str, dict] = {}
    for language, row in samples.items():
        result = {
            "checksum": row["checksum"],
            "external_ms": summarize(row["external"], seed=11),
            "affinity": affinity,
        }
        if DOMAINS[domain]["internal_timing"]:
            result["internal_ns"] = summarize(row["internal"], seed=23)
        out[language] = result
    return out


def geometric_mean(values: list[float]) -> float | None:
    values = [value for value in values if value > 0]
    if not values:
        return None
    product = 1.0
    for value in values:
        product *= value
    return product ** (1.0 / len(values))


def format_ratio(value: float | None) -> str:
    return f"{value:.3f}x" if value is not None else "n/a"


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def write_markdown(report: dict, path: Path, raw_name: str = "latest.json") -> None:
    env = report["environment"]
    build = report["builds"]
    lines = [
        "# Cerulean cross-language performance benchmark",
        "",
        "Generated by `benchmark/run_benchmarks.py`.",
        "",
        f"- CPU: {env['cpu']} ({env['cpus']} logical CPUs)",
        f"- OS: {env['os']}",
        f"- Kernel: {env['kernel']}",
        f"- Python: {env['python']}",
        f"- Git: `{env['git'] or 'working tree'}`",
        f"- Warmups per kernel/language: {report['methodology']['warmups']}",
        f"- Timed reps per kernel/language: {report['methodology']['repetitions']}",
        "",
        "## Build",
        "",
        "| Language | Median build (ms) | Binary size (bytes) |",
        "|---|---:|---:|",
    ]
    for language in LANGUAGES:
        row = build.get(language)
        if row:
            lines.append(
                f"| {language} | {row['median_ms']:.2f} | {row['binary_bytes']:,} |"
            )
        else:
            lines.append(f"| {language} | skipped | skipped |")
    lines += [
        "",
        "## Runtime",
        "",
        "Internal timing is the kernel's own monotonic-clock measurement, excluding process startup. "
        "External timing includes process startup and dispatch. Ratios compare Cerulean median to "
        "the best of C and Rust; C++ is reported for context only.",
        "",
        "| Domain | Cerulean ms | C ms | C++ ms | Rust ms | Cerulean / best |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for kernel in report["kernels"]:
        measurements = kernel["measurements"]
        values = []
        for language in LANGUAGES:
            row = measurements.get(language)
            if not row:
                values.append("skipped")
                continue
            if kernel["internal_timing"]:
                values.append(f"{row['internal_ns']['median'] / 1_000_000:.4f}")
            else:
                values.append(f"{row['external_ms']['median']:.4f}")
        ratio = kernel.get("cerulean_ratio")
        ratio_text = f"{ratio:.3f}x" if ratio is not None else "n/a"
        lines.append(
            f"| {kernel['name']} | {' | '.join(values)} | {ratio_text} |"
        )
    summary = report["summary"]
    lines += [
        "",
        "## Summary",
        "",
        f"- Runtime geometric-mean ratio vs. best baseline: **{format_ratio(summary['runtime_geomean_ratio_vs_best_baseline'])}**",
        f"- Spec 13 runtime target (<= 1.10x): **{'PASS' if summary['runtime_target_met'] else 'FAIL'}**",
        f"- Startup median ratio vs. best baseline: **{format_ratio(summary['startup_ratio'])}**",
        "",
        "The benchmark validates every language's checksum before timing. These are native "
        "microbenchmarks, not CADS agent-dominance results. See `benchmark/README.md` for "
        "the domain definitions, build flags, and limitations.",
        "",
        f"Raw samples and confidence intervals: [`{raw_name}`]({raw_name}).",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default=",".join(LANGUAGES), help="comma-separated languages")
    parser.add_argument("--kernels", default=",".join(DOMAINS), help="comma-separated kernel names")
    parser.add_argument("--reps", type=int, default=21, help="timed repetitions per kernel/language")
    parser.add_argument("--warmups", type=int, default=2, help="discarded warmup runs per kernel/language")
    parser.add_argument("--build-reps", type=int, default=3, help="build repetitions per language")
    parser.add_argument("--quick", action="store_true", help="three timed reps and one build rep")
    parser.add_argument("--validate-only", action="store_true", help="build and checksum-check without timing")
    parser.add_argument("--no-pin", action="store_true", help="do not pin processes with taskset")
    parser.add_argument("--output", default="benchmark/results/latest.json")
    parser.add_argument("--markdown", default="benchmark/results/latest.md")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    languages = [item.strip() for item in args.languages.split(",") if item.strip()]
    domains = [item.strip() for item in args.kernels.split(",") if item.strip()]
    unknown_languages = [item for item in languages if item not in LANGUAGES]
    unknown_domains = [item for item in domains if item not in DOMAINS]
    if unknown_languages:
        raise BenchmarkError(f"unknown languages: {', '.join(unknown_languages)}")
    if unknown_domains:
        raise BenchmarkError(f"unknown kernels: {', '.join(unknown_domains)}")
    if args.quick:
        args.reps = 3
        args.warmups = 1
        args.build_reps = 1
    BUILD.mkdir(parents=True, exist_ok=True)
    IO_PATH.write_bytes(IO_DATA)
    for language in LANGUAGES:
        if EXE_PATHS[language].exists():
            EXE_PATHS[language].unlink()

    if not args.quiet:
        print(f"building {', '.join(languages)}", file=sys.stderr)
    builds = {}
    for language in languages:
        builds[language] = build_one(language, max(1, args.build_reps))
        if not args.quiet:
            print(
                f"  {language}: {builds[language]['median_ms']:.2f} ms, "
                f"{builds[language]['binary_bytes']} bytes",
                file=sys.stderr,
            )

    if not args.quiet:
        print(f"validating {len(domains)} kernels", file=sys.stderr)
    validation = validate_all(languages, domains, args.no_pin)
    if args.validate_only:
        for row in validation:
            print(
                f"VALID {row['domain']:12s} {row['language']:9s} checksum={row['checksum']}",
                file=sys.stderr,
            )
        return 0

    if not args.quiet:
        print(
            f"measuring {args.reps} reps after {args.warmups} warmups, "
            f"affinity={'none' if args.no_pin else 'taskset'}",
            file=sys.stderr,
        )
    measured = {}
    for domain in domains:
        reps = DOMAINS[domain].get("repetitions", args.reps) if domain == "startup" else args.reps
        rows = measure_all(languages, domain, reps, args.warmups, args.no_pin)
        for language, row in rows.items():
            measured[(domain, language)] = row
            if not args.quiet:
                print(f"  {domain}/{language}: done", file=sys.stderr)

    kernels = []
    ratios = []
    startup_ratio = None
    for domain in domains:
        domain_spec = DOMAINS[domain]
        measurements = {
            language: measured[(domain, language)] for language in languages
        }
        # The objective baseline is C and Rust. C++ remains measured and
        # reported for context, but is not part of the pass/fail ratio.
        base = [
            measurements[language]
            for language in ("c", "rust")
            if language in measurements
        ]
        if domain_spec["internal_timing"]:
            best = min(
                (row["internal_ns"]["median"] for row in base if "internal_ns" in row),
                default=None,
            )
            cerulean = measurements.get("cerulean", {}).get("internal_ns", {}).get("median")
        else:
            best = min(
                (row["external_ms"]["median"] for row in base),
                default=None,
            )
            cerulean = measurements.get("cerulean", {}).get("external_ms", {}).get("median")
        ratio = (cerulean / best) if cerulean and best else None
        if domain == "startup" and ratio is not None:
            startup_ratio = ratio
        elif ratio is not None:
            ratios.append(ratio)
        kernels.append(
            {
                "name": domain,
                "category": domain_spec["category"],
                "description": domain_spec["description"],
                "internal_timing": domain_spec["internal_timing"],
                "expected_checksum": domain_spec["expected"],
                "checksums": {
                    language: row["checksum"] for language, row in measurements.items()
                },
                "measurements": measurements,
                "best_baseline_median": best,
                "cerulean_ratio": ratio,
            }
        )

    geomean = geometric_mean(ratios)
    report = {
        "schema": "cerulean.benchmark.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": environment(),
        "methodology": {
            "suite": "cerulean-native-microbenchmarks-v1",
            "languages": languages,
            "kernels": domains,
            "warmups": args.warmups,
            "repetitions": args.reps,
            "startup_repetitions": DOMAINS["startup"].get("repetitions", args.reps),
            "build_repetitions": max(1, args.build_reps),
            "measurement_order": "interleaved-round-robin",
            "affinity": "none" if args.no_pin else "taskset",
            "internal_timing": "kernel monotonic-clock elapsed time, excluding process startup",
            "external_timing": "parent wall-clock time including process startup",
            "checksum_validation": "every language is run once before timing",
            "compiler_flags": {
                "cerulean": "ceru build --release (opt O2, llc -O2, runtime O2, no-pie, gc-sections)",
                "c": "-O2 -std=gnu11 -pthread -DNDEBUG",
                "cpp": "-O2 -std=c++20 -pthread -DNDEBUG",
                "rust": "-O -C opt-level=2 -C panic=abort --edition 2021",
            },
            "source_sha256": {
            language: hashlib.sha256(SOURCE_PATHS[language].read_bytes()).hexdigest()
            for language in LANGUAGES
        },
        "expected_checksums": {name: spec["expected"] for name, spec in DOMAINS.items()},
        },
        "builds": builds,
        "kernels": kernels,
        "summary": {
            "runtime_geomean_ratio_vs_best_baseline": geomean,
            "runtime_target_ratio": 1.10,
            "runtime_target_met": geomean is not None and geomean <= 1.10,
            "startup_ratio": startup_ratio,
            "notes": [
                "Ratios compare Cerulean with the fastest C or Rust median for the same kernel; C++ is contextual.",
                "The suite is a native microbenchmark suite, not CADS or an agent-cost claim.",
                "Cerulean uses typed scalar and i64-container fast paths in its LLVM backend; these results do not claim full conformance.",
            ],
        },
    }
    output = ROOT / args.output
    markdown = ROOT / args.markdown
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(report, markdown, output.name)
    if not args.quiet:
        print(f"wrote {display_path(output)}")
        print(f"wrote {display_path(markdown)}")
        print(
            f"runtime geomean ratio vs best baseline: {format_ratio(geomean)} "
            f"(target <= 1.10x: {'PASS' if report['summary']['runtime_target_met'] else 'FAIL'})"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BenchmarkError as exc:
        print(f"benchmark: {exc}", file=sys.stderr)
        raise SystemExit(1)
