# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T22:44:28.398141+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `78e09bf00fe16b88`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 3 | 77.001 | structured tasks (4 CPUs) |
| Python | 30.548x | 0 | 2467.834 | process pool (4 processes) |
| C | 0.832x | 3 | 52.751 | pthreads (4 threads) |
| Java | 6.334x | 0 | 362.629 | java.lang.Thread (4 threads) |
| C++ | 0.811x | 5 | 67.915 | std::thread (4 threads) |
| C# | 5.015x | 0 | 273.877 | System.Threading.Thread (4 threads) |
| JavaScript | 5.155x | 0 | 227.196 | worker_threads (4 workers) |
| R | 105.479x | 0 | 5940.659 | parallel::mclapply (4 forks) |
| Go | 0.933x | 0 | 59.901 | goroutines (4 workers) |
| Rust | 0.770x | 8 | 49.657 | std::thread (4 threads) |
| PHP | 7.811x | 0 | 587.863 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.825 | 0.840 | 0.821 | 0.763 | 1.424 | 7.687 | 4.772 | 3.806 | 54.444 | 22.720 | 314.935 |
| fannkuch_redux | 1.910 | 1.481 | 1.438 | 1.185 | 1.589 | 9.076 | 7.247 | 9.077 | 69.685 | 25.548 | 527.363 |
| fasta | 6.601 | 4.816 | 4.732 | 4.235 | 6.102 | 9.983 | 9.959 | 10.170 | 102.400 | 22.067 | 412.106 |
| k_nucleotide | 5.006 | 1.953 | 2.049 | 3.075 | 4.112 | 41.978 | 10.982 | 12.305 | 74.052 | 27.292 | 101.492 |
| mandelbrot | 8.200 | 8.180 | 8.057 | 8.188 | 8.464 | 13.944 | 26.027 | 16.425 | 507.221 | 115.456 | 389.537 |
| nbody | 10.213 | 5.320 | 5.097 | 5.103 | 5.871 | 19.463 | 25.957 | 17.019 | 599.626 | 203.337 | 1919.939 |
| pidigits | 1.373 | 0.727 | 0.693 | 0.711 | 0.786 | 7.706 | 4.383 | 11.195 | 24.834 | 8.853 | 169.500 |
| regex_redux | 21.795 | 10.045 | 25.362 | 9.410 | 11.016 | 120.993 | 107.879 | 10.477 | 402.240 | 10.088 | 146.666 |
| reverse_complement | 7.875 | 6.963 | 6.817 | 5.716 | 8.624 | 15.650 | 12.252 | 18.008 | 134.548 | 39.193 | 445.558 |
| spectral_norm | 0.268 | 0.141 | 0.132 | 0.222 | 0.344 | 6.293 | 5.226 | 9.205 | 42.611 | 10.798 | 136.616 |
| startup | 5.609 | 5.062 | 5.711 | 5.244 | 5.271 | 57.627 | 17.912 | 27.055 | 19.865 | 34.465 | 152.732 |
| integer | 1.813 | 1.416 | 3.066 | 1.767 | 1.875 | 4.491 | 6.210 | 7.081 | 180.824 | 17.191 | 261.565 |
| float | 0.982 | 1.001 | 0.984 | 0.987 | 1.068 | 4.733 | 6.037 | 2.988 | 76.464 | 14.486 | 103.680 |
| memory | 0.418 | 0.474 | 0.463 | 0.419 | 0.445 | 3.783 | 3.735 | 6.225 | 7.358 | 2.457 | 22.267 |
| sort | 1.984 | 1.305 | 1.290 | 1.247 | 1.398 | 4.524 | 5.063 | 10.966 | 45.030 | 17.269 | 536.784 |
| text | 0.204 | 0.244 | 0.202 | 0.191 | 0.215 | 4.047 | 3.311 | 3.613 | 5.555 | 1.532 | 40.730 |
| map | 0.232 | 2.157 | 0.468 | 0.620 | 0.582 | 16.614 | 5.136 | 1.547 | 2.871 | 0.841 | 99.256 |
| concurrency | 0.421 | 0.315 | 0.273 | 0.328 | 0.426 | 8.947 | 4.655 | 46.079 | 112.718 | 12.937 | 119.813 |
| io | 0.272 | 0.311 | 0.259 | 0.246 | 0.288 | 5.089 | 7.135 | 3.956 | 5.489 | 1.332 | 40.120 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17738.128 | 1,795,816 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 261.448 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 540.185 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3869.792 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 133.760 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.672 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 402.752 | 4,599,352 |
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
