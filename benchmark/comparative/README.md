# Cerulean comparative benchmark: major-language baselines

This suite runs the same ten **Computer Language Benchmarks Game** tasks and
nine systems workloads in Cerulean and the ten general-purpose languages at the
top of the November 2026 TIOBE index. It is the cross-language companion to the
Cerulean-only [`../native/`](../native/) suite. It is not the CADS evaluation of
[`../../spec/13-evaluation.md`](../../spec/13-evaluation.md) §13.10, and it is
not the §13.10.3 reference-LLVM runtime target measured by
[`../run_benchmarks.py`](../run_benchmarks.py).

## Purpose

The comparison records how far the self-hosted backends are from native
C/C++/Rust/Go, which workloads are dominated by runtime representation versus
language features, and whether claimed optimizations move the ratio. A
performance claim that is not measured is marketing; results here are records,
not dominance claims. For when the safety, authority, contract, C ABI, and
agent-protocol tradeoff makes sense, see
[`../../spec/14-comparison.md`](../../spec/14-comparison.md) §14.6.

## Language set

Selection is the TIOBE Index for November 2026 top 12, fixed before
measurement:

| # | Language | Included | Reason |
|---:|---|---|---|
| 1 | Python | yes | general-purpose |
| 2 | C | yes | general-purpose |
| 3 | Java | yes | general-purpose |
| 4 | C++ | yes | general-purpose |
| 5 | C# | yes | general-purpose |
| 6 | JavaScript | yes | general-purpose |
| 7 | R | yes | general-purpose statistical language |
| 8 | SQL | no | query language, not a general-purpose program |
| 9 | Visual Basic | no | no maintained Linux implementation in this environment |
| 10 | Go | yes | general-purpose |
| 11 | Rust | yes | general-purpose |
| 12 | PHP | yes | general-purpose |

Excluded entries are recorded under `skipped` with a reason when their
toolchains are unavailable; languages are not added or removed after seeing
results.

## Workloads

The 19 workloads are identical to the Cerulean native comprehensive profile:

- **Benchmarks Game**: `binary_trees`, `fannkuch_redux`, `fasta`,
  `k_nucleotide`, `mandelbrot`, `nbody`, `pidigits`, `regex_redux`,
  `reverse_complement`, `spectral_norm`.
- **Systems**: `startup`, `integer`, `float`, `memory`, `sort`, `text`, `map`,
  `concurrency`, `io`.

Every language implements every workload in one source file under
`kernels/<language>/`. Constants, loop order, checksums, and the
`RESULT <checksum> <nanoseconds>` protocol match the Cerulean kernels exactly.
The harness validates all 209 language/workload checksums before timing.

## Quick start

```bash
# Build/validate every available language and workload without timing.
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only

# Full run with runner defaults: 1 warmup, 5 timed rounds, 1 build per source.
python3 benchmark/comparative/run_comparative_benchmarks.py

# Reproduce the optimized-record method: 2 warmups, 21 rounds, 3 builds.
python3 benchmark/comparative/run_comparative_benchmarks.py \
  --warmups 2 --repetitions 21 --build-repetitions 3 \
  --output benchmark/comparative/results/optimized-latest.json \
  --markdown benchmark/comparative/results/optimized-latest.md

# Fast wiring check; keep scratch reports out of results/.
python3 benchmark/comparative/run_comparative_benchmarks.py --repetitions 1 \
  --output build/comparative/quick.json --markdown build/comparative/quick.md
```

The runner prepends `~/.cargo/bin` and the Homebrew prefix to `PATH`; adjust
`runtime_env()` for a different host. It measures
`build/selfhost/ceru-self` by default; set `CERULEAN_SELF` to measure another
build, and run `bootstrap/bootstrap.sh` first. The runner invokes the compiler's
`build --release` without selecting a backend, so it uses the compiler's default
backend (the C-free machine backend on x86-64 Linux, with fallback for programs
outside its subset). Every report records the measured compiler binary hash;
use a compiler built with the desired default backend to reproduce a given
historical record.

## Checked-in results

The reference host is an AMD Ryzen 9 PRO 6950H, Linux 7.0, x86_64. Report
metadata includes compiler hash, host/toolchain versions, raw samples,
confidence intervals, peak RSS, and source hashes.

