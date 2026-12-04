#!/usr/bin/env python3
"""Run the comprehensive Cerulean comparative benchmark suite.

The same ten Computer Language Benchmarks Game tasks and nine systems
workloads are implemented in Cerulean and in the ten general-purpose
languages at the top of the November 2026 TIOBE index after excluding the
non-general-purpose SQL and Visual Basic entries.  Every implementation uses
the same constants, algorithm, and checksum; the harness validates every
checksum before timing and reports per-language slowdown relative to the
self-hosted Cerulean compiler.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "comparative"
NATIVE = ROOT / "benchmark" / "native"
COMPILER = Path(os.environ.get("CERULEAN_SELF", str(ROOT / "build" / "selfhost" / "ceru-self"))).resolve()
IO_PATH = BUILD / "io.txt"
RESULT_RE = __import__("re").compile(r"^RESULT (-?\d+) (\d+)$", __import__("re").MULTILINE)
RSS_RE = __import__("re").compile(r"Maximum resident set size \(kbytes\): (\d+)")
SCHEMA = "cerulean.comparative-benchmark.v1"
SUITE = "cerulean-major-language-comparison-v1"
CONFIDENCE = 0.95
BOOTSTRAP_ROUNDS = 5000

# Import the native suite's workload definitions and statistical helpers. The
# native module has no import-time side effects beyond defining constants.
sys.path.insert(0, str(NATIVE))
from run_native_benchmarks import CLBG, SYSTEMS, describe  # noqa: E402

# TIOBE Index for November 2026, top 12, minus SQL (query language) and
# Visual Basic (no maintained Linux implementation), plus Rust and PHP to
# complete the ten general-purpose languages.  The selection is fixed before
# measuring and recorded in the report.
LANGUAGE_SELECTION = [
    "python", "c", "java", "cpp", "csharp", "javascript", "r", "go", "rust", "php",
]

LANGUAGES = {
    "cerulean": {
        "name": "Cerulean",
        "version": ["--version"],
        "concurrency": "structured tasks (4 CPUs)",
        "special": True,
    },
    "python": {
        "name": "Python",
        "source": "kernels/python/all.py",
        "version": ["python3", "--version"],
        "run": ["python3"],
        "concurrency": "process pool (4 processes)",
        "interpreted": True,
    },
    "c": {
        "name": "C",
        "source": "kernels/c/all.c",
        "build": ["gcc", "-O2", "-std=c11", "-pthread"],
        "version": ["gcc", "--version"],
        "concurrency": "pthreads (4 threads)",
        "suffix": "",
    },
    "cpp": {
        "name": "C++",
        "source": "kernels/cpp/all.cpp",
        "build": ["g++", "-O2", "-std=c++20", "-pthread"],
        "version": ["g++", "--version"],
        "concurrency": "std::thread (4 threads)",
        "suffix": "",
    },
    "rust": {
        "name": "Rust",
        "source": "kernels/rust/all.rs",
        "build": ["rustc", "-O"],
        "version": ["rustc", "--version"],
        "concurrency": "std::thread (4 threads)",
        "suffix": "",
    },
    "go": {
        "name": "Go",
        "source": "kernels/go/all.go",
        "build": ["go", "build"],
        "version": ["go", "version"],
        "concurrency": "goroutines (4 workers)",
        "suffix": "",
    },
    "java": {
        "name": "Java",
        "source": "kernels/java/Bench.java",
        "build": ["javac"],
        "version": ["java", "-version"],
        "concurrency": "java.lang.Thread (4 threads)",
        "suffix": ".class",
        "java": True,
    },
    "csharp": {
        "name": "C#",
        "source": "kernels/csharp/Bench.cs",
        "build": ["mcs", "-optimize+"],
        "version": ["mono", "--version"],
        "concurrency": "System.Threading.Thread (4 threads)",
        "suffix": ".exe",
        "mono": True,
    },
    "javascript": {
        "name": "JavaScript",
        "source": "kernels/javascript/all.js",
        "version": ["node", "--version"],
        "run": ["node"],
        "concurrency": "worker_threads (4 workers)",
        "interpreted": True,
    },
    "php": {
        "name": "PHP",
        "source": "kernels/php/all.php",
        "version": ["php", "--version"],
        "run": ["php"],
        "concurrency": "pcntl forks (4 processes)",
        "interpreted": True,
    },
    "r": {
        "name": "R",
        "source": "kernels/r/all.R",
        "version": ["Rscript", "--version"],
        "run": ["Rscript"],
        "concurrency": "parallel::mclapply (4 forks)",
        "interpreted": True,
    },
}

CLBG_NAMES = list(CLBG)
SYSTEM_NAMES = list(SYSTEMS)
ALL_DOMAINS = CLBG_NAMES + SYSTEM_NAMES


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def runtime_env() -> dict[str, str]:
    env = os.environ.copy()
    extra = [
        str(Path.home() / ".cargo" / "bin"),
        "/home/linuxbrew/.linuxbrew/bin",
        "/home/linuxbrew/.linuxbrew/sbin",
    ]
    env["PATH"] = os.pathsep.join([*extra, env.get("PATH", "")])
    env.setdefault("LC_ALL", "C")
    env.setdefault("LANG", "C")
    return env


ENV = runtime_env()


def which(name: str) -> str | None:
    return shutil.which(name, path=ENV.get("PATH", ""))


def tool_version(argv: list[str]) -> str | None:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=20, env=ENV)
        lines = (proc.stdout or proc.stderr or "").strip().splitlines()
        return lines[0] if lines else None
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


def io_fixture() -> None:
    pattern = bytes(((i * 31 + 7) % 95) + 32 for i in range(1024))
    payload = (pattern * 64)[:65536]
    IO_PATH.parent.mkdir(parents=True, exist_ok=True)
    IO_PATH.write_bytes(payload)
    value = 0
    for byte in payload:
        value = (value * 31 + byte) % 1_000_000_007
    SYSTEMS["io"]["expected"] = value


def cpu_set(for_concurrency: bool) -> list[int] | None:
    try:
        allowed = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        allowed = []
    if not allowed:
        return None
    return allowed[:4] if for_concurrency else allowed[:1]


def wrap_taskset(argv: list[str], cpus: list[int] | None) -> list[str]:
    if not cpus:
        return argv
    taskset = which("taskset")
    if not taskset:
        return argv
    return [taskset, "-c", ",".join(str(cpu) for cpu in cpus), *argv]


def run_timed(argv: list[str], timeout: int = 900) -> tuple[int, float, int | None, str]:
    time_bin = which("time")
    wrapper = [time_bin, "-v"] if time_bin else []
    start = time.perf_counter()
    proc = subprocess.run(
        [*wrapper, *argv],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        env=ENV,
    )
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    peak = None
    if time_bin:
        match = RSS_RE.search(proc.stderr)
        if match:
            peak = int(match.group(1))
    return proc.returncode, elapsed_ms, peak, (proc.stdout or "") + (proc.stderr or "")


def parse_result(output: str) -> tuple[int, int]:
    match = RESULT_RE.search(output)
    if not match:
        raise RuntimeError(f"missing RESULT line in:\n{output[-2000:]}")
    return int(match.group(1)), int(match.group(2))


def language_available(lang: str) -> tuple[bool, str | None]:
    spec = LANGUAGES[lang]
    if spec.get("special"):
        return COMPILER.is_file(), None if COMPILER.is_file() else f"missing {COMPILER}"
    checks = {
        "python": ["python3"],
        "c": ["gcc"],
        "cpp": ["g++"],
        "rust": ["rustc"],
        "go": ["go"],
        "java": ["javac", "java"],
        "csharp": ["mcs", "mono"],
        "javascript": ["node"],
        "php": ["php"],
        "r": ["Rscript"],
    }[lang]
    for name in checks:
        if not which(name):
            return False, f"missing {name}"
    return True, None


def build_language(lang: str, build_repetitions: int) -> tuple[list[dict], Path | dict[str, Path]]:
    spec = LANGUAGES[lang]
    BUILD.mkdir(parents=True, exist_ok=True)
    samples: list[float] = []
    peak = None

    if spec.get("special"):
        binaries: dict[str, Path] = {}
        records: list[dict] = []
        sources = {name: NATIVE / "kernels" / CLBG[name]["source"] for name in CLBG}
        sources["systems"] = NATIVE / "kernels" / "systems.ceru"
        for source_name, source_path in sources.items():
            binary = BUILD / "cerulean" / Path(source_name).stem
            binary.parent.mkdir(parents=True, exist_ok=True)
            for path in (binary, Path(f"{binary}.c"), Path(f"{binary}.ll"), Path(f"{binary}.build.sh")):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            times = []
            source_peak = None
            for _ in range(build_repetitions):
                code, elapsed_ms, rss, output = run_timed([
                    str(COMPILER), "build", str(source_path.relative_to(ROOT)),
                    "--out", str(binary.relative_to(ROOT)), "--release",
                ])
                if code != 0 or not binary.is_file():
                    raise RuntimeError(f"Cerulean build failed for {source_path}:\n{output[-4000:]}")
                times.append(elapsed_ms)
                source_peak = rss if source_peak is None else max(source_peak, rss)
            binaries[source_name] = binary
            records.append({
                "source": str(source_path.relative_to(ROOT)),
                "binary": str(binary.relative_to(ROOT)),
                "binary_bytes": binary.stat().st_size,
                "source_sha256": sha256(source_path),
                "peak_rss_kib": source_peak,
                **describe(times),
            })
        return records, binaries

    source = BENCH / spec["source"]
    if spec.get("interpreted"):
        return [], source

    binary = BUILD / f"{lang}-bench{spec.get('suffix', '')}"
    if spec.get("java"):
        classes = BUILD / "java"
        for path in classes.glob("*.class"):
            path.unlink()
        binary = classes
        command = [*spec["build"], "-d", str(classes), str(source)]
    elif spec.get("mono"):
        command = [*spec["build"], f"-out:{binary}", str(source)]
    else:
        command = [*spec["build"], "-o", str(binary), str(source)]
        if lang == "c":
            command.append("-lm")
        if lang == "cpp":
            command.append("-lm")
    for _ in range(build_repetitions):
        code, elapsed_ms, rss, output = run_timed(command)
        if code != 0:
            raise RuntimeError(f"{lang} build failed:\n{output[-4000:]}")
        samples.append(elapsed_ms)
        peak = rss if peak is None else max(peak, rss)
    if not path_exists(binary):
        raise RuntimeError(f"{lang} build produced no output")
    size = source.stat().st_size if spec.get("java") else binary.stat().st_size
    record = {
        "source": str(source.relative_to(ROOT)),
        "binary": str(binary.relative_to(ROOT)),
        "binary_bytes": size,
        "source_sha256": sha256(source),
        "peak_rss_kib": peak,
        **describe(samples),
    }
    return [record], binary


def path_exists(path: Path) -> bool:
    return path.is_file() or path.is_dir()


def run_command(lang: str, binary: Path | dict[str, Path], domain: str) -> list[str]:
    spec = LANGUAGES[lang]
    if spec.get("special"):
        assert isinstance(binary, dict)
        if domain in CLBG:
            return [str(binary[domain])]
        return [str(binary["systems"]), domain]
    if spec.get("java"):
        return [which("java") or "java", "-cp", str(binary), "Bench", domain]
    if spec.get("mono"):
        return [which("mono") or "mono", str(binary), domain]
    if spec.get("interpreted"):
        return [spec["run"][0], str(binary), domain]
    return [str(binary), domain]


def execute(lang: str, binary, domain: str, expected: int, *, pin: bool,
            timeout: int = 900) -> tuple[int, float, int | None, int]:
    argv = run_command(lang, binary, domain)
    if pin:
        argv = wrap_taskset(argv, cpu_set(domain == "concurrency"))
    code, elapsed_ms, peak, output = run_timed(argv, timeout=timeout)
    if code != 0:
        raise RuntimeError(f"{lang} {domain} exited {code}:\n{output[-3000:]}")
    checksum, internal_ns = parse_result(output)
    if checksum != expected:
        raise RuntimeError(f"{lang} {domain} checksum {checksum} != {expected}")
    return checksum, elapsed_ms, peak, internal_ns


def environment(compiler_sha: str) -> dict:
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
    toolchains = {}
    for lang in LANGUAGE_SELECTION + ["cerulean"]:
        spec = LANGUAGES[lang]
        argv = [str(COMPILER), *spec["version"]] if spec.get("special") else spec["version"]
        toolchains[lang] = tool_version(argv)
    return {
        "os": platform.system(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        "cpus": os.cpu_count(),
        "affinity": affinity,
        "python": platform.python_version(),
        "git": git,
        "toolchains": toolchains,
        "selfhost_sha256": compiler_sha,
    }


def methodology(args) -> dict:
    return {
        "suite": SUITE,
        "language_selection": (
            "subset measured by this run: " + ", ".join(args.languages.split(","))
            if getattr(args, "languages", None)
            else "TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP"
        ),
        "language_selection_url": "https://www.tiobe.com/tiobe-index/",
        "standard_sources": [
            "Computer Language Benchmarks Game core tasks (2026-12 snapshot)",
            "Cerulean systems kernels (startup, integer, float, memory, sort, text, map, concurrency, io)",
        ],
        "implementation_policy": "one source file per language implements every workload with the same constants and algorithm; checksums are validated before timing",
        "build": "release/-O2 builds for compiled languages; interpreted languages run from source",
        "warmups": args.warmups,
        "repetitions": args.repetitions,
        "build_repetitions": args.build_repetitions,
        "measurement_order": "rotating round-robin across all language/benchmark pairs",
        "internal_timing": "monotonic nanosecond timer inside each implementation; printed as RESULT <checksum> <nanoseconds>",
        "external_timing": "wall time for the complete process, including runtime startup",
        "comparison_metric": "internal median for all workloads; external median for startup because its internal timer measures dispatch only",
        "checksum_validation": "every run is compared to an independently computed reference value; a mismatch aborts the run",
        "confidence_level": CONFIDENCE,
        "bootstrap_rounds": BOOTSTRAP_ROUNDS,
        "affinity": "single CPU for single-threaded kernels; up to four CPUs for concurrency",
        "statistics": "median, mean, min, max, stdev, CV, IQR, MAD, and percentile-bootstrap CI for the median",
        "relative_slowdown": "language metric / Cerulean metric; >1 means slower than Cerulean",
    }


def build_report(args) -> dict:
    if not COMPILER.is_file():
        raise RuntimeError(f"missing self-hosted compiler `{COMPILER}`; run bootstrap/bootstrap.sh")
    io_fixture()
    compiler_sha = sha256(COMPILER)

    skipped = [
        {"language": "sql", "reason": "query language, not a general-purpose executable program"},
        {"language": "visual_basic", "reason": "no maintained Linux implementation in this environment"},
    ]
    requested = LANGUAGE_SELECTION
    if getattr(args, "languages", None):
        requested = [item.strip() for item in args.languages.split(",") if item.strip()]
        requested = [item for item in requested if item != "cerulean"]
        unknown = [item for item in requested if item not in LANGUAGE_SELECTION]
        if unknown:
            raise RuntimeError(f"unknown language(s): {', '.join(unknown)}")
        requested = list(dict.fromkeys(requested))
    available = {}
    for lang in requested + ["cerulean"]:
        ok, reason = language_available(lang)
        available[lang] = ok
        if not ok:
            skipped.append({"language": lang, "reason": reason})
    measured = [lang for lang in ["cerulean", *requested] if available[lang]]
    if "cerulean" not in measured:
        raise RuntimeError("Cerulean reference is unavailable")
    if len(measured) < 2:
        raise RuntimeError("no comparison languages available")

    builds = {}
    binaries = {}
    language_records = []
    for lang in measured:
        records, binary = build_language(lang, args.build_repetitions)
        builds[lang] = records
        binaries[lang] = binary
        spec = LANGUAGES[lang]
        build_ms = sum(record["median_ms"] for record in records)
        binary_bytes = sum(record["binary_bytes"] for record in records)
        language_records.append({
            "id": lang,
            "name": spec["name"],
            "version": tool_version(
                [str(COMPILER), *spec["version"]] if spec.get("special") else spec["version"]
            ),
            "source": str((BENCH / spec["source"]).relative_to(ROOT)) if spec.get("source") else "benchmark/native/kernels/*.ceru",
            "source_sha256": sha256(BENCH / spec["source"]) if spec.get("source") else None,
            "concurrency": spec["concurrency"],
            "build_ms": round(build_ms, 3),
            "binary_bytes": binary_bytes,
            "interpreted": bool(spec.get("interpreted")),
            "builds": [record["source"] for record in records],
        })
        print(f"build {lang:10} {build_ms:9.2f} ms  {binary_bytes:8d} B", flush=True)

    domains = []
    for name in CLBG:
        domains.append((name, CLBG[name]["source"], CLBG[name]["category"], CLBG[name]["expected"]))
    for name in SYSTEMS:
        domains.append((name, "systems.ceru", SYSTEMS[name]["category"], SYSTEMS[name]["expected"]))

    # Validate every language/domain before timing.
    for name, _, _, expected in domains:
        for lang in measured:
            execute(lang, binaries[lang], name, expected, pin=False)
    print("validation complete", flush=True)

    if args.validate_only:
        return {
            "schema": SCHEMA,
            "suite": SUITE,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "environment": environment(compiler_sha),
            "methodology": methodology(args),
            "languages": language_records,
            "benchmarks": [
                {"name": name, "source": source, "category": category, "expected": expected,
                 "validated": True}
                for name, source, category, expected in domains
            ],
            "builds": builds,
            "summary": {"validated": True, "language_count": len(measured), "benchmark_count": len(domains)},
            "skipped": skipped,
        }

    samples = {name: {lang: {"internal": [], "external": [], "peak": None} for lang in measured}
               for name, _, _, _ in domains}
    for _ in range(args.warmups):
        for name, _, _, expected in domains:
            for lang in measured:
                execute(lang, binaries[lang], name, expected, pin=False)
    for round_index in range(args.repetitions):
        order = domains[round_index % len(domains):] + domains[:round_index % len(domains)]
        for name, _, _, expected in order:
            for lang in measured:
                _, external_ms, peak, internal_ns = execute(
                    lang, binaries[lang], name, expected, pin=True
                )
                entry = samples[name][lang]
                entry["internal"].append(internal_ns / 1_000_000.0)
                entry["external"].append(external_ms)
                if peak is not None:
                    entry["peak"] = peak if entry["peak"] is None else max(entry["peak"], peak)
        print(f"round {round_index + 1}/{args.repetitions} complete", flush=True)

    benchmarks = []
    for name, source, category, expected in domains:
        spec = CLBG.get(name) or SYSTEMS[name]
        results = {}
        reference_ms = None
        for lang in measured:
            entry = samples[name][lang]
            internal = describe(entry["internal"])
            external = describe(entry["external"])
            metric = external["median_ms"] if name == "startup" else internal["median_ms"]
            if lang == "cerulean":
                reference_ms = metric
            results[lang] = {
                "language": lang,
                "internal": internal,
                "external": external,
                "peak_rss_kib": entry["peak"],
                "comparison_median_ms": round(metric, 6),
            }
        for lang in measured:
            metric = results[lang]["comparison_median_ms"]
            results[lang]["slowdown_vs_cerulean"] = (
                round(metric / reference_ms, 6) if reference_ms and reference_ms > 0 else None
            )
        benchmarks.append({
            "name": name,
            "source": source,
            "category": category,
            "description": spec["description"],
            "workload": spec["workload"],
            "expected": expected,
            "validated": True,
            "cerulean_median_ms": round(reference_ms or 0.0, 6),
            "results": results,
            "fastest": min(measured, key=lambda lang: results[lang]["comparison_median_ms"]),
        })
        print(f"{name:20} " + " ".join(
            f"{lang}={results[lang]['comparison_median_ms']:.3f}ms" for lang in measured
        ), flush=True)

    per_language = {}
    for lang in measured:
        ratios = [
            item["results"][lang]["slowdown_vs_cerulean"]
            for item in benchmarks
            if item["results"][lang]["slowdown_vs_cerulean"] is not None
        ]
        geomean = math.exp(sum(math.log(value) for value in ratios) / len(ratios)) if ratios else None
        totals = [item["results"][lang]["comparison_median_ms"] for item in benchmarks]
        per_language[lang] = {
            "name": LANGUAGES[lang]["name"],
            "geometric_mean_slowdown": round(geomean, 4) if geomean else None,
            "wins": sum(1 for item in benchmarks if item["fastest"] == lang),
            "total_median_ms": round(sum(totals), 3),
        }

    summary = {
        "validated": True,
        "language_count": len(measured),
        "benchmark_count": len(benchmarks),
        "reference": "cerulean",
        "per_language": per_language,
        "fastest_overall": min(per_language, key=lambda lang: per_language[lang]["geometric_mean_slowdown"]),
    }
    return {
        "schema": SCHEMA,
        "suite": SUITE,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": environment(compiler_sha),
        "compiler": {"path": str(COMPILER.relative_to(ROOT)), "sha256": compiler_sha},
        "methodology": methodology(args),
        "languages": language_records,
        "builds": builds,
        "benchmarks": benchmarks,
        "summary": summary,
        "skipped": skipped,
    }


def markdown(report: dict) -> str:
    lines = [
        "# Cerulean comparative benchmark: major-language baselines",
        "",
        f"- Generated: {report['generated_at']}",
        f"- Self-hosted compiler: `{report.get('compiler', {}).get('path', 'build/selfhost/ceru-self')}` "
        f"(sha256 `{report['environment'].get('selfhost_sha256', '')[:16]}`)",
        f"- Host: {report['environment']['cpu']} / {report['environment']['os']} "
        f"{report['environment']['kernel']} / {report['environment']['machine']}",
        f"- Languages measured: {report['summary']['language_count']}",
        f"- Benchmarks: {report['summary']['benchmark_count']}",
        f"- Method: {report['methodology']['warmups']} warmups, "
        f"{report['methodology']['repetitions']} timed rounds, "
        f"{report['methodology']['build_repetitions']} builds per source.",
        "",
        f"Language selection: {report['methodology']['language_selection']}",
        "",
    ]
    if report["summary"].get("validated") and "per_language" not in report["summary"]:
        lines.append("Validation-only run; no timing samples.")
        return "\n".join(lines) + "\n"
    lines.extend([
        "## Relative performance",
        "",
        "| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |",
        "|---|---:|---:|---:|---|",
    ])
    for lang in ["cerulean", *LANGUAGE_SELECTION]:
        item = report["summary"]["per_language"].get(lang)
        if not item:
            continue
        lines.append(
            f"| {item['name']} | {item['geometric_mean_slowdown']:.3f}x | {item['wins']} | "
            f"{item['total_median_ms']:.3f} | {next(x['concurrency'] for x in report['languages'] if x['id'] == lang)} |"
        )
    lines.extend([
        "",
        "Slowdown is the language median divided by the Cerulean median; lower is faster. "
        "The geometric mean weights all 19 workloads equally; startup uses external wall time.",
        "",
        "## Per-workload medians",
        "",
        "| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    order = ["cerulean", "c", "cpp", "rust", "go", "java", "csharp", "javascript", "python", "php", "r"]
    for item in report["benchmarks"]:
        cells = []
        for lang in order:
            result = item["results"].get(lang)
            cells.append(f"{result['comparison_median_ms']:.3f}" if result else "n/a")
        lines.append(f"| {item['name']} | " + " | ".join(cells) + " |")
    lines.extend([
        "",
        "*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*",
        "",
        "## Build and artifact size",
        "",
        "| Language | Version | Build median (ms) | Source/binary bytes |",
        "|---|---|---:|---:|",
    ])
    for item in report["languages"]:
        version = (item["version"] or "n/a").replace("|", "\\|")
        lines.append(f"| {item['name']} | {version} | {item['build_ms']:.3f} | {item['binary_bytes']:,} |")
    lines.append("")
    if report.get("skipped"):
        lines.append("Skipped: " + ", ".join(f"{x['language']} ({x['reason']})" for x in report["skipped"]))
        lines.append("")
    lines.extend([
        "## Method and limitations",
        "",
        "- Every workload is implemented once per language with the same constants and checksum; "
        "checksums are validated before any timing.",
        "- Compiled languages use release optimization (`-O2` or language equivalent); "
        "interpreted languages run from source.",
        "- A single CPU is pinned for single-threaded workloads; concurrency workloads may use four CPUs.",
        "- Internal timers exclude process startup; startup is compared separately by external wall time.",
        "- JVM and Mono JIT warmup is not separately controlled beyond the warmup round; "
        "first-run class loading remains part of external startup.",
        "- JavaScript executes the concurrency workload with four `worker_threads`; "
        "worker startup is included in the internal timing.",
        "- R and PHP are interpreted; their results include interpreter dispatch overhead. "
        "PHP concurrency uses four forks, R uses four `mclapply` forks, and Python uses four processes.",
    ])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = build_report(args)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"comparative benchmark: {error}", file=sys.stderr)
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--build-repetitions", type=int, default=1)
    parser.add_argument("--languages", default=None,
                        help="comma-separated subset of comparison languages (Cerulean is always included)")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--output", default="benchmark/comparative/results/latest.json")
    parser.add_argument("--markdown", default="benchmark/comparative/results/latest.md")
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
