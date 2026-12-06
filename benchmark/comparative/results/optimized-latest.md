# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T01:24:25.920890+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `ac8ccdde0887bd5b`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 94.080 | structured tasks (4 CPUs) |
| Python | 25.823x | 0 | 2470.477 | process pool (4 processes) |
| C | 0.735x | 3 | 53.500 | pthreads (4 threads) |
| Java | 5.401x | 0 | 362.691 | java.lang.Thread (4 threads) |
| C++ | 0.695x | 4 | 68.266 | std::thread (4 threads) |
| C# | 4.346x | 0 | 280.855 | System.Threading.Thread (4 threads) |
| JavaScript | 4.497x | 0 | 235.090 | worker_threads (4 workers) |
| R | 91.696x | 0 | 6069.597 | parallel::mclapply (4 forks) |
| Go | 0.812x | 0 | 61.045 | goroutines (4 workers) |
| Rust | 0.659x | 10 | 50.014 | std::thread (4 threads) |
| PHP | 6.741x | 0 | 602.982 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.235 | 0.932 | 0.868 | 0.765 | 1.505 | 7.802 | 4.945 | 3.849 | 55.756 | 23.607 | 323.031 |
| fannkuch_redux | 1.982 | 1.457 | 1.455 | 1.184 | 1.597 | 8.885 | 7.364 | 9.464 | 70.425 | 25.954 | 539.324 |
| fasta | 7.834 | 4.827 | 4.832 | 4.340 | 6.227 | 10.223 | 10.217 | 10.035 | 102.966 | 22.418 | 418.808 |
| k_nucleotide | 16.688 | 2.021 | 2.052 | 3.101 | 4.175 | 42.803 | 11.124 | 13.377 | 74.937 | 27.688 | 105.904 |
| mandelbrot | 8.291 | 8.351 | 8.168 | 8.271 | 8.584 | 14.218 | 26.333 | 17.926 | 503.067 | 117.259 | 392.339 |
| nbody | 10.414 | 5.417 | 5.142 | 5.129 | 5.922 | 19.968 | 26.364 | 18.032 | 597.937 | 209.131 | 1950.182 |
| pidigits | 1.474 | 0.733 | 0.708 | 0.710 | 0.782 | 7.929 | 4.512 | 10.993 | 24.761 | 8.893 | 171.611 |
| regex_redux | 22.248 | 10.193 | 25.437 | 9.446 | 11.172 | 117.328 | 110.302 | 11.415 | 404.776 | 10.122 | 151.788 |
| reverse_complement | 9.215 | 7.023 | 6.891 | 5.761 | 8.775 | 15.940 | 12.494 | 19.437 | 132.768 | 40.078 | 453.948 |
| spectral_norm | 0.317 | 0.201 | 0.134 | 0.222 | 0.356 | 6.441 | 5.404 | 8.629 | 42.613 | 10.877 | 140.720 |
| startup | 4.836 | 4.519 | 5.394 | 5.124 | 5.338 | 58.142 | 19.118 | 28.472 | 20.431 | 37.106 | 161.165 |
| integer | 1.661 | 1.551 | 3.115 | 1.776 | 1.910 | 4.562 | 6.408 | 6.813 | 179.212 | 17.475 | 268.424 |
| float | 1.019 | 1.030 | 1.004 | 0.993 | 1.074 | 4.767 | 6.236 | 2.966 | 75.995 | 14.794 | 105.189 |
| memory | 0.462 | 0.525 | 0.500 | 0.472 | 0.503 | 3.887 | 3.838 | 6.282 | 7.376 | 2.555 | 23.533 |
| sort | 2.043 | 1.346 | 1.314 | 1.273 | 1.424 | 4.586 | 5.246 | 11.199 | 46.081 | 17.522 | 546.429 |
| text | 0.208 | 0.247 | 0.203 | 0.195 | 0.218 | 4.119 | 3.469 | 3.724 | 5.451 | 1.599 | 42.915 |
| map | 0.321 | 2.465 | 0.510 | 0.667 | 0.774 | 17.069 | 5.400 | 2.008 | 2.893 | 0.862 | 106.889 |
| concurrency | 0.550 | 0.285 | 0.274 | 0.329 | 0.412 | 8.767 | 4.697 | 46.525 | 117.637 | 13.674 | 125.001 |
| io | 0.282 | 0.377 | 0.265 | 0.254 | 0.297 | 5.254 | 7.384 | 3.945 | 5.396 | 1.367 | 42.396 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17133.295 | 1,711,528 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 265.243 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 535.755 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3881.793 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 133.839 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.839 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 409.200 | 4,599,352 |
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
