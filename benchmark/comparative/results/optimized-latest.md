# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T02:09:11.535435+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `412e12e849ee20a0`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 90.647 | structured tasks (4 CPUs) |
| Python | 26.011x | 0 | 2459.541 | process pool (4 processes) |
| C | 0.727x | 2 | 53.520 | pthreads (4 threads) |
| Java | 5.455x | 0 | 370.243 | java.lang.Thread (4 threads) |
| C++ | 0.697x | 6 | 68.338 | std::thread (4 threads) |
| C# | 4.363x | 0 | 279.422 | System.Threading.Thread (4 threads) |
| JavaScript | 4.493x | 0 | 233.345 | worker_threads (4 workers) |
| R | 91.747x | 0 | 6044.055 | parallel::mclapply (4 forks) |
| Go | 0.813x | 0 | 60.556 | goroutines (4 workers) |
| Rust | 0.664x | 9 | 49.814 | std::thread (4 threads) |
| PHP | 6.803x | 0 | 601.446 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.260 | 0.944 | 0.854 | 0.760 | 1.505 | 7.942 | 4.959 | 3.900 | 55.866 | 23.695 | 319.056 |
| fannkuch_redux | 1.958 | 1.598 | 1.458 | 1.191 | 1.605 | 8.994 | 7.400 | 9.236 | 69.968 | 25.933 | 534.769 |
| fasta | 7.805 | 4.852 | 4.762 | 4.256 | 6.124 | 10.110 | 10.181 | 9.862 | 101.998 | 22.469 | 418.250 |
| k_nucleotide | 13.256 | 2.073 | 2.049 | 3.107 | 4.125 | 43.099 | 11.168 | 13.286 | 75.363 | 27.378 | 103.533 |
| mandelbrot | 8.276 | 8.310 | 8.153 | 8.200 | 8.507 | 14.059 | 26.270 | 16.302 | 497.048 | 115.092 | 394.099 |
| nbody | 10.339 | 5.370 | 5.136 | 5.100 | 5.865 | 19.753 | 25.971 | 18.642 | 598.214 | 209.641 | 1951.251 |
| pidigits | 1.526 | 0.804 | 0.698 | 0.719 | 0.791 | 7.769 | 4.559 | 12.176 | 24.811 | 8.937 | 171.122 |
| regex_redux | 22.303 | 10.177 | 25.695 | 9.399 | 11.068 | 123.830 | 109.886 | 10.341 | 402.891 | 10.127 | 149.682 |
| reverse_complement | 9.150 | 7.033 | 6.864 | 5.795 | 8.722 | 15.944 | 12.468 | 19.361 | 133.863 | 39.866 | 452.664 |
| spectral_norm | 0.322 | 0.134 | 0.131 | 0.221 | 0.343 | 6.212 | 5.347 | 8.961 | 42.513 | 10.827 | 139.600 |
| startup | 4.818 | 4.497 | 5.442 | 5.140 | 5.354 | 59.818 | 19.031 | 28.736 | 20.403 | 37.107 | 159.238 |
| integer | 1.641 | 1.433 | 3.077 | 1.759 | 1.900 | 4.528 | 6.344 | 6.478 | 179.723 | 17.480 | 266.620 |
| float | 1.101 | 1.097 | 0.987 | 0.988 | 1.069 | 4.728 | 6.130 | 2.945 | 74.149 | 14.670 | 104.764 |
| memory | 0.460 | 0.547 | 0.493 | 0.467 | 0.492 | 3.877 | 3.827 | 6.387 | 7.363 | 2.574 | 23.343 |
| sort | 2.029 | 1.346 | 1.303 | 1.266 | 1.402 | 4.580 | 5.195 | 10.601 | 46.012 | 17.611 | 542.850 |
| text | 0.215 | 0.212 | 0.203 | 0.192 | 0.217 | 4.163 | 3.440 | 3.713 | 5.524 | 1.579 | 41.925 |
| map | 0.254 | 2.460 | 0.495 | 0.662 | 0.773 | 16.829 | 5.331 | 1.601 | 2.886 | 0.856 | 105.169 |
| concurrency | 0.649 | 0.310 | 0.274 | 0.334 | 0.403 | 8.703 | 4.664 | 46.049 | 115.515 | 14.251 | 124.757 |
| io | 0.285 | 0.323 | 0.265 | 0.258 | 0.291 | 5.305 | 7.252 | 4.766 | 5.430 | 1.354 | 41.363 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17302.265 | 1,726,456 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 273.375 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 537.302 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3919.747 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 135.766 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.203 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 414.257 | 4,599,352 |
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
