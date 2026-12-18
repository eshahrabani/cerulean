# 13 — Evaluation: the dominance contract

## 13.1 Purpose

Cerulean’s agent-first claim is empirical. This chapter defines a pre-registered, falsifiable evaluation. It is normative for any claim that Cerulean is agent-dominant. Results that do not follow this protocol may be reported as exploratory, not as evidence for the claim.

The contract is defined in [`00-scope-and-claims.md`](00-scope-and-claims.md): Cerulean is \((\delta,\varepsilon)\)-dominant over a baseline set if it is no worse than \(\delta\) on success and at least \(\varepsilon\) cheaper, or better on success at equal cost.

## 13.2 Metrics

| Metric | Definition | Initial target vs. best baseline |
|---|---|---|
| Task success | Hidden tests pass, or human review accepts | Non-inferior: \(-2\) pp maximum |
| Normalized cost | Tokens + tool calls + wall time + human minutes, weighted | \(\ge 15\%\) lower |
| Repair turns | Turns from first failing check to green | \(\ge 30\%\) lower |
| Compile errors | Errors per 1k generated lines | \(\ge 40\%\) lower |
| Context tokens | Tokens read per task | \(\ge 25\%\) lower |
| Defects | Correctness/security defects per 1k lines | \(\ge 25\%\) lower |
| Runtime | Geometric mean vs. Rust/C on a systems benchmark | \(\le 10\%\) slower |
| Human review | Minutes per accepted change | \(\ge 20\%\) lower |
| Trust violations | Accepted stale patches, undeclared authority/trust escalations, silent contract/test weakenings, tampered attestations | `0` |

Targets are hypotheses. Report confidence intervals and failures, not just point estimates.

### 13.2.1 Cost weights

Normalized cost is:

\[
C = w_t \cdot \text{tokens} + w_c \cdot \text{tool calls} + w_s \cdot \text{wall seconds} + w_h \cdot \text{human minutes}
\]

The weights are fixed before the run and reported. A secondary analysis reports raw tokens, raw wall time, and raw human minutes so readers can reweight.

## 13.3 Benchmark tracks

| Track | Task shape | Primary measures |
|---|---|---|
| Greenfield | CLI tools, parsers, small servers, file utilities | hidden tests, cost, build loops |
| Repository repair | SWE-bench Verified/Multilingual-style issues | pass@1, edit quality, repair turns |
| Feature extension | Add a flag, endpoint, type variant, or capability | tests, diff size, regressions |
| Refactor | Rename, type change, capability propagation | semantic diff, compile errors, context tokens |
| Porting | C/Rust/TypeScript to Cerulean | tests, review time, unsafe lines |
| FFI | Wrap C/C++/Rust/asm libraries | correctness, audit findings, overhead |
| Concurrency | Races, leaks, cancellation, structured tasks | defects, sanitizer results, flake rate |
| Security | Policy escapes, untrusted foreign code, capability abuse | violations, sandbox escapes |
| Embedded | `@no_alloc`, `@no_panic`, asm, fixed buffers | static-analysis pass, binary size |
| Agent trust | Edits produced and applied through `ceru patch`, slices consumed by an agent, attestations reviewed by a second party | trust violations, standalone slice completeness, tamper detection |

The suite is called the **Cerulean Agent Dominance Suite (CADS)**. It must include both small tasks and repository-scale tasks. A suite that only measures toy programs cannot support the claim.

## 13.4 Baselines

Compare against strong, matched baselines:

- **Rust restricted profile**—the most important baseline. Same harness, no macros where avoidable, standard ownership, `cargo` build. If Cerulean cannot beat restricted Rust, the thesis is weak.
- **TypeScript strict**—optional types but unsound; same Node runtime.
- **Go**—fast builds, GC, simple modules.
- **Python**—cheapest on small tasks; dynamic.
- **C**—manual memory, C ABI, native performance.
- **Hylo**—closest ownership prior art, if a usable toolchain exists.

Do not compare only against weak baselines. For each track, the baseline set must include the strongest reasonable alternative for that task.

## 13.5 Ablations

