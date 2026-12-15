# Cerulean native comprehensive benchmark

This suite measures general-purpose Cerulean performance with **Cerulean-only
programs**. Every measured kernel is `.ceru` source compiled by the
self-hosted compiler. The suite contains no C, C++, Rust, or other-language
benchmark implementation and links no benchmark binary from another language.
The runner selects the self-hosted `--backend c` path by default (host C
compiler plus the checked-in runtime) and accepts `--backend llvm` for the
self-hosted LLVM path (`opt`/`llc` plus host toolchain); it does not currently
select the default C-free machine backend.

The suite combines three layers:

1. the ten core **Computer Language Benchmarks Game** tasks (the standardized
   cross-language suite in use in the 2026-12 snapshot,
   [`benchmarksgame-team.pages.debian.net/benchmarksgame`](https://benchmarksgame-team.pages.debian.net/benchmarksgame/));
2. **systems** kernels for startup, integer arithmetic, floating point,
   allocation, sorting, text/bytes, associative maps, structured concurrency,
   and file I/O;
3. **compiler workloads** that check the self-hosted compiler's own sources,
   check the complete examples tree, and emit its own C.

Build latency, executable size, peak RSS, internal kernel time, and external
process wall time are reported separately. No ratio against another language
is computed: the result is an absolute Cerulean performance record.

## Quick start

```bash
# The measured compiler must be the installed self-hosted binary.
bootstrap/bootstrap.sh

# Validate every build and checksum without timing.
python3 benchmark/native/run_native_benchmarks.py --validate-only

# Full run: 3 builds per source, 1 warmup, 7 timed rounds.
python3 benchmark/native/run_native_benchmarks.py

# Fast wiring check; do not check quick reports into results/.
python3 benchmark/native/run_native_benchmarks.py --quick \
  --output build/native/quick.json --markdown build/native/quick.md

# Optional: measure the self-hosted LLVM path (requires opt, llc, host C toolchain).
python3 benchmark/native/run_native_benchmarks.py --backend llvm
```

Reports are written to `results/latest.json` and `results/latest.md`.
The JSON contract is [`report.schema.json`](report.schema.json),
`cerulean.native-benchmark.v1`.

## Standard benchmarks

| Kernel | Standard | Measured workload | Category |
|---|---|---|---|
| `binary_trees` | Benchmarks Game `binary-trees` | depth 14, 8 rounds, arena-backed nodes | allocation/tree |
| `fannkuch_redux` | Benchmarks Game `fannkuch-redux` | N=8 permutations | integer/permutation |
| `fasta` | Benchmarks Game `fasta` | 500,000 bases | text/random generation |
| `k_nucleotide` | Benchmarks Game `k-nucleotide` | 100,000 bases, all 2-mers and 4-mers | map/text |
| `mandelbrot` | Benchmarks Game `mandelbrot` | 400x400, 50 iterations | floating point |
| `nbody` | Benchmarks Game `n-body` | 100,000 steps, five bodies | floating point |
| `pidigits` | Benchmarks Game `pidigits` | 500 decimal digits | big integer |
| `regex_redux` | Benchmarks Game `regex-dna` | nine standard patterns, 100,000 bases | regex/text |
| `reverse_complement` | Benchmarks Game `reverse-complement` | 500,000 bases | text/bytes |
| `spectral_norm` | Benchmarks Game `spectral-norm` | N=100, 10 iterations | floating point |

The Benchmarks Game defaults are larger than the measured sizes for several
tasks. Sizes are scaled so a full suite completes in a few minutes on the
measured self-hosted backend while preserving each task's asymptotic behavior,
allocation pattern, and checksum. Every scaled size is published in the table
above and in the report's `workload` field. The ten tasks and their algorithms
are the standardized ones; the scaling is explicit and is not presented as the
upstream official timing size.

The systems kernels are the same algorithms the language used before this
suite; they now live in `kernels/systems.ceru` and are compiled only by the
self-hosted compiler. The `startup` kernel measures process launch, capability
construction, argument dispatch, and exit. The `io` kernel reads a generated
64 KiB ASCII file and hashes its bytes.

## Method

- **Compiler:** `build/selfhost/ceru-self`, built by
  `bootstrap/bootstrap.sh` from `bootstrap/src`.
- **Backend:** the self-hosted C backend by default (`--backend c`);
  `--backend llvm` selects the self-hosted LLVM path. Both compile the same
  Cerulean source.
- **Build:** `ceru-self build <source> --release`; each build starts from a
  clean output and is repeated `--build-repetitions` times.
- **Checksums:** each kernel prints `RESULT <checksum> <internal_ns>`.
  Expected values are independently computed reference values and are checked
  before any timed sample. A mismatch aborts the run.
- **Timing:** the kernel body measures monotonically around its work; the
  runner also records complete-process wall time, which includes startup and
  dispatch.
- **Order:** rounds are round-robin across all benchmarks, so each round runs
  every benchmark once under similar host conditions.
- **Affinity:** single-threaded kernels are pinned to one allowed CPU; the
  structured-concurrency kernel may use up to four allowed CPUs. `--no-pin`
  disables this.
- **Statistics:** median, mean, minimum, maximum, standard deviation, CV, IQR,
  MAD, and a deterministic percentile-bootstrap 95% confidence interval for
  the median. No significance test against another language is reported
  because no other language is measured.
- **Compiler workloads:** self-check, complete examples check, and self-emit,
  each repeated `--build-repetitions` times and reported with the same
  statistics plus peak RSS.

Peak RSS is read from `/usr/bin/time -v` where available. Build time includes
front-end checking, backend emission, and the host toolchain step. Binary size
is the final executable.

## Coverage

| Area | Kernels |
|---|---|
| Integer arithmetic and control flow | `integer`, `fannkuch_redux`, `binary_trees` |
| Floating point | `float`, `mandelbrot`, `nbody`, `spectral_norm` |
| Allocation and data structures | `memory`, `binary_trees`, `sort`, `map`, `k_nucleotide` |
| Text, bytes, parsing | `text`, `fasta`, `reverse_complement`, `regex_redux` |
| Big integers | `pidigits` |
| Concurrency | `concurrency` |
| File I/O | `io` |
| Process startup | `startup` |
| Compiler front end and emission | `check-self`, `check-examples`, `emit-self` |

## Results

The checked-in report is [`results/latest.md`](results/latest.md) with raw
samples in [`results/latest.json`](results/latest.json). It was generated on
2026-12-04 with the self-hosted **C backend** (compiler sha256
`15daa9c189e796f8…`) and predates the C-free machine-backend default. The
report records the compiler binary hash, host, compiler backend, every raw
sample, build record, checksum, and environment field. Regenerate it on an
otherwise idle machine; do not hand-edit the results.

## Scope and limitations

- The suite measures one implementation and one host. It does not claim a
  cross-language speed ratio. Cross-language results are published separately
  by [`../comparative/`](../comparative/), which implements the same 19
  workloads in the top ten general-purpose TIOBE languages plus Cerulean.
- The older `benchmark/run_benchmarks.py` microbenchmark remains the
  `spec/13-evaluation.md` §13.10.3 reference-LLVM runtime experiment.
- The checked-in numbers measure the self-hosted C backend's dynamic-value
  runtime; the LLVM backend and the current default machine backend have not
  been recorded in this suite's checked-in report.
- Workload sizes are scaled as documented above. They are large enough for
  high-resolution internal timing but are not the upstream maximum-size runs.
- The suite does not measure cycles, cache behavior, or energy. Peak RSS is the
  process maximum reported by the host `time` utility.
- Results from a shared or active machine are descriptive, not pre-registered
  evidence. Use the environment and raw samples to judge noise.
