# Benchmarks and checked-in records

This page is the canonical index for the informative benchmark records in the
repository. None is a CADS agent-dominance result, and no self-hosted record
may be substituted for the `spec/13-evaluation.md` §13.10.3 reference-LLVM
runtime target. Exact raw samples, hashes, intervals, toolchain versions, and
host metadata live in the linked JSON/Markdown reports; do not hand-edit them.

The default x86-64 Linux backend is the C-free machine backend. Checked-in
comparative and native reports predate that change (or were captured on the
optimized LLVM backend before the switch); no checked-in cross-language
comparative report and no native report yet measures the current default
machine backend.

| Record | Compiler/backend | Snapshot | Headline |
|---|---|---|---|
| [`comparative/results/optimized-latest.md`](../benchmark/comparative/results/optimized-latest.md) | self-hosted LLVM backend, compiler sha256 `17dd1d60540dae90…`, 2 warmups, 21 rounds, 3 builds | 2026-12-07 | **1.37× slower** than the per-workload best of C/C++/Rust (1.15× slower than C, 1.19× C++, 1.25× Rust); faster than Python, R, PHP, Java, C#, and JavaScript on the geometric mean; wins `map` and `memory` |
| [`comparative/results/latest.md`](../benchmark/comparative/results/latest.md) | self-hosted C backend, compiler sha256 `15daa9c189e796f8…`, 1 warmup, 5 rounds, 1 build | 2026-12-04 | **28–34× slower** than C/C++/Rust/Go on the geometric mean (that group's medians are 0.029–0.036× Cerulean's); Python is 1.159× slower than Cerulean (Python/Cerulean = 1.159×), but wins all ten Benchmarks Game kernels |
| [`comparative/results/llvm-latest.md`](../benchmark/comparative/results/llvm-latest.md) | pre-optimization self-hosted LLVM backend, compiler sha256 `38ef6b141f47928e…` | 2026-12-04 | 6.65× slower than the self-hosted C backend; slower than every baseline |
| [`native/results/latest.md`](../benchmark/native/results/latest.md) | self-hosted C backend, compiler sha256 `15daa9c189e796f8…` | 2026-12-04 | Cerulean-only 19-workload absolute record plus 3 compiler workloads; total internal kernel time 4,277 ms |
| [`compiler/results/latest.md`](../benchmark/compiler/results/latest.md) | earlier self-hosted compiler snapshot (C-emission path), compiler sha256 `15daa9c189e796f8…` | pre-machine cutover | Descriptive compiler timings over an earlier 23-module graph: 5 samples per repeated check/emit/build/test domain; one pass over 8 non-startup systems kernels (startup omitted); one historical C-text self-fixpoint measurement. Runner still asserts C-text fixpoint and has not been regenerated for the machine backend. Current fixpoint evidence is in [`bootstrap/fixpoint.md`](../bootstrap/fixpoint.md) (26 modules, 1,934 functions) |
| [`benchmark/results/latest.md`](../benchmark/results/latest.md) | reference LLVM pipeline (LLVM-default compiler), legacy cross-language suite | 2026-12-03 | **0.942×** best C/Rust median (Cerulean/best, lower is faster), 95% domain-bootstrap interval **[0.795, 1.073]**; point-estimate pass, interval includes parity; 3 of 18 primary paired comparisons significantly faster after Holm correction, 0 significantly slower |
| [`benchmark/results/selfhost-latest.md`](../benchmark/results/selfhost-latest.md) | self-hosted C backend, 9-domain legacy systems suite | historical | 12.114× slower than best C/Rust (interval [5.000, 24.548]); fails the §13.10.3 target |

## What each result means

- **Cerulean-native comprehensive (`benchmark/native/`)**: Cerulean-only
  absolute measurements of 10 Benchmarks Game kernels, 9 systems kernels, and
  compiler check/emit workloads. Its `--backend` flag defaults to `c` (or
  `llvm`), but the runner appends `--backend` only when the value is not `c`;
  with the current machine-first compiler a default rerun may therefore use
  the compiler default while the report labels it C. The checked-in report
  measured the C backend; it is not a cross-language ratio, and it does not
  currently measure the default machine backend.
- **Major-language comparative (`benchmark/comparative/`)**: the same 19
  workloads implemented in Cerulean and the ten major general-purpose languages
  of the November 2026 TIOBE index (SQL and Visual Basic excluded). Every
  checksum is validated before timing. The reported slowdown is the language
  median divided by the Cerulean median (lower is faster): a 0.032× C value
  means Cerulean is about 31× slower than C, while 1.159× for Python means
  Python is about 1.16× slower than Cerulean. It is a performance record with
  disclosed fairness limits, not a dominance claim.
