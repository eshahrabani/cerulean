# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-05T20:14:34.580403+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `eb22c7446ed816e6`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 113.004 | structured tasks (4 CPUs) |
| Python | 21.229x | 0 | 2456.467 | process pool (4 processes) |
| C | 0.594x | 3 | 52.837 | pthreads (4 threads) |
| Java | 4.460x | 0 | 374.268 | java.lang.Thread (4 threads) |
| C++ | 0.568x | 5 | 67.584 | std::thread (4 threads) |
| C# | 3.567x | 0 | 277.098 | System.Threading.Thread (4 threads) |
| JavaScript | 3.566x | 0 | 232.085 | worker_threads (4 workers) |
| R | 74.556x | 0 | 5983.387 | parallel::mclapply (4 forks) |
| Go | 0.664x | 0 | 60.344 | goroutines (4 workers) |
| Rust | 0.540x | 11 | 49.357 | std::thread (4 threads) |
| PHP | 5.518x | 0 | 596.394 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.381 | 0.925 | 0.847 | 0.758 | 1.528 | 7.856 | 4.918 | 3.835 | 55.576 | 23.205 | 315.757 |
| fannkuch_redux | 2.785 | 1.469 | 1.433 | 1.184 | 1.597 | 8.996 | 7.356 | 9.197 | 69.892 | 26.069 | 529.331 |
| fasta | 9.605 | 4.805 | 4.751 | 4.210 | 6.068 | 9.975 | 10.080 | 10.150 | 101.326 | 22.320 | 414.538 |
| k_nucleotide | 21.159 | 2.018 | 2.053 | 3.055 | 4.080 | 42.404 | 11.153 | 12.580 | 74.435 | 27.181 | 102.382 |
| mandelbrot | 8.251 | 8.276 | 8.084 | 8.122 | 8.403 | 13.911 | 26.005 | 16.103 | 496.267 | 114.999 | 392.725 |
| nbody | 12.382 | 5.338 | 5.115 | 5.074 | 5.896 | 19.683 | 26.203 | 18.855 | 600.599 | 207.151 | 1932.737 |
| pidigits | 1.462 | 0.794 | 0.698 | 0.703 | 0.778 | 7.565 | 4.489 | 11.294 | 24.757 | 8.799 | 169.177 |
| regex_redux | 29.573 | 10.170 | 25.310 | 9.414 | 11.064 | 130.949 | 108.223 | 11.582 | 404.505 | 9.998 | 151.806 |
| reverse_complement | 9.392 | 7.005 | 6.774 | 5.750 | 8.626 | 15.659 | 12.355 | 19.130 | 132.804 | 39.868 | 447.002 |
| spectral_norm | 0.322 | 0.138 | 0.133 | 0.225 | 0.343 | 6.520 | 5.378 | 8.226 | 42.367 | 10.845 | 136.015 |
| startup | 4.991 | 4.303 | 5.343 | 4.996 | 5.493 | 58.298 | 18.752 | 28.622 | 20.178 | 36.693 | 157.844 |
| integer | 1.619 | 1.482 | 3.051 | 1.736 | 1.882 | 4.519 | 6.310 | 6.735 | 178.165 | 17.172 | 261.598 |
| float | 1.001 | 1.092 | 0.993 | 0.981 | 1.063 | 4.720 | 6.166 | 2.994 | 74.410 | 14.547 | 103.791 |
| memory | 0.589 | 0.572 | 0.490 | 0.460 | 0.498 | 3.826 | 3.831 | 6.255 | 7.282 | 2.531 | 23.220 |
| sort | 2.875 | 1.312 | 1.287 | 1.259 | 1.383 | 4.542 | 5.174 | 11.463 | 45.319 | 17.331 | 537.345 |
| text | 0.220 | 0.292 | 0.201 | 0.194 | 0.216 | 4.071 | 3.397 | 1.707 | 5.404 | 1.498 | 41.817 |
| map | 1.537 | 2.280 | 0.483 | 0.654 | 0.732 | 16.988 | 5.325 | 1.839 | 2.861 | 0.849 | 101.630 |
| concurrency | 0.563 | 0.282 | 0.275 | 0.332 | 0.403 | 8.467 | 4.666 | 46.880 | 114.919 | 14.004 | 123.808 |
| io | 0.296 | 0.286 | 0.263 | 0.249 | 0.289 | 5.318 | 7.316 | 4.640 | 5.399 | 1.337 | 40.864 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17001.189 | 1,719,720 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 267.306 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 543.813 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3879.462 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 131.772 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 38.995 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 402.615 | 4,599,352 |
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
