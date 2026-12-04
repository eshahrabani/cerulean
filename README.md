# Cerulean

Cerulean is an agent-first systems programming language: C-like on the surface, statically and soundly typed, memory-safe without lifetime annotations, capability-secured, contract-checked, and designed so that the compiler and its machine-readable protocol are the primary interface for AI coding agents.

This repository contains the **v0.1 specification**, the implementation blueprint, and a **reference implementation** under [`compiler/`](compiler/). The reference implementation includes the lexer, parser, canonical formatter, name/type/ownership/capability checkers, contract and property tests, a typed-AST interpreter, a native LLVM IR backend, a portable C backend, a source-first standard library with networking, HTTP, JSON, interop, media, and GTK4 bindings, C/C++ foreign-block execution, process interop for major language runtimes, and two native GTK4 applications written in Cerulean, including a VLC-style media player. It includes a portable WASM backend, a manifest/lockfile package graph, an SMT-style contract prover, and pthread-backed native task execution.

## The claim, precisely

Cerulean does not claim to be provably better for every AI agent and every task. That claim is not well-defined: agent performance depends on the model, harness, prompt, training data, task distribution, and budget.

Cerulean makes two narrower claims:

1. **Mechanical guarantees.** Safe Cerulean has a set of formal invariants: a deterministic grammar, sound optional type annotations, memory safety without lifetime syntax, capability-confined authority, FFI isolation, and deterministic builds. These are specified in [`spec/12-formal-core.md`](spec/12-formal-core.md).
2. **An empirical dominance contract.** On a pre-registered benchmark, Cerulean must meet explicit success/cost thresholds against strong baselines, including restricted Rust, TypeScript strict, Go, and Python. The protocol, metrics, ablations, and kill criteria are in [`spec/13-evaluation.md`](spec/13-evaluation.md).

If the dominance contract fails, the design is wrong, not the benchmark.

## Why Cerulean

Cerulean is aimed at teams that want systems-level control and C ABI interoperability without accepting C/C++ memory hazards or Rust's lifetime annotation burden, and that want the compiler to be a first-class interface for humans and coding agents.

| Capability | Cerulean | Rust | C / C++ |
|---|---|---|---|
| Memory safety without lifetime syntax | Safe by default; places, moves, and scoped borrows are checked implicitly | Safe by default; explicit lifetimes and borrow-checker rules | Manual |
| Authority confinement | `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin` are capability values; safe code has no ambient authority over them | Libraries/OS policy | Libraries/OS policy |
| Contracts and property tests | `requires`, `ensures`, `invariant`, structured `ceru verify`, and a bounded contract prover in the language workflow | External test/property crates | External frameworks |
| Agent-facing compiler protocol | Stable diagnostic codes, structured fixes, context packets, impact analysis, valid-next queries, JSON reports, and checkpoints | Compiler/LSP-specific interfaces | Toolchain-specific interfaces |
| Foreign interoperability | C ABI first; executing C/C++ foreign blocks; process interop; Rust/assembly islands are specified but not yet executable in the reference runtime | Strong C ABI; C++ via bindings | Native |
| Build determinism | Specified and tested by the reference implementation | Requires deliberate setup | Requires deliberate setup |
| Maturity | v0.1 reference implementation, declared subset, pre-production | Mature ecosystem | Mature ecosystem |

The practical differentiator is the combination: **C-like code and C ABI reachability, memory safety without lifetime annotations, capability-confined authority, executable contracts, and a machine-readable compiler protocol in one language.** The reference implementation already exercises that combination with a source standard library, JSON/HTTP/networking, process interop, GTK4 bindings, and two native GUI applications.

See [`spec/14-comparison.md`](spec/14-comparison.md) for the language-level comparison and [`spec/13-evaluation.md`](spec/13-evaluation.md) for the evaluation contract. For Python, TypeScript, and Go, the distinction is the native C ABI plus capability/contract/agent tooling, not a published microbenchmark win; no such cross-runtime claim is made yet.

The compiler is also the repair-loop interface:

```bash
./ceru check --json examples
./ceru context --for withdraw examples/overview.ceru --format json
./ceru impact --since HEAD --json examples
./ceru fix --safe --dry-run examples
./ceru verify examples
```

