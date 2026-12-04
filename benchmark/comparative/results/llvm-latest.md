# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-04T20:58:05.170711+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `38ef6b141f47928e`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 1 warmups, 5 timed rounds, 1 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 20445.123 | structured tasks (4 CPUs) |
| Python | 0.175x | 0 | 2393.287 | process pool (4 processes) |
| C | 0.005x | 2 | 52.079 | pthreads (4 threads) |
| Java | 0.037x | 0 | 361.888 | java.lang.Thread (4 threads) |
| C++ | 0.005x | 8 | 67.006 | std::thread (4 threads) |
| C# | 0.029x | 0 | 269.784 | System.Threading.Thread (4 threads) |
| JavaScript | 0.031x | 0 | 227.792 | worker_threads (4 workers) |
| R | 0.612x | 0 | 5904.752 | parallel::mclapply (4 forks) |
| Go | 0.005x | 0 | 59.303 | goroutines (4 workers) |
| Rust | 0.004x | 9 | 48.351 | std::thread (4 threads) |
| PHP | 0.045x | 0 | 590.862 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 329.327 | 0.832 | 0.820 | 0.774 | 1.395 | 7.924 | 4.712 | 3.726 | 53.658 | 22.850 | 312.399 |
| fannkuch_redux | 920.636 | 1.431 | 1.431 | 1.172 | 1.578 | 8.863 | 6.980 | 9.606 | 69.481 | 25.304 | 514.004 |
| fasta | 1224.418 | 4.866 | 4.689 | 4.195 | 6.076 | 10.047 | 9.809 | 10.077 | 99.759 | 22.193 | 406.678 |
| k_nucleotide | 862.571 | 1.954 | 2.073 | 3.080 | 4.095 | 42.342 | 10.704 | 11.641 | 74.216 | 27.400 | 100.211 |
| mandelbrot | 3334.862 | 8.133 | 8.099 | 8.120 | 8.423 | 13.713 | 25.661 | 16.606 | 485.582 | 115.040 | 393.895 |
| nbody | 4235.952 | 5.489 | 5.052 | 5.075 | 5.905 | 19.369 | 25.573 | 17.205 | 577.498 | 207.569 | 1919.172 |
| pidigits | 316.366 | 0.776 | 0.702 | 0.707 | 0.778 | 7.469 | 4.340 | 11.360 | 24.498 | 8.658 | 166.734 |
| regex_redux | 6043.660 | 10.105 | 25.003 | 9.407 | 11.091 | 123.213 | 106.899 | 10.692 | 392.692 | 9.986 | 148.132 |
| reverse_complement | 1052.831 | 6.845 | 6.770 | 5.694 | 8.626 | 15.723 | 12.117 | 17.286 | 132.169 | 39.385 | 442.854 |
| spectral_norm | 272.481 | 0.138 | 0.133 | 0.219 | 0.333 | 6.547 | 5.200 | 8.191 | 41.944 | 10.695 | 133.924 |
| startup | 4.661 | 4.274 | 5.296 | 4.090 | 4.890 | 55.537 | 17.408 | 26.604 | 19.186 | 33.375 | 154.399 |
| integer | 819.124 | 1.541 | 3.008 | 1.717 | 1.861 | 4.410 | 6.122 | 8.793 | 175.738 | 17.639 | 259.881 |
| float | 440.999 | 1.055 | 0.976 | 0.982 | 1.056 | 4.689 | 5.888 | 3.604 | 72.323 | 14.720 | 103.412 |
| memory | 33.158 | 0.474 | 0.461 | 0.404 | 0.458 | 3.798 | 3.611 | 6.204 | 7.323 | 2.430 | 22.333 |
| sort | 390.578 | 1.280 | 1.270 | 1.336 | 1.382 | 4.473 | 4.989 | 11.920 | 43.971 | 17.509 | 530.813 |
| text | 34.463 | 0.214 | 0.202 | 0.192 | 0.218 | 4.034 | 3.201 | 3.473 | 5.320 | 1.502 | 40.539 |
| map | 14.360 | 2.029 | 0.490 | 0.621 | 0.571 | 16.486 | 5.012 | 1.813 | 2.829 | 0.826 | 95.249 |
| concurrency | 79.948 | 0.312 | 0.271 | 0.324 | 0.288 | 8.129 | 4.494 | 45.208 | 109.438 | 12.453 | 120.407 |
| io | 34.729 | 0.330 | 0.260 | 0.240 | 0.277 | 5.123 | 7.064 | 3.783 | 5.661 | 1.328 | 39.714 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 14326.323 | 1,495,632 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 269.330 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 525.084 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3900.968 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 133.044 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 36.897 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 410.129 | 4,599,352 |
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
