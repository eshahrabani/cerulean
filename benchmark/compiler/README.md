# Self-hosted compiler benchmarks

This directory measures the Cerulean compiler that is written in Cerulean
(`bootstrap/src/main.ceru`), not the Python bootstrap seed. The runner executes
real workloads: checking the compiler's own 12-module source, emitting C,
checking the full examples tree, building and validating the nine runtime
kernels, running contract tests, building the GUI and VLC applications, and
proving the stage-1/stage-2 C fixpoint.

These measurements are descriptive compiler infrastructure. They are not the
runtime-dominance contract in [`spec/13-evaluation.md`](../../spec/13-evaluation.md).
Runtime performance has two separate records: `benchmark/run_benchmarks.py`
measures the reference LLVM pipeline against C/C++/Rust, and
`benchmark/comparative/` measures the self-hosted C backend against the ten
major general-purpose languages. The comparative result currently shows the
self-hosted C backend roughly 28–34x slower than Rust/C++/C/Go on the geometric
mean; it is not a substitute for the reference runtime target.

## Build the measured compiler

```bash
bootstrap/bootstrap.sh
```

The measured binary defaults to the installed `build/selfhost/ceru-self` and
must be built from the current `bootstrap/src` sources. Pass `--compiler` to
measure a different self-hosted binary.
The compiler emits C and invokes the host C/C++ toolchain; `pkg-config` is used
for GUI foreign modules.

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
| `check-self` | parse, load, index, and check the 12-module compiler |
| `emit-self` | checker plus deterministic C emission for the compiler |
| `check-examples` | the complete examples tree, including both applications |
| `build-kernel` | check and native build of `benchmark/native/kernels/systems.ceru` |
| `runtime-kernels` | external wall time for all nine validated systems checksums |
| `build-gui` | native GUI studio build with GTK4/Cairo |
| `build-vlc` | native VLC-style application build with libvlc |
| `test-contracts` | native test/property harness for `examples/contracts.ceru` |
| `self-fixpoint` | stage 1 builds stage 2; `stage1.c` and `stage2.c` compared byte-for-byte |

Peak RSS is the maximum resident set size reported by `/usr/bin/time -v`.
Output bytes are the generated C file size where applicable. The runner fails
the run on a checksum mismatch, a build failure, non-deterministic C, or a
fixpoint mismatch; it never reports a skipped workload as success.

The JSON contract is [`report.schema.json`](report.schema.json).