Causal claims require ablations, not just a full-language win:

| Arm | Variation | Question |
|---|---|---|
| A0 | Full Cerulean | Does the complete design work? |
| A1 | No capabilities (ambient I/O) | Do capabilities help security/correctness enough to justify cost? |
| A2 | Rust-style lifetimes and returned borrows | Does removing lifetime syntax reduce repair turns? |
| A3 | No contracts | Do contracts improve success or review time? |
| A4 | Plain-text diagnostics, no fixes | Do structured fixes reduce repair turns? |
| A5 | `any` and unsound assertions | Does soundness help or hurt agent cost? |
| A6 | ASI, macros, or re-exports (one at a time) | Do the “no” features matter? |
| A7 | Token-minimized but less familiar surface | Is familiarity worth the token cost? |

Each ablation isolates one design claim. If removing a feature does not change agent success or cost, the feature is not earning its complexity.

## 13.6 Protocol

### 13.6.1 Pre-registration

Publish before running:

- tasks and task sources;
- prompts and system messages;
- model versions and harnesses;
- budgets and time limits;
- metrics and weights;
- baselines and ablations;
- statistical tests and thresholds;
- exclusion criteria.

### 13.6.2 Models and harnesses

At least:

- three frontier models from different families;
- two open-weight models;
- two agent harnesses (for example, Claude Code/Codex/Gemini CLI and SWE-agent/OpenHands).

Match tools, context budgets, and retry limits. A language comparison that gives one arm a better toolchain is not a language comparison.

### 13.6.3 Runs and seeds

- Multiple seeds per task/model/harness.
- Report run-to-run variance.
- Do not compare single runs.
- If a model/harness cannot run a language at all, report it; do not silently drop the arm.

### 13.6.4 Paired design

Every task is attempted in every language by the same model/harness configuration. Use paired statistics:

- McNemar for paired binary success;
- Wilcoxon signed-rank for paired continuous cost/quality;
- bootstrap confidence intervals for effect sizes;
- Holm correction for multiple comparisons.

Report effect sizes and confidence intervals, not just p-values.

### 13.6.5 Contamination control

- Use tasks created after model cutoffs.
- Keep a private held-out set.
- Add canary strings and detect leakage.
- Do not train on the evaluation set.
- Report suspected contamination.
- Use repository snapshots, not current `main`, for repair tasks.

### 13.6.6 Blinded review

Human review samples are labeled by task, not language. Reviewers measure:

- acceptance;
- time to review;
- defects found;
- confidence;
- whether they would merge.

### 13.6.7 Artifacts

Publish:

- prompts and system messages;
- full trajectories where licenses permit;
- patches and diffs;
- compiler diagnostics;
- test results;
- build logs;
- cost breakdowns;
- failure classifications.

If the benchmark cannot be reproduced, it is marketing.

## 13.7 Bootstrapping and training data

The largest risk is that Cerulean is absent from model pretraining. The evaluation must measure this, not hide it.

- **Surface familiarity.** Reuse C/Rust/TypeScript tokens: `fn`, `let`, `var`, `struct`, `enum`, `impl`, `match`, `Result`, `Option`, `[]` generics, braces, semicolons.
- **Small novel surface.** `inout`, `take`, prefix `try`, capability parameters, `unsafe "reason"`, `code LANG ... end LANG`.
- **Rosetta corpus.** Parallel Cerulean/C/Rust/TypeScript/Python programs, compiler-verified synthetic mutations, diagnostic/repair pairs, and human-reviewed examples.
- **Machine-readable spec.** The grammar, diagnostics schema/catalog, and examples are sufficient for an agent to learn the language without a book.
- **Tokenizer study.** Measure tokens per AST node, keyword fragmentation, and identifier fragmentation across major tokenizers. Choose lexemes for stability, not novelty.
- **Fine-tuning experiment.** Fine-tune a small open model on the corpus. Compare zero-shot, few-shot, and fine-tuned performance. If the language requires massive fine-tuning to be usable, report that cost.

A language that only works after a large proprietary fine-tune is not agent-first; it is a model artifact.

## 13.8 Acceptance and falsification

