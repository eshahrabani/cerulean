# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T02:31:52.800737+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `d65553328c1fb057`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 88.495 | structured tasks (4 CPUs) |
| Python | 26.846x | 0 | 2480.006 | process pool (4 processes) |
| C | 0.748x | 3 | 53.454 | pthreads (4 threads) |
| Java | 5.668x | 0 | 375.518 | java.lang.Thread (4 threads) |
| C++ | 0.720x | 5 | 68.669 | std::thread (4 threads) |
| C# | 4.519x | 0 | 281.770 | System.Threading.Thread (4 threads) |
| JavaScript | 4.686x | 0 | 236.166 | worker_threads (4 workers) |
| R | 95.672x | 0 | 6120.646 | parallel::mclapply (4 forks) |
| Go | 0.835x | 0 | 61.142 | goroutines (4 workers) |
| Rust | 0.683x | 9 | 49.936 | std::thread (4 threads) |
| PHP | 6.997x | 0 | 600.125 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.304 | 0.904 | 0.865 | 0.772 | 1.511 | 8.022 | 4.991 | 3.841 | 55.724 | 23.909 | 325.296 |
| fannkuch_redux | 1.981 | 1.568 | 1.450 | 1.192 | 1.607 | 9.033 | 7.477 | 9.449 | 70.664 | 26.019 | 547.923 |
| fasta | 7.847 | 4.827 | 4.821 | 4.308 | 6.195 | 10.346 | 10.255 | 10.157 | 102.759 | 22.365 | 420.963 |
| k_nucleotide | 13.246 | 2.026 | 2.050 | 3.124 | 4.174 | 43.181 | 11.208 | 13.088 | 75.075 | 27.864 | 105.739 |
| mandelbrot | 8.320 | 8.319 | 8.191 | 8.276 | 8.514 | 14.183 | 26.521 | 16.651 | 505.338 | 114.970 | 396.907 |
| nbody | 10.374 | 5.427 | 5.141 | 5.156 | 5.950 | 19.777 | 26.202 | 18.520 | 600.269 | 207.075 | 1962.458 |
| pidigits | 1.469 | 0.725 | 0.703 | 0.710 | 0.785 | 8.026 | 4.604 | 11.666 | 25.001 | 8.972 | 175.629 |
| regex_redux | 22.199 | 10.215 | 25.659 | 9.551 | 11.252 | 126.188 | 110.467 | 11.537 | 406.901 | 10.185 | 153.868 |
| reverse_complement | 9.146 | 7.073 | 6.860 | 5.814 | 8.827 | 15.895 | 12.640 | 17.231 | 135.033 | 40.320 | 457.108 |
| spectral_norm | 0.318 | 0.169 | 0.134 | 0.226 | 0.346 | 6.243 | 5.445 | 9.520 | 42.608 | 10.861 | 141.292 |
| startup | 4.659 | 4.545 | 5.621 | 4.843 | 5.419 | 60.114 | 19.233 | 29.274 | 20.288 | 37.518 | 165.258 |
| integer | 1.645 | 1.519 | 3.125 | 1.766 | 1.900 | 4.586 | 6.403 | 6.129 | 180.501 | 17.439 | 269.713 |
| float | 1.000 | 1.016 | 0.998 | 0.994 | 1.071 | 4.836 | 6.203 | 3.666 | 75.455 | 14.777 | 106.847 |
| memory | 0.458 | 0.534 | 0.503 | 0.464 | 0.488 | 3.907 | 3.857 | 6.368 | 7.439 | 2.572 | 23.602 |
| sort | 2.054 | 1.325 | 1.306 | 1.283 | 1.425 | 4.606 | 5.239 | 11.204 | 46.500 | 17.607 | 549.673 |
| text | 0.249 | 0.256 | 0.202 | 0.196 | 0.217 | 4.104 | 3.424 | 3.649 | 5.483 | 1.600 | 43.342 |
| map | 0.293 | 2.408 | 0.498 | 0.670 | 0.796 | 18.253 | 5.449 | 1.637 | 2.925 | 0.869 | 106.080 |
| concurrency | 0.649 | 0.290 | 0.274 | 0.339 | 0.373 | 8.872 | 4.685 | 47.828 | 116.537 | 13.835 | 127.251 |
| io | 0.283 | 0.308 | 0.268 | 0.252 | 0.291 | 5.344 | 7.468 | 4.750 | 5.506 | 1.368 | 41.697 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17922.460 | 1,732,152 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 266.546 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 553.112 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4015.900 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 139.099 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 39.622 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 420.262 | 4,599,352 |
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
