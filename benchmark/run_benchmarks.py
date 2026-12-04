#!/usr/bin/env python3
"""Run the standardized Cerulean/C/C++/Rust performance benchmark suite.

The runner builds one native executable per language, validates that every
kernel produces the same checksum, then measures the kernel's own
CLOCK_MONOTONIC / Instant / Clock timing and the external process wall time.
Warmups are discarded. Samples from the same repetition block are paired;
medians, bootstrap confidence intervals, exact paired Wilcoxon signed-rank
tests, effect sizes, and Holm-adjusted p-values are reported.

This is a microbenchmark suite for runtime/toolchain performance, not the CADS
agent-dominance evaluation in spec/13-evaluation.md.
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

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "bench"
IO_PATH = BUILD / "io.txt"
RESULT_RE = re.compile(r"^RESULT (-?\d+) (\d+)$", re.MULTILINE)
CONFIDENCE_LEVEL = 0.95
ALPHA = 0.05
BOOTSTRAP_ROUNDS = 10_000
STATISTICAL_TEST = (
    "exact two-sided Wilcoxon signed-rank (sign-flip distribution over paired "
    "samples; average ranks for ties, zero differences dropped)"
)
PAIRING = "paired by repetition block; rotating language order is balanced across rounds"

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
    try:
        version = subprocess.run(
            [CERU, "--version"], capture_output=True, text=True, timeout=10
        ).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        version = CERU
    toolchains["cerulean"] = version
    doctor = None
    try:
        proc = subprocess.run(
            [CERU, "doctor", "--json"],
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
CERU = RUNTIME_ENV.get("CERULEAN_CERU", str(ROOT / "ceru"))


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
                CERU,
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
        "mean_ms": statistics.mean(durations),
        "stdev_ms": statistics.stdev(durations) if len(durations) > 1 else 0.0,
        "ci95_ms": bootstrap_ci(
            durations,
            seed=stable_seed("build", language),
            rounds=BOOTSTRAP_ROUNDS,
        ),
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


def stable_seed(*parts: object) -> int:
    digest = hashlib.sha256("\0".join(str(part) for part in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def bootstrap_ci(
    samples: list[float],
    seed: int = 20261203,
    rounds: int = BOOTSTRAP_ROUNDS,
    statistic=statistics.median,
) -> list[float]:
    """Percentile bootstrap interval for an estimator.

    The interval is over resampled observations, not over model fits. It makes
    no normality assumption and preserves the observed sample size.
    """
    values = [float(value) for value in samples]
    if not values:
        return [0.0, 0.0]
    if len(values) < 2:
        point = statistic(values)
        return [float(point), float(point)]
    rng = random.Random(seed)
    estimates = []
    for _ in range(rounds):
        draw = [values[rng.randrange(len(values))] for _ in values]
        estimate = statistic(draw)
        if estimate is not None:
            estimates.append(float(estimate))
    if not estimates:
        point = statistic(values)
        return [float(point), float(point)]
    estimates.sort()
    tail = (1.0 - CONFIDENCE_LEVEL) / 2.0
    return [
        percentile(estimates, tail),
        percentile(estimates, 1.0 - tail),
    ]


def summarize(samples: list[float], seed: int) -> dict:
    values = [float(value) for value in samples]
    median = statistics.median(values)
    mean = statistics.mean(values)
    stdev = statistics.stdev(values) if len(values) > 1 else 0.0
    return {
        "n": len(values),
        "median": median,
        "mean": mean,
        "min": min(values),
        "max": max(values),
        "stdev": stdev,
        "stderr": stdev / math.sqrt(len(values)),
        "cv": (stdev / mean) if mean else 0.0,
        "iqr": percentile(sorted(values), 0.75) - percentile(sorted(values), 0.25),
        "median_abs_dev": statistics.median(abs(value - median) for value in values),
        "ci95": bootstrap_ci(values, seed=seed, rounds=BOOTSTRAP_ROUNDS),
        "samples": values,
    }


def rank_values(values: list[float]) -> list[float]:
    """Average ranks for ties, matching the Wilcoxon signed-rank convention."""
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index + 1
        while end < len(order) and values[order[end]] == values[order[index]]:
            end += 1
        average_rank = ((index + 1) + end) / 2.0
        for position in range(index, end):
            ranks[order[position]] = average_rank
        index = end
    return ranks


def exact_wilcoxon_signed_rank(cerulean: list[float], baseline: list[float]) -> dict:
    """Exact two-sided paired sign-flip Wilcoxon signed-rank test.

    The null distribution is generated by all sign assignments to the observed
    paired differences. Average ranks handle ties; zero differences are dropped.
    This avoids a normal approximation and remains valid for small n.
    """
    pairs = list(zip(cerulean, baseline))[: min(len(cerulean), len(baseline))]
    differences = [left - right for left, right in pairs if left != right]
    zero_differences = len(pairs) - len(differences)
    if not differences:
        return {
            "p_value": 1.0,
            "statistic": 0.0,
            "w_plus": 0.0,
            "w_minus": 0.0,
            "n_nonzero": 0,
            "zero_differences": zero_differences,
            "effect_size_rank_biserial": 0.0,
        }
    ranks = rank_values([abs(value) for value in differences])
    doubled_ranks = [int(round(rank * 2.0)) for rank in ranks]
    total = sum(doubled_ranks)
    w_plus_doubled = sum(
        rank for rank, difference in zip(doubled_ranks, differences) if difference > 0
    )
    counts = [0] * (total + 1)
    counts[0] = 1
    for rank in doubled_ranks:
        for value in range(total - rank, -1, -1):
            if counts[value]:
                counts[value + rank] += counts[value]
    assignments = 1 << len(differences)
    left_tail = sum(counts[: w_plus_doubled + 1])
    right_tail = sum(counts[w_plus_doubled:])
    p_value = min(1.0, 2.0 * min(left_tail, right_tail) / assignments)
    w_plus = w_plus_doubled / 2.0
    w_minus = (total - w_plus_doubled) / 2.0
    return {
        "p_value": p_value,
        "statistic": min(w_plus, w_minus),
        "w_plus": w_plus,
        "w_minus": w_minus,
        "n_nonzero": len(differences),
        "zero_differences": zero_differences,
        "effect_size_rank_biserial": (
            (w_plus - w_minus) / (w_plus + w_minus) if w_plus + w_minus else 0.0
        ),
    }


def paired_comparison(
    cerulean: list[float],
    baseline: list[float],
    *,
    baseline_name: str,
    domain: str,
    metric: str,
    family: str,
) -> dict:
    count = min(len(cerulean), len(baseline))
    cerulean = cerulean[:count]
    baseline = baseline[:count]
    if count == 0:
        raise BenchmarkError(f"no paired samples for {domain}/{baseline_name}")
    ratios = [
        left / right
        for left, right in zip(cerulean, baseline)
        if right > 0 and left > 0
    ]
    differences = [left - right for left, right in zip(cerulean, baseline)]
    if not ratios:
        ratios = [1.0]
    cerulean_median = statistics.median(cerulean)
    baseline_median = statistics.median(baseline)
    seed = stable_seed("paired", domain, baseline_name)
    ratio_ci = bootstrap_ci(
        ratios,
        seed=seed,
        rounds=BOOTSTRAP_ROUNDS,
    )
    difference_ci = bootstrap_ci(
        differences,
        seed=seed ^ 0x9E3779B97F4A7C15,
        rounds=BOOTSTRAP_ROUNDS,
    )
    test = exact_wilcoxon_signed_rank(cerulean, baseline)
    median_ratio = statistics.median(ratios)
    if median_ratio < 1.0:
        direction = "faster"
    elif median_ratio > 1.0:
        direction = "slower"
    else:
        direction = "tie"
    return {
        "baseline": baseline_name,
        "family": family,
        "metric": metric,
        "n_pairs": count,
        "cerulean_median": cerulean_median,
        "baseline_median": baseline_median,
        "ratio_of_medians": (
            cerulean_median / baseline_median if baseline_median else None
        ),
        "median_ratio": median_ratio,
        "median_ratio_ci95": ratio_ci,
        "geometric_mean_ratio": math.exp(
            math.fsum(math.log(value) for value in ratios) / len(ratios)
        ),
        "median_difference": statistics.median(differences),
        "median_difference_ci95": difference_ci,
        **test,
        "direction": direction,
        "test": STATISTICAL_TEST,
        "paired": True,
    }


def holm_adjust(p_values: dict[str, float]) -> dict[str, float]:
    """Holm-Bonferroni adjusted p-values, monotone and capped at 1."""
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    count = len(ordered)
    adjusted = {}
    running = 0.0
    for index, (key, p_value) in enumerate(ordered):
        corrected = min(1.0, max(running, p_value * (count - index)))
        adjusted[key] = corrected
        running = corrected
    return adjusted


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


def format_p(value: float) -> str:
    if value == 0.0:
        return "0"
    if value < 0.001:
        return f"{value:.1e}"
    return f"{value:.3f}"


def format_ratio_ci(comparison: dict) -> str:
    low, high = comparison["median_ratio_ci95"]
    return f"{comparison['median_ratio']:.3f} [{low:.3f}, {high:.3f}]"


def write_markdown(report: dict, path: Path, raw_name: str = "latest.json") -> None:
    env = report["environment"]
    build = report["builds"]
    methodology = report["methodology"]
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
        f"- Warmups per kernel/language: {methodology['warmups']}",
        f"- Timed reps per kernel/language: {methodology['repetitions']}",
        "- Stopping rule: fixed block count; no optional stopping or exclusions",
        f"- Pairing: {methodology['pairing']}",
        f"- Test: {methodology['statistical_test']}",
        f"- Confidence level: {methodology['confidence_level']:.0%}; bootstrap rounds: {methodology['bootstrap_rounds']:,}",
        f"- Multiplicity: {methodology['multiple_comparison_correction']}",
        "",
        "## Build",
        "",
        "Build latency is descriptive because builds are not paired and are repeated "
        "fewer times than runtime kernels.",
        "",
        "| Language | Median build (ms) | 95% CI (ms) | Binary size (bytes) |",
        "|---|---:|---:|---:|",
    ]
    for language in LANGUAGES:
        row = build.get(language)
        if row:
            ci = row.get("ci95_ms")
            ci_text = f"{ci[0]:.2f} – {ci[1]:.2f}" if ci else "n/a"
            lines.append(
                f"| {language} | {row['median_ms']:.2f} | {ci_text} | {row['binary_bytes']:,} |"
            )
        else:
            lines.append(f"| {language} | skipped | skipped | skipped |")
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
    lines += [
        "",
        "## Paired comparisons",
        "",
        "Each ratio is Cerulean divided by the baseline, paired by repetition block. "
        "A ratio below 1.0 favors Cerulean. Bracketed values are percentile bootstrap "
        "95% confidence intervals for the median paired ratio. P-values are exact "
        "two-sided Wilcoxon signed-rank tests, Holm-adjusted within the primary C/Rust "
        "family or the contextual C++ family. A star marks Holm-adjusted `p <= 0.05`.",
        "",
        "| Domain | vs C ratio [95% CI] | p (Holm) | vs Rust ratio [95% CI] | p (Holm) | vs C++ ratio [95% CI] | p (Holm) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for kernel in report["kernels"]:
        cells = []
        for baseline in ("c", "rust", "cpp"):
            comparison = kernel.get("comparisons", {}).get(baseline)
            if not comparison:
                cells.extend(["n/a", "n/a"])
                continue
            significance = "*" if comparison.get("significant_holm_0_05") else ""
            cells.extend([
                format_ratio_ci(comparison),
                f"{format_p(comparison['p_value_holm'])}{significance}",
            ])
        lines.append(f"| {kernel['name']} | {' | '.join(cells)} |")
    lines += [
        "",
        "### Effect sizes",
        "",
        "Rank-biserial correlation from the paired signed-rank test. Positive values "
        "mean Cerulean was slower in more of the ranked paired differences; negative "
        "values favor Cerulean. Effect sizes are descriptive and are not multiplicity-adjusted.",
        "",
        "| Domain | vs C | vs Rust | vs C++ |",
        "|---|---:|---:|---:|",
    ]
    for kernel in report["kernels"]:
        values = []
        for baseline in ("c", "rust", "cpp"):
            comparison = kernel.get("comparisons", {}).get(baseline)
            values.append(
                f"{comparison['effect_size_rank_biserial']:.2f}"
                if comparison
                else "n/a"
            )
        lines.append(f"| {kernel['name']} | {' | '.join(values)} |")
    summary = report["summary"]
    primary = summary.get("primary_comparisons", {})
    geomean_ci = summary.get("runtime_geomean_ratio_ci95")
    geomean_ci_text = (
        f" [{geomean_ci[0]:.3f}, {geomean_ci[1]:.3f}]" if geomean_ci else ""
    )
    lines += [
        "",
        "## Summary",
        "",
        f"- Runtime geometric-mean ratio vs. best baseline: **{format_ratio(summary['runtime_geomean_ratio_vs_best_baseline'])}{geomean_ci_text}**",
        f"- Spec 13 runtime target (<= 1.10x): **{'PASS' if summary['runtime_target_met'] else 'FAIL'}**",
        f"- Startup median ratio vs. best baseline: **{format_ratio(summary['startup_ratio'])}**",
        f"- Primary paired tests (Cerulean vs C/Rust): **{primary.get('tests', 0)}**, "
        f"significant faster **{primary.get('significant_faster', 0)}**, "
        f"significant slower **{primary.get('significant_slower', 0)}**, "
        f"not significant **{primary.get('not_significant', 0)}**.",
        "",
        "The geometric-mean interval resamples runtime domains as units; it reflects "
        "between-domain variation, not only within-kernel sampling error. "
        "Non-significance is not evidence of equivalence. The benchmark validates every "
        "language's checksum before timing. These are native microbenchmarks, not CADS "
        "agent-dominance results. See `benchmark/README.md` for domain definitions, "
        "flags, and limitations.",
        "",
        f"Raw samples, per-language medians, IQR/MAD/CV, effect sizes, unadjusted "
        f"p-values, and confidence intervals: [`{raw_name}`]({raw_name}).",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default=",".join(LANGUAGES), help="comma-separated languages")
    parser.add_argument("--kernels", default=",".join(DOMAINS), help="comma-separated kernel names")
    parser.add_argument("--reps", type=int, default=21, help="timed repetitions per kernel/language")
    parser.add_argument("--warmups", type=int, default=2, help="discarded warmup runs per kernel/language")
    parser.add_argument("--build-reps", type=int, default=5, help="build repetitions per language")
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
        base_languages = [
            language for language in ("c", "rust") if language in measurements
        ]
        if domain_spec["internal_timing"]:
            metric = "internal_ns"
            best_language = min(
                base_languages,
                key=lambda language: measurements[language][metric]["median"],
                default=None,
            )
            best = (
                measurements[best_language][metric]["median"]
                if best_language is not None
                else None
            )
            cerulean = measurements.get("cerulean", {}).get(metric, {}).get("median")
        else:
            metric = "external_ms"
            best_language = min(
                base_languages,
                key=lambda language: measurements[language][metric]["median"],
                default=None,
            )
            best = (
                measurements[best_language][metric]["median"]
                if best_language is not None
                else None
            )
            cerulean = measurements.get("cerulean", {}).get(metric, {}).get("median")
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
                "best_baseline_language": best_language,
                "cerulean_ratio": ratio,
                "comparisons": {},
            }
        )

    # Pair by repetition block: every language runs once in each block, so the
    # same round under the same host conditions forms a matched pair.
    primary_p_values: dict[str, float] = {}
    context_p_values: dict[str, float] = {}
    for kernel in kernels:
        domain = kernel["name"]
        measurements = kernel["measurements"]
        metric = "internal_ns" if kernel["internal_timing"] else "external_ms"
        cerulean_measurement = measurements.get("cerulean")
        if not cerulean_measurement or metric not in cerulean_measurement:
            continue
        for baseline in ("c", "cpp", "rust"):
            baseline_measurement = measurements.get(baseline)
            if not baseline_measurement or metric not in baseline_measurement:
                continue
            family = "primary" if baseline in ("c", "rust") else "context"
            comparison = paired_comparison(
                cerulean_measurement[metric]["samples"],
                baseline_measurement[metric]["samples"],
                baseline_name=baseline,
                domain=domain,
                metric=metric,
                family=family,
            )
            kernel["comparisons"][baseline] = comparison
            key = f"{domain}:{baseline}"
            if family == "primary":
                primary_p_values[key] = comparison["p_value"]
            else:
                context_p_values[key] = comparison["p_value"]

    primary_adjusted = holm_adjust(primary_p_values)
    context_adjusted = holm_adjust(context_p_values)
    primary_comparisons = []
    for kernel in kernels:
        for baseline, comparison in kernel["comparisons"].items():
            key = f"{kernel['name']}:{baseline}"
            adjusted = (
                primary_adjusted[key]
                if comparison["family"] == "primary"
                else context_adjusted[key]
            )
            comparison["p_value_holm"] = adjusted
            comparison["significant_holm_0_05"] = adjusted <= ALPHA
            if comparison["family"] == "primary":
                primary_comparisons.append(comparison)

    significant_faster = sum(
        1
        for comparison in primary_comparisons
        if comparison["significant_holm_0_05"] and comparison["median_ratio"] < 1.0
    )
    significant_slower = sum(
        1
        for comparison in primary_comparisons
        if comparison["significant_holm_0_05"] and comparison["median_ratio"] > 1.0
    )
    not_significant = (
        len(primary_comparisons) - significant_faster - significant_slower
    )

    geomean = geometric_mean(ratios)
    geomean_ci = (
        bootstrap_ci(
            ratios,
            seed=stable_seed("runtime-geomean"),
            rounds=BOOTSTRAP_ROUNDS,
            statistic=geometric_mean,
        )
        if ratios
        else None
    )
    report = {
        "schema": "cerulean.benchmark.v2",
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
            "measurement_order": "interleaved-round-robin; balanced rotation",
            "pairing": PAIRING,
            "statistical_test": STATISTICAL_TEST,
            "multiple_comparison_correction": (
                f"Holm-Bonferroni within the {len(primary_p_values)}-test "
                "Cerulean-vs-C/Rust primary family and within the "
                f"{len(context_p_values)}-test Cerulean-vs-C++ contextual family"
            ),
            "confidence_level": CONFIDENCE_LEVEL,
            "bootstrap_rounds": BOOTSTRAP_ROUNDS,
            "alpha": ALPHA,
            "affinity": "none" if args.no_pin else "taskset",
            "internal_timing": "kernel monotonic-clock elapsed time, excluding process startup",
            "external_timing": "parent wall-clock time including process startup",
            "checksum_validation": "every language is run once before timing",
            "build_statistics": (
                "descriptive median, mean, standard deviation, and percentile "
                "bootstrap 95% interval; no significance test is assigned to "
                "build latency because builds are not paired and n is small"
            ),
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
            "runtime_geomean_ratio_ci95": geomean_ci,
            "runtime_geomean_ratio_ci95_method": (
                "percentile bootstrap over runtime-domain ratios; domains are "
                "resampled as units"
            ),
            "runtime_target_ratio": 1.10,
            "runtime_target_met": geomean is not None and geomean <= 1.10,
            "startup_ratio": startup_ratio,
            "primary_comparisons": {
                "family": "Cerulean-vs-C-and-Rust runtime domains",
                "tests": len(primary_comparisons),
                "alpha": ALPHA,
                "correction": "Holm-Bonferroni",
                "significant_faster": significant_faster,
                "significant_slower": significant_slower,
                "not_significant": not_significant,
            },
            "notes": [
                "Ratios compare Cerulean with the fastest C or Rust median for the same kernel; C++ is contextual.",
                "P-values are from exact paired sign-flip Wilcoxon signed-rank tests; Holm adjustment controls the family-wise error rate across the stated C/Rust family.",
                "Confidence intervals are percentile bootstrap intervals; they describe uncertainty in the reported estimator, not practical significance.",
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