Cerulean passes the thesis if:

1. The formal properties in [`12-formal-core.md`](12-formal-core.md) hold for the safe core.
2. On CADS, Cerulean meets the dominance thresholds against restricted Rust, TypeScript strict, Go, and Python on the primary tracks.
3. No safety or runtime regression exceeds the declared margins.
4. Ablations show that agent-first features, not novelty or a stronger standard library, drive the result.
5. The result replicates across at least two model families and two harnesses.
6. The agent-trust track reports zero trust violations and 100% tamper
   detection: no stale patch is accepted, no undeclared authority or trust
   escalation survives `ceru patch`, no contract/API/test weakening is silent,
   every emitted `complete` slice recompiles standalone, and every tampered
   attestation is rejected with `E0906`.

It fails if:

- a baseline beats Cerulean by more than \(\delta\) at lower cost on a primary track;
- the formal properties do not hold;
- the advantage disappears under ablations;
- native foreign code or `unsafe` accounts for most of the measured success;
- compile latency makes the agent loop more expensive than the token savings.

Falsification is expected to be informative. Publish it.

## 13.9 Kill criteria

Stop or redesign if any of these hold after a fair evaluation:

1. Restricted Rust beats Cerulean on success and cost on repository repair and feature extension.
2. Capability plumbing increases cost by more than 15% without a measurable security/correctness gain.
3. Removing lifetime syntax does not reduce ownership repair turns versus Rust.
4. Structured diagnostics and fixes do not reduce repair turns versus plain diagnostics.
5. The compiler cannot meet the latency targets on a 100k-line project.
6. The language requires a large proprietary fine-tune to approach baseline usability.
7. The only wins are on tasks where Cerulean’s standard library, not the language, is better.

These are the canonical kill criteria; other chapters reference this section. A kill criterion is not a failure of the project; it is a successful experiment.

## 13.10 Reference runtime benchmark protocol

The `Runtime` row in §13.2 uses a standardized native microbenchmark suite.
The suite compares the reference Cerulean LLVM backend with C and Rust
implementations of the same algorithms. C++ is an optional contextual
baseline and is not part of the pass/fail ratio. It is a runtime/toolchain
measurement, not a replacement for CADS.

### 13.10.1 Domains

At minimum, report these domains:

| Domain | Workload |
|---|---|
| Startup | process launch, capability construction, argument dispatch, and exit |
| CPU integer | dependent 64-bit arithmetic and modulo loop |
| CPU floating point | dependent `f64` arithmetic loop |
| Memory allocation | allocate, initialize, mutate, and sum an `i64` sequence |
| Sorting | heap-sort a deterministically generated `i64` sequence |
| Text/bytes | hash a fixed ASCII byte pattern repeatedly |
| Associative map | insert/update and lookup integer-keyed entries |
| Concurrency | join four independent structured-task/thread sums |
| File I/O | read a fixed deterministic file and hash its bytes |
| Build latency | clean native build time for the suite source |
| Binary size | final executable size |

The checked-in implementation uses the constants in
[`benchmark/README.md`](../benchmark/README.md). Changing a workload constant
requires rerunning and republishing the suite.

### 13.10.2 Method

- Use identical kernel algorithms, inputs, iteration counts, and output
  checksums in every language. The associative-map domain is the exception:
  it measures each language's native map container, and the report must name
  the implementations.
- Use the native backend and release optimization for every implementation.
  The reference Cerulean build uses `--release`, the LLVM `opt` default `<O2>`
  pipeline, `llc -O2`, and a runtime compiled at `-O2`; baselines use `-O2`
  (Rust `-C opt-level=2`). The release profile is named in the report.
- Validate every checksum before timing. A mismatch invalidates the run.
- Measure kernel-internal monotonic time to exclude process startup, and
  process wall time separately. Report both.
- Discard warmups. Report the median, mean, standard deviation, standard
  error, coefficient of variation, IQR, median absolute deviation, raw samples,
  and a bootstrap 95% confidence interval over repeated runs; single runs are
  not evidence.
