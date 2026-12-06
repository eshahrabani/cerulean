# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T00:46:55.202187+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `05d6fb7b3e20079e`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 99.076 | structured tasks (4 CPUs) |
| Python | 23.166x | 0 | 2447.699 | process pool (4 processes) |
| C | 0.661x | 3 | 53.350 | pthreads (4 threads) |
| Java | 4.899x | 0 | 372.377 | java.lang.Thread (4 threads) |
| C++ | 0.623x | 6 | 67.999 | std::thread (4 threads) |
| C# | 3.897x | 0 | 278.716 | System.Threading.Thread (4 threads) |
| JavaScript | 4.039x | 0 | 233.092 | worker_threads (4 workers) |
| R | 81.884x | 0 | 6025.747 | parallel::mclapply (4 forks) |
| Go | 0.727x | 0 | 60.481 | goroutines (4 workers) |
| Rust | 0.589x | 9 | 49.427 | std::thread (4 threads) |
| PHP | 6.057x | 0 | 597.988 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.220 | 0.919 | 0.860 | 0.759 | 1.501 | 7.884 | 4.906 | 3.874 | 55.301 | 23.654 | 321.025 |
| fannkuch_redux | 2.032 | 1.550 | 1.451 | 1.181 | 1.582 | 9.014 | 7.301 | 9.354 | 69.753 | 25.757 | 538.492 |
| fasta | 7.730 | 4.798 | 4.806 | 4.254 | 6.100 | 10.145 | 10.151 | 9.916 | 102.718 | 22.384 | 414.490 |
| k_nucleotide | 20.579 | 1.998 | 2.035 | 3.082 | 4.122 | 44.079 | 11.010 | 13.371 | 74.449 | 27.412 | 103.104 |
| mandelbrot | 8.305 | 8.224 | 8.103 | 8.177 | 8.433 | 14.076 | 26.211 | 16.977 | 497.465 | 115.687 | 392.114 |
| nbody | 10.444 | 5.388 | 5.143 | 5.071 | 5.860 | 19.871 | 26.068 | 18.733 | 589.832 | 206.733 | 1942.471 |
| pidigits | 1.454 | 0.806 | 0.700 | 0.707 | 0.793 | 7.776 | 4.528 | 11.335 | 24.710 | 8.846 | 169.160 |
| regex_redux | 22.150 | 10.155 | 25.463 | 9.400 | 11.087 | 125.254 | 109.747 | 11.509 | 403.230 | 10.059 | 152.157 |
| reverse_complement | 9.144 | 6.932 | 6.856 | 5.729 | 8.659 | 15.783 | 12.405 | 19.040 | 132.489 | 39.714 | 451.594 |
| spectral_norm | 0.319 | 0.180 | 0.133 | 0.221 | 0.345 | 6.450 | 5.399 | 8.788 | 42.376 | 10.745 | 137.788 |
| startup | 4.848 | 4.697 | 5.369 | 4.936 | 5.458 | 58.884 | 18.691 | 28.176 | 20.223 | 37.124 | 161.398 |
| integer | 1.632 | 1.438 | 3.067 | 1.761 | 1.882 | 4.478 | 6.307 | 6.319 | 178.260 | 17.230 | 267.112 |
| float | 1.004 | 1.039 | 0.982 | 0.987 | 1.066 | 4.722 | 6.168 | 3.077 | 74.733 | 14.653 | 104.217 |
| memory | 0.446 | 0.523 | 0.492 | 0.458 | 0.497 | 3.839 | 3.828 | 6.334 | 7.341 | 2.538 | 22.968 |
| sort | 2.007 | 1.388 | 1.311 | 1.277 | 1.412 | 4.560 | 5.209 | 10.765 | 45.786 | 17.525 | 537.017 |
| text | 0.213 | 0.229 | 0.199 | 0.192 | 0.216 | 4.135 | 3.455 | 3.647 | 5.489 | 1.568 | 42.102 |
| map | 1.671 | 2.410 | 0.488 | 0.659 | 0.781 | 17.172 | 5.349 | 1.999 | 2.875 | 0.849 | 102.753 |
| concurrency | 0.566 | 0.285 | 0.277 | 0.331 | 0.390 | 9.007 | 4.693 | 45.922 | 115.325 | 14.145 | 124.082 |
| io | 0.313 | 0.390 | 0.263 | 0.245 | 0.296 | 5.249 | 7.291 | 3.958 | 5.346 | 1.363 | 41.701 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17079.031 | 1,711,528 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 266.578 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 516.209 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3876.449 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 134.785 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.410 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 419.097 | 4,599,352 |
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
