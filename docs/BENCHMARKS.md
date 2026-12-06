# Comparative benchmarks: LLVM-backed self-hosted compiler

## Optimized result (2026-12-06)

The compiler was optimized through the repository's autoresearch loop. The
current 11-language, 19-workload run used the self-hosted LLVM backend
(compiler sha256 `bc5775d3ecb60a92…`) with two warmups, 21 timed rounds, and
three builds per source; every checksum was validated before timing. Raw
samples, intervals, source hashes, and toolchain versions are in
[`optimized-latest.md`](../benchmark/comparative/results/optimized-latest.md).

| Metric | Pre-optimization | Current | Improvement |
|---|---:|---:|---:|
| Geometric mean vs fastest compiled per workload | 241.65× | **1.89×** | 127.9× |
| Geometric mean vs C | 197.95× | 1.55× | 127.7× |
| Geometric mean vs C++ | 211.64× | 1.63× | 129.5× |
| Geometric mean vs Rust | 222.20× | 1.72× | 129.1× |
| Worst workload | 2,099.32× (spectral_norm) | 10.16× (k_nucleotide) | — |
| Sum of the 19 medians | 20,357.8 ms | 101.0 ms | 201.5× |

| Compiled baseline | Geometric-mean slowdown vs Cerulean | Times faster than Cerulean | Sum of medians |
|---|---:|---:|---:|
| Rust | 0.581x | 1.72× | 49.9 ms |
| C++ | 0.612x | 1.63× | 68.6 ms |
| C | 0.645x | 1.55× | 53.3 ms |
| Go | 0.711x | 1.41× | 61.0 ms |
| Best of the three C/C++/Rust per workload | 0.529x | 1.89× | — |
| **Cerulean (LLVM)** | **1.000x** | **1×** | **101.0 ms** |

| Workload | Cerulean LLVM (ms) | Fastest baseline | Baseline (ms) | Cerulean × slower |
|---|---:|---|---:|---:|
| binary_trees | 4.21 | Rust | 0.770 | 5.47× |
| fannkuch_redux | 1.93 | Rust | 1.178 | 1.64× |
| fasta | 9.60 | Rust | 4.276 | 2.24× |
| k_nucleotide | 20.70 | C++ | 2.038 | 10.16× |
| mandelbrot | 8.34 | C++ | 8.204 | 1.02× |
| nbody | 10.45 | Rust | 5.087 | 2.05× |
| pidigits | 1.46 | C++ | 0.702 | 2.07× |
| regex_redux | 22.23 | Rust | 9.389 | 2.37× |
| reverse_complement | 9.16 | Rust | 5.797 | 1.58× |
| spectral_norm | 0.327 | C++ | 0.132 | 2.48× |
| startup | 4.70 | C | 4.544 | 1.04× |
| integer | 1.72 | C | 1.457 | 1.18× |
| float | 1.01 | Rust | 0.987 | 1.03× |
| memory | 0.498 | Rust | 0.476 | 1.04× |
| sort | 2.04 | Rust | 1.276 | 1.60× |
| text | 0.278 | Rust | 0.198 | 1.40× |
| map | 1.52 | C++ | 0.499 | 3.04× |
| concurrency | 0.562 | C++ | 0.273 | 2.06× |
| io | 0.295 | Rust | 0.249 | 1.18× |

The geometric mean is 1.89× behind the per-workload best of C, C++, and
Rust; C, C++, Rust, and Go remain faster on the geometric mean. Cerulean now
leads Python, R, PHP, Java, C#, and JavaScript on the same measure. This is a
performance record, not a runtime-dominance claim. The remaining largest gaps
are `k_nucleotide`, where Cerulean slices `Text` map keys while C and Rust
encode k-mers as integers, and dynamic-container kernels such as
`binary_trees`, `map`, `regex_redux`, and `spectral_norm`.

The canonical 5-round, 11-language pre-optimization report follows. Its
historical tables are retained unchanged.

## Canonical pre-optimization report

This report was measured on 2026-12-04 on an AMD Ryzen 9 PRO 6950H (Linux 7.0,
x86_64, 16 CPUs) with the pre-optimization self-hosted compiler at
`build/selfhost/ceru-self` (sha256 `38ef6b141f47928e`). `build`/`run` default
to the self-hosted textual LLVM IR backend: `llc` assembles the IR and the
host linker links the checked-in C runtime. See the optimized result above for
the current figures.

