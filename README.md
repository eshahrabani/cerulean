# Cerulean

Cerulean is an agent-first systems programming language: C-like on the surface, statically and soundly typed, memory-safe without lifetime annotations, capability-secured, contract-checked, and designed so that the compiler and its machine-readable protocol are the primary interface for AI coding agents.

This repository contains the **v0.1 specification**, the implementation blueprint, a **self-hosted implementation** under [`bootstrap/`](bootstrap/), and the retained first-generation Python implementation under [`legacy/compiler/`](legacy/compiler/). The reference implementation includes the lexer, parser, canonical formatter, name/type/ownership/capability checkers, contract and property tests, a typed-AST interpreter, a native LLVM IR backend, a portable C backend, a source-first standard library with networking, HTTP, JSON, interop, pure math, software media, and software GUI modules, C/C++ foreign-block execution, process interop for major language runtimes, and two pure Cerulean software-rendered applications, including a media cockpit. It includes a portable WASM backend, a manifest/lockfile package graph, an SMT-style contract prover, and pthread-backed native task execution.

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
| Proof-carrying change protocol | `ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest`: edits bound to exact bytes, an authority-delta gate from the checker's own capability map, obligation integrity, and independently recheckable attestations | No compiler guarantee; external tooling can approximate some of it | No compiler guarantee |
| Foreign interoperability | C ABI first; executing C/C++ foreign blocks; process interop; Rust/assembly islands are specified but not yet executable in the reference runtime | Strong C ABI; C++ via bindings | Native |
| Build determinism | Specified and tested by the reference implementation | Requires deliberate setup | Requires deliberate setup |
| Maturity | v0.1 reference implementation, declared subset, pre-production | Mature ecosystem | Mature ecosystem |

The practical differentiator is the combination: **C-like code and C ABI reachability, memory safety without lifetime annotations, capability-confined authority, executable contracts, and a machine-readable compiler protocol in one language.** The reference implementation already exercises that combination with a source standard library, JSON/HTTP/networking, process interop, native bindings, and two pure Cerulean software-rendered applications.

Performance is measured, not assumed, and the current answer is deliberately uncomfortable. The separate [`benchmark/comparative/`](benchmark/comparative/) suite runs the same 19 workloads in the ten major general-purpose languages plus Cerulean. On the reference host, the self-hosted C backend is **0.032x C, 0.031x C++, 0.029x Rust, and 0.036x Go** on the geometric mean: roughly **28–34x slower** than those compiled baselines. It is faster than Python on the geometric mean (Python 1.159x), but Python wins all ten Benchmarks Game kernels; Cerulean's geometric mean is helped by Python's process startup and process-pool costs. The reference LLVM pipeline is measured separately by the legacy [`benchmark/`](benchmark/) suite and is near the C/Rust point estimate; the self-hosted C backend is a bootstrap runtime, not native-performance parity.

That gap is part of the design problem, not a hidden footnote. Cerulean is aimed at teams that value its safety, authority, contract, and agent-facing compiler properties enough to accept a young toolchain and, today, a slower bootstrap backend. If a workload requires native C/Rust throughput, the current backend is a poor fit; the path is the LLVM/typed backend and numeric fast paths, not a claim that a dynamic runtime is fast.

See [`spec/14-comparison.md`](spec/14-comparison.md) for the language-level comparison, [`spec/13-evaluation.md`](spec/13-evaluation.md) for the evaluation contract, and [`benchmark/comparative/README.md`](benchmark/comparative/README.md) for the cross-language method and caveats.

The compiler is also the repair-loop interface:

```bash
./ceru check --json examples
./ceru context --for withdraw examples/overview.ceru --format json
./ceru impact --since HEAD --json examples
./ceru fix --safe --dry-run examples
./ceru verify examples
```

## Agent trust protocol

`ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest` turn the compiler
into a change protocol rather than a linter. Each command is defined
normatively in [`spec/18-agent-trust.md`](spec/18-agent-trust.md):

```bash
# What exactly is `contracts.withdraw`? Bound to bytes and resolved effects.
./ceru identity examples/contracts.ceru --for withdraw --json

# A context slice that was recompiled standalone with the interface preserved.
./ceru slice examples/overview.ceru --for withdraw --require-complete --json

# Apply a patch only if the base is current and no authority/trust/obligation
# delta goes undeclared. Writes all edits or none.
./ceru patch --patch change.json --apply --certificate change.cert.json examples

# A deterministic whole-program record another party can recompute.
./ceru attest examples/contracts.ceru --out /tmp/contracts.attest.json
./ceru attest --verify /tmp/contracts.attest.json examples/contracts.ceru
```

