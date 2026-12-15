# Self-hosted compiler benchmarks

This directory measures the Cerulean compiler written in Cerulean
(`bootstrap/src/main.ceru`). The runner executes real workloads: checking the
compiler's own 23-module source graph, emitting C, checking the full examples
tree, building and validating the nine runtime kernels, running contract tests,
building the GUI studio and VLC-style applications, and running a two-stage
self-fixpoint. It never substitutes mocks.

These measurements are descriptive compiler infrastructure. They are not the
runtime-dominance contract in [`spec/13-evaluation.md`](../../spec/13-evaluation.md).
The checked-in report measures an earlier C-emission path and C-text fixpoint;
the current default compiler backend is the C-free machine backend, and this
runner has not been updated to time the machine-ELF fixpoint or the new
Qwen4 application. See [`../../docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md)
for report provenance and [`../../bootstrap/fixpoint.md`](../../bootstrap/fixpoint.md)
for current machine-ELF fixpoint evidence.

## Build the measured compiler

```bash
bootstrap/bootstrap.sh
```

The measured binary defaults to the installed `build/selfhost/ceru-self` and
must be built from the current `bootstrap/src` sources. Pass `--compiler` to
measure a different self-hosted binary. The checked-in report was produced
before the machine-backend cutover; its `self-fixpoint` check compares
`stage1.c` and `stage2.c` and therefore only works against a compiler whose
build path emits C (for example with an explicit `--backend c` wrapper) or an
updated runner.

## Run

```bash
# Fast validation without GUI/VLC builds.
python3 benchmark/compiler/run_compiler_benchmarks.py --validate-only

# Five samples per repeated workload; writes results/latest.{json,md}.
python3 benchmark/compiler/run_compiler_benchmarks.py

# Choose a different compiler binary.
python3 benchmark/compiler/run_compiler_benchmarks.py --compiler build/bootstrap/ceru-self0
```

Domains:

| Domain | What is measured |
|---|---|
| `check-self` | parse, load, index, and check the compiler source graph (currently 23 modules) |
| `emit-self` | checker plus deterministic C emission for the compiler |
| `check-examples` | the complete examples tree, including all applications |
| `build-kernel` | check and native build of `benchmark/native/kernels/systems.ceru` |
| `runtime-kernels` | external wall time for all nine validated systems checksums |
| `build-gui` | native GUI studio build (pure Cerulean software-rendered app) |
| `build-vlc` | native VLC-style media cockpit build (pure Cerulean software media app) |
| `test-contracts` | native test/property harness for `examples/contracts.ceru` |
| `self-fixpoint` | stage 1 builds stage 2; historically `stage1.c` and `stage2.c` compared byte-for-byte |

Peak RSS is the maximum resident set size reported by `/usr/bin/time -v`.
Output bytes are the generated C file size where applicable. The runner fails
the run on a checksum mismatch, a build failure, non-deterministic C, or a
fixpoint mismatch; it never reports a skipped workload as success.

The JSON contract is [`report.schema.json`](report.schema.json).
