# Self-hosted compiler benchmarks

These measurements exercise the compiler written in Cerulean. They are descriptive,
not the runtime-dominance contract in `spec/13-evaluation.md`.

- Compiler: `/home/elan/git/cerulean/build/compiler-bench/ceru-self` (ceru-self 0.1.0)
- SHA-256: `05166e930c20df7b0c2458d8c0814de4a95d590b7456d6bbde53ff35ae868329`
- Git: `12c3ba7f4d5c89c7d15e062f510bf519e93fc368`
- Samples per repeated domain: 3
- CPU: AMD Ryzen 9 PRO 6950H with Radeon Graphics
- OS: Linux-7.0.0-44-generic-x86_64-with-glibc2.43

| Domain | Kind | Median ms | Min ms | Max ms | Peak RSS KiB | Output bytes | Status |
|---|---|---:|---:|---:|---:|---:|---|
| check-self | check | 1104.85 | 1100.11 | 1108.72 | 619076 |  | ok |
| emit-self | emit | 1821.21 | 1801.86 | 1826.79 | 1035552 | 1142464 | ok |
| check-examples | check | 359.40 | 358.12 | 359.70 | 196344 |  | ok |
| build-kernel | build | 1399.34 | 1383.53 | 1399.58 | 87236 | 134616 | ok |
| runtime-kernels | runtime | 8.66 | 2.83 | 48.66 |  |  | ok |
| build-gui | build | 4027.74 | 3971.60 | 4037.81 | 212516 | 371192 | ok |
| build-vlc | build | 2958.27 | 2942.43 | 2962.12 | 185604 | 249616 | ok |
| test-contracts | test | 1115.14 | 1092.61 | 1123.52 | 77252 | 109760 | ok |
| self-fixpoint | fixpoint | 29584.28 | 29584.28 | 29584.28 |  | 1142464 | ok |

`emit-self` hashes the generated C and fails if repeated runs differ. `self-fixpoint`
builds stage 1 with the measured compiler, builds stage 2 with stage 1, and compares
`stage1.c` with `stage2.c` byte-for-byte. `runtime-kernels` validates every checksum
before reporting external wall time.

