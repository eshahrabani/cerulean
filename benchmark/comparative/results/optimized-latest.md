# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-07T03:56:48.009865+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `7302e0df55ed737a`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 73.609 | structured tasks (4 CPUs) |
| Python | 32.031x | 0 | 2487.642 | process pool (4 processes) |
| C | 0.878x | 3 | 52.602 | pthreads (4 threads) |
| Java | 6.591x | 0 | 365.152 | java.lang.Thread (4 threads) |
| C++ | 0.845x | 5 | 67.768 | std::thread (4 threads) |
| C# | 5.209x | 0 | 275.030 | System.Threading.Thread (4 threads) |
| JavaScript | 5.325x | 0 | 227.744 | worker_threads (4 workers) |
| R | 110.950x | 0 | 6007.104 | parallel::mclapply (4 forks) |
| Go | 0.971x | 0 | 60.049 | goroutines (4 workers) |
| Rust | 0.801x | 9 | 49.502 | std::thread (4 threads) |
| PHP | 8.148x | 0 | 591.927 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.591 | 0.849 | 0.846 | 0.758 | 1.417 | 7.835 | 4.807 | 4.077 | 54.794 | 22.778 | 315.898 |
| fannkuch_redux | 1.992 | 1.440 | 1.444 | 1.174 | 1.595 | 9.001 | 7.229 | 9.204 | 71.102 | 25.641 | 533.590 |
| fasta | 6.505 | 4.788 | 4.739 | 4.234 | 6.088 | 10.058 | 9.974 | 10.071 | 103.886 | 22.260 | 413.376 |
| k_nucleotide | 3.379 | 1.956 | 2.032 | 3.083 | 4.114 | 42.073 | 10.880 | 11.970 | 74.500 | 27.275 | 104.190 |
| mandelbrot | 8.228 | 8.239 | 8.112 | 8.203 | 8.504 | 14.068 | 26.030 | 16.300 | 512.614 | 116.196 | 396.883 |
| nbody | 8.928 | 5.325 | 5.084 | 5.106 | 5.889 | 19.497 | 25.759 | 18.057 | 600.829 | 204.543 | 1945.643 |
| pidigits | 1.382 | 0.723 | 0.696 | 0.709 | 0.784 | 7.718 | 4.393 | 11.104 | 25.062 | 8.915 | 170.029 |
| regex_redux | 21.795 | 10.060 | 25.276 | 9.366 | 11.022 | 122.350 | 108.903 | 10.196 | 404.518 | 10.048 | 149.968 |
| reverse_complement | 7.824 | 7.027 | 6.773 | 5.748 | 8.708 | 15.748 | 12.248 | 17.487 | 134.918 | 39.818 | 448.398 |
| spectral_norm | 0.267 | 0.176 | 0.132 | 0.225 | 0.347 | 6.376 | 5.213 | 9.165 | 43.834 | 10.820 | 140.109 |
| startup | 5.444 | 4.619 | 5.580 | 5.066 | 5.252 | 58.106 | 18.220 | 27.634 | 20.387 | 34.738 | 155.919 |
| integer | 1.829 | 1.419 | 3.067 | 1.752 | 1.881 | 4.501 | 6.269 | 6.837 | 181.075 | 17.267 | 261.172 |
| float | 0.991 | 1.020 | 0.999 | 0.986 | 1.072 | 4.741 | 6.072 | 2.898 | 77.880 | 14.593 | 104.607 |
| memory | 0.421 | 0.497 | 0.466 | 0.432 | 0.455 | 3.792 | 3.736 | 6.217 | 7.457 | 2.461 | 23.041 |
| sort | 1.902 | 1.296 | 1.296 | 1.248 | 1.396 | 4.513 | 5.045 | 10.840 | 44.989 | 17.505 | 538.467 |
| text | 0.202 | 0.288 | 0.202 | 0.193 | 0.216 | 4.039 | 3.320 | 3.572 | 5.629 | 1.540 | 41.381 |
| map | 0.229 | 2.275 | 0.483 | 0.620 | 0.590 | 16.975 | 5.149 | 1.550 | 2.874 | 0.835 | 101.303 |
| concurrency | 0.428 | 0.331 | 0.276 | 0.352 | 0.431 | 8.638 | 4.622 | 46.801 | 115.778 | 13.362 | 122.506 |
| io | 0.273 | 0.273 | 0.262 | 0.245 | 0.288 | 5.123 | 7.162 | 3.763 | 5.516 | 1.332 | 40.624 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 18574.999 | 1,822,184 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 277.853 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 545.558 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3952.907 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 134.279 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.088 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 415.586 | 4,599,352 |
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
