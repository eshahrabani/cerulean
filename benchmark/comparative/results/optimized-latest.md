# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T20:56:41.398805+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `e3e324690b96bce6`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 77.261 | structured tasks (4 CPUs) |
| Python | 30.279x | 0 | 2444.653 | process pool (4 processes) |
| C | 0.829x | 3 | 52.120 | pthreads (4 threads) |
| Java | 6.274x | 0 | 363.869 | java.lang.Thread (4 threads) |
| C++ | 0.807x | 5 | 67.395 | std::thread (4 threads) |
| C# | 4.977x | 0 | 271.730 | System.Threading.Thread (4 threads) |
| JavaScript | 5.155x | 0 | 227.390 | worker_threads (4 workers) |
| R | 105.163x | 0 | 5921.212 | parallel::mclapply (4 forks) |
| Go | 0.928x | 0 | 59.680 | goroutines (4 workers) |
| Rust | 0.767x | 9 | 49.352 | std::thread (4 threads) |
| PHP | 7.778x | 0 | 584.893 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.832 | 0.947 | 0.820 | 0.757 | 1.401 | 7.634 | 4.748 | 3.775 | 54.162 | 22.664 | 312.961 |
| fannkuch_redux | 1.906 | 1.418 | 1.425 | 1.172 | 1.573 | 8.917 | 7.111 | 9.630 | 69.235 | 25.348 | 524.748 |
| fasta | 6.550 | 4.764 | 4.729 | 4.221 | 6.048 | 9.922 | 9.968 | 10.145 | 102.822 | 22.024 | 410.079 |
| k_nucleotide | 5.055 | 1.952 | 2.027 | 3.084 | 4.092 | 40.884 | 10.802 | 12.409 | 74.661 | 27.113 | 101.278 |
| mandelbrot | 8.151 | 8.231 | 8.051 | 8.126 | 8.408 | 13.892 | 25.906 | 16.185 | 499.161 | 115.388 | 390.588 |
| nbody | 10.125 | 5.250 | 5.074 | 5.053 | 5.841 | 19.326 | 25.523 | 16.610 | 591.852 | 201.226 | 1913.373 |
| pidigits | 1.376 | 0.720 | 0.695 | 0.711 | 0.780 | 7.609 | 4.344 | 11.255 | 24.749 | 8.833 | 167.764 |
| regex_redux | 22.281 | 9.983 | 25.022 | 9.375 | 10.954 | 124.895 | 106.967 | 11.150 | 399.445 | 10.049 | 146.915 |
| reverse_complement | 7.855 | 6.883 | 6.776 | 5.691 | 8.583 | 15.626 | 12.183 | 17.366 | 132.959 | 38.882 | 445.039 |
| spectral_norm | 0.262 | 0.145 | 0.131 | 0.220 | 0.339 | 6.177 | 5.183 | 9.352 | 42.108 | 10.720 | 135.622 |
| startup | 5.518 | 4.590 | 5.665 | 5.141 | 5.375 | 57.580 | 17.929 | 27.328 | 19.639 | 34.681 | 152.924 |
| integer | 1.816 | 1.400 | 3.051 | 1.756 | 1.871 | 4.450 | 6.163 | 6.965 | 181.089 | 17.289 | 261.207 |
| float | 0.986 | 1.013 | 0.984 | 0.989 | 1.060 | 4.749 | 5.996 | 2.933 | 73.960 | 14.394 | 103.156 |
| memory | 0.419 | 0.517 | 0.460 | 0.419 | 0.449 | 3.791 | 3.718 | 6.249 | 7.333 | 2.442 | 22.504 |
| sort | 1.978 | 1.295 | 1.282 | 1.247 | 1.393 | 4.466 | 5.024 | 11.223 | 44.616 | 17.201 | 533.716 |
| text | 0.202 | 0.241 | 0.200 | 0.193 | 0.216 | 4.036 | 3.320 | 3.546 | 5.415 | 1.526 | 41.000 |
| map | 0.229 | 2.171 | 0.469 | 0.618 | 0.591 | 16.429 | 5.136 | 1.548 | 2.866 | 0.834 | 98.965 |
| concurrency | 0.448 | 0.315 | 0.271 | 0.329 | 0.420 | 8.405 | 4.601 | 45.878 | 113.147 | 12.944 | 119.498 |
| io | 0.273 | 0.284 | 0.262 | 0.248 | 0.285 | 5.082 | 7.106 | 3.842 | 5.433 | 1.337 | 39.873 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17779.293 | 1,795,816 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 264.464 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 524.189 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3866.199 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 130.798 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 39.103 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 403.613 | 4,599,352 |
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
