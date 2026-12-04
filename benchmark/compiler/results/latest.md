# Self-hosted compiler benchmarks

These measurements exercise the compiler written in Cerulean. They are descriptive,
not the runtime-dominance contract in `spec/13-evaluation.md`.

- Compiler: `/home/elan/git/cerulean/build/compiler-bench/ceru-self` (ceru-self 0.1.0)
- SHA-256: `146b3f54525c95589796ea8e34027a28e28bbd518db3641eb213ebb091840851`
- Git: `50f5c9747790dd4e5de5e28db5b315240c31913a`
- Samples per repeated domain: 3
- CPU: AMD Ryzen 9 PRO 6950H with Radeon Graphics
- OS: Linux-7.0.0-44-generic-x86_64-with-glibc2.43

| Domain | Kind | Median ms | Min ms | Max ms | Peak RSS KiB | Output bytes | Status |
|---|---|---:|---:|---:|---:|---:|---|
| check-self | check | 1619.41 | 1610.65 | 1638.81 | 868212 |  | ok |
| emit-self | emit | 2537.37 | 2536.15 | 2566.69 | 1398472 | 1384138 | ok |
| check-examples | check | 492.76 | 492.10 | 493.51 | 250136 |  | ok |
| build-kernel | build | 1398.73 | 1388.95 | 1416.21 | 86580 | 134616 | ok |
| runtime-kernels | runtime | 8.61 | 2.71 | 51.24 |  |  | ok |
| build-gui | build | 4088.54 | 4086.43 | 4138.34 | 212012 | 371192 | ok |
| build-vlc | build | 2978.01 | 2971.51 | 2981.66 | 185528 | 249616 | ok |
| test-contracts | test | 1129.40 | 1105.08 | 1166.75 | 77072 | 109760 | ok |
| self-fixpoint | fixpoint | 36744.20 | 36744.20 | 36744.20 |  | 1384138 | ok |

`emit-self` hashes the generated C and fails if repeated runs differ. `self-fixpoint`
builds stage 1 with the measured compiler, builds stage 2 with stage 1, and compares
`stage1.c` with `stage2.c` byte-for-byte. `runtime-kernels` validates every checksum
before reporting external wall time.

