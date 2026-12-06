# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T03:49:57.466579+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `7c0a8fd1b759b2a8`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 85.120 | structured tasks (4 CPUs) |
| Python | 27.322x | 0 | 2462.675 | process pool (4 processes) |
| C | 0.744x | 3 | 52.791 | pthreads (4 threads) |
| Java | 5.697x | 0 | 369.321 | java.lang.Thread (4 threads) |
| C++ | 0.736x | 5 | 68.222 | std::thread (4 threads) |
| C# | 4.557x | 0 | 278.516 | System.Threading.Thread (4 threads) |
| JavaScript | 4.668x | 0 | 229.747 | worker_threads (4 workers) |
| R | 96.430x | 0 | 6057.910 | parallel::mclapply (4 forks) |
| Go | 0.843x | 0 | 60.414 | goroutines (4 workers) |
| Rust | 0.697x | 10 | 49.630 | std::thread (4 threads) |
| PHP | 7.083x | 0 | 599.193 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.015 | 0.906 | 0.835 | 0.748 | 1.432 | 7.799 | 4.867 | 3.967 | 54.791 | 23.111 | 318.042 |
| fannkuch_redux | 1.956 | 1.450 | 1.444 | 1.183 | 1.604 | 8.880 | 7.298 | 9.579 | 70.200 | 25.811 | 541.953 |
| fasta | 7.838 | 4.817 | 4.753 | 4.233 | 6.109 | 10.095 | 10.037 | 9.939 | 103.003 | 22.199 | 418.320 |
| k_nucleotide | 9.892 | 1.981 | 2.052 | 3.076 | 4.118 | 42.976 | 11.130 | 12.428 | 74.833 | 27.332 | 104.329 |
| mandelbrot | 8.234 | 8.272 | 8.128 | 8.192 | 8.494 | 14.093 | 26.309 | 16.931 | 498.741 | 117.567 | 398.078 |
| nbody | 10.369 | 5.353 | 5.135 | 5.116 | 5.899 | 19.553 | 26.119 | 18.074 | 597.051 | 208.073 | 1956.401 |
| pidigits | 1.399 | 0.713 | 0.694 | 0.711 | 0.782 | 7.891 | 4.446 | 11.265 | 24.823 | 8.914 | 174.632 |
| regex_redux | 22.256 | 10.132 | 25.472 | 9.404 | 11.093 | 126.376 | 109.719 | 11.425 | 403.565 | 10.175 | 150.427 |
| reverse_complement | 9.156 | 7.000 | 6.868 | 5.753 | 8.752 | 15.814 | 12.410 | 17.956 | 133.417 | 39.976 | 452.313 |
| spectral_norm | 0.327 | 0.133 | 0.132 | 0.225 | 0.349 | 6.384 | 5.287 | 8.984 | 42.580 | 10.802 | 140.389 |
| startup | 4.876 | 4.739 | 5.611 | 5.042 | 5.380 | 57.817 | 18.761 | 27.775 | 20.173 | 35.806 | 157.392 |
| integer | 1.840 | 1.425 | 3.055 | 1.774 | 1.906 | 4.517 | 6.303 | 6.895 | 179.012 | 17.346 | 265.134 |
| float | 0.993 | 1.016 | 0.990 | 0.997 | 1.074 | 4.831 | 6.071 | 3.032 | 75.557 | 14.787 | 104.423 |
| memory | 0.486 | 0.502 | 0.482 | 0.436 | 0.468 | 3.882 | 3.825 | 6.380 | 7.394 | 2.491 | 23.479 |
| sort | 2.013 | 1.308 | 1.293 | 1.263 | 1.401 | 4.545 | 5.153 | 11.142 | 46.152 | 17.472 | 542.809 |
| text | 0.210 | 0.278 | 0.202 | 0.194 | 0.216 | 4.110 | 3.362 | 3.658 | 5.518 | 1.582 | 41.940 |
| map | 0.233 | 2.178 | 0.490 | 0.634 | 0.617 | 16.150 | 5.240 | 1.563 | 2.827 | 0.845 | 103.803 |
| concurrency | 0.699 | 0.328 | 0.322 | 0.400 | 0.431 | 8.357 | 4.900 | 44.865 | 117.602 | 13.559 | 123.201 |
| io | 0.326 | 0.260 | 0.264 | 0.248 | 0.288 | 5.250 | 7.279 | 3.889 | 5.437 | 1.344 | 40.845 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17767.929 | 1,731,728 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 277.891 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 557.154 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4003.514 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 136.882 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 38.112 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 419.636 | 4,599,352 |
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