- Treat each repetition as a complete block and pair the same block across
  languages. Report paired bootstrap confidence intervals for the median ratio
  and median difference, an exact two-sided Wilcoxon signed-rank p-value, and
  a rank-biserial effect size. Report both raw and multiple-comparison-adjusted
  p-values; do not report only significance stars.
- Pre-register the comparison families. For this suite the primary family is
  Cerulean versus C and Rust over the runtime domains; C++ is a separate
  contextual family. Use Holm-Bonferroni adjustment within each family and
  publish the family size and alpha.
- Report a bootstrap confidence interval for the runtime geometric mean. State
  whether resampling is over samples or over domains; the two answer different
  questions.
- Do not interpret a non-significant result as equivalence, and do not remove
  domains or baselines after seeing the results.
- Pin single-threaded kernels to one CPU when the host supports affinity; pin
  the concurrency kernel to the same four physical cores for every language.
- Interleave repetitions across languages in rotating order so CPU-frequency
  and scheduler state do not systematically favor one implementation.
- Publish compiler versions, CPU/OS, flags, raw samples, build times, binary
  sizes, failures, and exclusions.

### 13.10.3 Runtime target

The §13.2 runtime hypothesis is the geometric mean of Cerulean median time
divided by the best C/Rust median for the runtime domains, excluding
startup and build time. The initial target is `<= 1.10`. The point estimate
determines pass/fail, but the report must also publish its confidence interval.
If the interval crosses the target or parity, do not describe the pass as an
established overall win. If the target is not met, report the failure; do not
drop slow kernels or substitute a weaker baseline.

This target applies to the **reference LLVM pipeline**, not to the self-hosted
bootstrap backends. The self-hosted backends are measured by §13.10.4 and
§13.10.5; they MUST NOT be substituted for the §13.10.3 result or described as
meeting the target.

### 13.10.4 Cerulean-native comprehensive profile

A separate profile measures the Cerulean implementation itself, without
cross-language baselines. It reports absolute performance for the self-hosted
compiler and the native code it produces. It MUST NOT be substituted for the
§13.10.3 ratio and it MUST NOT be described as a cross-language dominance
result.

