# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T04:27:39.437353+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `a88a83e5076d3e63`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 82.894 | structured tasks (4 CPUs) |
| Python | 27.800x | 0 | 2461.930 | process pool (4 processes) |
| C | 0.774x | 3 | 53.335 | pthreads (4 threads) |
| Java | 5.862x | 0 | 377.225 | java.lang.Thread (4 threads) |
| C++ | 0.747x | 4 | 68.300 | std::thread (4 threads) |
| C# | 4.665x | 0 | 279.469 | System.Threading.Thread (4 threads) |
| JavaScript | 4.788x | 0 | 232.700 | worker_threads (4 workers) |
| R | 98.276x | 0 | 6040.021 | parallel::mclapply (4 forks) |
| Go | 0.868x | 0 | 60.523 | goroutines (4 workers) |
| Rust | 0.706x | 10 | 49.531 | std::thread (4 threads) |
| PHP | 7.258x | 0 | 598.807 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.067 | 0.925 | 0.858 | 0.762 | 1.508 | 7.889 | 4.932 | 3.852 | 55.207 | 23.553 | 320.860 |
| fannkuch_redux | 1.956 | 1.483 | 1.448 | 1.187 | 1.596 | 9.054 | 7.296 | 9.497 | 70.004 | 25.828 | 533.806 |
| fasta | 7.893 | 4.838 | 4.746 | 4.247 | 6.136 | 10.091 | 10.149 | 10.221 | 102.433 | 22.263 | 417.643 |
| k_nucleotide | 7.557 | 2.046 | 2.054 | 3.103 | 4.119 | 44.380 | 11.046 | 12.506 | 74.824 | 27.546 | 105.037 |
| mandelbrot | 8.262 | 8.268 | 8.148 | 8.186 | 8.542 | 14.071 | 26.232 | 16.220 | 503.354 | 115.253 | 393.350 |
| nbody | 10.405 | 5.497 | 5.111 | 5.109 | 5.845 | 19.584 | 25.936 | 18.665 | 595.539 | 207.574 | 1947.880 |
| pidigits | 1.419 | 0.745 | 0.705 | 0.709 | 0.779 | 7.821 | 4.542 | 11.541 | 24.929 | 8.921 | 170.571 |
| regex_redux | 22.311 | 10.135 | 25.492 | 9.409 | 11.052 | 130.485 | 110.197 | 11.630 | 403.164 | 10.082 | 151.669 |
| reverse_complement | 9.113 | 7.034 | 6.859 | 5.776 | 8.738 | 15.863 | 12.408 | 17.392 | 132.904 | 39.874 | 453.197 |
| spectral_norm | 0.332 | 0.144 | 0.132 | 0.226 | 0.348 | 6.331 | 5.342 | 9.336 | 42.424 | 10.883 | 138.651 |
| startup | 4.840 | 4.612 | 5.626 | 4.914 | 5.329 | 58.831 | 18.969 | 28.812 | 20.339 | 36.954 | 159.360 |
| integer | 1.840 | 1.441 | 3.097 | 1.747 | 1.882 | 4.471 | 6.360 | 6.604 | 179.873 | 17.400 | 264.825 |
| float | 1.015 | 1.035 | 0.995 | 0.990 | 1.078 | 4.779 | 6.162 | 3.056 | 73.923 | 14.671 | 104.224 |
| memory | 0.456 | 0.526 | 0.495 | 0.458 | 0.496 | 3.866 | 3.817 | 6.297 | 7.348 | 2.562 | 23.629 |
| sort | 2.007 | 1.322 | 1.298 | 1.276 | 1.398 | 4.569 | 5.179 | 11.219 | 46.245 | 17.478 | 542.533 |
| text | 0.209 | 0.248 | 0.200 | 0.193 | 0.217 | 4.147 | 3.460 | 3.756 | 5.491 | 1.582 | 42.734 |
| map | 0.256 | 2.415 | 0.495 | 0.657 | 0.773 | 16.750 | 5.375 | 1.615 | 2.910 | 0.855 | 103.102 |
| concurrency | 0.668 | 0.304 | 0.275 | 0.328 | 0.391 | 8.942 | 4.706 | 46.525 | 115.617 | 14.169 | 125.317 |
| io | 0.288 | 0.315 | 0.265 | 0.254 | 0.295 | 5.301 | 7.361 | 3.956 | 5.401 | 1.357 | 41.633 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17857.124 | 1,787,312 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 267.681 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 530.691 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3917.880 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 132.920 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 39.512 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 418.302 | 4,599,352 |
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