Cerulean is not yet a drop-in production replacement. The reference implementation declares its supported subset and does not claim full conformance; the ecosystem is young, the Python reference compiler is not a fast cold-build tool, and some advanced features remain interpreter-only. Those limits are documented rather than hidden.

Good fits today:

- systems components that need a C ABI boundary plus a capability-scoped, contract-checked core;
- agent-assisted or audited codebases where stable diagnostics, structured fixes, impact analysis, and checkpoints materially reduce repair cost;
- native tools that combine filesystem/network/process access with explicit authority, such as the included JSON/HTTP and media examples;
- teams migrating incrementally from C/C++ through foreign blocks and process interop without rewriting the world;
- Linux desktop applications that want typed GTK4 bindings and Cerulean application logic.

Poor fits today:

- teams that need a mature package ecosystem, full conformance, or production support;
- workloads dominated by cold build time rather than runtime;
- projects that require the reference implementation to match every Rust/C++ kernel individually; the current suite point estimate is faster overall, but several domains remain close to parity and the geometric-mean interval includes parity.

## Performance

The checked-in native benchmark suite compares the reference Cerulean LLVM backend with C and Rust on the same kernels, inputs, and checksums; C++ is reported for context. Languages are measured in interleaved, rotating order in paired repetition blocks on the same host. Build flags, CPU/OS details, raw samples, confidence intervals, exact paired tests, and adjusted p-values are published with the report.

Measured on an AMD Ryzen 9 PRO 6950H under Linux with 21 timed samples per kernel. The Cerulean build uses `--release` (wrapping `+`/`-`/`*`; bounds, division, shifts, and memory safety remain checked) and a stripped native executable.

| Domain | Cerulean | C | C++ (context) | Rust | Cerulean / best C or Rust |
|---|---:|---:|---:|---:|---:|
| Startup | 1.472 ms | 1.337 ms | 1.927 ms | 1.772 ms | 1.101× |
| Integer arithmetic | 1.720 ms | 1.718 ms | 1.410 ms | 1.906 ms | 1.001× |
| Floating point | 1.024 ms | 1.368 ms | 1.107 ms | 0.989 ms | 1.035× |
| Memory | 0.347 ms | 0.376 ms | 0.396 ms | 0.385 ms | 0.922× |
| Heap sort | 1.490 ms | 1.317 ms | 1.277 ms | 1.374 ms | 1.132× |
| Text / bytes | 0.177 ms | 0.203 ms | 0.208 ms | 0.203 ms | 0.870× |
| Associative map | 0.367 ms | 2.599 ms | 0.436 ms | 0.651 ms | 0.563× |
| Concurrency | 0.266 ms | 0.220 ms | 0.229 ms | 0.308 ms | 1.212× |
| File I/O | 0.242 ms | 0.251 ms | 0.261 ms | 0.260 ms | 0.968× |

**Geometric mean across runtime domains: 0.942× the best C or Rust median, with a 95% bootstrap interval of [0.795, 1.073].** The §13 runtime target (`≤ 1.10×`) passes on the point estimate, but the interval includes parity; this is not a claim that every domain is faster or significantly different. C++ is faster than Cerulean on some kernels and is shown for context, not used in the pass/fail ratio.

### Paired statistical comparisons

For each domain, the ratio is **Cerulean / baseline**; values below 1 favor Cerulean. Bracketed values are 95% percentile-bootstrap confidence intervals for the median paired ratio over the 21 repetition blocks. P-values are exact two-sided Wilcoxon signed-rank tests over the paired samples, adjusted with Holm–Bonferroni within the 18-test C/Rust primary family. `*` marks adjusted `p ≤ 0.05`.

| Domain | vs C ratio [95% CI] | p (Holm) | vs Rust ratio [95% CI] | p (Holm) |
|---|---:|---:|---:|---:|
| Startup | 1.153 [1.044, 1.279] | 0.342 | 0.852 [0.795, 0.905] | 0.190 |
| Integer arithmetic | 1.127 [1.001, 1.176] | 1.000 | 0.897 [0.864, 0.955] | 1.000 |
| Floating point | 0.997 [0.921, 1.013] | 1.000 | 1.009 [0.997, 1.376] | 1.000 |
| Memory | 0.922 [0.900, 0.985] | 0.502 | 0.906 [0.891, 0.943] | 0.010* |
| Heap sort | 1.069 [1.006, 1.133] | 1.000 | 1.030 [0.952, 1.181] | 1.000 |
| Text / bytes | 0.869 [0.840, 1.246] | 1.000 | 0.890 [0.856, 0.896] | 0.273 |
| Associative map | 0.137 [0.105, 0.163] | 1.7e-05* | 0.511 [0.438, 0.628] | 1.7e-05* |
| Concurrency | 1.146 [0.937, 1.537] | 0.421 | 0.825 [0.696, 1.027] | 1.000 |
| File I/O | 0.971 [0.962, 0.977] | 1.000 | 0.965 [0.825, 0.999] | 0.421 |

