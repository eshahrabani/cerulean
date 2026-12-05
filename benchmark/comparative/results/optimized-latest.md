# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-05T18:32:50.096632+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `037c08e3e57d7f44`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 142.266 | structured tasks (4 CPUs) |
| Python | 18.423x | 0 | 2479.036 | process pool (4 processes) |
| C | 0.524x | 2 | 53.658 | pthreads (4 threads) |
| Java | 3.857x | 0 | 375.489 | java.lang.Thread (4 threads) |
| C++ | 0.493x | 7 | 68.632 | std::thread (4 threads) |
| C# | 3.095x | 0 | 280.823 | System.Threading.Thread (4 threads) |
| JavaScript | 3.309x | 0 | 236.091 | worker_threads (4 workers) |
| R | 65.484x | 0 | 6100.728 | parallel::mclapply (4 forks) |
| Go | 0.573x | 0 | 61.005 | goroutines (4 workers) |
| Rust | 0.469x | 10 | 49.899 | std::thread (4 threads) |
| PHP | 4.787x | 0 | 604.779 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.345 | 0.958 | 0.854 | 0.763 | 1.517 | 7.719 | 4.947 | 3.928 | 55.967 | 23.361 | 322.939 |
| fannkuch_redux | 2.841 | 1.499 | 1.469 | 1.193 | 1.618 | 9.052 | 7.353 | 9.367 | 70.683 | 26.275 | 544.770 |
| fasta | 9.690 | 4.821 | 4.791 | 4.273 | 6.137 | 10.182 | 10.159 | 9.960 | 102.761 | 22.590 | 419.512 |
| k_nucleotide | 37.476 | 2.129 | 2.046 | 3.110 | 4.148 | 42.909 | 11.217 | 12.928 | 75.041 | 27.390 | 104.187 |
| mandelbrot | 8.321 | 8.268 | 8.195 | 8.180 | 8.544 | 14.208 | 26.335 | 16.831 | 503.217 | 116.948 | 401.446 |
| nbody | 12.535 | 5.361 | 5.130 | 5.154 | 5.919 | 19.764 | 26.116 | 18.912 | 604.974 | 210.798 | 1957.006 |
| pidigits | 1.411 | 0.818 | 0.697 | 0.711 | 0.790 | 7.804 | 4.593 | 11.643 | 24.995 | 8.941 | 173.486 |
| regex_redux | 39.093 | 10.186 | 25.686 | 9.514 | 11.216 | 129.214 | 110.457 | 11.480 | 406.690 | 10.191 | 154.701 |
| reverse_complement | 11.029 | 7.060 | 6.870 | 5.777 | 8.725 | 15.917 | 12.498 | 19.295 | 133.890 | 40.164 | 454.969 |
| spectral_norm | 0.364 | 0.134 | 0.132 | 0.222 | 0.341 | 6.287 | 5.420 | 8.894 | 42.879 | 10.942 | 140.843 |
| startup | 4.862 | 4.540 | 5.640 | 5.038 | 5.524 | 59.108 | 18.947 | 28.752 | 20.816 | 37.319 | 164.153 |
| integer | 1.781 | 1.417 | 3.097 | 1.761 | 1.906 | 4.517 | 6.371 | 6.763 | 177.473 | 17.460 | 267.264 |
| float | 1.099 | 1.150 | 0.982 | 1.005 | 1.082 | 4.748 | 6.188 | 3.220 | 75.920 | 14.773 | 105.837 |
| memory | 1.519 | 0.583 | 0.503 | 0.471 | 0.485 | 3.899 | 3.878 | 6.402 | 7.452 | 2.555 | 23.480 |
| sort | 2.791 | 1.310 | 1.310 | 1.282 | 1.410 | 4.578 | 5.268 | 10.709 | 45.442 | 17.481 | 548.041 |
| text | 0.337 | 0.278 | 0.200 | 0.197 | 0.217 | 4.108 | 3.432 | 3.210 | 5.477 | 1.515 | 42.668 |
| map | 1.865 | 2.477 | 0.490 | 0.662 | 0.744 | 17.401 | 5.473 | 3.547 | 2.928 | 0.853 | 105.167 |
| concurrency | 0.614 | 0.292 | 0.274 | 0.329 | 0.389 | 8.792 | 4.749 | 45.683 | 117.065 | 13.865 | 127.768 |
| io | 0.293 | 0.378 | 0.266 | 0.255 | 0.294 | 5.282 | 7.420 | 4.568 | 5.364 | 1.357 | 42.492 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17206.679 | 1,709,024 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 273.872 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 530.145 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3939.803 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 139.658 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 42.155 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 412.963 | 4,599,352 |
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