| Report | Compiler/backend | Result |
|---|---|---|
| [`results/optimized-latest.md`](results/optimized-latest.md) (2026-12-07) | self-hosted **LLVM** backend, sha256 `17dd1d60540dae90…`, 2 warmups, 21 rounds, 3 builds | **1.37× slower** than the per-workload best of C/C++/Rust (1.15× C, 1.19× C++, 1.25× Rust); 176.3× better than the pre-optimization baseline; leads Python, R, PHP, Java, C#, JavaScript and wins `map` and `memory` |
| [`results/llvm-latest.md`](results/llvm-latest.md) (2026-12-04) | **pre-optimization LLVM** backend, sha256 `38ef6b141f47928e…`, 1 warmup, 5 rounds, 1 build | 6.65× slower than the C backend; slower than every baseline |
| [`results/latest.md`](results/latest.md) (2026-12-04) | self-hosted **C** backend, sha256 `15daa9c189e796f8…`, 1 warmup, 5 rounds, 1 build | **28–34× slower** than C/C++/Rust/Go on the geometric mean (0.032× C, 0.031× C++, 0.029× Rust, 0.036× Go); 1.159× faster than Python on the geometric mean, but Python wins all ten Benchmarks Game kernels |

The checked-in reports predate the machine-backend default; no checked-in
comparative report yet measures the current default machine backend. The
headline numbers and historical tables are summarized in
[`../../docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md).

## Method

- Compiled baselines use `-O2` or the language-equivalent release mode:
  `gcc -O2`, `g++ -O2`, `rustc -O`, `go build`, `javac`, `mcs -optimize+`, and
  Cerulean `build --release`.
- Interpreted languages run from source: Python 3.15, Node 24, PHP 8.6, R 4.6.
- Single-threaded workloads are pinned to one CPU; `concurrency` may use up to
  four.
- Internal timers measure only the kernel; external wall time includes process
  startup. `startup` is compared by external wall time because its internal
  timer measures dispatch only.
- The optimized record used two warmups and 21 rotating timed rounds; the
  historical C-backend record used one warmup and five rounds. Reports include
  medians, means, extrema, standard deviation, CV, IQR, MAD, and a 95%
  percentile-bootstrap confidence interval per workload.
- Build time and artifact size are reported separately. Cerulean builds 11
  binaries (10 Benchmarks Game kernels plus systems); other languages build one
  combined binary, so build totals are not directly comparable. Managed-runtime
  artifact sizes exclude the JVM/Mono runtime itself.
- Checksums are independently derived from the algorithms and validated before
  timing; a mismatch aborts the run.

## Fairness notes

- **Regex:** C++ (`std::regex`), Java (`java.util.regex`), JavaScript
  (`RegExp`), C# (`System.Text.RegularExpressions`), PHP (PCRE), and R (PCRE)
  use their standard regex engines. C, Rust, Go, and Cerulean use a small
  custom matcher with identical ordered-alternation semantics because those
  standard libraries lack a regex facility or the measured build avoids
  external packages.
- **C#:** the checked-in baseline uses Mono 6.14, not the .NET 11 SDK. Mono is
  a maintained runtime but older; a future run SHOULD add a modern .NET row.
- **Concurrency:** C, C++, Rust, Go, Java, C#, PHP, R, and Python use four
  threads/processes/forks. JavaScript uses four `worker_threads`; worker
  startup is included in internal timing.
- **JIT/startup:** Java and C# are warmed once, but external startup still
  includes runtime initialization. Python, PHP, Node, and R process startup is
  included in `startup` and excluded from kernel-internal timings.
- **R timer:** R uses `Sys.time()` (microsecond resolution), not
  `proc.time()`'s millisecond resolution.

## Adding a language

1. Add `kernels/<id>/all.<ext>` implementing all 19 domains and printing
   `RESULT <checksum> <nanoseconds>`.
2. Register the build/run command, version command, and concurrency model in
   `LANGUAGES` in `run_comparative_benchmarks.py`.
3. Run `--validate-only`; every checksum must match before timing.
4. Add the language to the documented selection only if it belongs to the
   pre-registered major-language set; otherwise label it as an extended row.
5. Run the full suite and check in `results/latest.{json,md}`.

The schema is [`report.schema.json`](report.schema.json). Sources: the
[TIOBE Index](https://www.tiobe.com/tiobe-index/) and the
[Computer Language Benchmarks Game](https://benchmarksgame-team.pages.debian.net/benchmarksgame/).