Of the 18 Cerulean-vs-C/Rust primary comparisons, **3 are significantly faster, 0 significantly slower, and 15 are not significant** after Holm correction. Non-significance is not evidence of equivalence; the intervals carry the uncertainty. In the separate C++ contextual family, Cerulean is significantly faster on startup and map, significantly slower on integer and sort, and not significantly different on the other five domains in this run. All unadjusted p-values, effect sizes, IQR/MAD/CV, raw samples, and C++ confidence intervals are in [`benchmark/results/latest.md`](benchmark/results/latest.md) and [`latest.json`](benchmark/results/latest.json).

| Build metric | Cerulean | C | C++ (context) | Rust |
|---|---:|---:|---:|---:|
| Clean native build median (95% CI) | 1.531 s [1.488, 1.564] | 0.100 s [0.099, 0.103] | 1.089 s [1.084, 1.126] | 0.222 s [0.220, 0.228] |
| Final executable | 88,608 B | 16,600 B | 28,328 B | 4,555,088 B |

Build latency is descriptive because builds are not paired and have only five samples; no build significance test is claimed. The tradeoff is explicit: Cerulean currently builds much more slowly than optimized C/Rust, while producing a small binary and competitive runtime. The full methodology, confidence intervals, raw samples, and per-domain failures are in [`benchmark/README.md`](benchmark/README.md). Reproduce with:

```bash
python3 benchmark/run_benchmarks.py
python3 benchmark/run_benchmarks.py --quick --output build/bench/quick.json --markdown build/bench/quick.md
```

This is a native microbenchmark suite, not the CADS agent-dominance experiment or a general claim that every workload is faster. The runtime target is assessed against the best C and Rust medians; C++ remains an informative baseline.

## Start here

| Reader | Start with |
|---|---|
| Implementer | [`spec/README.md`](spec/README.md), then [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md) |
| Language designer / reviewer | [`spec/00-scope-and-claims.md`](spec/00-scope-and-claims.md), [`spec/01-evidence.md`](spec/01-evidence.md), [`spec/02-principles.md`](spec/02-principles.md) |
| Parser / tooling implementer | [`spec/grammar.ebnf`](spec/grammar.ebnf), [`spec/04-lexical-and-syntax.md`](spec/04-lexical-and-syntax.md), [`spec/diagnostics.schema.json`](spec/diagnostics.schema.json) |
| Runtime / FFI implementer | [`spec/06-ownership.md`](spec/06-ownership.md), [`spec/10-foreign-and-asm.md`](spec/10-foreign-and-asm.md) |
| Agent-integration implementer | [`spec/11-agent-interface.md`](spec/11-agent-interface.md), [`spec/diagnostics/catalog.md`](spec/diagnostics/catalog.md) |
| Evaluator | [`spec/13-evaluation.md`](spec/13-evaluation.md) |

## Repository layout

