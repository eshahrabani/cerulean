# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T03:32:59.424570+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `3e3b4fec7d12265b`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 87.662 | structured tasks (4 CPUs) |
| Python | 27.255x | 0 | 2457.152 | process pool (4 processes) |
| C | 0.749x | 3 | 52.787 | pthreads (4 threads) |
| Java | 5.766x | 0 | 380.343 | java.lang.Thread (4 threads) |
| C++ | 0.732x | 5 | 68.040 | std::thread (4 threads) |
| C# | 4.573x | 0 | 278.916 | System.Threading.Thread (4 threads) |
| JavaScript | 4.741x | 0 | 234.338 | worker_threads (4 workers) |
| R | 96.374x | 0 | 6043.829 | parallel::mclapply (4 forks) |
| Go | 0.852x | 0 | 60.781 | goroutines (4 workers) |
| Rust | 0.696x | 9 | 49.824 | std::thread (4 threads) |
| PHP | 7.136x | 0 | 602.502 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.079 | 0.915 | 0.864 | 0.751 | 1.514 | 7.806 | 4.981 | 4.144 | 55.366 | 23.389 | 316.930 |
| fannkuch_redux | 1.957 | 1.444 | 1.447 | 1.182 | 1.599 | 8.893 | 7.367 | 11.729 | 70.338 | 25.883 | 540.049 |
| fasta | 7.841 | 4.826 | 4.786 | 4.220 | 6.089 | 10.147 | 10.155 | 10.005 | 102.769 | 22.407 | 418.018 |
| k_nucleotide | 12.853 | 1.999 | 2.050 | 3.096 | 4.113 | 43.148 | 11.103 | 12.989 | 74.973 | 27.694 | 102.949 |
| mandelbrot | 8.302 | 8.229 | 8.124 | 8.163 | 8.454 | 14.087 | 26.235 | 16.980 | 501.505 | 117.657 | 392.398 |
| nbody | 10.361 | 5.417 | 5.145 | 5.138 | 5.950 | 19.763 | 26.425 | 17.903 | 593.050 | 208.151 | 1943.534 |
| pidigits | 1.407 | 0.736 | 0.706 | 0.712 | 0.788 | 7.995 | 4.503 | 11.428 | 24.689 | 8.903 | 173.544 |
| regex_redux | 22.195 | 10.240 | 25.373 | 9.507 | 11.228 | 133.353 | 109.168 | 11.502 | 401.273 | 10.171 | 151.599 |
| reverse_complement | 9.147 | 7.007 | 6.919 | 5.757 | 8.685 | 15.815 | 12.396 | 19.351 | 132.951 | 39.615 | 452.033 |
| spectral_norm | 0.356 | 0.171 | 0.134 | 0.225 | 0.342 | 6.523 | 5.362 | 8.374 | 42.556 | 10.864 | 141.228 |
| startup | 4.510 | 4.232 | 5.398 | 5.103 | 5.464 | 59.775 | 18.879 | 27.892 | 20.707 | 37.307 | 160.487 |
| integer | 1.833 | 1.477 | 3.073 | 1.779 | 1.905 | 4.586 | 6.359 | 6.704 | 180.007 | 17.388 | 267.490 |
| float | 1.016 | 1.024 | 0.981 | 0.993 | 1.075 | 4.789 | 6.105 | 3.090 | 74.959 | 14.761 | 105.518 |
| memory | 0.450 | 0.546 | 0.501 | 0.472 | 0.495 | 3.916 | 3.823 | 6.334 | 7.314 | 2.527 | 22.857 |
| sort | 1.999 | 1.332 | 1.302 | 1.274 | 1.412 | 4.590 | 5.219 | 11.076 | 45.842 | 17.639 | 538.090 |
| text | 0.210 | 0.227 | 0.203 | 0.192 | 0.217 | 4.151 | 3.461 | 3.665 | 5.486 | 1.589 | 41.868 |
| map | 0.255 | 2.405 | 0.493 | 0.672 | 0.771 | 17.036 | 5.329 | 1.542 | 2.896 | 0.866 | 108.445 |
| concurrency | 0.608 | 0.279 | 0.276 | 0.334 | 0.391 | 8.704 | 4.677 | 45.572 | 115.007 | 14.336 | 125.583 |
| io | 0.283 | 0.280 | 0.266 | 0.253 | 0.290 | 5.266 | 7.368 | 4.058 | 5.464 | 1.354 | 41.209 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17335.232 | 1,731,728 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 267.893 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 530.359 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3882.004 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 135.840 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.471 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 409.595 | 4,599,352 |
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
