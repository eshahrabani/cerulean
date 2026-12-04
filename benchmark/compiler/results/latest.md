# Self-hosted compiler benchmarks

These measurements exercise the compiler written in Cerulean. They are descriptive,
not the runtime-dominance contract in `spec/13-evaluation.md`.

- Compiler: `/home/elan/git/cerulean/build/selfhost/ceru-self` (ceru-self 0.1.0)
- SHA-256: `15daa9c189e796f8c6ad3a909e65805d68634d17a95c38ca016fc740f90af21a`
- Git: `acceee42e7bbf9f88510b88a1a5ae4e34dda6795`
- Samples per repeated domain: 5
- CPU: AMD Ryzen 9 PRO 6950H with Radeon Graphics
- OS: Linux-7.0.0-44-generic-x86_64-with-glibc2.43

| Domain | Kind | Median ms | Min ms | Max ms | Peak RSS KiB | Output bytes | Status |
|---|---|---:|---:|---:|---:|---:|---|
| check-self | check | 1475.16 | 1455.66 | 1482.60 | 879916 |  | ok |
| emit-self | emit | 2306.23 | 2293.49 | 2318.74 | 1417712 | 1401078 | ok |
| check-examples | check | 444.17 | 435.43 | 447.94 | 250560 |  | ok |
| build-kernel | build | 1254.98 | 1240.72 | 1292.79 | 85144 | 134632 | ok |
| runtime-kernels | runtime | 7.66 | 2.23 | 44.72 |  |  | ok |
| build-gui | build | 3614.83 | 3585.69 | 3652.88 | 209964 | 371192 | ok |
| build-vlc | build | 2651.74 | 2647.22 | 2656.47 | 183988 | 249616 | ok |
| test-contracts | test | 999.70 | 984.64 | 1006.95 | 75160 | 109760 | ok |
| self-fixpoint | fixpoint | 32951.39 | 32951.39 | 32951.39 |  | 1401078 | ok |

`emit-self` hashes the generated C and fails if repeated runs differ. `self-fixpoint`
builds stage 1 with the measured compiler, builds stage 2 with stage 1, and compares
`stage1.c` with `stage2.c` byte-for-byte. `runtime-kernels` validates every checksum
before reporting external wall time.