A patch that is stale, that adds a capability or an `unsafe` block without a
declaration, or that deletes a contract or a test without a declaration, is
rejected with a stable `E09xx` code. The gate is not a lint: it is the
checker's capability map and obligation graph, which a language with ambient I/O
cannot produce soundly. The protocol proves staleness, authority, trust,
obligation, and whole-tree integrity — not functional correctness, and nothing
about edits that bypass `ceru patch`.

Cerulean is not yet a drop-in production replacement. The reference implementation declares its supported subset and does not claim full conformance; the ecosystem is young, the Python reference compiler is not a fast cold-build tool, and some advanced features remain interpreter-only. Those limits are documented rather than hidden.

Good fits today:

- systems components that need a C ABI boundary plus a capability-scoped, contract-checked core;
- agent-assisted or audited codebases where stable diagnostics, structured fixes, impact analysis, and checkpoints materially reduce repair cost;
- native tools that combine filesystem/network/process access with explicit authority, such as the included JSON/HTTP and media examples;
- teams migrating incrementally from C/C++ through foreign blocks and process interop without rewriting the world;
- Linux desktop and headless applications that want pure Cerulean software rendering, screenshot output, and application logic.

Poor fits today:

- teams that need a mature package ecosystem, full conformance, or production support;
- workloads dominated by cold build time rather than runtime;
- projects that require the self-hosted backend to match optimized native C or Rust kernels; the current LLVM backend remains about 28× from the per-workload best and is not yet a runtime-dominance result.

## Performance

The primary general-purpose benchmark is the **Cerulean-native comprehensive
suite** in [`benchmark/native/`](benchmark/native/). It combines the ten core
Computer Language Benchmarks Game tasks with nine systems workloads and three
self-hosted compiler workloads. Every measured program is Cerulean source
compiled by the self-hosted compiler; no other-language benchmark
implementation is included in the suite or in the report.

The checked-in report is
[`benchmark/native/results/latest.md`](benchmark/native/results/latest.md) with
raw samples in [`latest.json`](benchmark/native/results/latest.json). On the
reference host (AMD Ryzen 9 PRO 6950H, Linux, x86_64) the 19 benchmarks and
11 compiled sources produce:

| Kernel | Standard | Internal median | Build median | Binary |
|---|---|---:|---:|---:|
| `binary_trees` | Benchmarks Game | 70.648 ms | 1.022 s | 109,744 B |
| `fannkuch_redux` | Benchmarks Game | 242.856 ms | 1.137 s | 113,752 B |
| `fasta` | Benchmarks Game | 301.294 ms | 1.079 s | 109,616 B |
| `k_nucleotide` | Benchmarks Game | 220.254 ms | 1.159 s | 121,984 B |
| `mandelbrot` | Benchmarks Game | 759.392 ms | 1.062 s | 113,728 B |
| `nbody` | Benchmarks Game | 882.046 ms | 1.395 s | 151,864 B |
| `pidigits` | Benchmarks Game | 81.491 ms | 1.112 s | 113,720 B |
| `regex_redux` | Benchmarks Game | 1,331.794 ms | 1.176 s | 126,128 B |
| `reverse_complement` | Benchmarks Game | 231.789 ms | 1.039 s | 109,648 B |
| `spectral_norm` | Benchmarks Game | 66.818 ms | 1.115 s | 118,792 B |
| `startup` | systems | 0.002 ms | 1.266 s | 134,632 B |
| `integer` | systems | 17.071 ms | 1.266 s | 134,632 B |
| `float` | systems | 1.238 ms | 1.266 s | 134,632 B |
| `memory` | systems | 4.281 ms | 1.266 s | 134,632 B |
| `sort` | systems | 42.696 ms | 1.266 s | 134,632 B |
| `text` | systems | 7.527 ms | 1.266 s | 134,632 B |
| `map` | systems | 3.467 ms | 1.266 s | 134,632 B |
| `concurrency` | systems | 5.558 ms | 1.266 s | 134,632 B |
| `io` | systems | 6.903 ms | 1.266 s | 134,632 B |
\* Startup is normally read from external process wall time (4.769 ms); the
internal number is the in-process timer around dispatch. Build medians are
three clean builds per source. The report publishes every raw sample, 95%
bootstrap confidence interval, peak RSS, executable hash, and environment
field. Compiler workloads on the same host: self-check 1,470 ms, complete
examples check 441 ms, self-emission 2,296 ms.

The native suite is deliberately Cerulean-only. Cross-language comparison is
the separate [`benchmark/comparative/`](benchmark/comparative/) suite: it runs
the same 19 workloads in the ten general-purpose languages at the top of the
November 2026 TIOBE index (Python, C, Java, C++, C#, JavaScript, R, Go, Rust,
PHP) plus Cerulean, validates every checksum, and publishes per-language
medians, confidence intervals, and geometric-mean slowdown. The checked-in
report is
[`benchmark/comparative/results/latest.md`](benchmark/comparative/results/latest.md).

