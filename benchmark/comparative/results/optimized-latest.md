# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-07T00:35:55.916512+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `f7724cfd820774a4`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 75.412 | structured tasks (4 CPUs) |
| Python | 30.942x | 0 | 2459.759 | process pool (4 processes) |
| C | 0.821x | 3 | 52.349 | pthreads (4 threads) |
| Java | 6.406x | 0 | 361.787 | java.lang.Thread (4 threads) |
| C++ | 0.817x | 4 | 67.563 | std::thread (4 threads) |
| C# | 5.047x | 0 | 273.848 | System.Threading.Thread (4 threads) |
| JavaScript | 5.229x | 0 | 226.987 | worker_threads (4 workers) |
| R | 106.484x | 0 | 5951.145 | parallel::mclapply (4 forks) |
| Go | 0.944x | 0 | 59.991 | goroutines (4 workers) |
| Rust | 0.772x | 10 | 49.331 | std::thread (4 threads) |
| PHP | 7.891x | 0 | 588.254 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.807 | 0.891 | 0.823 | 0.749 | 1.411 | 7.808 | 4.761 | 3.852 | 54.278 | 22.539 | 313.316 |
| fannkuch_redux | 1.977 | 1.431 | 1.430 | 1.174 | 1.578 | 9.014 | 7.197 | 9.381 | 70.333 | 25.635 | 528.158 |
| fasta | 6.501 | 4.769 | 4.734 | 4.212 | 6.077 | 9.995 | 10.034 | 10.298 | 103.424 | 22.028 | 411.195 |
| k_nucleotide | 5.026 | 1.957 | 2.020 | 3.048 | 4.085 | 43.788 | 10.909 | 12.259 | 74.212 | 27.162 | 101.285 |
| mandelbrot | 8.263 | 8.167 | 8.073 | 8.161 | 8.457 | 13.950 | 25.963 | 16.367 | 502.869 | 114.695 | 391.337 |
| nbody | 8.907 | 5.318 | 5.069 | 5.038 | 5.821 | 19.184 | 25.625 | 16.594 | 595.419 | 204.075 | 1935.675 |
| pidigits | 1.368 | 0.750 | 0.692 | 0.707 | 0.780 | 7.750 | 4.369 | 10.963 | 24.987 | 8.895 | 168.547 |
| regex_redux | 21.708 | 10.107 | 25.086 | 9.342 | 10.953 | 119.214 | 108.345 | 10.528 | 399.466 | 9.977 | 148.038 |
| reverse_complement | 7.846 | 6.998 | 6.838 | 5.733 | 8.652 | 15.779 | 12.288 | 16.780 | 133.691 | 39.348 | 444.835 |
| spectral_norm | 0.266 | 0.133 | 0.131 | 0.224 | 0.343 | 6.405 | 5.183 | 8.609 | 43.978 | 10.880 | 136.323 |
| startup | 5.623 | 4.683 | 5.636 | 5.194 | 5.520 | 56.795 | 18.180 | 27.074 | 19.937 | 34.831 | 151.581 |
| integer | 1.602 | 1.468 | 3.089 | 1.741 | 1.883 | 4.544 | 6.197 | 7.668 | 180.082 | 17.283 | 261.373 |
| float | 0.981 | 1.011 | 0.985 | 0.983 | 1.061 | 4.679 | 5.997 | 2.911 | 76.249 | 14.470 | 103.697 |
| memory | 0.419 | 0.478 | 0.461 | 0.412 | 0.456 | 3.814 | 3.697 | 6.115 | 7.526 | 2.460 | 22.380 |
| sort | 1.961 | 1.292 | 1.297 | 1.243 | 1.384 | 4.503 | 5.005 | 10.981 | 45.156 | 17.357 | 532.893 |
| text | 0.215 | 0.204 | 0.201 | 0.191 | 0.214 | 4.078 | 3.308 | 3.645 | 5.501 | 1.531 | 40.521 |
| map | 0.228 | 2.131 | 0.467 | 0.615 | 0.589 | 16.720 | 5.144 | 1.564 | 2.854 | 0.834 | 98.967 |
| concurrency | 0.441 | 0.304 | 0.271 | 0.322 | 0.442 | 8.686 | 4.576 | 46.868 | 114.266 | 12.919 | 121.144 |
| io | 0.272 | 0.255 | 0.259 | 0.243 | 0.287 | 5.082 | 7.069 | 4.531 | 5.532 | 1.336 | 39.879 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 18249.248 | 1,822,184 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 268.301 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 531.447 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3835.675 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 136.950 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 36.994 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 404.615 | 4,599,352 |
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
