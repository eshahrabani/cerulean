# Cerulean

Cerulean is an agent-first systems programming language: C-like on the surface, statically and soundly typed, memory-safe without lifetime annotations, capability-secured, contract-checked, and designed so that the compiler and its machine-readable protocol are the primary interface for AI coding agents.

This repository contains the **v0.1 specification**, the implementation blueprint, the **self-hosted compiler** under [`bootstrap/`](bootstrap/), and the retained first-generation Python compiler under [`legacy/compiler/`](legacy/compiler/). The self-hosted compiler is the product compiler: `./ceru` is a thin launcher for `build/selfhost/ceru-self`, built by `bootstrap/bootstrap.sh`. It declares bootstrap profile **B0** and does not claim full conformance for Levels 0–7.

The implementations include a lexer, parser, full-layout canonical formatter, name/type/ownership/capability/contract checkers, property tests, contract proving, a source standard library, native x86-64 Linux machine-code, textual LLVM IR, portable C, and WASM backends, C/C++ foreign modules, manifest/lockfile/package workflows, and the `ceru` agent protocol. The self-hosted compiler implements the `ceru intrinsics` registry, `E0217` numeric conversion checks, `E0613` intrinsic checks, `E0810` runtime/ABI profile checks, and the full CLI/JSON-RPC query surface; the Python implementation additionally retains the typed-AST interpreter as the differential reference.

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
| Authority confinement | `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, `Gpu` are capability values; safe code has no ambient authority over them | Libraries/OS policy | Libraries/OS policy |
| Contracts and property tests | `requires`, `ensures`, `invariant`, structured `ceru verify`, and a bounded contract prover in the language workflow | External test/property crates | External frameworks |
| Agent-facing compiler protocol | Stable diagnostic codes, structured fixes, context packets, impact analysis, valid-next queries, JSON reports, and checkpoints | Compiler/LSP-specific interfaces | Toolchain-specific interfaces |
| Proof-carrying change protocol | `ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest`: edits bound to exact bytes, an authority-delta gate from the checker's own capability map, obligation integrity, and independently recheckable attestations | No compiler guarantee; external tooling can approximate some of it | No compiler guarantee |
| Foreign interoperability | C ABI first; dynamic C ABI libraries and C/C++ foreign blocks through retained backends; process interop; Rust/assembly islands are specified but not executable | Strong C ABI; C++ via bindings | Native |
| Build determinism | Specified and tested by the reference implementations | Requires deliberate setup | Requires deliberate setup |
| Maturity | v0.1 partial self-hosted compiler, declared subset, pre-production | Mature ecosystem | Mature ecosystem |

The practical differentiator is the combination: **C-like code and C ABI reachability, memory safety without lifetime annotations, capability-confined authority, executable contracts, and a machine-readable compiler protocol in one language.** The reference implementations exercise that combination with a pure Cerulean source standard library, JSON/HTTP/networking, process interop, C/C++ foreign modules, and the pure Cerulean applications under [`examples/`](examples/).

Performance is measured, not assumed, and the current answer is deliberately uncomfortable. The checked-in cross-language records are:

- **Self-hosted C backend (2026-12-04):** roughly **28–34× slower** than C, C++, Rust, and Go on the geometric mean, and about 1.16× faster than Python; Python wins all ten Benchmarks Game kernels. This measures a dynamic-value bootstrap backend, not the runtime target.
- **Optimized self-hosted LLVM backend (2026-12-07):** **1.37× slower** than the per-workload best of C/C++/Rust (1.15× C, 1.19× C++, 1.25× Rust), and faster than Python, R, PHP, Java, C#, and JavaScript on the geometric mean. This is a performance record, not a runtime-dominance claim.
- **Reference LLVM pipeline (legacy cross-language suite):** **0.942×** the best C/Rust median with a [0.795, 1.073] interval, below the 1.10 target; this remains the `spec/13-evaluation.md` §13.10.3 runtime-target experiment.

The current default x86-64 Linux backend is the C-free machine backend; the comparative reports above predate that default and no checked-in comparative report yet measures it. Raw data and provenance are in [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) and [`benchmark/`](benchmark/README.md). If a workload requires native C/Rust throughput, the current frontends are a poor fit; the paths are the LLVM backend (`--backend llvm`, requiring `llc`/`opt`), foreign islands, or another language until the backend gap closes.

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

Cerulean is not yet a drop-in production replacement. Both reference
implementations declare their supported subset and do not claim full
conformance; the ecosystem is young; some spec features (including Level 7
media decoding of full codec payloads, full alias/lifetime inference, and
complete least-authority capability-type flow) remain partial. Those limits
are documented rather than hidden. The 2026-12 intrinsic/ABI/numeric rules in
[`spec/10-foreign-and-asm.md`](spec/10-foreign-and-asm.md) and
[`spec/appendix-d-abi-and-runtime.md`](spec/appendix-d-abi-and-runtime.md)
(`E0217`, `E0613`, and `E0810`) are enforced by the self-hosted compiler.

Good fits today:

- systems components that need a C ABI boundary plus a capability-scoped, contract-checked core;
- agent-assisted or audited codebases where stable diagnostics, structured fixes, impact analysis, and checkpoints materially reduce repair cost;
- native tools that combine filesystem/network/process access with explicit authority, such as the included JSON/HTTP and media examples;
- teams migrating incrementally from C/C++ through foreign blocks and process interop without rewriting the world;
- Linux desktop and headless applications that want pure Cerulean software rendering, screenshot output, and application logic.

Poor fits today:

- teams that need a mature package ecosystem, full conformance, or production support;
- workloads dominated by cold build time rather than runtime;
- projects that require the self-hosted backends to match optimized native C or Rust kernels.

## Start here

| Reader | Start with |
|---|---|
| Implementer | [`spec/README.md`](spec/README.md), then [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md) and [`bootstrap/README.md`](bootstrap/README.md) |
| Language designer / reviewer | [`spec/00-scope-and-claims.md`](spec/00-scope-and-claims.md), [`spec/01-evidence.md`](spec/01-evidence.md), [`spec/02-principles.md`](spec/02-principles.md) |
| Parser / tooling implementer | [`spec/grammar.ebnf`](spec/grammar.ebnf), [`spec/04-lexical-and-syntax.md`](spec/04-lexical-and-syntax.md), [`spec/diagnostics.schema.json`](spec/diagnostics.schema.json) |
| Runtime / FFI implementer | [`spec/06-ownership.md`](spec/06-ownership.md), [`spec/10-foreign-and-asm.md`](spec/10-foreign-and-asm.md), [`spec/appendix-d-abi-and-runtime.md`](spec/appendix-d-abi-and-runtime.md) |
| Agent-integration implementer | [`spec/11-agent-interface.md`](spec/11-agent-interface.md), [`spec/18-agent-trust.md`](spec/18-agent-trust.md), [`spec/diagnostics/catalog.md`](spec/diagnostics/catalog.md) |
| Evaluator | [`spec/13-evaluation.md`](spec/13-evaluation.md), [`benchmark/README.md`](benchmark/README.md) |

## Repository layout

```text
.
├── README.md
├── AGENTS.md
├── spec/                         normative specification, grammar, schemas, catalog, fixtures
│   ├── 00-…18-*.md               chapters (18 = agent trust protocol)
│   ├── appendices A–D            grammar, diagnostics, references, ABI/runtime profiles
│   ├── grammar.ebnf              normative grammar
│   ├── diagnostics.schema.json   normative diagnostics schema
│   ├── verify.schema.json        normative verify/run/test schema
│   ├── identity/slice/patch/attest.schema.json
│   ├── diagnostics/catalog.md    stable diagnostic codes
│   └── fixtures/                 schema and diagnostic fixtures
├── docs/
│   ├── IMPLEMENTATION.md         informative compiler/toolchain plan
│   └── BENCHMARKS.md             readable benchmark summary and provenance
├── examples/                     illustrative pure-Cerulean programs and apps
│   ├── gui_studio/               software-rendered dashboard and PNG export
│   ├── vlc_cerulean/             software media cockpit and PNG screenshots
│   └── qwen4_infer/              GGUF/Qwen4 inference engine with optional CUDA path
├── stdlib/src/std/               pure-Cerulean source standard library (`std.*`)
├── bootstrap/                    self-hosted compiler written in Cerulean
│   ├── src/                      lexer, parser, checker, formatters, machine/LLVM/C emitters, driver
│   ├── tests/                    positive corpus and negative checker fixtures
│   ├── build/ceru-self           checked-in self-hosted stage-0 seed
│   ├── bootstrap.sh              stage 0 → stage 1 → stage 2 → stage 3 C-free ELF fixpoint
│   ├── DEVIATIONS.md             fixed legacy-only capabilities
│   ├── REPLACEMENT.md            replacement matrix and evidence
│   └── fixpoint.md               recorded fixpoint measurements
├── legacy/                       retained first-generation Python compiler and tests
│   ├── ceru                      `python3 legacy/ceru` entry point
│   └── compiler/                 parser/checker/interpreter/backends/tests
├── runtime/                      checked-in C runtime, LLVM handle shim, freestanding runtime
├── benchmark/
│   ├── native/                   Cerulean-only comprehensive suite and results
│   ├── comparative/              major-language comparison suite and results
│   ├── compiler/                 self-hosted compiler benchmarks and results
│   ├── kernels/                  legacy C/C++/Rust/Cerulean microbenchmark sources and results
│   └── run_benchmarks.py         legacy reference-LLVM runtime runner
├── tests/                        self-hosted acceptance, parity, spec-fixture and C-free gates
├── ceru                          launcher: executes build/selfhost/ceru-self
├── ceru-self                     self-hosted compiler entry point
└── build/                        generated artifacts (not versioned)
```

## Core design decisions

- **C-like surface.** Braces, semicolons, mandatory parentheses for conditions, `fn`/`let`/`var`, `struct`/`enum`/`interface`, no significant whitespace.
- **Optional type annotations, mandatory checking.** Local binding types may be inferred. Function signatures, fields, interfaces, constants, and foreign declarations are explicit. There is no `any`.
- **Ownership without lifetimes.** Parameters are shared borrows by default; `inout` is exclusive; `take` moves. Borrows are second-class and cannot escape. No lifetime annotations and no returned borrows.
- **Authority is a value.** Filesystem, mapping, network, process, environment, clock, randomness, spawn, arguments, stdin, and accelerator/device resources are capability values. Safe code has no ambient authority over them; stdout/stderr, allocation, and panic are documented exceptions.
- **Contracts and one gate.** `requires`/`ensures`/`invariant`, property tests, contract proving, and `ceru verify` are part of the language workflow.
- **C ABI first FFI.** C ABI foreign modules and C/C++ code blocks are executable through the retained backends; C++/Rust through C ABI shims; Rust/assembly execution and inline asm remain specified but unimplemented; native foreign code is an explicit trust boundary.
- **Agent protocol.** Stable diagnostic codes, structured fixes, context packets, impact analysis, valid-next queries, proof-carrying identity/slice/patch/attest, and verified checkpoints.
- **No macros, preprocessor, build scripts, re-exports, import aliases, exceptions, null, truthiness, implicit conversions, or ASI.**

## Quick start

On x86_64 Linux, the self-hosted compiler's default build path is the C-free
machine backend: static ELF executables with a Cerulean-owned `_start`, an mmap
arena, and raw Linux syscalls; no C runtime, libc, assembler, or linker
participates. `bootstrap/bootstrap.sh` builds a byte-identical three-stage ELF
fixpoint from the checked-in self-hosted seed (falling back to Python only if
no seed is present) and installs `build/selfhost/ceru-self` for `./ceru`.

```bash
bootstrap/bootstrap.sh
./ceru check examples
./ceru fmt --check examples
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru
./ceru verify examples
./ceru build examples/hello.ceru --out build/hello
./ceru build examples/hello.ceru --emit llvm --out build/hello.ll
./ceru build examples/gui_studio --out build/gui_studio
./build/gui_studio --self-test
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
./build/vlc_cerulean --self-test --fixtures tests/fixtures/media --screenshot /tmp/vlc.png
./ceru build examples/qwen4_infer --out build/qwen4_infer
./ceru prove examples/proofs.ceru --json
python3 -m unittest discover -s tests -v
python3 tests/parity/run_parity.py
python3 benchmark/native/run_native_benchmarks.py --validate-only
```

The textual LLVM IR backend (`--backend llvm`/`--emit llvm`) and portable C
backend (`--backend c`) are available when `llc`/`opt` or a host C/C++ toolchain
and `runtime/` are present; they link the checked-in freestanding runtime, and
`--link-c` opts into the host C runtime and foreign C/C++ modules. The
`examples/` programs use the default machine backend; `examples/qwen4_infer`
contains an optional runtime CUDA-driver foreign block and machine `Raw`
intrinsics, so it is an application prototype rather than safe-profile
conformance evidence.

The formerly legacy-only capabilities (WASM, manifest/lockfile/vendor/package
commands, and the extra agent JSON-RPC methods) are implemented by the
self-hosted compiler as well; the retained compiler remains available as the
differential reference and interpreter:

```bash
python3 legacy/ceru check examples/hello.ceru
python3 legacy/ceru lock tests/fixtures/manifest/app
python3 legacy/ceru build examples/hello.ceru --backend wasm --out build/hello.wasm
python3 -m unittest discover -s legacy/compiler/tests -v
```

## Status and versioning

- Specification version: **0.1.0**.
- The product compiler is self-hosted (`bootstrap/`, profile B0, 23 modules and
  1,381 functions in its own build graph). It supports a declared subset, not
  full Levels 0–7 conformance; see [`bootstrap/README.md`](bootstrap/README.md)
  and [`bootstrap/DEVIATIONS.md`](bootstrap/DEVIATIONS.md).
- The retained Python compiler under [`legacy/`](legacy/README.md) is the
  first-generation implementation, optional stage-0 seed, and differential
  parity oracle. It owns the fixed deviations and the AST interpreter.
- On x86_64 Linux, `bootstrap/bootstrap.sh` produces a byte-identical C-free
  static x86-64 ELF fixpoint: `stage1 == stage2 == stage3` (4,549,344 bytes,
  SHA-256 `ddff4c0e…`), with no C source, C runtime, libc, assembler, or
  linker involved. See [`bootstrap/fixpoint.md`](bootstrap/fixpoint.md).
- The source standard library under `stdlib/src/std/` is pure Cerulean with no
  foreign bindings or external runtime dependencies. It covers core utilities,
  math, text, collections, sorting, encoding, paths, IO/FS, time, randomness,
  environment/args, processes, networking/HTTP, JSON, logging, testing, interop,
  a pure software media model, and a pure software GUI canvas/PNG writer.
- The checked-in applications under `examples/` are `gui_studio/` (software
  dashboard), `vlc_cerulean/` (software media cockpit with WAV/OGG/MP4 header
  checks and PNG screenshots), and `qwen4_infer/` (GGUF/Qwen4 inference engine
  with optional CUDA-driver acceleration and CPU fallback).
- Replacement deviations are fixed (count 0 in
  [`bootstrap/DEVIATIONS.md`](bootstrap/DEVIATIONS.md)): WASM emission,
  manifest/lockfile/vendor/package commands, and the full agent JSON-RPC query
  surface are self-hosted. Rust/assembly foreign execution, inline asm
  execution under C/Rust/Asm backends, `static mut`, and synchronous
  `async`/`await` lowering are supported; B0 still has partial alias/lifetime
  inference and partial least-authority capability-type flow. The prover
  handles straight-line linear arithmetic and returns `unknown` outside it.
- The normative runtime/ABI/intrinsic/numeric rules in spec chapter 10 and
  Appendix D (`E0217`, `E0613`, `E0810`, intrinsic registry, ambient `Raw.*`
  removal, `f32`/NaN semantics, opt-in fast-math) are enforced by the
  self-hosted compiler.
- Benchmark reports and their exact compiler/backend provenance are indexed in
  [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md). Reports are informative evidence,
  not dominance claims; never substitute the bootstrap profiles for the
  §13.10.3 reference LLVM target.
- Normative text is under `spec/`; external references and rationale are
  informative unless explicitly marked normative.
- Diagnostic codes, the diagnostics schema, and the grammar are versioned
  artifacts. A change that alters their meaning requires a spec-version bump
  and a conformance update.

## Contributing

Every normative change must:

1. state the problem and the decision;
2. update the relevant spec chapter;
3. update `spec/grammar.ebnf`, `spec/diagnostics.schema.json`, and `spec/diagnostics/catalog.md` if the surface changes;
4. add or update a conformance fixture and an example;
5. preserve the principles in [`spec/02-principles.md`](spec/02-principles.md) or explicitly argue for an exception.

Do not add a second way to express a construct without a measured reason. The default answer to “we could also support…” is no.
