# Cerulean comparative benchmark: major-language baselines

- Generated: 2026-12-06T17:09:14.931739+00:00
- Self-hosted compiler: `build/selfhost/ceru-self` (sha256 `b796236d4e095b28`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Languages measured: 11
- Benchmarks: 19
- Method: 2 warmups, 21 timed rounds, 3 builds per source.

Language selection: TIOBE Index November 2026 top 12; SQL (query language) and Visual Basic (no maintained Linux implementation) excluded, leaving the ten general-purpose languages Python, C, Java, C++, C#, JavaScript, R, Go, Rust, and PHP

## Relative performance

| Language | Geometric-mean slowdown vs Cerulean | Wins | Total median (ms) | Concurrency model |
|---|---:|---:|---:|---|
| Cerulean | 1.000x | 3 | 90.047 | structured tasks (4 CPUs) |
| Python | 28.567x | 0 | 2707.377 | process pool (4 processes) |
| C | 0.753x | 4 | 57.255 | pthreads (4 threads) |
| Java | 5.850x | 0 | 401.991 | java.lang.Thread (4 threads) |
| C++ | 0.761x | 3 | 74.532 | std::thread (4 threads) |
| C# | 4.689x | 0 | 300.558 | System.Threading.Thread (4 threads) |
| JavaScript | 4.873x | 0 | 248.896 | worker_threads (4 workers) |
| R | 97.427x | 0 | 6453.906 | parallel::mclapply (4 forks) |
| Go | 0.874x | 0 | 66.380 | goroutines (4 workers) |
| Rust | 0.718x | 9 | 54.569 | std::thread (4 threads) |
| PHP | 7.306x | 0 | 646.426 | pcntl forks (4 processes) |

Slowdown is the language median divided by the Cerulean median; lower is faster. The geometric mean weights all 19 workloads equally; startup uses external wall time.

## Per-workload medians

| Benchmark | Cerulean | C | C++ | Rust | Go | Java | C# | JavaScript | Python | PHP | R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| binary_trees | 2.200 | 0.923 | 0.921 | 0.837 | 1.584 | 7.230 | 5.310 | 4.463 | 59.922 | 25.156 | 344.896 |
| fannkuch_redux | 2.162 | 1.585 | 1.600 | 1.295 | 1.764 | 9.619 | 7.888 | 9.942 | 77.677 | 27.904 | 567.377 |
| fasta | 8.651 | 5.265 | 5.289 | 4.686 | 6.756 | 11.043 | 10.980 | 11.184 | 112.683 | 24.370 | 449.102 |
| k_nucleotide | 8.237 | 2.186 | 2.252 | 3.396 | 4.543 | 46.290 | 12.024 | 13.679 | 82.084 | 29.940 | 110.267 |
| mandelbrot | 9.042 | 9.050 | 8.930 | 9.053 | 9.348 | 15.343 | 28.789 | 18.160 | 556.304 | 127.064 | 412.246 |
| nbody | 11.305 | 5.838 | 5.672 | 5.640 | 6.507 | 21.235 | 28.376 | 19.624 | 656.201 | 223.754 | 2104.076 |
| pidigits | 1.518 | 0.795 | 0.772 | 0.780 | 0.871 | 8.413 | 4.815 | 12.159 | 27.448 | 9.788 | 180.912 |
| regex_redux | 24.428 | 11.102 | 27.778 | 10.319 | 12.132 | 140.199 | 118.244 | 12.093 | 439.764 | 10.999 | 161.907 |
| reverse_complement | 9.903 | 7.666 | 7.543 | 6.314 | 9.538 | 17.169 | 13.461 | 18.783 | 146.459 | 43.395 | 488.185 |
| spectral_norm | 0.301 | 0.144 | 0.146 | 0.245 | 0.384 | 6.559 | 5.734 | 9.495 | 46.813 | 11.937 | 147.619 |
| startup | 5.020 | 4.988 | 5.854 | 5.638 | 6.021 | 61.261 | 19.610 | 29.527 | 21.551 | 37.345 | 164.196 |
| integer | 1.996 | 1.554 | 3.418 | 1.928 | 2.087 | 4.916 | 6.880 | 8.376 | 199.738 | 18.887 | 287.726 |
| float | 1.088 | 1.112 | 1.103 | 1.094 | 1.186 | 5.239 | 6.646 | 3.170 | 83.849 | 15.953 | 113.212 |
| memory | 0.456 | 0.505 | 0.509 | 0.457 | 0.495 | 4.168 | 4.071 | 6.809 | 8.075 | 2.685 | 24.911 |
| sort | 2.194 | 1.426 | 1.421 | 1.398 | 1.565 | 4.948 | 5.609 | 12.309 | 49.354 | 19.287 | 573.901 |
| text | 0.227 | 0.266 | 0.223 | 0.213 | 0.239 | 4.458 | 3.641 | 3.959 | 6.046 | 1.696 | 44.007 |
| map | 0.263 | 2.275 | 0.521 | 0.675 | 0.654 | 18.973 | 5.705 | 2.037 | 3.149 | 0.912 | 106.627 |
| concurrency | 0.741 | 0.298 | 0.291 | 0.331 | 0.388 | 9.406 | 5.010 | 48.972 | 124.212 | 13.877 | 129.676 |
| io | 0.316 | 0.277 | 0.288 | 0.270 | 0.317 | 5.522 | 7.765 | 4.153 | 6.048 | 1.478 | 43.063 |

*All values are milliseconds. Startup uses external wall time; all others use the implementation's internal timer.*

## Build and artifact size

| Language | Version | Build median (ms) | Source/binary bytes |
|---|---|---:|---:|
| Cerulean | ceru-self 0.1.0 | 19324.278 | 1,787,312 |
| Python | Python 3.15.2 | 0.000 | 0 |
| C | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 293.127 | 25,632 |
| Java | openjdk version "21.0.13.1" 2026-11-17 | 568.634 | 18,011 |
| C++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 | 4166.720 | 193,600 |
| C# | Mono JIT compiler version 6.14.1 (tarball Tue Apr 29 17:43:02 UTC 2025) | 144.861 | 13,312 |
| JavaScript | v24.19.0 | 0.000 | 0 |
| R | Rscript (R) version 4.6.2 (2026-10-29) | 0.000 | 0 |
| Go | go version go1.26.8 linux/amd64 | 41.011 | 2,605,254 |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | 443.351 | 4,599,352 |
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
