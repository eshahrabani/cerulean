# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T20:14:11.968138+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `225d74a97deb990f`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 1 | 78.773 | structured tasks (4 CPUs) |
| Python | 30.044x | 0 | 2457.386 | process pool (4 processes) |
| C | 0.794x | 3 | 51.794 | pthreads (4 threads) |
| Java | 6.229x | 0 | 363.979 | java.lang.Thread (4 threads) |
| C++ | 0.797x | 4 | 67.359 | std::thread (4 threads) |
| C# | 4.911x | 0 | 272.174 | System.Threading.Thread (4 threads) |
| JavaScript | 5.060x | 0 | 224.166 | worker_threads (4 workers) |
| R | 103.777x | 0 | 5908.189 | parallel::mclapply (4 forks) |
| Go | 0.917x | 0 | 59.629 | goroutines (4 workers) |
| Rust | 0.759x | 11 | 49.432 | std::thread (4 threads) |
| PHP | 7.673x | 0 | 584.144 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.838 | 0.848 | 0.824 | 0.755 | 1.398 | 7.664 | 4.713 | 3.776 | 54.042 | 22.509 | 312.622 |
| fannkuch_redux | 1.922 | 1.445 | 1.425 | 1.167 | 1.579 | 9.067 | 7.132 | 9.031 | 69.850 | 25.515 | 523.541 |
| fasta | 6.545 | 4.766 | 4.711 | 4.210 | 6.051 | 9.941 | 9.911 | 10.125 | 101.486 | 21.952 | 409.916 |
| k_nucleotide | 6.682 | 1.963 | 2.017 | 3.056 | 4.075 | 41.809 | 10.794 | 12.177 | 74.511 | 27.119 | 100.273 |
| mandelbrot | 8.172 | 8.147 | 8.011 | 8.087 | 8.373 | 13.862 | 25.765 | 16.349 | 502.096 | 114.235 | 387.466 |
| nbody | 10.158 | 5.337 | 5.065 | 5.059 | 5.847 | 19.389 | 25.454 | 16.705 | 602.642 | 202.059 | 1912.308 |
| pidigits | 1.375 | 0.710 | 0.696 | 0.703 | 0.778 | 7.754 | 4.325 | 11.355 | 24.906 | 8.809 | 167.673 |
| regex_redux | 22.150 | 10.033 | 24.985 | 9.315 | 11.009 | 123.951 | 107.680 | 11.139 | 397.911 | 10.001 | 146.316 |
| reverse_complement | 7.805 | 6.880 | 6.739 | 5.772 | 8.602 | 15.518 | 12.117 | 16.854 | 131.903 | 38.865 | 443.578 |
| spectral_norm | 0.262 | 0.132 | 0.132 | 0.223 | 0.341 | 6.187 | 5.174 | 8.951 | 42.430 | 10.755 | 136.775 |
| startup | 5.552 | 4.500 | 5.757 | 5.301 | 5.308 | 56.637 | 18.166 | 26.543 | 19.633 | 34.441 | 152.310 |
| integer | 1.814 | 1.404 | 3.072 | 1.748 | 1.861 | 4.433 | 6.168 | 6.803 | 181.181 | 17.221 | 259.738 |
| float | 0.980 | 1.028 | 0.984 | 0.977 | 1.065 | 4.649 | 5.955 | 2.925 | 75.339 | 14.387 | 103.004 |
| memory | 0.417 | 0.485 | 0.453 | 0.416 | 0.447 | 3.804 | 3.700 | 6.144 | 7.280 | 2.433 | 22.457 |
| sort | 1.967 | 1.283 | 1.287 | 1.245 | 1.379 | 4.467 | 5.042 | 10.434 | 44.363 | 17.298 | 528.985 |
| text | 0.202 | 0.207 | 0.198 | 0.192 | 0.215 | 4.033 | 3.281 | 3.582 | 5.490 | 1.523 | 40.276 |
| map | 0.221 | 2.066 | 0.472 | 0.620 | 0.584 | 17.116 | 5.130 | 1.796 | 2.873 | 0.829 | 100.124 |
| concurrency | 0.437 | 0.284 | 0.273 | 0.337 | 0.428 | 8.646 | 4.558 | 45.691 | 113.909 | 12.866 | 120.966 |
| io | 0.273 | 0.274 | 0.259 | 0.249 | 0.287 | 5.050 | 7.109 | 3.786 | 5.540 | 1.328 | 39.863 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17655.090 | 1,795,320 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 262.342 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 534.168 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3834.630 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 132.055 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 38.445 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 399.734 | 4,599,352 |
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