The current default LLVM-backed self-hosted compiler was optimized through the
autoresearch loop. The latest 11-language, 19-workload run (two warmups, 21
timed rounds, three builds per source, every checksum validated) measures:

| Compiled baseline | Times faster than Cerulean (LLVM backend) |
|---|---:|
| Rust | 1.25× |
| C++ | 1.19× |
| C | 1.15× |
| Go | 1.03× |
| Best of the three C/C++/Rust per workload | 1.37× |
| **Cerulean (LLVM)** | **1×** |

This is **176.3× better** than the pre-optimization 241.65× baseline; the sum
of medians fell from 20,357.8 ms to 73.1 ms. C, C++, Rust, and Go remain
faster on the geometric mean; Cerulean now leads Python, R, PHP, Java, C#, and
JavaScript. This is a performance record, not a runtime-dominance claim. The
current table, the historical C-backend comparison, and per-workload medians
are in [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) and
[`benchmark/comparative/results/optimized-latest.md`](benchmark/comparative/results/optimized-latest.md).

The reference LLVM pipeline is a different record: the legacy cross-language
suite reports a **0.942x** geometric-mean ratio against the best C/Rust
baseline, with a [0.795, 1.073] interval, below the 1.10 target, and remains
the `spec/13-evaluation.md` §13.10.3 runtime-target experiment. The
self-hosted C backend MUST NOT be substituted for it.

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
├── examples/                         illustrative pure Cerulean programs
│   ├── gui_studio/                   pure Cerulean software-rendered dashboard
│   ├── vlc_cerulean/                 pure Cerulean software media cockpit
│   └── call_interop.ceru             pure Cerulean command dispatch example
├── stdlib/                           source standard library (`std.*`)
├── legacy/compiler/                  first-generation Python compiler and tests
├── bootstrap/                        self-hosted compiler written in Cerulean
│   ├── src/                          lexer, parser, checker, C emitter, driver
│   ├── tests/                        positive corpus and negative checker fixtures
│   └── bootstrap.sh                  stage 0 → stage 1 → stage 2 fixpoint check
├── benchmark/                        performance benchmarks
│   ├── native/                       Cerulean-only comprehensive suite and results
│   ├── comparative/                  major-language comparison suite and results
│   ├── kernels/                      legacy cross-language microbenchmark sources
│   ├── run_benchmarks.py             legacy runtime-dominance runner
│   ├── compiler/                     self-hosted compiler benchmarks and reports
│   └── results/                      legacy cross-language reports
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
./build/gui_studio --self-test
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
build/vlc_cerulean --self-test --fixtures tests/fixtures/media --screenshot /tmp/vlc.png
./ceru build examples/hello.ceru --backend wasm --out build/hello.wasm
./ceru run examples/hello.ceru --backend wasm
./ceru prove examples/proofs.ceru --json
bootstrap/bootstrap.sh
./ceru-self check examples/hello.ceru
./ceru check examples/hello.ceru
python3 -m unittest discover -s legacy/compiler/tests -p 'test_bootstrap.py' -v
./ceru lock tests/fixtures/manifest/app
python3 benchmark/native/run_native_benchmarks.py --validate-only
python3 benchmark/native/run_native_benchmarks.py
```

On x86_64 Linux, `ceru build`/`run`/`test` default to the self-contained C-free
machine backend: it emits static ELF executables that start at a
Cerulean-owned `_start`, use an mmap arena and raw Linux syscalls, and link no
C runtime or libc. `bootstrap/bootstrap.sh` reaches a byte-identical C-free
machine ELF fixpoint using the checked-in self-hosted seed. The textual LLVM IR
backend and portable C backend (`--backend llvm` / `--backend c`) remain
available for cross-platform and foreign forms outside the machine subset;
`--link-c` opts into the checked-in host C runtime explicitly. The examples
under `examples/` are pure Cerulean and build on the same C-free machine
backend without external libraries or native bindings. The GUI studio and
VLC-style cockpit use self-contained software canvases and indexed-PNG writers
with headless `--self-test` support.

See [`legacy/compiler/README.md`](legacy/compiler/README.md) for the implemented subset,
known deviations, commands, and test instructions.

## Status and versioning

- Specification version: **0.1.0**.
- The reference implementation supports a declared subset of Levels 0–7; it does not claim full conformance. See [`legacy/compiler/README.md`](legacy/compiler/README.md#supported-subset-and-deviations).
- A Level 8 self-hosting **profile** is provided by `bootstrap/`: a compiler written in Cerulean. `./ceru` executes the installed self-hosted binary for every command; the first-generation Python compiler is retained under `legacy/` as an optional stage-0 seed and differential parity oracle. On x86_64 Linux the compiler bootstraps through the C-free machine backend to a byte-identical static ELF fixpoint (23 modules, 1381 functions, 4,549,344 bytes; `stage1 == stage2 == stage3`), with no C runtime, libc, assembler, or linker involved. The profile includes stdlib and examples-tree compilation, C/C++ foreign modules, a self-hosted LLVM IR backend, closures, native run/test harnesses, GUI/VLC application builds, a positive corpus, and catalogued negative diagnostics. Schema-validated compiler and runtime benchmarks are checked in under `benchmark/`. Level 8 is a profile, not a cumulative language level; see [`spec/17-self-hosting.md`](spec/17-self-hosting.md) and [`bootstrap/README.md`](bootstrap/README.md).
- The LLVM-backed self-hosted compiler's current comparative result (19 workloads, 11 languages, 21 timed rounds) is 1.37× slower than the per-workload best of C/C++/Rust and 1.15–1.25× slower than C, C++, and Rust on the geometric mean, 176.3× better than its pre-optimization baseline. C, C++, Rust, and Go remain faster; Cerulean leads Python, R, PHP, Java, C#, and JavaScript. The current table and historical raw reports are in [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md), [`benchmark/comparative/results/optimized-latest.md`](benchmark/comparative/results/optimized-latest.md), and [`optimized-latest.json`](benchmark/comparative/results/optimized-latest.json).
- On x86_64 Linux the native pipeline emits static C-free machine-code ELFs with direct syscalls as its primary backend and uses no C runtime or libc; the retained LLVM IR and C backends keep the checked-in C runtime for cross-platform and foreign forms outside the machine subset.
- The source standard library under `stdlib/src/std/` is pure Cerulean with no foreign bindings or external runtime dependencies. It covers core utilities, math, text, collections, sorting, encoding, paths, IO/FS, time, randomness, environment/args, processes, networking/HTTP, JSON, logging, testing, interop, a pure software media model, and a pure software GUI canvas/PNG writer. The VLC-style cockpit under `examples/vlc_cerulean/` validates checked-in WAV, OGG, and MP4 headers and renders a software media interface and PNG screenshots.
- `examples/gui_studio/` is a pure Cerulean software-rendered dashboard; it builds as a static C-free ELF and has a headless `--self-test` mode.
- `examples/qwen4_infer/` is a from-scratch native LLM inference engine written only in Cerulean. It mmaps the Qwen4 GGUF directly, tokenizes byte-level BPE with the model's merge ranks, dequantizes F32/BF16/Q5_0/Q8_0/Q4_K/Q5_K/Q6_K, implements the Qwen4 hyper-connection, GDN, sparse QSA attention, MoE, and PLE forward pass, and generates greedily or with seeded top-k/top-p sampling on the C-free machine backend. When a system CUDA driver and GPU are available it automatically JIT-compiles embedded PTX matvec kernels and caches dense weights on the GPU, with a transparent pure-Cerulean CPU fallback; no CUDA toolkit or build-time dependency is required. Its short-prefill logits and greedy continuations match the `qwen4exp` graph in `llama.cpp` to float rounding, and GPU/CPU greedy continuations match token-for-token; see [`examples/qwen4_infer/README.md`](examples/qwen4_infer/README.md).
- WASM currently targets the checked core subset (primitive values, calls, locals, arithmetic, control flow, string/int/float printing); structs, closures, and foreign blocks are reported as `E0809`. The manifest/lockfile resolver supports local path dependencies and deterministic content hashes; registry/network fetching is deliberately absent. The prover handles straight-line linear arithmetic and returns `unknown` outside that subset. Native task scopes run on pthread workers; cancellation remains cooperative. Rust/assembly execution and inline asm execution remain unimplemented. Fake capabilities and some library methods remain interpreter-only.
- Two benchmark layers exist. [`benchmark/native/`](benchmark/native/) records absolute self-hosted Cerulean performance on 19 workloads; [`benchmark/comparative/`](benchmark/comparative/) runs the same 19 workloads in the TIOBE top-ten general-purpose languages plus Cerulean, validates every checksum, and publishes per-language medians and geometric-mean slowdown. The optimized LLVM-backed self-hosted compiler is 1.15–1.25× slower than C/C++/Rust and 1.37× slower than the per-workload best on the geometric mean, while leading Python, R, PHP, Java, C#, and JavaScript; C, C++, Rust, and Go remain faster. That is a performance record, not a dominance claim. The older [`benchmark/`](benchmark/) suite compares the reference LLVM pipeline with C and Rust across startup, integer, floating-point, memory, sorting, text, map, concurrency, and file-I/O domains; C++ is contextual. The self-hosted compiler is measured separately under [`benchmark/compiler/`](benchmark/compiler/). Its legacy results remain in [`benchmark/results/latest.md`](benchmark/results/latest.md).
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
