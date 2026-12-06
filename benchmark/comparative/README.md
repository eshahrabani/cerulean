# Cerulean comparative benchmark: major-language baselines

This suite runs the same ten **Computer Language Benchmarks Game** tasks and
nine systems workloads in Cerulean and in the ten general-purpose languages at
the top of the November 2026 TIOBE index. It is the cross-language companion
to the Cerulean-only suite in [`../native/`](../native/), not a replacement for
the CADS evaluation in [`../../spec/13-evaluation.md`](../../spec/13-evaluation.md)
§13.10. It is also **not** the §13.10.3 reference-LLVM runtime target; the
legacy [`../run_benchmarks.py`](../run_benchmarks.py) suite measures that target
separately.

## Why run a comparison if Cerulean is slower?

Because a performance claim that is not measured is marketing. The comparison
answers four questions:

- how far the self-hosted C backend is from native C/C++/Rust/Go;
- which workloads are dominated by runtime representation versus language
  features;
- whether Cerulean is usable relative to interpreted languages such as Python,
  PHP, and R;
- whether a claimed optimization actually moves the ratio.

The current answer is that Cerulean is not a native-performance language yet.
Its case is safety, authority, contracts, C ABI reachability, and the agent
compiler protocol; [`../../spec/14-comparison.md`](../../spec/14-comparison.md)
§14.6 states when that tradeoff does and does not make sense.

## Language set

TIOBE Index for November 2026, top 12:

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

The excluded entries are not silently omitted: `results/latest.json` records
them under `skipped` with a reason when their toolchains are unavailable. The
selection is fixed before measurement; languages are not added or removed
after seeing results.

## Workloads

The 19 workloads are identical to the Cerulean native comprehensive profile:

- **Benchmarks Game**: `binary_trees`, `fannkuch_redux`, `fasta`,
  `k_nucleotide`, `mandelbrot`, `nbody`, `pidigits`, `regex_redux`,
  `reverse_complement`, `spectral_norm`.
- **Systems**: `startup`, `integer`, `float`, `memory`, `sort`, `text`, `map`,
  `concurrency`, `io`.

Every language implements every workload in one source file under
`kernels/<language>/`. Constants, loop order, checksums, and the
`RESULT <checksum> <nanoseconds>` protocol match the Cerulean kernels exactly.
The harness validates all 209 language/workload checksums before timing.

## Quick start

Requirements vary by language; the runner detects missing toolchains and skips
them. On the reference host:

```bash
# Build/validate every available language and workload without timing.
python3 benchmark/comparative/run_comparative_benchmarks.py --validate-only

# Full run: 1 warmup, 5 timed rounds, 1 build per source.
python3 benchmark/comparative/run_comparative_benchmarks.py

# Fast wiring check; keep scratch reports out of results/.
python3 benchmark/comparative/run_comparative_benchmarks.py --repetitions 1 \
  --output build/comparative/quick.json --markdown build/comparative/quick.md
```

The runner prepends `~/.cargo/bin` and the Homebrew prefix to `PATH`; adjust
`runtime_env()` for a different host. The measured compiler defaults to
`build/selfhost/ceru-self`; set `CERULEAN_SELF` to measure another build, and
run `bootstrap/bootstrap.sh` first to install the default compiler. The runner
uses the compiler's default backend, which is the self-hosted LLVM IR backend
in this revision.

## Checked-in results

The reference host is an AMD Ryzen 9 PRO 6950H, Linux 7.0, x86_64. The original
checked-in [`results/latest.md`](results/latest.md) was generated with the
self-hosted **C backend**; raw samples, confidence intervals, peak RSS, hashes,
and toolchain versions are in [`results/latest.json`](results/latest.json).

With the LLVM IR backend as the default, [`results/llvm-latest.md`](results/llvm-latest.md)
records the same suite for the **pre-optimization** LLVM backend (compiler
sha256 `38ef6b14…`), with raw data in
[`results/llvm-latest.json`](results/llvm-latest.json). It was **6.65× slower
than the C backend** on the geometric mean; a readable summary and the
per-workload table are in [`docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md).

The current optimized compiler was measured against all eleven languages
(`results/optimized-latest.*`): two warmups, 21 timed rounds, three builds per
source, every checksum validated. The geometric mean is **1.66× slower than
the per-workload best of C/C++/Rust** (1.38× C, 1.43× C++, 1.51× Rust), down
from 241.65× (**145.9× better**). C, C++, Rust, and Go remain faster on the
geometric mean; Cerulean leads Python, R, PHP, Java, C#, and JavaScript. The
tables below are the pre-optimization C-backend canonical record; the current
per-workload table and language ranking are in
[`docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md).

Geometric-mean slowdown relative to the pre-optimization C-backend Cerulean
reference across the 19 workloads (lower is faster; values below 1.0 mean the
language is faster than Cerulean):