```
.
├── README.md
├── spec/
│   ├── README.md                     normative index and conventions
│   ├── 00-scope-and-claims.md
│   ├── 01-evidence.md
│   ├── 02-principles.md
│   ├── 03-overview.md
│   ├── 04-lexical-and-syntax.md
│   ├── 05-types.md
│   ├── 06-ownership.md
│   ├── 07-errors-contracts.md
│   ├── 08-capabilities.md
│   ├── 09-modules-and-builds.md
│   ├── 10-foreign-and-asm.md
│   ├── 11-agent-interface.md
│   ├── 12-formal-core.md
│   ├── 13-evaluation.md
│   ├── 14-comparison.md
│   ├── 15-risks-and-roadmap.md
│   ├── 16-ecosystem-and-media.md
│   ├── 17-self-hosting.md
│   ├── appendix-a-grammar.md
│   ├── appendix-b-diagnostics.md
│   ├── appendix-c-references.md
│   ├── CONFORMANCE.md
│   ├── grammar.ebnf                 normative grammar
│   ├── diagnostics.schema.json      normative diagnostics JSON Schema
│   ├── verify.schema.json           normative verification report schema
│   ├── diagnostics/
│   │   └── catalog.md               initial stable diagnostic codes
│   └── fixtures/                    schema and diagnostic fixtures
├── examples/                         illustrative Cerulean programs
│   ├── gui_studio/                   high-complexity GTK4 desktop application
│   ├── vlc_cerulean/                 native GTK4 VLC-style media player
│   └── call_interop.ceru             process interop driver
├── stdlib/                           source standard library (`std.*`)
├── compiler/                         Python reference implementation and tests
├── bootstrap/                        self-hosted compiler written in Cerulean
│   ├── src/                          lexer, parser, checker, C emitter, driver
│   ├── tests/                        positive corpus and negative checker fixtures
│   └── bootstrap.sh                  stage 0 → stage 1 → stage 2 fixpoint check
├── benchmark/                        runtime and compiler benchmarks
│   ├── kernels/                      one all-kernel source per language
│   ├── run_benchmarks.py             runtime build, validate, measure, report
│   ├── compiler/                     self-hosted compiler benchmarks and reports
│   └── results/                      checked-in JSON and Markdown reports
├── tests/fixtures/                   deterministic language, FFI, and media fixtures
├── ceru                              launcher: self-hosted compiler core, reference tooling fallback
├── ceru-self                         self-hosted compiler entry point
└── docs/
    └── IMPLEMENTATION.md             compiler/toolchain implementation plan
```

## Core design decisions

- **C-like surface.** Braces, semicolons, mandatory parentheses for conditions, `fn`/`let`/`var`, `struct`/`enum`/`interface`, no significant whitespace.
- **Optional type annotations, mandatory checking.** Local binding types may be inferred. Function signatures, fields, interfaces, constants, and foreign declarations are explicit. There is no `any`.
- **Ownership without lifetimes.** Parameters are shared borrows by default; `inout` is exclusive; `take` moves. Borrows are second-class and cannot escape. No lifetime annotations and no returned borrows.
- **Authority is a value.** Filesystem, network, process, environment, clock, randomness, spawn, arguments, and stdin are capability values. Safe code has no ambient authority over them; stdout/stderr, allocation, and panic are documented exceptions.
- **Contracts and one gate.** `requires`/`ensures`/`invariant`, property tests, and `ceru verify` are part of the language workflow.
- **C ABI first FFI.** Inline C/C++/Rust/assembly islands and foreign modules; C++/Rust through generated C ABI shims; native foreign code is an explicit trust boundary.
- **Agent protocol.** Stable diagnostic codes, structured fixes, context packets, semantic diff, impact analysis, valid-next queries, and verified checkpoints.
- **No macros, preprocessor, build scripts, re-exports, import aliases, exceptions, null, truthiness, implicit conversions, or ASI.**

## Quick start

```bash
./ceru check examples
./ceru fmt --check examples
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru
./ceru verify examples
./ceru build examples/hello.ceru --out build/hello
./ceru run examples/hello.ceru --native
./ceru build examples/hello.ceru --emit llvm --out build/hello.ll
./ceru build examples/gui_studio --out build/gui_studio
./ceru build examples/gui_studio --out build/gui_studio --backend c
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
build/vlc_cerulean --self-test --fixtures tests/fixtures/media --screenshot /tmp/vlc.png
python3 -m unittest discover -s compiler/tests -p 'test_ffi_languages.py' -v
./ceru build examples/hello.ceru --backend wasm --out build/hello.wasm
./ceru run examples/hello.ceru --backend wasm
./ceru prove examples/proofs.ceru --json
bootstrap/bootstrap.sh
./ceru-self check examples/hello.ceru
./ceru check examples/hello.ceru
python3 -m unittest discover -s compiler/tests -p 'test_bootstrap.py' -v
./ceru lock tests/fixtures/manifest/app
python3 benchmark/run_benchmarks.py --quick --output build/bench/quick.json --markdown build/bench/quick.md
```

