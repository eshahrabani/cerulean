# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-07T04:49:16.066794+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `17dd1d60540dae90`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 73.114 | structured tasks (4 CPUs) |
| Python | 31.963x | 0 | 2470.891 | process pool (4 processes) |
| C | 0.866x | 3 | 52.375 | pthreads (4 threads) |
| Java | 6.578x | 0 | 360.463 | java.lang.Thread (4 threads) |
| C++ | 0.844x | 5 | 67.476 | std::thread (4 threads) |
| C# | 5.212x | 0 | 273.661 | System.Threading.Thread (4 threads) |
| JavaScript | 5.394x | 0 | 227.356 | worker_threads (4 workers) |
| R | 110.130x | 0 | 5949.337 | parallel::mclapply (4 forks) |
| Go | 0.972x | 0 | 59.768 | goroutines (4 workers) |
| Rust | 0.800x | 9 | 49.451 | std::thread (4 threads) |
| PHP | 8.148x | 0 | 589.121 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.586 | 0.904 | 0.820 | 0.752 | 1.419 | 7.773 | 4.772 | 3.742 | 54.383 | 22.843 | 313.012 |
| fannkuch_redux | 1.968 | 1.453 | 1.430 | 1.168 | 1.569 | 8.919 | 7.127 | 9.095 | 70.142 | 25.324 | 524.437 |
| fasta | 6.483 | 4.792 | 4.745 | 4.235 | 6.095 | 9.989 | 9.963 | 10.121 | 103.318 | 22.187 | 411.760 |
| k_nucleotide | 3.346 | 2.004 | 2.032 | 3.064 | 4.090 | 41.993 | 10.841 | 12.973 | 75.824 | 27.248 | 100.872 |
| mandelbrot | 8.218 | 8.211 | 8.063 | 8.123 | 8.424 | 14.010 | 25.961 | 16.242 | 503.232 | 115.037 | 391.724 |
| nbody | 8.587 | 5.342 | 5.066 | 5.060 | 5.825 | 19.350 | 25.691 | 17.100 | 601.580 | 204.587 | 1934.621 |
| pidigits | 1.373 | 0.756 | 0.697 | 0.707 | 0.781 | 7.586 | 4.384 | 10.970 | 25.038 | 8.905 | 167.540 |
| regex_redux | 21.721 | 10.087 | 25.095 | 9.388 | 10.990 | 120.012 | 108.129 | 10.114 | 401.365 | 9.968 | 147.803 |
| reverse_complement | 7.829 | 6.958 | 6.777 | 5.713 | 8.651 | 15.699 | 12.286 | 19.195 | 134.753 | 39.271 | 445.022 |
| spectral_norm | 0.266 | 0.133 | 0.131 | 0.221 | 0.343 | 6.377 | 5.200 | 8.555 | 42.955 | 10.803 | 136.624 |
| startup | 5.507 | 4.524 | 5.617 | 5.247 | 5.288 | 56.941 | 18.221 | 26.975 | 19.803 | 34.666 | 152.947 |
| integer | 1.812 | 1.407 | 3.073 | 1.742 | 1.876 | 4.509 | 6.220 | 7.158 | 182.786 | 17.361 | 260.893 |
| float | 0.991 | 1.004 | 0.981 | 0.981 | 1.057 | 4.679 | 6.012 | 2.914 | 76.002 | 14.505 | 103.432 |
| memory | 0.423 | 0.478 | 0.467 | 0.428 | 0.450 | 3.859 | 3.736 | 6.338 | 7.302 | 2.438 | 22.718 |
| sort | 1.880 | 1.325 | 1.275 | 1.246 | 1.385 | 4.478 | 5.033 | 10.939 | 45.382 | 17.301 | 533.658 |
| text | 0.201 | 0.298 | 0.201 | 0.193 | 0.215 | 4.047 | 3.302 | 3.566 | 5.556 | 1.533 | 40.958 |
| map | 0.228 | 2.129 | 0.471 | 0.610 | 0.590 | 16.845 | 5.134 | 1.530 | 2.879 | 0.833 | 100.649 |
| concurrency | 0.421 | 0.307 | 0.275 | 0.324 | 0.432 | 8.245 | 4.504 | 45.258 | 113.073 | 12.978 | 120.816 |
| io | 0.274 | 0.262 | 0.261 | 0.250 | 0.288 | 5.150 | 7.146 | 4.570 | 5.518 | 1.332 | 39.850 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 18271.062 | 1,822,184 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 263.792 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 530.178 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3845.958 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 132.027 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.747 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 406.273 | 4,599,352 |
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
