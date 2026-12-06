# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T01:06:40.640185+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `05d6fb7b3e20079e`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 0 | 95.171 | structured tasks (4 CPUs) |
| Python | 23.305x | 0 | 2443.987 | process pool (4 processes) |
| C | 0.656x | 3 | 53.172 | pthreads (4 threads) |
| Java | 4.875x | 0 | 364.859 | java.lang.Thread (4 threads) |
| C++ | 0.625x | 7 | 67.828 | std::thread (4 threads) |
| C# | 3.913x | 0 | 278.247 | System.Threading.Thread (4 threads) |
| JavaScript | 3.860x | 0 | 231.704 | worker_threads (4 workers) |
| R | 82.412x | 0 | 6031.903 | parallel::mclapply (4 forks) |
| Go | 0.729x | 0 | 60.706 | goroutines (4 workers) |
| Rust | 0.596x | 9 | 49.908 | std::thread (4 threads) |
| PHP | 6.096x | 0 | 599.163 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 4.131 | 0.938 | 0.859 | 0.764 | 1.511 | 7.846 | 4.962 | 3.872 | 55.465 | 23.670 | 320.246 |
| fannkuch_redux | 1.934 | 1.474 | 1.442 | 1.188 | 1.582 | 8.971 | 7.309 | 9.381 | 69.997 | 25.810 | 539.370 |
| fasta | 7.781 | 4.847 | 4.775 | 4.255 | 6.087 | 10.111 | 10.177 | 10.121 | 101.162 | 22.392 | 414.900 |
| k_nucleotide | 16.630 | 2.001 | 2.044 | 3.118 | 4.141 | 43.334 | 11.138 | 12.392 | 74.908 | 27.490 | 103.574 |
| mandelbrot | 8.505 | 8.233 | 8.116 | 8.181 | 8.465 | 14.043 | 26.113 | 16.419 | 494.894 | 115.843 | 395.173 |
| nbody | 10.375 | 5.504 | 5.117 | 5.124 | 5.872 | 19.881 | 26.442 | 18.519 | 589.006 | 206.991 | 1936.731 |
| pidigits | 1.451 | 0.860 | 0.699 | 0.716 | 0.778 | 8.009 | 4.504 | 12.616 | 24.801 | 8.914 | 172.568 |
| regex_redux | 22.139 | 10.159 | 25.330 | 9.495 | 11.113 | 120.246 | 108.921 | 11.581 | 402.800 | 10.067 | 151.286 |
| reverse_complement | 9.154 | 7.019 | 6.819 | 5.727 | 8.688 | 15.758 | 12.415 | 19.285 | 132.795 | 39.794 | 452.369 |
| spectral_norm | 0.320 | 0.133 | 0.133 | 0.221 | 0.341 | 6.453 | 5.368 | 8.620 | 42.039 | 10.722 | 138.337 |
| startup | 4.873 | 4.270 | 5.400 | 5.190 | 5.610 | 58.387 | 18.676 | 28.670 | 20.202 | 37.307 | 160.880 |
| integer | 1.637 | 1.425 | 3.073 | 1.763 | 1.893 | 4.492 | 6.320 | 6.381 | 176.356 | 17.270 | 266.699 |
| float | 1.000 | 1.060 | 0.982 | 0.999 | 1.076 | 4.704 | 6.125 | 2.992 | 75.988 | 14.766 | 105.002 |
| memory | 0.479 | 0.582 | 0.498 | 0.459 | 0.497 | 3.834 | 3.802 | 6.316 | 7.453 | 2.544 | 22.952 |
| sort | 2.023 | 1.408 | 1.313 | 1.266 | 1.404 | 4.580 | 5.243 | 11.303 | 46.060 | 17.579 | 538.212 |
| text | 0.220 | 0.305 | 0.199 | 0.194 | 0.215 | 4.136 | 3.438 | 1.773 | 5.438 | 1.576 | 41.724 |
| map | 1.598 | 2.386 | 0.487 | 0.666 | 0.743 | 16.479 | 5.381 | 1.536 | 2.898 | 0.857 | 103.627 |
| concurrency | 0.580 | 0.294 | 0.279 | 0.334 | 0.400 | 8.359 | 4.670 | 46.011 | 116.288 | 14.218 | 126.938 |
| io | 0.343 | 0.277 | 0.265 | 0.246 | 0.291 | 5.236 | 7.245 | 3.918 | 5.437 | 1.353 | 41.315 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17092.106 | 1,711,528 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 274.656 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 526.830 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3901.794 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 138.571 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.390 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 407.468 | 4,599,352 |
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
