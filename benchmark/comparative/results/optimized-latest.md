# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T00:17:47.586720+00:00
- Self-hosted compiler: `build/autoresearch/ceru-self` (sha256 `bc5775d3ecb60a92`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 101.014 | structured tasks (4 CPUs) |
| Python | 22.821x | 0 | 2471.385 | process pool (4 processes) |
| C | 0.645x | 2 | 53.320 | pthreads (4 threads) |
| Java | 4.800x | 0 | 377.070 | java.lang.Thread (4 threads) |
| C++ | 0.612x | 6 | 68.618 | std::thread (4 threads) |
| C# | 3.814x | 0 | 280.883 | System.Threading.Thread (4 threads) |
| JavaScript | 4.003x | 0 | 236.491 | worker_threads (4 workers) |
| R | 80.655x | 0 | 6083.171 | parallel::mclapply (4 forks) |
| Go | 0.711x | 0 | 60.994 | goroutines (4 workers) |
| Rust | 0.581x | 11 | 49.906 | std::thread (4 threads) |
| PHP | 5.946x | 0 | 601.238 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.209 | 0.884 | 0.876 | 0.770 | 1.520 | 7.831 | 4.936 | 4.298 | 55.591 | 23.539 | 321.775 |
| fannkuch_redux | 1.930 | 1.495 | 1.438 | 1.178 | 1.594 | 8.986 | 7.309 | 9.650 | 70.154 | 25.939 | 540.616 |
| fasta | 9.595 | 4.840 | 4.824 | 4.276 | 6.152 | 10.181 | 10.192 | 10.226 | 102.881 | 22.408 | 417.710 |
| k_nucleotide | 20.701 | 2.054 | 2.038 | 3.087 | 4.130 | 43.239 | 11.114 | 13.231 | 74.670 | 27.649 | 104.606 |
| mandelbrot | 8.338 | 8.251 | 8.204 | 8.215 | 8.532 | 14.177 | 26.482 | 17.268 | 500.733 | 116.283 | 393.922 |
| nbody | 10.452 | 5.365 | 5.120 | 5.087 | 5.850 | 19.829 | 25.999 | 18.012 | 596.720 | 208.001 | 1966.655 |
| pidigits | 1.455 | 0.739 | 0.702 | 0.709 | 0.775 | 7.953 | 4.524 | 11.515 | 24.925 | 8.936 | 171.940 |
| regex_redux | 22.226 | 10.262 | 25.660 | 9.389 | 11.067 | 130.545 | 111.352 | 11.555 | 406.664 | 10.086 | 150.838 |
| reverse_complement | 9.159 | 7.058 | 6.905 | 5.797 | 8.781 | 16.039 | 12.487 | 19.422 | 134.342 | 40.068 | 455.143 |
| spectral_norm | 0.327 | 0.185 | 0.132 | 0.224 | 0.348 | 6.432 | 5.331 | 9.016 | 42.736 | 10.892 | 139.945 |
| startup | 4.703 | 4.544 | 5.549 | 5.243 | 5.710 | 59.159 | 18.762 | 28.332 | 20.407 | 37.125 | 161.297 |
| integer | 1.715 | 1.457 | 3.113 | 1.754 | 1.905 | 4.545 | 6.408 | 6.998 | 179.955 | 17.374 | 267.554 |
| float | 1.013 | 1.022 | 0.997 | 0.987 | 1.065 | 4.810 | 6.176 | 3.059 | 75.947 | 14.707 | 105.633 |
| memory | 0.498 | 0.584 | 0.496 | 0.476 | 0.487 | 3.858 | 3.809 | 6.449 | 7.393 | 2.548 | 23.240 |
| sort | 2.039 | 1.372 | 1.326 | 1.276 | 1.402 | 4.588 | 5.188 | 11.171 | 46.118 | 17.572 | 546.160 |
| text | 0.278 | 0.297 | 0.201 | 0.198 | 0.216 | 4.178 | 3.435 | 3.692 | 5.526 | 1.576 | 42.009 |
| map | 1.518 | 2.313 | 0.499 | 0.655 | 0.786 | 16.554 | 5.348 | 1.846 | 2.886 | 0.861 | 105.324 |
| concurrency | 0.562 | 0.291 | 0.273 | 0.336 | 0.378 | 8.872 | 4.686 | 46.883 | 118.314 | 14.308 | 126.787 |
| io | 0.295 | 0.307 | 0.264 | 0.249 | 0.294 | 5.294 | 7.346 | 3.867 | 5.423 | 1.365 | 42.018 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17429.692 | 1,711,528 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 270.809 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 526.228 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3938.657 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 133.590 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.834 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 415.288 | 4,599,352 |
| PHP | PHP 8.6.0 (cli) (built: Nov 17 2026 14:21:54) (NTS) | 0.000 | 0 |

Skipped: sql (query language, not a general-purpose executable program), visual_basic (no maintained Linux implementation in this environment)

## Method and limitations

- Every workload is implemented once per language with the same constants and checksum; checksums are validated before any timing.
- Compiled languages use release optimization (`-O2` or language equivalent); interpreted languages run from source.
- A single CPU is pinned for single-threaded workloads; concurrency workloads may use four CPUs.
- Internal timers exclude process startup; startup is compared separately by external wall time.
- JVM and Mono JIT warmup is not separately controlled beyond the warmup round; first-run class loading remains part of external startup.
- JavaScript executes the concurrency workload with four `worker_threads`; worker startup is included in the internal timing.
- R and PHP are interpreted; their results include interpreter dispatch overhead. PHP concurrency uses four forks, R uses four `mclapply` forks, and Python uses four processes.
