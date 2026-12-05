# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-05T17:21:48.386426+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `9181001376ca9cb0`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 159.149 | structured tasks (4 CPUs) |
| Python | 18.536x | 0 | 2526.567 | process pool (4 processes) |
| C | 0.503x | 3 | 53.943 | pthreads (4 threads) |
| Java | 3.936x | 0 | 387.577 | java.lang.Thread (4 threads) |
| C++ | 0.497x | 5 | 69.644 | std::thread (4 threads) |
| C# | 3.107x | 0 | 287.011 | System.Threading.Thread (4 threads) |
| JavaScript | 3.216x | 0 | 241.052 | worker_threads (4 workers) |
| R | 66.141x | 0 | 6303.850 | parallel::mclapply (4 forks) |
| Go | 0.563x | 0 | 61.818 | goroutines (4 workers) |
| Rust | 0.475x | 10 | 50.943 | std::thread (4 threads) |
| PHP | 4.806x | 0 | 620.285 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.330 | 0.880 | 0.880 | 0.804 | 1.494 | 8.061 | 5.010 | 3.790 | 56.188 | 23.886 | 329.834 |
| fannkuch_redux | 4.612 | 1.559 | 1.453 | 1.213 | 1.630 | 9.368 | 7.588 | 9.868 | 73.979 | 26.754 | 570.236 |
| fasta | 10.418 | 4.900 | 4.843 | 4.362 | 6.294 | 10.313 | 10.332 | 10.275 | 105.461 | 23.005 | 426.838 |
| k_nucleotide | 40.980 | 2.000 | 2.078 | 3.159 | 4.227 | 44.746 | 11.362 | 12.589 | 76.706 | 28.228 | 107.802 |
| mandelbrot | 8.459 | 8.364 | 8.394 | 8.488 | 8.801 | 14.517 | 26.990 | 18.004 | 507.729 | 120.780 | 430.416 |
| nbody | 12.938 | 5.490 | 5.254 | 5.234 | 6.036 | 20.139 | 26.694 | 18.265 | 607.699 | 216.800 | 2037.231 |
| pidigits | 1.259 | 0.755 | 0.717 | 0.736 | 0.798 | 8.224 | 4.732 | 11.700 | 25.477 | 9.065 | 176.291 |
| regex_redux | 49.088 | 10.306 | 26.095 | 9.576 | 11.315 | 133.094 | 112.827 | 11.644 | 417.353 | 10.356 | 153.113 |
| reverse_complement | 11.948 | 7.126 | 7.003 | 5.840 | 8.917 | 16.182 | 12.577 | 19.916 | 136.451 | 40.995 | 458.557 |
| spectral_norm | 0.365 | 0.150 | 0.141 | 0.223 | 0.350 | 6.656 | 5.534 | 9.374 | 44.081 | 11.323 | 144.202 |
| startup | 4.502 | 4.563 | 5.490 | 5.166 | 5.499 | 60.389 | 19.765 | 28.154 | 20.740 | 37.473 | 165.920 |
| integer | 1.856 | 1.572 | 3.133 | 1.817 | 1.924 | 4.594 | 6.497 | 6.848 | 185.896 | 17.825 | 270.819 |
| float | 1.082 | 1.031 | 1.009 | 1.018 | 1.084 | 5.055 | 6.293 | 3.369 | 75.935 | 15.209 | 107.754 |
| memory | 1.466 | 0.533 | 0.497 | 0.469 | 0.494 | 4.007 | 3.947 | 6.422 | 7.753 | 2.542 | 24.222 |
| sort | 3.201 | 1.349 | 1.344 | 1.297 | 1.449 | 4.997 | 5.366 | 11.670 | 47.567 | 17.973 | 569.276 |
| text | 0.211 | 0.222 | 0.206 | 0.200 | 0.230 | 4.311 | 3.568 | 3.612 | 5.604 | 1.541 | 43.828 |
| map | 1.527 | 2.530 | 0.502 | 0.650 | 0.632 | 18.419 | 5.457 | 1.727 | 2.935 | 0.892 | 112.005 |
| concurrency | 0.574 | 0.333 | 0.332 | 0.425 | 0.334 | 8.944 | 4.966 | 49.070 | 123.422 | 14.266 | 132.002 |
| io | 0.332 | 0.281 | 0.272 | 0.265 | 0.308 | 5.560 | 7.507 | 4.755 | 5.587 | 1.374 | 43.506 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 24274.617 | 1,743,104 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 357.914 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 669.685 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4953.903 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 142.742 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.771 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 421.797 | 4,599,352 |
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
