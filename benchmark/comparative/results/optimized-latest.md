# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T01:48:41.219659+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `f856a8a09a4e8bba`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 92.493 | structured tasks (4 CPUs) |
| Python | 25.883x | 0 | 2458.454 | process pool (4 processes) |
| C | 0.727x | 3 | 53.340 | pthreads (4 threads) |
| Java | 5.426x | 0 | 373.713 | java.lang.Thread (4 threads) |
| C++ | 0.694x | 4 | 68.198 | std::thread (4 threads) |
| C# | 4.343x | 0 | 278.802 | System.Threading.Thread (4 threads) |
| JavaScript | 4.287x | 0 | 231.199 | worker_threads (4 workers) |
| R | 91.395x | 0 | 6043.874 | parallel::mclapply (4 forks) |
| Go | 0.811x | 0 | 60.726 | goroutines (4 workers) |
| Rust | 0.655x | 10 | 49.440 | std::thread (4 threads) |
| PHP | 6.766x | 0 | 599.872 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.249 | 0.963 | 0.864 | 0.757 | 1.517 | 7.762 | 4.943 | 3.965 | 55.425 | 23.469 | 319.748 |
| fannkuch_redux | 1.942 | 1.484 | 1.449 | 1.186 | 1.590 | 9.041 | 7.348 | 9.303 | 69.729 | 25.805 | 537.707 |
| fasta | 7.827 | 4.870 | 4.802 | 4.260 | 6.132 | 10.110 | 10.188 | 9.964 | 102.304 | 22.401 | 417.425 |
| k_nucleotide | 15.538 | 1.991 | 2.057 | 3.097 | 4.127 | 43.530 | 11.174 | 13.291 | 74.714 | 27.494 | 103.852 |
| mandelbrot | 8.275 | 8.199 | 8.121 | 8.155 | 8.449 | 14.041 | 26.301 | 17.594 | 497.205 | 116.089 | 392.771 |
| nbody | 10.387 | 5.516 | 5.132 | 5.117 | 5.909 | 19.599 | 26.030 | 17.807 | 595.964 | 207.050 | 1947.662 |
| pidigits | 1.462 | 0.722 | 0.700 | 0.712 | 0.787 | 7.867 | 4.540 | 11.592 | 24.724 | 8.881 | 170.980 |
| regex_redux | 22.061 | 10.151 | 25.545 | 9.462 | 11.122 | 127.453 | 109.128 | 11.662 | 403.638 | 10.108 | 150.014 |
| reverse_complement | 9.122 | 7.016 | 6.882 | 5.770 | 8.738 | 15.913 | 12.454 | 19.439 | 132.635 | 40.116 | 453.591 |
| spectral_norm | 0.317 | 0.184 | 0.132 | 0.221 | 0.343 | 6.346 | 5.354 | 8.794 | 42.638 | 10.905 | 138.601 |
| startup | 4.679 | 4.582 | 5.424 | 4.804 | 5.450 | 59.437 | 18.943 | 28.151 | 20.565 | 37.196 | 162.167 |
| integer | 1.692 | 1.460 | 3.070 | 1.752 | 1.899 | 4.541 | 6.343 | 6.381 | 180.341 | 17.452 | 266.122 |
| float | 1.015 | 1.013 | 0.992 | 0.988 | 1.067 | 4.770 | 6.155 | 3.027 | 74.960 | 14.626 | 105.552 |
| memory | 0.453 | 0.603 | 0.498 | 0.465 | 0.487 | 3.844 | 3.857 | 6.380 | 7.353 | 2.545 | 23.154 |
| sort | 2.035 | 1.391 | 1.292 | 1.267 | 1.394 | 4.544 | 5.199 | 10.652 | 46.237 | 17.446 | 539.890 |
| text | 0.210 | 0.211 | 0.200 | 0.196 | 0.219 | 4.138 | 3.427 | 1.850 | 5.452 | 1.590 | 42.228 |
| map | 0.289 | 2.376 | 0.488 | 0.663 | 0.787 | 17.227 | 5.374 | 1.581 | 2.909 | 0.865 | 103.973 |
| concurrency | 0.657 | 0.293 | 0.281 | 0.317 | 0.415 | 8.186 | 4.692 | 45.842 | 116.174 | 14.476 | 126.796 |
| io | 0.283 | 0.315 | 0.268 | 0.250 | 0.294 | 5.362 | 7.351 | 3.922 | 5.485 | 1.358 | 41.644 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17554.608 | 1,720,208 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 274.458 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 550.783 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4000.698 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 135.008 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.471 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 425.958 | 4,599,352 |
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
