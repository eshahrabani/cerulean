# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T04:11:58.943543+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `01f942e82f1cd763`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 84.600 | structured tasks (4 CPUs) |
| Python | 27.411x | 0 | 2462.775 | process pool (4 processes) |
| C | 0.790x | 2 | 53.478 | pthreads (4 threads) |
| Java | 5.776x | 0 | 375.534 | java.lang.Thread (4 threads) |
| C++ | 0.739x | 6 | 68.511 | std::thread (4 threads) |
| C# | 4.600x | 0 | 279.975 | System.Threading.Thread (4 threads) |
| JavaScript | 4.808x | 0 | 235.376 | worker_threads (4 workers) |
| R | 96.539x | 0 | 6034.543 | parallel::mclapply (4 forks) |
| Go | 0.855x | 0 | 60.914 | goroutines (4 workers) |
| Rust | 0.700x | 10 | 49.960 | std::thread (4 threads) |
| PHP | 7.147x | 0 | 600.390 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.109 | 0.971 | 0.854 | 0.764 | 1.515 | 7.832 | 4.909 | 4.347 | 55.430 | 23.587 | 320.447 |
| fannkuch_redux | 1.994 | 1.457 | 1.450 | 1.171 | 1.589 | 9.114 | 7.354 | 9.461 | 70.168 | 25.847 | 536.869 |
| fasta | 7.799 | 4.851 | 4.813 | 4.274 | 6.160 | 10.139 | 10.232 | 10.112 | 102.956 | 22.288 | 416.948 |
| k_nucleotide | 9.152 | 2.034 | 2.033 | 3.119 | 4.143 | 44.199 | 11.146 | 13.138 | 74.761 | 27.604 | 103.655 |
| mandelbrot | 8.290 | 8.241 | 8.146 | 8.271 | 8.536 | 14.216 | 26.332 | 16.609 | 502.661 | 116.834 | 389.702 |
| nbody | 10.476 | 5.463 | 5.151 | 5.096 | 5.872 | 19.598 | 26.104 | 18.764 | 595.747 | 207.772 | 1946.816 |
| pidigits | 1.401 | 0.818 | 0.706 | 0.717 | 0.786 | 7.965 | 4.537 | 11.472 | 24.791 | 8.920 | 170.897 |
| regex_redux | 22.362 | 10.154 | 25.501 | 9.432 | 11.103 | 127.893 | 110.225 | 11.580 | 403.658 | 10.109 | 150.197 |
| reverse_complement | 9.160 | 7.001 | 6.907 | 5.795 | 8.753 | 15.912 | 12.459 | 19.262 | 133.561 | 39.697 | 453.543 |
| spectral_norm | 0.354 | 0.202 | 0.133 | 0.226 | 0.347 | 6.457 | 5.384 | 8.750 | 42.413 | 10.873 | 136.910 |
| startup | 4.767 | 4.561 | 5.654 | 5.165 | 5.636 | 59.617 | 18.951 | 28.746 | 20.396 | 37.148 | 159.976 |
| integer | 1.820 | 1.441 | 3.094 | 1.757 | 1.892 | 4.554 | 6.440 | 6.884 | 178.448 | 17.376 | 265.163 |
| float | 1.000 | 1.035 | 0.990 | 0.991 | 1.062 | 4.764 | 6.168 | 3.012 | 75.319 | 14.779 | 105.500 |
| memory | 0.463 | 0.577 | 0.503 | 0.460 | 0.493 | 3.873 | 3.869 | 6.474 | 7.366 | 2.547 | 23.333 |
| sort | 2.030 | 1.319 | 1.315 | 1.262 | 1.396 | 4.593 | 5.222 | 11.269 | 45.919 | 17.443 | 542.387 |
| text | 0.207 | 0.263 | 0.201 | 0.194 | 0.219 | 4.141 | 3.435 | 3.690 | 5.479 | 1.588 | 42.312 |
| map | 0.274 | 2.438 | 0.520 | 0.676 | 0.739 | 16.933 | 5.332 | 1.866 | 2.900 | 0.857 | 103.959 |
| concurrency | 0.665 | 0.313 | 0.274 | 0.337 | 0.385 | 8.495 | 4.592 | 46.034 | 115.314 | 13.756 | 124.262 |
| io | 0.279 | 0.337 | 0.266 | 0.252 | 0.288 | 5.238 | 7.284 | 3.908 | 5.487 | 1.364 | 41.667 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17868.067 | 1,787,312 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 268.163 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 539.233 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3909.256 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 137.887 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.600 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 411.870 | 4,599,352 |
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
