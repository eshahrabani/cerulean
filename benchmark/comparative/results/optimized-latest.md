# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T19:19:18.175541+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `685442565aad2699`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 81.584 | structured tasks (4 CPUs) |
| Python | 28.846x | 0 | 2452.847 | process pool (4 processes) |
| C | 0.792x | 2 | 52.522 | pthreads (4 threads) |
| Java | 5.963x | 0 | 362.065 | java.lang.Thread (4 threads) |
| C++ | 0.762x | 5 | 67.421 | std::thread (4 threads) |
| C# | 4.707x | 0 | 272.425 | System.Threading.Thread (4 threads) |
| JavaScript | 4.814x | 0 | 223.319 | worker_threads (4 workers) |
| R | 99.040x | 0 | 5907.516 | parallel::mclapply (4 forks) |
| Go | 0.880x | 0 | 59.644 | goroutines (4 workers) |
| Rust | 0.725x | 10 | 49.209 | std::thread (4 threads) |
| PHP | 7.343x | 0 | 584.044 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.803 | 0.849 | 0.806 | 0.744 | 1.419 | 7.654 | 4.739 | 3.756 | 53.963 | 22.588 | 312.525 |
| fannkuch_redux | 1.915 | 1.433 | 1.429 | 1.180 | 1.587 | 9.060 | 7.157 | 9.273 | 70.455 | 25.476 | 522.154 |
| fasta | 7.779 | 4.759 | 4.726 | 4.205 | 6.037 | 9.942 | 9.934 | 9.683 | 102.175 | 21.974 | 409.592 |
| k_nucleotide | 6.965 | 2.080 | 2.013 | 3.049 | 4.092 | 41.533 | 10.808 | 12.194 | 74.411 | 27.076 | 100.797 |
| mandelbrot | 8.216 | 8.126 | 8.021 | 8.130 | 8.401 | 13.982 | 26.015 | 16.329 | 502.081 | 114.272 | 391.644 |
| nbody | 10.160 | 5.376 | 5.072 | 5.052 | 5.807 | 19.312 | 25.530 | 16.612 | 594.368 | 202.008 | 1915.890 |
| pidigits | 1.392 | 0.722 | 0.689 | 0.702 | 0.772 | 7.460 | 4.336 | 11.316 | 24.877 | 8.800 | 166.430 |
| regex_redux | 22.469 | 10.030 | 25.078 | 9.363 | 11.014 | 122.328 | 107.463 | 10.873 | 396.378 | 9.951 | 146.426 |
| reverse_complement | 8.959 | 6.961 | 6.799 | 5.717 | 8.649 | 15.623 | 12.216 | 16.806 | 132.643 | 39.056 | 443.843 |
| spectral_norm | 0.265 | 0.143 | 0.131 | 0.223 | 0.344 | 6.401 | 5.195 | 8.627 | 42.606 | 10.735 | 135.002 |
| startup | 5.034 | 4.781 | 5.669 | 5.053 | 5.218 | 56.528 | 18.084 | 26.784 | 19.678 | 34.204 | 151.853 |
| integer | 1.826 | 1.420 | 3.067 | 1.750 | 1.884 | 4.492 | 6.167 | 6.918 | 178.567 | 17.093 | 258.710 |
| float | 1.009 | 1.094 | 0.983 | 0.980 | 1.059 | 4.690 | 6.013 | 2.931 | 81.499 | 14.473 | 102.446 |
| memory | 0.427 | 0.500 | 0.460 | 0.428 | 0.461 | 3.799 | 3.714 | 6.149 | 7.360 | 2.434 | 22.741 |
| sort | 1.990 | 1.280 | 1.276 | 1.240 | 1.383 | 4.463 | 5.006 | 10.949 | 44.146 | 17.240 | 531.529 |
| text | 0.205 | 0.281 | 0.200 | 0.194 | 0.218 | 4.009 | 3.278 | 3.578 | 5.505 | 1.533 | 40.854 |
| map | 0.233 | 2.089 | 0.471 | 0.609 | 0.589 | 16.864 | 5.168 | 1.626 | 2.891 | 0.835 | 95.789 |
| concurrency | 0.659 | 0.300 | 0.272 | 0.336 | 0.427 | 8.828 | 4.534 | 45.018 | 113.793 | 12.975 | 119.701 |
| io | 0.278 | 0.299 | 0.258 | 0.253 | 0.285 | 5.097 | 7.069 | 3.895 | 5.449 | 1.321 | 39.589 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17549.989 | 1,787,312 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 268.600 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 519.776 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3868.895 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 131.810 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 39.042 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 418.119 | 4,599,352 |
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
