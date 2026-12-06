# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T20:37:02.025249+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `18a44f5e310cd009`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 77.685 | structured tasks (4 CPUs) |
| Python | 30.296x | 0 | 2463.982 | process pool (4 processes) |
| C | 0.823x | 3 | 52.296 | pthreads (4 threads) |
| Java | 6.259x | 0 | 368.388 | java.lang.Thread (4 threads) |
| C++ | 0.804x | 4 | 67.257 | std::thread (4 threads) |
| C# | 4.957x | 0 | 271.447 | System.Threading.Thread (4 threads) |
| JavaScript | 5.157x | 0 | 226.511 | worker_threads (4 workers) |
| R | 104.584x | 0 | 5918.732 | parallel::mclapply (4 forks) |
| Go | 0.928x | 0 | 59.766 | goroutines (4 workers) |
| Rust | 0.760x | 10 | 49.162 | std::thread (4 threads) |
| PHP | 7.739x | 0 | 583.826 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 1.813 | 0.842 | 0.822 | 0.748 | 1.411 | 7.734 | 4.785 | 3.806 | 54.620 | 22.763 | 313.957 |
| fannkuch_redux | 1.920 | 1.423 | 1.439 | 1.166 | 1.571 | 8.761 | 7.144 | 9.084 | 70.046 | 25.229 | 527.254 |
| fasta | 6.537 | 4.742 | 4.734 | 4.193 | 6.039 | 9.897 | 9.866 | 10.111 | 102.187 | 21.894 | 407.844 |
| k_nucleotide | 5.606 | 2.024 | 2.028 | 3.049 | 4.066 | 40.659 | 10.843 | 12.408 | 73.861 | 27.324 | 99.955 |
| mandelbrot | 8.171 | 8.146 | 8.020 | 8.104 | 8.429 | 13.825 | 25.791 | 15.872 | 503.086 | 114.050 | 387.546 |
| nbody | 10.179 | 5.307 | 5.084 | 5.076 | 5.841 | 19.339 | 25.608 | 17.493 | 610.354 | 201.822 | 1918.210 |
| pidigits | 1.365 | 0.732 | 0.689 | 0.703 | 0.775 | 7.837 | 4.358 | 11.209 | 24.541 | 8.842 | 167.773 |
| regex_redux | 22.142 | 10.011 | 25.002 | 9.365 | 10.978 | 131.197 | 106.623 | 11.215 | 396.698 | 9.992 | 148.779 |
| reverse_complement | 7.799 | 6.910 | 6.754 | 5.657 | 8.556 | 15.480 | 12.116 | 18.067 | 132.032 | 38.815 | 442.047 |
| spectral_norm | 0.261 | 0.132 | 0.131 | 0.221 | 0.342 | 6.246 | 5.195 | 9.334 | 42.724 | 10.636 | 134.389 |
| startup | 5.566 | 4.806 | 5.568 | 5.102 | 5.450 | 56.100 | 18.225 | 26.777 | 19.735 | 34.384 | 153.309 |
| integer | 1.828 | 1.394 | 3.050 | 1.761 | 1.879 | 4.432 | 6.134 | 6.854 | 181.387 | 17.112 | 262.084 |
| float | 0.981 | 1.052 | 0.985 | 0.986 | 1.066 | 4.651 | 5.987 | 2.920 | 75.422 | 14.468 | 102.576 |
| memory | 0.421 | 0.474 | 0.459 | 0.414 | 0.457 | 3.819 | 3.704 | 6.143 | 7.376 | 2.421 | 22.090 |
| sort | 1.959 | 1.288 | 1.286 | 1.246 | 1.383 | 4.490 | 5.063 | 10.525 | 44.172 | 17.396 | 529.761 |
| text | 0.203 | 0.204 | 0.202 | 0.190 | 0.213 | 4.060 | 3.285 | 3.705 | 5.622 | 1.524 | 40.001 |
| map | 0.230 | 2.122 | 0.474 | 0.605 | 0.586 | 16.578 | 5.157 | 1.826 | 2.854 | 0.829 | 100.757 |
| concurrency | 0.433 | 0.307 | 0.271 | 0.324 | 0.436 | 8.230 | 4.545 | 45.427 | 111.870 | 12.984 | 120.624 |
| io | 0.273 | 0.379 | 0.258 | 0.252 | 0.287 | 5.053 | 7.019 | 3.733 | 5.393 | 1.341 | 39.774 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17713.170 | 1,795,816 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 264.277 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 532.571 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3826.820 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 132.387 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.523 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 397.815 | 4,599,352 |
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
