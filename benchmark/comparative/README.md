# Cerulean comparative benchmark: major-language baselines

This suite runs the same ten **Computer Language Benchmarks Game** tasks and
nine systems workloads in Cerulean and ten selected general-purpose languages
from the top 12 of the November 2026 TIOBE index. It is the cross-language
companion to the Cerulean-only [`../native/`](../native/) suite. It is not the
CADS evaluation of [`../../spec/13-evaluation.md`](../../spec/13-evaluation.md)
§13.10, and it is not the §13.10.3 reference-LLVM runtime target measured by
[`../run_benchmarks.py`](../run_benchmarks.py).

## Purpose

The comparison records how far the self-hosted backends are from native
C/C++/Rust/Go, which workloads are dominated by runtime representation versus
language features, and whether claimed optimizations move the ratio. A
performance claim that is not measured is marketing; results here are records,
not dominance claims. For when the safety, authority, contract, C ABI, and
agent-protocol tradeoff makes sense, see
[`../../spec/14-comparison.md`](../../spec/14-comparison.md) §14.6.

## Language set

Selection is the TIOBE Index for November 2026 top 12, fixed before
measurement:

| # | Language | Included | Reason |
|---:|---|---|---|
| 1 | Python | yes | general-purpose |
| 2 | C | yes | general-purpose |
| 3 | Java | yes | general-purpose |
| 4 | C++ | yes | general-purpose |
| 5 | C# | yes | general-purpose |
| 6 | JavaScript | yes | general-purpose |
| 7 | R | yes | general-purpose statistical language |
| 8 | SQL | no | query language, not a general-purpose program |
| 9 | Visual Basic | no | no maintained Linux implementation in this environment |
| 10 | Go | yes | general-purpose |
| 11 | Rust | yes | general-purpose |
| 12 | PHP | yes | general-purpose |

SQL and Visual Basic are always recorded under `skipped` with those reasons.
If a selected language's toolchain is unavailable on the host, it is skipped
with the missing tool as the reason and omitted from the measured language
count (`summary.language_count`); the run fails if Cerulean is unavailable or
no comparison language is available. Languages are not added or removed after
seeing results.

## Workloads

The 19 workloads are identical to the Cerulean native comprehensive profile:

- **Benchmarks Game**: `binary_trees`, `fannkuch_redux`, `fasta`,
  `k_nucleotide`, `mandelbrot`, `nbody`, `pidigits`, `regex_redux`,
  `reverse_complement`, `spectral_norm`.
- **Systems**: `startup`, `integer`, `float`, `memory`, `sort`, `text`, `map`,
  `concurrency`, `io`.

