# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T04:47:11.723813+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `325af403d8847173`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 83.207 | structured tasks (4 CPUs) |
| Python | 27.888x | 0 | 2460.881 | process pool (4 processes) |
| C | 0.791x | 3 | 53.450 | pthreads (4 threads) |
| Java | 5.861x | 0 | 372.663 | java.lang.Thread (4 threads) |
| C++ | 0.749x | 4 | 68.278 | std::thread (4 threads) |
| C# | 4.693x | 0 | 280.082 | System.Threading.Thread (4 threads) |
| JavaScript | 4.866x | 0 | 236.662 | worker_threads (4 workers) |
| R | 98.452x | 0 | 6044.915 | parallel::mclapply (4 forks) |
| Go | 0.872x | 0 | 60.991 | goroutines (4 workers) |
| Rust | 0.713x | 10 | 49.864 | std::thread (4 threads) |
| PHP | 7.279x | 0 | 600.532 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.097 | 1.023 | 0.848 | 0.764 | 1.516 | 7.778 | 4.939 | 4.009 | 55.439 | 23.557 | 321.422 |
| fannkuch_redux | 1.967 | 1.532 | 1.444 | 1.186 | 1.584 | 9.102 | 7.339 | 9.366 | 69.944 | 26.089 | 536.957 |
| fasta | 7.938 | 4.847 | 4.796 | 4.279 | 6.164 | 10.184 | 10.159 | 10.134 | 103.189 | 22.386 | 418.191 |
| k_nucleotide | 7.584 | 1.995 | 2.027 | 3.115 | 4.153 | 42.431 | 11.133 | 13.455 | 74.191 | 27.558 | 104.049 |
| mandelbrot | 8.376 | 8.330 | 8.180 | 8.230 | 8.519 | 14.135 | 26.425 | 16.652 | 496.907 | 117.108 | 393.301 |
| nbody | 10.423 | 5.372 | 5.108 | 5.092 | 5.883 | 19.640 | 25.971 | 18.454 | 600.067 | 207.309 | 1947.515 |
| pidigits | 1.417 | 0.859 | 0.702 | 0.708 | 0.781 | 7.711 | 4.572 | 11.572 | 24.926 | 8.928 | 170.006 |
| regex_redux | 22.423 | 10.120 | 25.444 | 9.482 | 11.070 | 126.832 | 110.100 | 11.543 | 404.691 | 10.097 | 150.712 |
| reverse_complement | 9.128 | 6.996 | 6.904 | 5.842 | 8.834 | 16.094 | 12.605 | 19.692 | 133.712 | 40.115 | 452.606 |
| spectral_norm | 0.276 | 0.135 | 0.132 | 0.224 | 0.346 | 6.306 | 5.405 | 8.828 | 42.317 | 10.890 | 139.664 |
| startup | 4.808 | 4.415 | 5.538 | 4.998 | 5.616 | 59.236 | 18.894 | 28.668 | 20.597 | 36.966 | 161.582 |
| integer | 1.843 | 1.480 | 3.107 | 1.765 | 1.898 | 4.521 | 6.410 | 6.745 | 176.538 | 17.266 | 265.864 |
| float | 1.007 | 1.023 | 0.991 | 0.990 | 1.075 | 4.782 | 6.175 | 3.057 | 75.012 | 14.745 | 104.858 |
| memory | 0.466 | 0.615 | 0.499 | 0.472 | 0.495 | 3.846 | 3.824 | 6.445 | 7.283 | 2.552 | 23.468 |
| sort | 2.013 | 1.411 | 1.306 | 1.270 | 1.405 | 4.611 | 5.259 | 11.693 | 46.187 | 17.559 | 543.752 |
| text | 0.206 | 0.286 | 0.200 | 0.194 | 0.217 | 4.134 | 3.458 | 3.666 | 5.485 | 1.587 | 42.405 |
| map | 0.284 | 2.435 | 0.509 | 0.657 | 0.762 | 17.436 | 5.333 | 1.667 | 2.903 | 0.866 | 102.371 |
| concurrency | 0.666 | 0.285 | 0.274 | 0.335 | 0.386 | 8.533 | 4.645 | 47.086 | 116.016 | 13.599 | 124.799 |
| io | 0.285 | 0.289 | 0.268 | 0.261 | 0.290 | 5.352 | 7.434 | 3.930 | 5.476 | 1.356 | 41.394 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 18219.678 | 1,787,312 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 280.852 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 546.160 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4068.103 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 143.889 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 42.156 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 419.332 | 4,599,352 |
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
