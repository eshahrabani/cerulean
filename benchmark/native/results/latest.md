# Cerulean native comprehensive benchmark

- Generated: 2026-12-04T17:36:47.296956+00:00
- Compiler: `build/selfhost/ceru-self` (c backend, sha256 `15daa9c189e796f8`)
- Host: AMD Ryzen 9 PRO 6950H with Radeon Graphics / Linux 7.0.0-44-generic / x86_64
- Method: 1 warmups, 7 timed rounds, 3 builds per source.

| Benchmark | Category | Internal median (ms) | 95% CI | External median (ms) | Build median (ms) | Binary (B) | Peak RSS (KiB) |
|---|---|---:|---|---:|---:|---:|---:|
| binary_trees | allocation/tree | 70.648 | [70.389, 71.796] | 76.462 | 1021.730 | 109744 | 14652 |
| fannkuch_redux | integer/permutation | 242.856 | [242.595, 249.277] | 256.675 | 1137.476 | 113752 | 144816 |
| fasta | text/random-generation | 301.294 | [297.836, 302.912] | 310.862 | 1078.736 | 109616 | 111676 |
| k_nucleotide | associative-map/text | 220.254 | [219.481, 221.138] | 232.759 | 1159.160 | 121984 | 143304 |
| mandelbrot | floating-point | 759.392 | [708.093, 762.895] | 764.523 | 1062.470 | 113728 | 2368 |
| nbody | floating-point | 882.046 | [875.788, 892.043] | 916.300 | 1394.856 | 151864 | 424248 |
| pidigits | big-integer | 81.491 | [80.214, 84.239] | 86.792 | 1111.696 | 113720 | 22576 |
| regex_redux | regex/text | 1331.794 | [1324.938, 1364.218] | 1397.038 | 1176.235 | 126128 | 826140 |
| reverse_complement | text/bytes | 231.789 | [230.647, 232.157] | 238.517 | 1038.635 | 109648 | 41908 |
| spectral_norm | floating-point | 66.818 | [65.560, 67.430] | 71.817 | 1114.892 | 118792 | 17880 |
| startup | process-startup | 0.002 | [0.001, 0.002] | 4.769 | 1266.130 | 134632 | 2376 |
| integer | integer | 17.071 | [16.879, 17.443] | 21.158 | 1266.130 | 134632 | 2384 |
| float | floating-point | 1.238 | [0.984, 1.375] | 5.297 | 1266.130 | 134632 | 2340 |
| memory | allocation | 4.281 | [4.111, 4.400] | 8.465 | 1266.130 | 134632 | 4644 |
| sort | sorting | 42.696 | [42.161, 43.829] | 46.946 | 1266.130 | 134632 | 2768 |
| text | text/bytes | 7.527 | [7.266, 7.776] | 11.801 | 1266.130 | 134632 | 2340 |
| map | associative-map | 3.467 | [3.396, 3.671] | 7.618 | 1266.130 | 134632 | 5584 |
| concurrency | concurrency | 5.558 | [5.413, 5.703] | 10.174 | 1266.130 | 134632 | 2320 |
| io | file-io | 6.903 | [6.634, 7.260] | 10.897 | 1266.130 | 134632 | 2376 |

Total internal kernel time: **4277.125 ms**; total external wall time: **4478.868 ms**.

## Compiler workloads

| Workload | Kind | Median (ms) | 95% CI | Peak RSS (KiB) |
|---|---|---:|---|---:|
| check-self | check | 1469.636 | [1465.831, 1475.214] | 879848 |
| check-examples | check | 440.629 | [440.408, 443.073] | 250428 |
| emit-self | emit | 2296.410 | [2281.964, 2311.581] | 1417680 |

All measured benchmark programs are Cerulean source compiled by the self-hosted compiler. No other-language benchmark source or binary is included.
