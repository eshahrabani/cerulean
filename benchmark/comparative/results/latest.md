# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-04T19:26:51.323907+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `15daa9c189e796f8`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 1 warmups, 5 timed rounds, 1 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 4267.826 | structured tasks (4 CPUs) |
| Python | 1.159x | 0 | 2407.992 | process pool (4 processes) |
| C | 0.032x | 2 | 52.578 | pthreads (4 threads) |
| Java | 0.245x | 0 | 360.244 | java.lang.Thread (4 threads) |
| C++ | 0.031x | 4 | 67.291 | std::thread (4 threads) |
| C# | 0.191x | 0 | 270.209 | System.Threading.Thread (4 threads) |
| JavaScript | 0.200x | 0 | 227.470 | worker_threads (4 workers) |
| R | 4.064x | 0 | 5894.868 | parallel::mclapply (4 forks) |
| Go | 0.036x | 0 | 59.623 | goroutines (4 workers) |
| Rust | 0.029x | 12 | 48.484 | std::thread (4 threads) |
| PHP | 0.299x | 0 | 584.360 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 70.222 | 0.993 | 0.797 | 0.743 | 1.398 | 7.580 | 4.672 | 4.968 | 53.681 | 22.230 | 312.260 |
| fannkuch_redux | 247.404 | 1.596 | 1.481 | 1.163 | 1.574 | 9.280 | 7.060 | 8.841 | 69.562 | 25.008 | 524.927 |
| fasta | 297.688 | 4.827 | 4.674 | 4.204 | 6.053 | 9.897 | 9.755 | 9.991 | 101.363 | 21.758 | 411.337 |
| k_nucleotide | 215.543 | 2.016 | 2.013 | 3.082 | 4.042 | 44.889 | 10.828 | 12.883 | 73.343 | 27.011 | 98.903 |
| mandelbrot | 717.553 | 8.233 | 8.018 | 8.077 | 8.347 | 13.811 | 25.686 | 16.224 | 486.035 | 114.399 | 398.918 |
| nbody | 910.586 | 5.289 | 5.157 | 5.021 | 5.773 | 19.386 | 25.413 | 17.557 | 582.613 | 205.718 | 1898.675 |
| pidigits | 84.211 | 0.704 | 0.701 | 0.695 | 0.768 | 7.557 | 4.364 | 12.540 | 24.567 | 8.630 | 164.367 |
| regex_redux | 1334.431 | 9.910 | 24.706 | 9.269 | 10.943 | 118.067 | 107.616 | 10.120 | 398.251 | 9.986 | 148.500 |
| reverse_complement | 230.650 | 6.928 | 6.848 | 5.767 | 8.683 | 15.799 | 12.286 | 18.658 | 131.854 | 39.245 | 442.355 |
| spectral_norm | 66.508 | 0.128 | 0.129 | 0.224 | 0.347 | 6.410 | 5.148 | 8.029 | 41.588 | 10.896 | 138.015 |
| startup | 4.620 | 4.533 | 5.756 | 4.485 | 5.556 | 55.810 | 16.982 | 26.733 | 19.174 | 31.927 | 146.835 |
| integer | 16.954 | 1.487 | 3.086 | 1.736 | 1.855 | 4.503 | 6.144 | 5.986 | 177.695 | 16.961 | 256.984 |
| float | 0.974 | 0.995 | 0.990 | 0.977 | 1.052 | 4.746 | 5.897 | 6.723 | 73.141 | 14.481 | 101.134 |
| memory | 4.301 | 0.484 | 0.446 | 0.432 | 0.440 | 3.737 | 3.610 | 5.520 | 7.139 | 2.412 | 22.703 |
| sort | 42.812 | 1.302 | 1.278 | 1.231 | 1.351 | 4.494 | 4.930 | 10.727 | 44.225 | 17.624 | 532.863 |
| text | 7.505 | 0.224 | 0.202 | 0.193 | 0.217 | 4.017 | 3.268 | 1.660 | 5.232 | 1.504 | 41.463 |
| map | 3.468 | 2.345 | 0.482 | 0.596 | 0.584 | 16.541 | 5.008 | 1.446 | 2.787 | 0.818 | 96.062 |
| concurrency | 5.628 | 0.300 | 0.266 | 0.337 | 0.359 | 8.574 | 4.561 | 44.427 | 110.384 | 12.426 | 119.178 |
| io | 6.766 | 0.285 | 0.261 | 0.251 | 0.282 | 5.147 | 6.983 | 4.437 | 5.357 | 1.326 | 39.389 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 12783.364 | 1,323,608 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 265.411 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 511.530 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3777.000 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 131.377 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.378 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 404.939 | 4,599,352 |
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
