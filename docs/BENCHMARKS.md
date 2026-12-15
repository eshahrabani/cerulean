# Benchmarks and checked-in records

This page indexes the informative benchmark records in the repository. None of
these is a CADS agent-dominance result, and none of the self-hosted records may
be substituted for the `spec/13-evaluation.md` §13.10.3 reference-LLVM runtime
target. Exact raw samples, hashes, intervals, toolchain versions, and host
metadata live in the linked JSON/Markdown reports; do not hand-edit them.

The default x86-64 Linux backend is now the C-free machine backend. The
checked-in benchmark results predate that change (or were captured on the
optimized LLVM backend before the switch). The current default machine backend
has no checked-in cross-language comparative or Cerulean-native report yet.

| Record | Compiler/backend | Snapshot | Headline |
|---|---|---|---|
| [`comparative/results/optimized-latest.md`](../benchmark/comparative/results/optimized-latest.md) | self-hosted LLVM backend, compiler sha256 `17dd1d60540dae90…`, 2 warmups, 21 rounds, 3 builds | 2026-12-07 | **1.37× slower** than the per-workload best of C/C++/Rust (1.15× C, 1.19× C++, 1.25× Rust); leads Python, R, PHP, Java, C#, JavaScript; 176.3× better than the pre-optimization LLVM baseline |
| [`comparative/results/latest.md`](../benchmark/comparative/results/latest.md) | self-hosted C backend, compiler sha256 `15daa9c189e796f8…`, 1 warmup, 5 rounds, 1 build | 2026-12-04 | **28–34× slower** than C/C++/Rust/Go on the geometric mean (0.029–0.036×); 1.159× faster than Python on the geometric mean |
| [`comparative/results/llvm-latest.md`](../benchmark/comparative/results/llvm-latest.md) | pre-optimization self-hosted LLVM backend, compiler sha256 `38ef6b141f47928e…` | 2026-12-04 | 6.65× slower than the C backend; no workload won |
| [`native/results/latest.md`](../benchmark/native/results/latest.md) | self-hosted C backend, compiler sha256 `15daa9c189e796f8…` | 2026-12-04 | Cerulean-only 19-workload absolute record plus 3 compiler workloads; total internal kernel time 4,277 ms |
| [`compiler/results/latest.md`](../benchmark/compiler/results/latest.md) | earlier self-hosted compiler, SHA `15daa9c189e796f8…` | pre-machine cutover | 5-sample check, deterministic C emission, GUI/VLC builds, contracts, runtime kernels, and C-text fixpoint; runner still targets the C-emission fixpoint and has not been regenerated for the machine backend |
| [`benchmark/results/latest.md`](../benchmark/results/latest.md) | reference LLVM pipeline, legacy cross-language suite | 2026-12-03 | **0.942×** best C/Rust median, 95% domain-bootstrap interval **[0.795, 1.073]**; passes the §13.10.3 target on the point estimate |
| [`benchmark/results/selfhost-latest.md`](../benchmark/results/selfhost-latest.md) | self-hosted C backend, 9-domain legacy systems suite | historical | 12.114× [5.000, 24.548] vs best C/Rust; fails the §13.10.3 target |

## What each result means

- **Cerulean-native comprehensive (`benchmark/native/`)**: Cerulean-only
  absolute measurements of 10 Benchmarks Game kernels, 9 systems kernels, and
  compiler check/emit workloads. Its runner explicitly selects `--backend c`
  by default or `--backend llvm` with `--backend llvm`; it does not select the
  default machine backend. It is not a cross-language ratio.
- **Major-language comparative (`benchmark/comparative/`)**: the same 19
  workloads implemented in Cerulean and the ten major general-purpose languages
  of the November 2026 TIOBE index (SQL and Visual Basic excluded). Every
  checksum is validated before timing. It is a performance record with disclosed
  fairness limits, not a dominance claim.
- **Reference LLVM pipeline (`benchmark/run_benchmarks.py`)**: the legacy
  C/C++/Rust runtime experiment used for `spec/13-evaluation.md` §13.10.3. The
  checked-in 0.942× report is a point-estimate pass with an interval that
  includes parity; three of 18 primary paired comparisons are significantly
  faster after Holm correction and none are significantly slower. The runner
  invokes `ceru build --release` without an explicit backend selector, so the
  reference-LLVM record was produced with an LLVM-default compiler; use an
  explicit backend-selecting wrapper via `CERULEAN_CERU` when reproducing it
  after the machine-backend switch.
- **Compiler suite (`benchmark/compiler/`)**: descriptive compiler
  infrastructure timings. The checked-in report measures the earlier
  C-emission path and C-text fixpoint; it predates the machine-backend
  cutover. `spec/17-self-hosting.md` §17.5 and `bootstrap/fixpoint.md` carry
  the current C-free ELF fixpoint evidence.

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

```bash
bootstrap/bootstrap.sh

# Cerulean-only absolute suite (C backend by default; --backend llvm available)
python3 benchmark/native/run_native_benchmarks.py --validate-only
python3 benchmark/native/run_native_benchmarks.py

# Major-language comparison; records whichever backend the compiler chooses.
# Pin a compiler built with the desired default backend for a comparable record.
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only
python3 benchmark/comparative/run_comparative_benchmarks.py \
  --warmups 2 --repetitions 21 --build-repetitions 3 \
  --output benchmark/comparative/results/optimized-latest.json \
  --markdown benchmark/comparative/results/optimized-latest.md

# Legacy reference-LLVM experiment (needs llc, opt, gcc/g++, rustc)
python3 benchmark/run_benchmarks.py --validate-only
python3 benchmark/run_benchmarks.py

# Descriptive compiler suite (see caveats above about C-emission fixpoint)
python3 benchmark/compiler/run_compiler_benchmarks.py --validate-only
python3 benchmark/compiler/run_compiler_benchmarks.py
```

All suites validate checksums before timing and fail on mismatches. Results
from a shared or active machine are descriptive, not pre-registered evidence;
publish raw reports and environment metadata.