Cerulean reuses its 11 native kernel source files under
`benchmark/native/kernels/` (10 Benchmarks Game kernels plus
`systems.ceru`). Each baseline uses one source file under `kernels/<language>/`
(`all.<ext>`, except `Bench.java` for Java and `Bench.cs` for C#). Constants,
loop order, checksums, and the `RESULT <checksum> <nanoseconds>` protocol match
the Cerulean kernels exactly. The harness validates up to 209 language/workload
checksums (11 languages × 19 workloads) before timing; skipped languages reduce
the count. A mismatch aborts the run.

## Quick start

```bash
# Build/validate every available language and workload without timing.
# This writes a validation-only report; keep scratch reports out of results/.
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only \
  --output build/comparative/validate.json --markdown build/comparative/validate.md

# Full run with runner defaults: 1 warmup, 5 timed rounds, 1 build per source.
# Default output overwrites benchmark/comparative/results/latest.*.
python3 benchmark/comparative/run_comparative_benchmarks.py

# Reproduce the optimized-record method to a scratch file: 2 warmups, 21 rounds, 3 builds.
# Pin CERULEAN_SELF to a compiler with the historical LLVM default for exact reproduction.
python3 benchmark/comparative/run_comparative_benchmarks.py \
  --warmups 2 --repetitions 21 --build-repetitions 3 \
  --output build/comparative/optimized-repro.json \
  --markdown build/comparative/optimized-repro.md

# Fast wiring check; keep scratch reports out of results/.
python3 benchmark/comparative/run_comparative_benchmarks.py --repetitions 1 \
  --output build/comparative/quick.json --markdown build/comparative/quick.md
```

Reproduction warning: default `--output`/`--markdown` paths (and explicit
`results/latest.*` or `results/optimized-latest.*` targets) overwrite checked-in
historical records, and `--validate-only` still writes a report. Use scratch or
new filenames unless you deliberately intend to replace a record. Reproducing a
historical record requires pinning a compiler with the historical default
backend; the current compiler defaults to the C-free machine backend.

The runner prepends `~/.cargo/bin` and the Homebrew prefix to `PATH`; adjust
`runtime_env()` for a different host. It measures `build/selfhost/ceru-self` by
default; set `CERULEAN_SELF` to measure another build, and run
`bootstrap/bootstrap.sh` first. The runner invokes the compiler's
`build --release` without selecting a backend, so it uses the compiler's default
backend (the C-free machine backend on x86-64 Linux, with fallback for programs
outside its subset). Every report records the measured compiler binary hash;
use a compiler built with the desired default backend to reproduce a given
historical record.

## Checked-in results

The reference host is an AMD Ryzen 9 PRO 6950H, Linux 7.0, x86_64. Report
metadata includes compiler hash, host/toolchain versions, raw samples,
confidence intervals, peak RSS, and source hashes. See
[`../../docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md) for the canonical
provenance and headline index.

| Report | Compiler/backend | Result |
|---|---|---|
| [`results/optimized-latest.md`](results/optimized-latest.md) (2026-12-07) | self-hosted **LLVM** backend, sha256 `17dd1d60540dae90…`, 2 warmups, 21 rounds, 3 builds | Cerulean **1.37× slower** than the per-workload best of C/C++/Rust (1.15× slower than C, 1.19× C++, 1.25× Rust); faster than Python, R, PHP, Java, C#, and JavaScript on the geometric mean; wins `map` and `memory` |
| [`results/llvm-latest.md`](results/llvm-latest.md) (2026-12-04) | **pre-optimization LLVM** backend, sha256 `38ef6b141f47928e…`, 1 warmup, 5 rounds, 1 build | 6.65× slower than the C backend; slower than every baseline |
| [`results/latest.md`](results/latest.md) (2026-12-04) | self-hosted **C** backend, sha256 `15daa9c189e796f8…`, 1 warmup, 5 rounds, 1 build | Cerulean **28–34× slower** than C/C++/Rust/Go on the geometric mean (slowdown 0.032× C, 0.031× C++, 0.029× Rust, 0.036× Go, where slowdown is baseline/Cerulean); Python is **1.159× slower** than Cerulean on the geometric mean, but Python wins all ten Benchmarks Game kernels |

The checked-in reports predate the machine-backend default; no checked-in
comparative report yet measures the current default machine backend.

## Method

- Compiled baselines use `-O2` or the language-equivalent release mode:
  `gcc -O2 -std=c11 -pthread`, `g++ -O2 -std=c++20 -pthread`, `rustc -O`,
  `go build`, `javac`, `mcs -optimize+`, and Cerulean `build --release`.
- Interpreted languages run from source: Python 3.15, Node 24, PHP 8.6, R 4.6.
- Single-threaded workloads are pinned to one CPU; `concurrency` may use up to
  four.
- Internal timers measure only the kernel; external wall time includes process
  startup. `startup` is compared by external wall time because its internal
  timer measures dispatch only.
- The optimized record used two warmups and 21 rotating timed rounds; the
  historical C-backend record used one warmup and five rounds. Reports include
  medians, means, extrema, standard deviation, CV, IQR, MAD, and a 95%
  percentile-bootstrap confidence interval per workload.
- Build time and artifact size are reported separately. Cerulean builds 11
  binaries (10 Benchmarks Game kernels plus systems); each compiled baseline
  builds one artifact per language (Java compiles a class directory, and its
  reported size is the source file size). Interpreted languages run from
  source and report 0 build time and 0 artifact bytes. Managed-runtime artifact
  sizes exclude the JVM/Mono runtime itself.
- Checksums are independently derived from the algorithms and validated before
  timing; a mismatch aborts the run.

## Fairness notes

- **Regex:** C++ (`std::regex`), Java (`java.util.regex`), JavaScript
  (`RegExp`), C# (`System.Text.RegularExpressions`), PHP (PCRE), and R (PCRE)
  use their standard regex engines. C, Rust, Go, Python, and Cerulean use a
  small custom matcher with identical ordered-alternation semantics because
  those standard libraries lack a regex facility or the measured build avoids
  external packages.
- **C#:** the checked-in baseline uses Mono 6.14, not the .NET 11 SDK. Mono is
  a maintained runtime but older; a future run SHOULD add a modern .NET row.
- **Concurrency:** C, C++, Rust, Go, Java, C#, PHP, R, and Python use four
  threads/processes/forks. JavaScript uses four `worker_threads`; worker
  startup is included in internal timing.
- **JIT/startup:** each timed sample launches a fresh process. Warmup rounds
  are discarded, but JVM/Mono JIT compilation, class loading, and interpreter
  initialization can still occur in timed samples; external `startup` includes
  runtime initialization. Python, PHP, Node, and R process startup is included
  in `startup` and excluded from kernel-internal timings.
- **R timer:** R uses `Sys.time()` (microsecond resolution), not
  `proc.time()`'s millisecond resolution.

## Adding a language

1. Add a source file under `kernels/<id>/` (`all.<ext>`, or `Bench.java` /
   `Bench.cs` matching the existing Java/C# naming) implementing all 19 domains
   and printing `RESULT <checksum> <nanoseconds>`.
2. Register the source path, build/run commands, version command, concurrency
   model, and artifact suffix in `LANGUAGES`, plus its tool checks in
   `language_available`, in `run_comparative_benchmarks.py`. Add it to
   `LANGUAGE_SELECTION` only for the pre-registered set.
3. Run `--validate-only` with scratch `--output`/`--markdown` paths; every checksum must match before timing.
4. Add the language to the documented selection only if it belongs to the
   pre-registered major-language set; otherwise label it as an extended row.
5. Run the full suite with `--output`/`--markdown` to new report filenames;
   only replace checked-in reports deliberately.

The schema is [`report.schema.json`](report.schema.json). Sources: the
[TIOBE Index](https://www.tiobe.com/tiobe-index/) and the
[Computer Language Benchmarks Game](https://benchmarksgame-team.pages.debian.net/benchmarksgame/).
