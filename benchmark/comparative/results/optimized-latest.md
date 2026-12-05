# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-05T19:21:19.118040+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `6e9a43ea8059c28b`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 119.803 | structured tasks (4 CPUs) |
| Python | 20.621x | 0 | 2459.879 | process pool (4 processes) |
| C | 0.589x | 3 | 53.508 | pthreads (4 threads) |
| Java | 4.331x | 0 | 369.562 | java.lang.Thread (4 threads) |
| C++ | 0.554x | 5 | 68.384 | std::thread (4 threads) |
| C# | 3.486x | 0 | 280.997 | System.Threading.Thread (4 threads) |
| JavaScript | 3.572x | 0 | 235.316 | worker_threads (4 workers) |
| R | 72.974x | 0 | 6049.435 | parallel::mclapply (4 forks) |
| Go | 0.645x | 0 | 60.918 | goroutines (4 workers) |
| Rust | 0.526x | 11 | 49.739 | std::thread (4 threads) |
| PHP | 5.362x | 0 | 599.267 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.415 | 0.913 | 0.848 | 0.757 | 1.509 | 7.806 | 5.008 | 3.857 | 55.553 | 23.363 | 318.160 |
| fannkuch_redux | 2.836 | 1.504 | 1.451 | 1.178 | 1.599 | 8.914 | 7.402 | 9.295 | 70.134 | 25.997 | 542.848 |
| fasta | 9.593 | 4.844 | 4.793 | 4.268 | 6.151 | 10.179 | 10.217 | 10.200 | 102.066 | 22.654 | 417.067 |
| k_nucleotide | 26.028 | 2.019 | 2.057 | 3.100 | 4.144 | 44.818 | 11.130 | 12.827 | 75.055 | 27.573 | 104.089 |
| mandelbrot | 8.424 | 8.220 | 8.149 | 8.214 | 8.538 | 14.106 | 26.333 | 16.425 | 499.888 | 115.633 | 395.521 |
| nbody | 12.380 | 5.390 | 5.146 | 5.103 | 5.900 | 19.733 | 26.375 | 19.105 | 596.620 | 208.103 | 1950.326 |
| pidigits | 1.407 | 0.936 | 0.705 | 0.711 | 0.780 | 7.899 | 4.571 | 11.375 | 25.123 | 8.892 | 169.942 |
| regex_redux | 29.783 | 10.218 | 25.418 | 9.393 | 11.071 | 122.331 | 110.295 | 11.449 | 404.344 | 10.072 | 151.428 |
| reverse_complement | 10.811 | 7.079 | 6.904 | 5.758 | 8.712 | 15.937 | 12.480 | 19.260 | 133.097 | 39.803 | 450.628 |
| spectral_norm | 0.393 | 0.165 | 0.132 | 0.223 | 0.342 | 6.313 | 5.385 | 8.761 | 42.719 | 10.909 | 139.369 |
| startup | 4.721 | 4.568 | 5.703 | 5.099 | 5.680 | 59.087 | 19.221 | 29.595 | 20.528 | 36.955 | 160.176 |
| integer | 1.632 | 1.452 | 3.071 | 1.749 | 1.888 | 4.522 | 6.410 | 6.440 | 178.926 | 17.270 | 262.913 |
| float | 1.021 | 1.096 | 0.988 | 0.987 | 1.067 | 4.739 | 6.166 | 2.906 | 74.477 | 14.634 | 104.342 |
| memory | 0.590 | 0.544 | 0.497 | 0.478 | 0.497 | 3.888 | 3.898 | 6.339 | 7.318 | 2.546 | 23.233 |
| sort | 2.871 | 1.321 | 1.299 | 1.279 | 1.392 | 4.550 | 5.226 | 11.149 | 45.477 | 17.369 | 542.334 |
| text | 0.213 | 0.274 | 0.199 | 0.193 | 0.217 | 4.150 | 3.488 | 3.651 | 5.454 | 1.510 | 42.416 |
| map | 1.829 | 2.358 | 0.485 | 0.665 | 0.749 | 16.625 | 5.359 | 1.840 | 2.891 | 0.853 | 105.656 |
| concurrency | 0.572 | 0.302 | 0.273 | 0.326 | 0.391 | 8.669 | 4.708 | 46.899 | 114.785 | 13.778 | 127.246 |
| io | 0.284 | 0.305 | 0.265 | 0.257 | 0.291 | 5.294 | 7.327 | 3.940 | 5.422 | 1.355 | 41.740 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17062.584 | 1,713,240 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 268.421 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 539.129 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3930.998 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 138.085 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.665 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 410.348 | 4,599,352 |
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
