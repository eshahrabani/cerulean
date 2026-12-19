# Self-hosted compiler benchmarks

This directory measures the Cerulean compiler written in Cerulean
(`bootstrap/src/main.ceru`). The runner executes real workloads: checking the
compiler's own source graph (currently 26 modules and 1,935 functions; see
[`bootstrap/fixpoint.md`](../../bootstrap/fixpoint.md) for the canonical
measurement), emitting C, checking the full examples tree, building and
validating the eight non-startup systems runtime kernels, running contract
tests, building the GUI studio and VLC-style applications, and running a
two-stage self-fixpoint. It never substitutes mocks.

These measurements are descriptive compiler infrastructure. They are not the
runtime-dominance contract in [`spec/13-evaluation.md`](../../spec/13-evaluation.md).
The checked-in report measures an earlier C-emission path and C-text fixpoint;
the current default compiler backend is the C-free machine backend, and this
runner has not been updated to time the machine-ELF fixpoint or the new Qwen4
application. See [`docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md) for report
provenance and [`bootstrap/fixpoint.md`](../../bootstrap/fixpoint.md) for
current machine-ELF fixpoint evidence.

> **Important:** `self-fixpoint` runs `ceru build` twice and compares
> `stage1.c` with `stage2.c` byte-for-byte. The current machine-first compiler
> emits ELF rather than C, so this check cannot run on the default machine
> compiler; it works only with a compiler whose build path emits C (for example
> a wrapper selecting the C backend) or an updated runner. The checked-in
> report predates that cutover.

## Build the measured compiler

```bash
bootstrap/bootstrap.sh
```

The measured binary defaults to the installed `build/selfhost/ceru-self` and
must be built from the current `bootstrap/src` sources. Override it with
`--compiler`, or set `CERULEAN_CERU` for the default path. The checked-in
report was produced before the machine-backend cutover and includes a
developer-specific absolute compiler path and historical C-emission backend
limitations in its generated metadata; do not hand-edit it.

## Run

```bash
# Validate with one sample, skip GUI/VLC builds, and write no report.
python3 benchmark/compiler/run_compiler_benchmarks.py --validate-only

# Five samples per repeated domain (default); writes results/latest.{json,md}.
# Default output overwrites checked-in history, so redirect for scratch runs.
python3 benchmark/compiler/run_compiler_benchmarks.py \
  --output build/compiler/latest.json --markdown build/compiler/latest.md

# One sample and skip GUI/VLC builds; still writes the report paths.
python3 benchmark/compiler/run_compiler_benchmarks.py --quick

# Choose a different compiler binary.
python3 benchmark/compiler/run_compiler_benchmarks.py --compiler build/bootstrap/ceru-self0
```

`--samples` controls repeated domain samples (default 5); `quick` forces one
sample and omits `build-gui` and `build-vlc`, and `--validate-only` forces one
sample while skipping those builds and writing no report. `--output` and
`--markdown` default to `benchmark/compiler/results/latest.json` and
`benchmark/compiler/results/latest.md`.

Domains:

| Domain | What is measured |
|---|---|
| `check-self` | parse, load, index, and check the compiler source graph (currently 26 modules; the checked-in report predates the current tree) |
| `emit-self` | checker plus deterministic C emission for the compiler |
| `check-examples` | the complete examples tree, including all applications |
| `build-kernel` | check and native build of `benchmark/native/kernels/systems.ceru` |
| `runtime-kernels` | external wall time for the eight validated non-startup systems kernels (`integer`, `float`, `memory`, `sort`, `text`, `map`, `concurrency`, `io`), one pass |
| `build-gui` | native GUI studio build (pure Cerulean software-rendered app) |
| `build-vlc` | native VLC-style media cockpit build (pure Cerulean software media app) |
| `test-contracts` | native test/property harness for `examples/contracts.ceru` |
| `self-fixpoint` | one measurement of the two-stage build; historically compares `stage1.c` and `stage2.c` byte-for-byte |

Repeated domains use `--samples` measurements (default 5). `runtime-kernels` is
a single pass timing each of the eight kernels once, and `self-fixpoint` is a
single measurement.

Peak RSS is the maximum resident set size reported by `/usr/bin/time -v`.
`output_bytes` is the generated C file size for `emit-self` and `self-fixpoint`
and the final executable size for `build-kernel`, `build-gui`, `build-vlc`, and
`test-contracts`; domains without a file output leave it empty. The runner
fails the run on a checksum mismatch, a build failure, non-deterministic C, or a
fixpoint mismatch; it never reports a skipped workload as success.

The JSON contract is [`report.schema.json`](report.schema.json).
