# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T19:56:21.778624+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `02d48ef7c3272989`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 78.961 | structured tasks (4 CPUs) |
| Python | 29.346x | 0 | 2456.906 | process pool (4 processes) |
| C | 0.797x | 3 | 52.365 | pthreads (4 threads) |
| Java | 6.074x | 0 | 360.621 | java.lang.Thread (4 threads) |
| C++ | 0.777x | 4 | 67.263 | std::thread (4 threads) |
| C# | 4.794x | 0 | 271.503 | System.Threading.Thread (4 threads) |
| JavaScript | 5.006x | 0 | 227.878 | worker_threads (4 workers) |
| R | 101.256x | 0 | 5918.728 | parallel::mclapply (4 forks) |
| Go | 0.896x | 0 | 59.811 | goroutines (4 workers) |
| Rust | 0.739x | 11 | 49.364 | std::thread (4 threads) |
| PHP | 7.486x | 0 | 583.999 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.834 | 0.866 | 0.821 | 0.743 | 1.402 | 7.732 | 4.789 | 3.773 | 54.305 | 22.524 | 314.094 |
| fannkuch_redux | 1.938 | 1.424 | 1.435 | 1.178 | 1.572 | 8.953 | 7.130 | 9.030 | 70.289 | 25.215 | 527.321 |
| fasta | 6.558 | 4.768 | 4.739 | 4.216 | 6.074 | 9.993 | 9.913 | 10.158 | 102.177 | 22.075 | 409.574 |
| k_nucleotide | 6.805 | 1.959 | 2.026 | 3.061 | 4.090 | 40.955 | 10.772 | 11.954 | 74.219 | 27.170 | 101.015 |
| mandelbrot | 8.191 | 8.116 | 7.996 | 8.141 | 8.456 | 13.883 | 25.827 | 17.034 | 500.471 | 114.229 | 389.263 |
| nbody | 10.331 | 5.320 | 5.086 | 5.025 | 5.817 | 19.471 | 25.687 | 17.410 | 599.344 | 201.986 | 1914.649 |
| pidigits | 1.369 | 0.784 | 0.689 | 0.705 | 0.775 | 7.796 | 4.367 | 11.294 | 24.723 | 8.811 | 166.559 |
| regex_redux | 22.160 | 10.027 | 25.063 | 9.319 | 10.967 | 121.516 | 106.983 | 11.238 | 398.529 | 9.979 | 147.275 |
| reverse_complement | 7.919 | 7.027 | 6.739 | 5.689 | 8.591 | 15.545 | 12.145 | 16.993 | 133.870 | 39.057 | 444.884 |
| spectral_norm | 0.260 | 0.133 | 0.131 | 0.219 | 0.340 | 6.397 | 5.202 | 9.992 | 42.771 | 10.626 | 134.675 |
| startup | 5.001 | 4.726 | 5.549 | 5.292 | 5.451 | 56.496 | 17.851 | 26.768 | 19.584 | 34.646 | 152.922 |
| integer | 1.832 | 1.448 | 3.058 | 1.737 | 1.880 | 4.428 | 6.133 | 6.753 | 179.175 | 17.009 | 261.679 |
| float | 0.987 | 1.006 | 0.987 | 0.984 | 1.060 | 4.641 | 5.953 | 2.921 | 79.379 | 14.409 | 102.891 |
| memory | 0.422 | 0.483 | 0.459 | 0.412 | 0.443 | 3.849 | 3.733 | 6.088 | 7.227 | 2.440 | 22.344 |
| sort | 1.972 | 1.286 | 1.287 | 1.254 | 1.388 | 4.481 | 5.024 | 10.806 | 44.946 | 17.247 | 531.307 |
| text | 0.204 | 0.275 | 0.198 | 0.194 | 0.218 | 4.042 | 3.285 | 3.666 | 5.431 | 1.530 | 40.381 |
| map | 0.230 | 2.147 | 0.469 | 0.608 | 0.573 | 16.932 | 5.112 | 1.802 | 2.844 | 0.829 | 96.327 |
| concurrency | 0.668 | 0.306 | 0.273 | 0.338 | 0.427 | 8.471 | 4.581 | 46.390 | 112.149 | 12.879 | 121.362 |
| io | 0.277 | 0.264 | 0.259 | 0.249 | 0.287 | 5.039 | 7.016 | 3.809 | 5.473 | 1.339 | 40.209 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17593.534 | 1,783,216 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 261.020 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 535.671 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3843.285 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 131.269 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 39.204 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 397.151 | 4,599,352 |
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