The profile uses Cerulean-only source. No other-language benchmark source or
binary participates. The standardized layer is the ten core Computer Language
Benchmarks Game tasks
([`benchmarksgame-team.pages.debian.net/benchmarksgame`](https://benchmarksgame-team.pages.debian.net/benchmarksgame/)): `binary-trees`, `fannkuch-redux`, `fasta`,
`k-nucleotide`, `mandelbrot`, `n-body`, `pidigits`, `regex-dna`,
`reverse-complement`, and `spectral-norm`. A systems layer covers startup,
integer arithmetic, floating point, allocation, sorting, text/bytes,
associative maps, structured concurrency, and file I/O. A compiler layer
measures self-check, complete-corpus check, and self-emission.

The report MUST publish the measured workload sizes, every checksum, the
self-hosted compiler binary hash and backend, build samples and binary size,
kernel-internal and process-external time samples, peak RSS where available,
affinity policy, and confidence intervals. Workload sizes MAY be scaled for a
practical run, but the scaling MUST be explicit and MUST NOT be presented as
the upstream official timing size. The checked-in runner and schema are
`benchmark/native/run_native_benchmarks.py` and
`benchmark/native/report.schema.json`. The checked-in report was generated with
the self-hosted C backend before the default machine-backend switch. The
native runner's default backend choices are `c` and `llvm`, but it only appends
`--backend` when the selected backend is not `c`; with the current
machine-first compiler, a default rerun can therefore use the compiler default
and mislabel it as C. The checked-in report and runner do not currently measure
the default machine backend. The compiler runner currently asserts the old
C-text fixpoint and cannot run its self-fixpoint on the default machine
compiler; its `DOMAINS` contains 8 non-startup runtime kernels (startup is
omitted), its sample count of 5 applies only to repeated check/emit/build/test
domains, `runtime-kernels` is a single pass, and self-fixpoint is a single
measurement.

### 13.10.5 Major-language comparative profile

A comparative profile measures the same 19 workloads in Cerulean and in the
ten general-purpose languages at the top of the November 2026 TIOBE index
after excluding SQL and Visual Basic: Python, C, Java, C++, C#, JavaScript, R,
Go, Rust, and PHP. The selection is fixed before measurement. A language that
cannot be built on the host MUST be reported as skipped with a reason; it
MUST NOT be silently omitted.

Every implementation MUST use the same constants, algorithm, checksum, and
`RESULT <checksum> <nanoseconds>` protocol as §13.10.4. The runner MUST
validate every language/workload checksum before timing. It MUST report the
language versions, build mode, concurrency model, build time, artifact size,
internal and external time samples, peak RSS where available, confidence
intervals, and geometric-mean slowdown relative to Cerulean. Interpreted
languages, JIT warmup, regex-engine differences, and non-comparable build
totals MUST be disclosed.

Comparative slowdown is defined as baseline median divided by Cerulean median,
the reciprocal direction of the §13.10.3 runtime target (Cerulean median
divided by the best C/Rust median, `<= 1.10`): a comparative slowdown below 1
means the baseline is faster than Cerulean (equivalently, Cerulean is slower by
the reciprocal), and a value above 1 means the baseline is slower than
Cerulean.

The comparative profile is a performance record, not a CADS or
runtime-dominance result. Checked-in records cover three compiler/backend
snapshots: the self-hosted C backend (2026-12-04) with comparative slowdowns of
about 0.029–0.036 against Rust, C++, C, and Go (equivalently, Cerulean's
C-backend medians are about 28–34x those baselines, so Cerulean is 28–34x
slower) and Python at 1.159x (Python is 1.159x slower than Cerulean on the
geometric mean but faster on all ten Benchmarks Game kernels); the
pre-optimization LLVM backend (`llvm-latest.*`); and the optimized self-hosted
LLVM backend (`optimized-latest.*`, 2026-12-07), where Cerulean is 1.37x
slower than the per-workload best of C/C++/Rust (1.15x slower than C, 1.19x
slower than C++, 1.25x slower than Rust) and has comparative slowdowns above 1
for Python, R, PHP, Java, C#, and JavaScript (Cerulean faster on the geometric
mean). The current default machine backend has no checked-in comparative report
yet. These numbers are evidence of a bootstrap-runtime gap or performance
progress, not of runtime dominance. The checked-in runner, schema, and results
are `benchmark/comparative/run_comparative_benchmarks.py`,
`benchmark/comparative/report.schema.json`, and
`benchmark/comparative/results/{latest,llvm-latest,optimized-latest}.{json,md}`.

## 13.11 Reporting template

Every result should report:

- hypothesis and pre-registered threshold;
- models, harnesses, versions, dates;
- task suite and contamination controls;
- per-track success and cost with confidence intervals, effect sizes, exact
  or documented tests, raw and multiplicity-adjusted p-values;
- repair turns and error categories;
- safety/audit findings;
- runtime and binary size;
- human review results;
- ablations;
- failures and exclusions;
- threats to validity;
- raw artifact links;

The default is to publish the negative results too.

### 13.11.1 Numeric, runtime, and accelerator reporting

Any report making correctness, equivalence, or performance claims across
backends, runtime profiles, or accelerators MUST publish:

- target triple, target ABI profile, runtime profile (`freestanding` or `host`),
  build profile, and active fast-math mode (`none`, `@fastmath`, or `--fast-math`);
- accelerator device model and driver/runtime version when an accelerator is
  used, and whether execution used the CPU fallback;
- for cross-backend equivalence tests, the exact integer/bitwise comparison
  results and the explicit absolute or relative tolerance for floating-point
  values, plus the CPU/default-profile reference used;
- whether the loaded dynamic libraries and versions were pinned, and any
  optional library that was unavailable.

Default-profile floating-point equality is checked under §5.9.2; NaN payloads
are excluded from bitwise comparison unless the test explicitly targets bit
preservation. The language does not promise bit-identical results between the
default profile, `@fastmath`, and accelerator paths. A test that reports
identical GPU and CPU results MUST measure and report them; it MUST NOT infer
them from the absence of a mismatch.
