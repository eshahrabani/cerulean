# Cerulean performance benchmarks

This directory contains three benchmark suites plus the checked-in reports they
produce:

- [`native/`](native/): **Cerulean-only** absolute performance for 10
  Computer Language Benchmarks Game tasks, 9 systems kernels, and 3
  self-hosted compiler workloads. Start here for absolute Cerulean timings.
- [`comparative/`](comparative/): the same 19 workloads in Cerulean and the ten
  major general-purpose languages of the November 2026 TIOBE index, with
  per-language medians and geometric-mean slowdown.
- [`run_benchmarks.py`](run_benchmarks.py) and [`results/`](results/): the legacy
  C/C++/Rust microbenchmark used for the `spec/13-evaluation.md` §13.10.3
  reference-LLVM runtime target.
- [`compiler/`](compiler/): descriptive timings for the self-hosted compiler's
  front end, emission, application builds, tests, and fixpoint.

This file documents the legacy C/C++/Rust microbenchmark in the sections below.
Read [`docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) for the exact provenance and
headline numbers of every checked-in report.

## Current status and provenance

The repository's default x86-64 Linux backend is now the C-free machine
backend. The checked-in cross-language reports predate that switch or measure a
specific retained backend:

- `comparative/results/latest.*` measures the self-hosted **C backend**
  (2026-12-04): about 28–34× slower than C, C++, Rust, and Go on the geometric
  mean, and 1.159× faster than Python.
- `comparative/results/llvm-latest.*` measures the **pre-optimization LLVM
  backend** (2026-12-04): 6.65× slower than the C backend.
- `comparative/results/optimized-latest.*` measures the **optimized LLVM
  backend** (2026-12-07): 1.37× slower than the per-workload best of
  C/C++/Rust (1.15× C, 1.19× C++, 1.25× Rust), and faster than Python, R, PHP,
  Java, C#, and JavaScript on the geometric mean.
- `native/results/latest.*` measures the self-hosted **C backend**
  (2026-12-04) on the Cerulean-only suite.
- `results/latest.*` is the legacy reference-LLVM runtime-target experiment:
  **0.942×** the best C/Rust median, 95% interval **[0.795, 1.073]**.
- `results/selfhost-latest.*` is an older self-hosted C-backend run of the
  9-domain systems suite: 12.114× the best C/Rust baseline (fails the target).

No checked-in comparative report yet measures the current default machine
backend. The records above are performance history, not dominance claims, and
the self-hosted records MUST NOT be substituted for the §13.10.3 reference-LLVM
result.

## Legacy reference-LLVM suite

This suite measures runtime, process startup, build latency, and binary size
across CPU, memory, sorting, text, associative-map, concurrency, and file-I/O
domains. It is **not** the CADS agent-dominance evaluation: it says nothing
about model success, token cost, repair turns, or developer review time.

### Quick start

Requirements:

- Python 3.10+;
- `llc`, `opt`, and a host C/C++ toolchain (`gcc`/`g++` or `clang`/`clang++`);
- a Rust compiler (`rustup`/`rustc`). Cargo is not required.

```bash
# Full run: 21 timed samples per kernel/language, 2 warmups, 5 builds.
python3 benchmark/run_benchmarks.py

# Fast wiring/validation check; keep scratch reports out of results/.
python3 benchmark/run_benchmarks.py --quick --output build/bench/quick.json --markdown build/bench/quick.md

# Build and verify every kernel checksum without timing.
python3 benchmark/run_benchmarks.py --validate-only

# Run a subset.
python3 benchmark/run_benchmarks.py --languages cerulean,c,rust --kernels integer,float,map
```

Reports are written to `benchmark/results/latest.json` (raw samples,
confidence intervals, paired tests, adjusted p-values, effect sizes, build
records, environment) and `benchmark/results/latest.md`. The JSON contract is
[`report.schema.json`](report.schema.json), `cerulean.benchmark.v2`.

The runner builds Cerulean with `ceru build --release` and no explicit backend
flag. The checked-in reference-LLVM record was produced with an LLVM-default
compiler; to reproduce that exact pipeline after the machine-backend switch,
set `CERULEAN_CERU` to a wrapper that selects the LLVM backend. If Rust is not
on `PATH`, the runner also checks `~/.cargo/bin`; override tools with `CC`,
`CXX`, or `RUSTC`. Missing toolchains are an error, not a silently dropped
baseline.

### Standardized domains

Every implementation uses the same constants and algorithms. All binaries are
single-file, all-kernel executables selected by a domain argument; this keeps
process startup and dispatch identical within a language.

| Domain | Category | Workload |
|---|---|---|
| `startup` | startup | Launch, construct capabilities, select `startup`, and exit. |
| `integer` | CPU integer | 2,000,000 iterations of dependent 64-bit arithmetic and modulo. |
| `float` | CPU floating point | 1,000,000 iterations of dependent `f64` arithmetic. |
| `memory` | memory allocation | Allocate, initialize, mutate, and sum 100,000 `i64` elements. |
| `sort` | sorting | Generate and heap-sort 20,000 `i64` values with the same LCG seed. |
| `text` | text/bytes | Hash a fixed 64-byte ASCII pattern for 1,024 rounds. |
| `map` | associative map | Insert/update and look up 10,000 integer-keyed entries. |
| `concurrency` | concurrency | Four independent 100,000-iteration sums, joined task/thread results. |
| `io` | file I/O | Read a deterministic 65,536-byte ASCII file and hash its bytes. |

Checksums are validated before timing; a mismatch fails the run. The I/O
fixture is generated by the runner and is ASCII so Cerulean's `Fs.read_text`
and the byte-oriented baselines read the same contents.

### Method

| Language | Build |
|---|---|
| Cerulean | `ceru build --release`, LLVM `opt default<O2>` + `llc -O2`, runtime `-O2`, `-no-pie`, dead-section elimination (reference-LLVM record) |
| C | `gcc -O2 -std=gnu11 -pthread -DNDEBUG` |
| C++ | `g++ -O2 -std=c++20 -pthread -DNDEBUG` |
| Rust | `rustc -O -C opt-level=2 -C panic=abort --edition 2021` |

No `-march=native`, profile-guided optimization, LTO, or third-party
dependencies are used. Build latency is measured by cleanly rebuilding each
executable; the median of five builds and a descriptive percentile bootstrap
95% interval are reported. Builds are not paired and use a small sample, so
build latency is not assigned a significance test. The `--release` profile
wraps Cerulean `+`, `-`, and `*`; indexing, division, shifts, and memory safety
remain checked.

Each program measures its own kernel with a monotonic clock and prints
`RESULT <checksum> <kernel_elapsed_ns>`; the runner also records external wall
time including startup and dispatch. Runtime tables use the internal
measurement; startup uses external wall time. Each result reports median, mean,
minimum, maximum, standard deviation, standard error, coefficient of variation,
IQR, median absolute deviation, raw samples, and a 10,000-round percentile
bootstrap 95% confidence interval for the median. Warmups are discarded.
Languages run in interleaved, rotating order so CPU-frequency and scheduler
state do not systematically favor one implementation.

Each round is a complete block: every language runs once under the same host
conditions, and samples with the same block index are paired for
Cerulean-versus-baseline comparisons. The primary family is the 18
Cerulean-versus-C and Cerulean-versus-Rust tests across the nine runtime
domains; the nine Cerulean-versus-C++ tests form a separate contextual family.
Reports include median paired ratio and geometric-mean paired ratio,
rank-biserial correlation, 10,000-round percentile bootstrap intervals for
median ratio/difference, exact two-sided Wilcoxon signed-rank tests (sign-flip
distribution, average ranks for ties, zero differences dropped), and
Holm-Bonferroni adjustment within each family. The summary reports an interval
over runtime-domain ratios, resampling domains as units; it reflects
between-domain variation as well as within-kernel sampling error.

Single-threaded kernels are pinned with `taskset` to one allowed CPU; the
concurrency kernel uses the same four allowed CPUs for every language. Use
`--no-pin` when affinity control is unavailable or unsuitable. Builds are not
pinned. The runner records OS, kernel, architecture, CPU model, logical CPU
count, affinity, toolchain versions, git revision, compiler flags, workload
constants, raw sources, all samples/builds/binary sizes, dispersion,
intervals, and statistical method. Run it on an otherwise idle machine; publish
the report file rather than only summarized numbers.

### Current result

[`results/latest.md`](results/latest.md) and `results/latest.json` contain the
checked-in reference-LLVM run: geometric mean **0.942×** the best C/Rust median,
with domain-bootstrap 95% interval **0.795–1.073**. Because the interval
includes parity, the suite-level point-estimate pass is not a claim of a
significant overall win. Of 18 primary Cerulean-vs-C/Rust tests, 3 are
significantly faster after Holm correction, 0 are significantly slower, and 15
are not significant. Startup and build time are reported separately and do not
enter the geometric mean. The report is regenerated, not hand-edited.

### Scope and limitations

- This is a microbenchmark suite, not a general language-performance claim.
- Heap sort, integer/float/text kernels, and concurrency sums use the same
  algorithms across languages. The associative-map kernel uses each language's
  native map implementation (C fixed open-addressing table, C++
  `std::unordered_map`, Rust `std::collections::HashMap`, Cerulean `Map`).
- Workloads are sized to complete in reasonable time; internal timing is
  high-resolution, so faster C/Rust kernels are measured over their full work.
- Rust binaries statically link the Rust standard library by default; binary
  size is an observed artifact size, not a distribution-size comparison. `io`
  measures read throughput only.
- The suite does not measure peak RSS, CPU cycles, cache behavior, or energy.
- Shared/active-host results are not pre-registered evidence; use the
  environment and raw samples to judge noise.
- The exact Wilcoxon test assumes exchangeable signs within paired differences
  under the null. Rotating order and interleaved blocks reduce, but do not
  eliminate, order and drift effects.
- Twenty-one samples detect large shifts reliably but have limited power for
  small effects. Intervals, not only significance stars, are part of the
  result. Do not remove domains or baselines after seeing p-values.
- The summary geometric mean interval resamples runtime domains as units, not
  samples within a kernel.

### Adding a domain

1. Add the same algorithm and constants to all four kernels.
2. Pick a deterministic checksum and add it to `DOMAINS` in the runner.
3. Update this table and the methodology in `spec/13-evaluation.md` §13.10.
4. Run `--validate-only`, then a full run.
5. Update `results/latest.json` and `results/latest.md`.

## Other suites

- [`native/README.md`](native/README.md): Cerulean-only comprehensive suite;
  runner selects `--backend c` by default or `--backend llvm` with
  `--backend llvm`.
- [`comparative/README.md`](comparative/README.md): major-language comparison;
  runner uses the compiler's default backend and records the compiler binary
  hash in every report.
- [`compiler/README.md`](compiler/README.md): self-hosted compiler benchmark
  runner. Its checked-in report predates the machine-backend cutover and still
  checks a C-emission fixpoint.