`ceru build` uses the LLVM IR backend by default and links the checked-in
runtime; `--backend c` selects the portable C backend. The GUI example uses
GTK4 through the standard library's `std.gui` native bindings and supports
`--self-test` for headless verification. The VLC-style example uses
`std.media`/libvlc for decoding while its playlist, transport, state machine,
and drawing remain Cerulean.

See [`compiler/README.md`](compiler/README.md) for the implemented subset,
known deviations, commands, and test instructions.

## Status and versioning

- Specification version: **0.1.0**.
- The reference implementation supports a declared subset of Levels 0–7; it does not claim full conformance. See [`compiler/README.md`](compiler/README.md#supported-subset-and-deviations).
- A Level 8 self-hosting **profile** is provided by `bootstrap/`: a compiler written in Cerulean. `./ceru` routes `check`/`build`/`run`/`test`/`agent` to the installed self-hosted binary unconditionally; `fmt` and `verify` use it for supported paths. The profile has a stage 0 → stage 1 → stage 2 fixpoint (423 functions, 1,384,138 generated bytes at the time of writing), stdlib and examples-tree compilation, C/C++ foreign modules, a clang-backed LLVM path, closures, native run/test harnesses, GUI/VLC application builds, a positive corpus, and catalogued negative diagnostics. The Python reference remains the stage-0 seed, conformance oracle, and non-core tooling fallback. Schema-validated compiler and runtime benchmarks are checked in under `benchmark/`. Level 8 is a profile, not a cumulative language level; see [`spec/17-self-hosting.md`](spec/17-self-hosting.md) and [`bootstrap/README.md`](bootstrap/README.md).
- The native pipeline emits LLVM IR as its primary backend and links a checked-in C runtime; the C backend remains as a portability and differential-testing oracle. It compiles the core language, closures, native task scopes, interfaces with runtime dispatch, collections, C/C++ foreign blocks, and process interop.
- The source standard library under `stdlib/src/std/` covers core utilities, math, text, collections, sorting, encoding, paths, IO/FS, time, randomness, environment/args, processes, networking/HTTP, JSON, logging, testing, interop, media, and GTK4 GUI bindings. A native VLC-style player under `examples/vlc_cerulean/` exercises WAV, OGG, and MP4 playback.
- `examples/gui_studio/` is a high-complexity GTK4 desktop dashboard written in Cerulean; it builds through the same LLVM pipeline and has a headless `--self-test` mode.
- WASM currently targets the checked core subset (primitive values, calls, locals, arithmetic, control flow, string/int/float printing); structs, closures, and foreign blocks are reported as `E0809`. The manifest/lockfile resolver supports local path dependencies and deterministic content hashes; registry/network fetching is deliberately absent. The prover handles straight-line linear arithmetic and returns `unknown` outside that subset. Native task scopes run on pthread workers; cancellation remains cooperative. Rust/assembly execution and inline asm execution remain unimplemented. Fake capabilities and some library methods remain interpreter-only.
- The standardized native performance suite under [`benchmark/`](benchmark/) compares Cerulean with C and Rust across startup, integer, floating-point, memory, sorting, text, map, concurrency, and file-I/O domains, plus build latency and binary size; C++ is reported for context. The self-hosted compiler is measured separately under [`benchmark/compiler/`](benchmark/compiler/). It publishes paired bootstrap confidence intervals, exact Wilcoxon p-values with Holm correction, rank-biserial effect sizes, and raw samples. Current results are in [`benchmark/results/latest.md`](benchmark/results/latest.md); the reference implementation passes the spec 13 runtime geometric-mean target on the point estimate and reports per-domain results, including non-significant comparisons, honestly.
- Normative text is under `spec/`; external references and rationale are informative unless explicitly marked normative.
- Diagnostic codes, the diagnostics schema, and the grammar are versioned artifacts. A change that alters their meaning requires a spec-version bump and a conformance update.

## Contributing

Every normative change must:

1. state the problem and the decision;
2. update the relevant spec chapter;
3. update `spec/grammar.ebnf`, `spec/diagnostics.schema.json`, and `spec/diagnostics/catalog.md` if the surface changes;
4. add or update a conformance fixture and an example;
5. preserve the principles in [`spec/02-principles.md`](spec/02-principles.md) or explicitly argue for an exception.

Do not add a second way to express a construct without a measured reason. The default answer to “we could also support…” is no.