- **Reference LLVM pipeline (`benchmark/run_benchmarks.py`)**: the legacy
  C/C++/Rust runtime experiment used for `spec/13-evaluation.md` §13.10.3. The
  checked-in 0.942× report is a point-estimate pass with an interval that
  includes parity; three of 18 primary paired comparisons are significantly
  faster after Holm correction and none are significantly slower. The runner
  invokes `ceru build --release` without an explicit backend selector, so the
  reference-LLVM record was produced with an LLVM-default compiler; use a
  pinned compiler or an explicit backend-selecting wrapper via `CERULEAN_CERU`
  when reproducing it after the machine-backend switch.
- **Compiler suite (`benchmark/compiler/`)**: descriptive compiler
  infrastructure timings. The checked-in report predates the machine-backend
  cutover and measured an earlier 23-module graph and C-emission path. Its
  five samples apply only to repeated check/emit/build/test domains;
  `runtime-kernels` is a single pass over 8 non-startup systems kernels
  (startup omitted), and `self-fixpoint` is one historical stage1.c/stage2.c
  C-text comparison. The runner still asserts the C-text fixpoint and cannot
  run its self-fixpoint against the default machine compiler without an
  explicit C wrapper or runner update. Current fixpoint evidence (26 modules,
  1,934 functions) is in `spec/17-self-hosting.md` §17.5 and
  [`bootstrap/fixpoint.md`](../bootstrap/fixpoint.md).

## Why the optimized LLVM result improved

The pre-optimization LLVM backend lowered every Cerulean value to a heap handle
and called the dynamic runtime for every operation. The optimization pass added
stack-slot scalar values, checked numeric fast paths, stack-allocated local
cells, interned field names, fused container accessors, and arena allocation.
The remaining gap is structural: heap value structs, boxed scalar returns, and
the dynamic text runtime. See
[`comparative/results/optimized-latest.md`](../benchmark/comparative/results/optimized-latest.md)
and the historical tables in
[`comparative/results/llvm-latest.md`](../benchmark/comparative/results/llvm-latest.md).

## Reproducing records

Checked-in `results/*-latest.*` files are historical evidence; do not hand-edit
them. The commands below write scratch reports under `build/bench/` so a
reproduction does not overwrite checked-in records. Runners that invoke
`ceru build` without an explicit backend follow the compiler's default backend;
pin a compiler built with the desired default backend (or use an explicit
backend-selecting wrapper) when reproducing a historical record.

```bash
bootstrap/bootstrap.sh

# Cerulean-only absolute suite. The checked-in report measured the C backend,
# but the runner's default --backend c does not pass --backend to the compiler;
# pin a C-default compiler or explicit wrapper when reproducing it.
python3 benchmark/native/run_native_benchmarks.py --validate-only \
  --output build/bench/native-validate.json --markdown build/bench/native-validate.md
python3 benchmark/native/run_native_benchmarks.py \
  --output build/bench/native.json --markdown build/bench/native.md

# Major-language comparison; records whichever backend the compiler chooses.
# Pin a compiler built with the desired default backend (CERULEAN_SELF) for a
# comparable record.
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only \
  --output build/bench/comparative-validate.json --markdown build/bench/comparative-validate.md
python3 benchmark/comparative/run_comparative_benchmarks.py \
  --warmups 2 --repetitions 21 --build-repetitions 3 \
  --output build/bench/comparative.json \
  --markdown build/bench/comparative.md

# Legacy reference-LLVM experiment (needs llc, opt, gcc/g++, rustc).
# The runner calls `ceru build --release` with no backend selector; set
# CERULEAN_CERU to a wrapper selecting the LLVM backend to reproduce the
# historical record after the machine-backend switch.
python3 benchmark/run_benchmarks.py --validate-only
python3 benchmark/run_benchmarks.py \
  --output build/bench/reference.json --markdown build/bench/reference.md

# Descriptive compiler suite; its self-fixpoint check still expects C-text output.
python3 benchmark/compiler/run_compiler_benchmarks.py --validate-only
python3 benchmark/compiler/run_compiler_benchmarks.py \
  --output build/bench/compiler.json --markdown build/bench/compiler.md
```

All suites validate checksums before timing and fail on mismatches. Results
from a shared or active machine are descriptive, not pre-registered evidence;
publish raw reports and environment metadata.
