#!/usr/bin/env python3
"""Emit autoresearch metrics from a comparative benchmark report.

The primary metric is the geometric mean of the Cerulean LLVM median divided
by the fastest of the C, C++, and Rust medians for every workload.  A value of
1.0 means Cerulean matches the best compiled baseline on that workload set;
lower is faster.  The benchmark runner validates every checksum before timing.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

BASELINES = ("c", "cpp", "rust")


def geomean(values: list[float]) -> float:
    return math.exp(sum(math.log(value) for value in values) / len(values))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: autoresearch_metrics.py REPORT.json", file=sys.stderr)
        return 2
    report_path = Path(argv[1])
    report = json.loads(report_path.read_text(encoding="utf-8"))

    ratios: list[float] = []
    per_language: dict[str, list[float]] = {lang: [] for lang in BASELINES}
    total_ms = 0.0
    worst = ("", 0.0)
    for benchmark in report["benchmarks"]:
        name = benchmark["name"]
        results = benchmark["results"]
        missing = [lang for lang in ("cerulean", *BASELINES) if lang not in results]
        if missing:
            raise SystemExit(f"{name}: missing language result(s): {', '.join(missing)}")
        cerulean = results["cerulean"]["comparison_median_ms"]
        if cerulean <= 0:
            raise SystemExit(f"{name}: non-positive Cerulean median")
        total_ms += cerulean
        best_lang = min(BASELINES, key=lambda lang: results[lang]["comparison_median_ms"])
        best = results[best_lang]["comparison_median_ms"]
        if best <= 0:
            raise SystemExit(f"{name}: non-positive {best_lang} median")
        ratio = cerulean / best
        ratios.append(ratio)
        for lang in BASELINES:
            per_language[lang].append(cerulean / results[lang]["comparison_median_ms"])
        if ratio > worst[1]:
            worst = (name, ratio)
        print(
            f"KERNEL {name:20s} {ratio:9.2f}x  "
            f"cerulean={cerulean:11.3f} ms  best={best:8.3f} ms ({best_lang})"
        )

    builder = next(
        (item for item in report["languages"] if item["id"] == "cerulean"), {}
    )
    print(f"METRIC geomean_vs_best_compiled={geomean(ratios):.6f}")
    print(f"METRIC worst_kernel_ratio={worst[1]:.6f}")
    for lang in BASELINES:
        print(f"METRIC geomean_vs_{lang}={geomean(per_language[lang]):.6f}")
    print(f"METRIC total_median_ms={total_ms:.3f}")
    print(f"METRIC cerulean_build_ms={float(builder.get('build_ms', 0.0)):.3f}")
    print(f"KERNEL worst={worst[0]} ratio={worst[1]:.2f}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv))
