# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-07T02:47:43.701297+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `548de0ec3baca37e`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 73.265 | structured tasks (4 CPUs) |
| Python | 31.567x | 0 | 2479.365 | process pool (4 processes) |
| C | 0.858x | 3 | 52.043 | pthreads (4 threads) |
| Java | 6.536x | 0 | 359.467 | java.lang.Thread (4 threads) |
| C++ | 0.837x | 5 | 67.260 | std::thread (4 threads) |
| C# | 5.149x | 0 | 271.224 | System.Threading.Thread (4 threads) |
| JavaScript | 5.359x | 0 | 224.511 | worker_threads (4 workers) |
| R | 108.593x | 0 | 5903.922 | parallel::mclapply (4 forks) |
| Go | 0.963x | 0 | 59.579 | goroutines (4 workers) |
| Rust | 0.793x | 10 | 49.039 | std::thread (4 threads) |
| PHP | 8.053x | 0 | 584.706 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.791 | 0.858 | 0.823 | 0.749 | 1.396 | 7.837 | 4.726 | 3.717 | 54.503 | 22.834 | 309.153 |
| fannkuch_redux | 1.973 | 1.427 | 1.434 | 1.169 | 1.575 | 9.082 | 7.143 | 9.061 | 69.810 | 25.346 | 527.267 |
| fasta | 6.441 | 4.722 | 4.711 | 4.184 | 6.004 | 9.889 | 9.873 | 10.126 | 101.255 | 21.762 | 407.222 |
| k_nucleotide | 3.315 | 2.008 | 2.022 | 3.042 | 4.060 | 41.982 | 10.815 | 12.241 | 73.568 | 26.702 | 99.506 |
| mandelbrot | 8.135 | 8.117 | 7.987 | 8.104 | 8.400 | 13.728 | 25.690 | 16.105 | 503.257 | 114.591 | 389.430 |
| nbody | 8.873 | 5.307 | 5.086 | 5.026 | 5.790 | 19.232 | 25.609 | 16.447 | 625.960 | 202.673 | 1915.736 |
| pidigits | 1.362 | 0.715 | 0.692 | 0.705 | 0.771 | 7.734 | 4.341 | 10.863 | 24.825 | 8.819 | 167.578 |
| regex_redux | 21.561 | 9.968 | 25.098 | 9.302 | 10.964 | 120.153 | 106.939 | 9.944 | 398.289 | 9.963 | 147.566 |
| reverse_complement | 7.819 | 6.904 | 6.721 | 5.661 | 8.562 | 15.486 | 12.143 | 17.474 | 132.800 | 38.908 | 441.973 |
| spectral_norm | 0.263 | 0.148 | 0.132 | 0.222 | 0.339 | 6.458 | 5.174 | 8.899 | 42.591 | 10.723 | 135.139 |
| startup | 5.638 | 4.629 | 5.580 | 5.106 | 5.441 | 56.454 | 18.127 | 26.800 | 19.713 | 34.542 | 152.374 |
| integer | 1.599 | 1.453 | 3.051 | 1.739 | 1.882 | 4.450 | 6.122 | 6.856 | 181.246 | 17.090 | 260.802 |
| float | 0.989 | 1.039 | 0.975 | 0.983 | 1.060 | 4.694 | 5.923 | 2.915 | 74.516 | 14.467 | 102.532 |
| memory | 0.417 | 0.506 | 0.457 | 0.410 | 0.439 | 3.862 | 3.694 | 6.256 | 7.481 | 2.415 | 22.073 |
| sort | 1.942 | 1.290 | 1.282 | 1.259 | 1.384 | 4.419 | 4.979 | 11.773 | 44.046 | 17.344 | 527.744 |
| text | 0.215 | 0.230 | 0.201 | 0.190 | 0.213 | 4.067 | 3.291 | 3.566 | 5.487 | 1.511 | 40.078 |
| map | 0.221 | 2.120 | 0.480 | 0.602 | 0.584 | 16.573 | 5.103 | 1.793 | 2.823 | 0.830 | 97.606 |
| concurrency | 0.441 | 0.326 | 0.271 | 0.337 | 0.422 | 8.282 | 4.520 | 45.175 | 111.802 | 12.861 | 120.928 |
| io | 0.270 | 0.275 | 0.257 | 0.248 | 0.291 | 5.086 | 7.011 | 4.502 | 5.394 | 1.324 | 39.217 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 18186.382 | 1,826,280 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 268.738 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 527.196 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3840.687 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 133.124 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 37.470 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 401.253 | 4,599,352 |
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
