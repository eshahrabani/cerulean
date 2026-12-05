# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-05T19:57:59.948663+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `2b7b1f604a33c198`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 115.089 | structured tasks (4 CPUs) |
| Python | 21.008x | 0 | 2443.789 | process pool (4 processes) |
| C | 0.611x | 3 | 53.487 | pthreads (4 threads) |
| Java | 4.436x | 0 | 375.452 | java.lang.Thread (4 threads) |
| C++ | 0.565x | 5 | 67.911 | std::thread (4 threads) |
| C# | 3.536x | 0 | 277.003 | System.Threading.Thread (4 threads) |
| JavaScript | 3.589x | 0 | 230.562 | worker_threads (4 workers) |
| R | 73.672x | 0 | 5975.154 | parallel::mclapply (4 forks) |
| Go | 0.657x | 0 | 60.609 | goroutines (4 workers) |
| Rust | 0.537x | 11 | 49.552 | std::thread (4 threads) |
| PHP | 5.456x | 0 | 597.017 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.337 | 0.947 | 0.851 | 0.762 | 1.507 | 7.705 | 4.939 | 3.806 | 55.074 | 23.271 | 315.657 |
| fannkuch_redux | 2.806 | 1.479 | 1.427 | 1.180 | 1.593 | 8.889 | 7.342 | 9.631 | 70.062 | 25.914 | 528.943 |
| fasta | 9.560 | 4.813 | 4.773 | 4.255 | 6.079 | 10.023 | 10.109 | 9.837 | 101.713 | 22.343 | 412.584 |
| k_nucleotide | 21.606 | 1.980 | 2.036 | 3.051 | 4.090 | 43.300 | 11.014 | 12.631 | 74.039 | 27.125 | 102.163 |
| mandelbrot | 8.295 | 8.238 | 8.078 | 8.145 | 8.427 | 13.973 | 26.137 | 16.530 | 494.416 | 115.348 | 390.943 |
| nbody | 12.559 | 5.370 | 5.088 | 5.063 | 5.850 | 19.532 | 25.859 | 16.746 | 594.654 | 208.354 | 1934.666 |
| pidigits | 1.392 | 0.752 | 0.695 | 0.708 | 0.778 | 7.727 | 4.545 | 10.275 | 25.079 | 8.841 | 168.010 |
| regex_redux | 29.621 | 10.181 | 25.296 | 9.390 | 11.134 | 131.263 | 108.326 | 11.521 | 403.222 | 10.104 | 149.597 |
| reverse_complement | 10.859 | 6.958 | 6.829 | 5.727 | 8.661 | 15.761 | 12.358 | 19.396 | 132.515 | 39.722 | 448.173 |
| spectral_norm | 0.313 | 0.148 | 0.132 | 0.222 | 0.340 | 6.572 | 5.344 | 8.762 | 42.532 | 10.721 | 135.222 |
| startup | 5.078 | 4.691 | 5.625 | 5.161 | 5.695 | 57.809 | 18.862 | 27.775 | 20.166 | 36.738 | 155.906 |
| integer | 1.637 | 1.626 | 3.079 | 1.752 | 1.887 | 4.482 | 6.314 | 6.604 | 176.532 | 17.230 | 261.628 |
| float | 1.003 | 1.071 | 0.986 | 0.981 | 1.064 | 4.677 | 6.123 | 2.977 | 73.799 | 14.609 | 104.325 |
| memory | 0.574 | 0.562 | 0.490 | 0.464 | 0.477 | 3.813 | 3.816 | 6.255 | 7.293 | 2.523 | 22.747 |
| sort | 2.839 | 1.355 | 1.294 | 1.263 | 1.401 | 4.527 | 5.186 | 11.798 | 45.301 | 17.281 | 536.026 |
| text | 0.240 | 0.339 | 0.198 | 0.192 | 0.216 | 4.104 | 3.417 | 3.603 | 5.473 | 1.495 | 41.487 |
| map | 1.504 | 2.289 | 0.496 | 0.649 | 0.715 | 17.122 | 5.343 | 1.556 | 2.850 | 0.850 | 101.652 |
| concurrency | 0.574 | 0.293 | 0.275 | 0.335 | 0.404 | 8.795 | 4.645 | 46.922 | 113.698 | 13.213 | 124.198 |
| io | 0.292 | 0.395 | 0.263 | 0.253 | 0.291 | 5.377 | 7.324 | 3.938 | 5.371 | 1.336 | 41.228 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 16958.531 | 1,723,816 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 269.714 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 523.047 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3866.692 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 136.728 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.293 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 409.703 | 4,599,352 |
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