Raw report: [`benchmark/comparative/results/llvm-latest.md`](../benchmark/comparative/results/llvm-latest.md)
and [`.json`](../benchmark/comparative/results/llvm-latest.json) (samples,
confidence intervals, peak RSS, source hashes, toolchain versions). The earlier
C-backend measurement remains in
[`results/latest.md`](../benchmark/comparative/results/latest.md).

## Method

The fixed comparative suite: 19 workloads (ten Computer Language Benchmarks
Game tasks plus startup, integer, float, memory, sort, text, map, concurrency,
io) implemented with identical constants and checksums in Cerulean and the ten
general-purpose languages of the November 2026 TIOBE top 12 (SQL and Visual
Basic excluded by the suite's pre-registered rule). The current run used two
warmups, 21 timed rounds, and three builds per source; the historical
canonical run used one warmup, five rounds, and one build per source. Every
checksum is validated before timing.
Single-threaded workloads are pinned to one CPU; concurrency workloads may use
four. Startup uses external wall time; all other workloads use each
implementation's internal monotonic timer.

**All 209 language/workload checksums passed**, including the LLVM-built
Cerulean binaries.

## Pre-optimization headline

The LLVM backend was correct on the full suite but **6.65× slower than the
C backend** before the optimization pass (geometric mean of the per-workload
ratios; sum of medians 20.4 s vs 4.3 s). It was slower than every baseline:

- **1.6× slower than R** and **5.7× slower than Python** on the geometric mean.
- **190–230× slower than Rust, C, C++, and Go.**
- **22–35× slower than PHP, Java, JavaScript, and C# (Mono).**
- Near parity only on `startup` (1.1× behind the fastest baseline).

This measured the pre-optimization handle-based lowering, not the LLVM
optimizer. It was a correctness-first bootstrap backend and made **no
runtime-dominance claim** for the self-hosted compiler.

## Language ranking

Lower is faster; `1.000x` is Cerulean. A value of `0.005x` means the language's
median is about 200× faster. Sum of medians is the sum of the 19 per-workload
medians, not suite wall time.

| Language | Version | Geometric-mean slowdown vs Cerulean | Sum of medians (ms) | Wins |
|---|---|---:|---:|---:|
| Rust | rustc 1.100.1 | 0.004x | 48.4 | 9 |
| C++ | g++ 15.2.0 | 0.005x | 67.0 | 8 |
| C | gcc 15.2.0 | 0.005x | 52.1 | 2 |
| Go | go1.26.8 | 0.005x | 59.3 | 0 |
| C# | Mono 6.14.1 | 0.029x | 269.8 | 0 |
| JavaScript | Node 24.19.0 | 0.031x | 227.8 | 0 |
| Java | OpenJDK 21.0.13 | 0.037x | 361.9 | 0 |
| PHP | PHP 8.6.0 | 0.045x | 590.9 | 0 |
| Python | CPython 3.15.2 | 0.175x | 2393.3 | 0 |
| R | R 4.6.2 | 0.612x | 5904.8 | 0 |
| **Cerulean (LLVM)** | **ceru-self 0.1.0** | **1.000x** | **20445.1** | **0** |

No workload is won by the LLVM backend. `startup` is the only near-tie; the
compiled baselines win the CPU-bound kernels and Rust/C++ split the rest.

## Per-workload medians

Cerulean is the LLVM backend. "Fastest baseline" is the best of the ten
comparison languages for that workload; "× slower" is Cerulean divided by that
baseline.

| Workload | Cerulean LLVM (ms) | Fastest baseline | Baseline (ms) | Cerulean × slower |
|---|---:|---|---:|---:|
| binary_trees | 329.33 | Rust | 0.77 | 426× |
| fannkuch_redux | 920.64 | Rust | 1.17 | 785× |
| fasta | 1,224.42 | Rust | 4.20 | 292× |
| k_nucleotide | 862.57 | C | 1.95 | 441× |
| mandelbrot | 3,334.86 | C++ | 8.10 | 412× |
| nbody | 4,235.95 | C++ | 5.05 | 838× |
| pidigits | 316.37 | C++ | 0.70 | 451× |
| regex_redux | 6,043.66 | Rust | 9.41 | 642× |
| reverse_complement | 1,052.83 | Rust | 5.69 | 185× |
| spectral_norm | 272.48 | C++ | 0.13 | 2,051× |
| startup | 4.66 | Rust | 4.09 | 1.1× |
| integer | 819.12 | C | 1.54 | 532× |
| float | 441.00 | C++ | 0.98 | 452× |
| memory | 33.16 | Rust | 0.40 | 82× |
| sort | 390.58 | C++ | 1.27 | 307× |
| text | 34.46 | Rust | 0.19 | 179× |
| map | 14.36 | C++ | 0.49 | 29× |
| concurrency | 79.95 | C++ | 0.27 | 295× |
| io | 34.73 | Rust | 0.24 | 145× |

## LLVM backend vs C backend

The same suite previously measured the C backend. The LLVM backend regresses
most on scalar arithmetic and concurrency-adjacent paths:

| Workload | C backend (ms) | LLVM backend (ms) | LLVM / C |
|---|---:|---:|---:|
| float | 0.97 | 441.00 | 452.6× |
| integer | 16.95 | 819.12 | 48.3× |
| concurrency | 5.63 | 79.95 | 14.2× |
| sort | 42.81 | 390.58 | 9.1× |
| memory | 4.30 | 33.16 | 7.7× |
| io | 6.77 | 34.73 | 5.1× |
| startup | 4.62 | 4.66 | 1.0× |

Across all 19 workloads the LLVM/C geometric mean is **6.65×**. The remaining
CLBG kernels sit at 3.7–4.7×; `startup` is unchanged. Rebuilding the systems
kernel with the current compiler's `--backend c` reproduces the checked-in C
medians (float 0.95 ms, integer 16.9 ms, sort 41.6 ms, memory 4.1 ms, io
6.6–7.3 ms), so the gap is the lowering, not a different C code generator.

## Why the gap

The LLVM backend lowers every Cerulean value to a heap handle and calls the
dynamic runtime for each operation. Locals are one-element cells, every read
copies the handle (`crh_cell_get`), and every binary operator goes through
`crh_binary`; there is no native scalar representation or inline fast path.
The C backend keeps values in by-value `CrValue` structs and uses inline
`cr_add`/`cr_lt` fast paths for primitives. The float loop exercises exactly
that difference: 1M boxed additions cost 452× the C backend's inline path.

Closing this required native scalar locals, unboxed arithmetic, and direct
container fast paths in the LLVM lowering. The optimization pass addressed a
large part of this with stack-slot scalar values, checked numeric fast paths,
stack-allocated local cells, interned field names, fused `get`/`set`/`push`
accessors, and arena allocation; the remaining gap is structural: heap value
structs, boxed scalar returns, and the dynamic text runtime.

## Reproduce

For the optimized 19-workload C/C++/Rust measurement:

```bash
bash autoresearch.sh
```

The following commands regenerate the current 11-language report. The
checked-in `llvm-latest.*` files remain the pre-optimization record;
`latest.*` is the historical C-backend record.

```bash
bootstrap/bootstrap.sh

python3 benchmark/comparative/run_comparative_benchmarks.py \
  --warmups 2 --repetitions 21 --build-repetitions 3 \
  --output benchmark/comparative/results/optimized-latest.json \
  --markdown benchmark/comparative/results/optimized-latest.md
```

`--validate-only` builds and checksum-checks every language/workload without
timing. The C-backend numbers in the comparison come from the checked-in
`results/latest.*`, generated when the C backend was the default; the runner
uses the compiler's default backend, which is now LLVM.

## Limits

- One host and one run series; medians and bootstrap intervals are in the raw
  report, but the numbers are not a cross-machine claim.
- C# uses Mono; Java and Mono pay JIT warmup beyond the single warmup round.
  Interpreted languages run from source.
- This is the comparative suite, not the CADS dominance evaluation of
  [`spec/13-evaluation.md`](../spec/13-evaluation.md).
- The dynamic runtime and handle-based lowering dominate the result; the LLVM
  optimizer cannot recover the C backend's inline scalar fast paths.
