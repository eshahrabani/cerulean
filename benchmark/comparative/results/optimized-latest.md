# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T02:48:39.568112+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `d115ba9a17b451bb`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 2 | 87.741 | structured tasks (4 CPUs) |
| Python | 27.268x | 0 | 2457.452 | process pool (4 processes) |
| C | 0.776x | 3 | 53.399 | pthreads (4 threads) |
| Java | 5.773x | 0 | 379.089 | java.lang.Thread (4 threads) |
| C++ | 0.733x | 5 | 68.417 | std::thread (4 threads) |
| C# | 4.582x | 0 | 279.683 | System.Threading.Thread (4 threads) |
| JavaScript | 5.001x | 0 | 237.231 | worker_threads (4 workers) |
| R | 96.250x | 0 | 6046.073 | parallel::mclapply (4 forks) |
| Go | 0.854x | 0 | 60.750 | goroutines (4 workers) |
| Rust | 0.695x | 9 | 49.865 | std::thread (4 threads) |
| PHP | 7.108x | 0 | 597.553 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.294 | 0.904 | 0.837 | 0.766 | 1.513 | 7.842 | 4.922 | 3.871 | 55.347 | 23.737 | 319.209 |
| fannkuch_redux | 1.975 | 1.452 | 1.448 | 1.182 | 1.606 | 9.006 | 7.320 | 9.444 | 70.087 | 25.781 | 538.813 |
| fasta | 7.788 | 4.843 | 4.808 | 4.268 | 6.124 | 10.145 | 10.230 | 9.855 | 102.445 | 22.165 | 417.300 |
| k_nucleotide | 12.960 | 2.000 | 2.051 | 3.103 | 4.137 | 44.188 | 11.199 | 12.825 | 74.631 | 27.491 | 103.686 |
| mandelbrot | 8.283 | 8.197 | 8.106 | 8.206 | 8.485 | 14.027 | 26.219 | 16.724 | 498.531 | 115.434 | 392.462 |
| nbody | 10.400 | 5.441 | 5.164 | 5.114 | 5.899 | 19.807 | 26.156 | 17.161 | 592.946 | 206.319 | 1947.477 |
| pidigits | 1.467 | 0.818 | 0.697 | 0.711 | 0.784 | 7.967 | 4.519 | 12.182 | 24.590 | 8.910 | 170.748 |
| regex_redux | 22.006 | 10.206 | 25.447 | 9.450 | 11.095 | 131.689 | 109.954 | 11.601 | 403.976 | 10.109 | 151.078 |
| reverse_complement | 9.115 | 7.072 | 6.842 | 5.751 | 8.712 | 15.851 | 12.378 | 19.341 | 133.244 | 39.867 | 453.483 |
| spectral_norm | 0.315 | 0.175 | 0.133 | 0.226 | 0.342 | 6.538 | 5.368 | 8.774 | 42.632 | 10.847 | 138.425 |
| startup | 4.650 | 4.493 | 5.757 | 5.173 | 5.513 | 59.111 | 18.992 | 28.479 | 20.372 | 37.133 | 161.247 |
| integer | 1.626 | 1.440 | 3.098 | 1.757 | 1.892 | 4.550 | 6.402 | 6.448 | 178.883 | 17.432 | 267.923 |
| float | 0.994 | 1.100 | 0.981 | 0.991 | 1.082 | 4.722 | 6.104 | 3.891 | 74.333 | 14.691 | 105.111 |
| memory | 0.455 | 0.654 | 0.505 | 0.465 | 0.500 | 3.927 | 3.820 | 6.326 | 7.378 | 2.551 | 23.245 |
| sort | 2.029 | 1.317 | 1.307 | 1.271 | 1.406 | 4.621 | 5.243 | 11.130 | 46.226 | 17.638 | 543.701 |
| text | 0.206 | 0.249 | 0.201 | 0.192 | 0.217 | 4.129 | 3.450 | 3.657 | 5.473 | 1.582 | 41.780 |
| map | 0.262 | 2.433 | 0.493 | 0.659 | 0.752 | 16.852 | 5.401 | 3.585 | 2.890 | 0.862 | 104.498 |
| concurrency | 0.632 | 0.284 | 0.276 | 0.328 | 0.398 | 8.815 | 4.712 | 47.196 | 118.030 | 13.647 | 124.721 |
| io | 0.283 | 0.322 | 0.266 | 0.251 | 0.294 | 5.301 | 7.293 | 4.737 | 5.437 | 1.357 | 41.163 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 17364.220 | 1,731,728 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 269.975 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 527.951 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 3921.683 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 140.834 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 40.295 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 411.416 | 4,599,352 |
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