| Language | Slowdown vs Cerulean | Wins |
|---|---:|---:|
| C | 0.032x | 2 |
| C++ | 0.031x | 4 |
| Rust | 0.029x | 12 |
| Go | 0.036x | 0 |
| C# (Mono 6.14) | 0.191x | 0 |
| JavaScript (Node 24) | 0.200x | 0 |
| Java 21 | 0.245x | 0 |
| PHP 8.6 | 0.299x | 0 |
| Python 3.15 | 1.159x | 0 |
| Cerulean (C backend) | 1.000x | 1 |
| R 4.6 | 4.064x | 0 |

The C-backend result is deliberately uncomfortable: it is slower than every
compiled baseline. Its geometric mean is slightly faster than Python's, but
Python wins most individual algorithm kernels; the Python geometric mean is
pulled down by process startup and process-pool concurrency costs. That is a
valid benchmark outcome, not a claim of dominance.
The Cerulean runtime is a dynamic-value C runtime; C, C++, Rust, Go, Java, C#,
JavaScript, PHP, and R use optimized native or JIT execution. Python wins
several workloads because its dictionary, sorting, and string operations are
implemented in C.

This is a documented operationalization of "major": the pre-registered
top-ten general-purpose TIOBE languages. It is not a claim that every
language in the index, or every language with a benchmark implementation, is
measured.

## Method

- Compiled baselines use `-O2` or the language-equivalent release mode:
  `gcc -O2`, `g++ -O2`, `rustc -O`, `go build`, `javac`, `mcs -optimize+`.
- Interpreted languages run from source: Python 3.15, Node 24, PHP 8.6, R 4.6.
- Each workload is pinned to one CPU for single-threaded kernels and up to four
  CPUs for `concurrency`.
- Internal timers measure only the kernel; external wall time includes process
  startup. `startup` is compared by external wall time because its internal
  timer measures dispatch only.
- The current report uses two warmups and 21 rotating timed rounds; the
  historical C-backend record used one warmup and five rounds. Medians, means,
  extrema, standard deviation, CV, IQR, MAD, and a 95% percentile-bootstrap
  confidence interval are reported per workload.
- Build time and artifact size are reported separately. Cerulean builds 11
  binaries (10 Benchmarks Game kernels plus systems); every other language
  builds one combined binary, so build totals are not directly comparable.
  Managed-runtime artifact sizes exclude the JVM/Mono runtime itself.
- Checksums are independently derived from the algorithms and validated before
  timing; a mismatch aborts the run.

## Fairness notes

- **Regex:** C++ (`std::regex`), Java (`java.util.regex`), JavaScript
  (`RegExp`), C# (`System.Text.RegularExpressions`), PHP (PCRE), and R (PCRE)
  use their standard regex engines. C, Rust, Go, and Cerulean use a small
  custom matcher with identical ordered-alternation semantics because those
  standard libraries either lack a regex facility or the measured build avoids
  external packages. This is recorded rather than hidden.
- **C#:** the checked-in baseline uses Mono 6.14, not the .NET 11 SDK. Mono is
  a maintained C# runtime but its JIT and BCL are older. A future run SHOULD
  add a modern .NET row; the current result is labeled accordingly.
- **Concurrency:** C, C++, Rust, Go, Java, C#, PHP, R, and Python use four
  threads/processes/forks. JavaScript uses four `worker_threads`; the worker
  startup cost is included in the internal timing.
- **JIT/startup:** Java and C# are warmed once, but external startup still
  includes runtime initialization. Python, PHP, Node, and R process startup is
  included in `startup` and excluded from kernel-internal timings.
- **R timer:** R's internal timer uses `Sys.time()` (microsecond resolution),
  not `proc.time()`'s millisecond resolution.
- **Build:** Cerulean's build total is the sum of 11 separate compiler
  invocations; the single-binary language build times are not a like-for-like
  comparison. The per-source Cerulean build records are in the report.

## Adding a language

1. Add `kernels/<id>/all.<ext>` implementing all 19 domains and printing
   `RESULT <checksum> <nanoseconds>`.
2. Register the build/run command, version command, and concurrency model in
   `LANGUAGES` in `run_comparative_benchmarks.py`.
3. Run `--validate-only`; every checksum must match before timing.
4. Add the language to the documented selection only if it belongs to the
   pre-registered major-language set; otherwise label it as an extended row.
5. Run the full suite and check in `results/latest.{json,md}`.

The schema is [`report.schema.json`](report.schema.json). The source of the
language ranking is the [TIOBE Index](https://www.tiobe.com/tiobe-index/); the
standard workloads are from the
[Computer Language Benchmarks Game](https://benchmarksgame-team.pages.debian.net/benchmarksgame/).
