# Cerulean

Cerulean is an agent-first systems programming language: C-like on the surface, statically and soundly typed, memory-safe without lifetime annotations, capability-secured, contract-checked, and designed so that the compiler and its machine-readable protocol are the primary interface for AI coding agents.

This repository contains the **v0.1 specification**, the implementation blueprint, and a **reference implementation** under [`compiler/`](compiler/). The reference implementation includes the lexer, parser, canonical formatter, name/type/ownership/capability checkers, contract and property tests, a typed-AST interpreter, and C/C++ foreign-block execution. A native LLVM/C/WASM backend is not implemented yet; `ceru build` emits deterministic typed IR.

## The claim, precisely

Cerulean does not claim to be provably better for every AI agent and every task. That claim is not well-defined: agent performance depends on the model, harness, prompt, training data, task distribution, and budget.

Cerulean makes two narrower claims:

1. **Mechanical guarantees.** Safe Cerulean has a set of formal invariants: a deterministic grammar, sound optional type annotations, memory safety without lifetime syntax, capability-confined authority, FFI isolation, and deterministic builds. These are specified in [`spec/12-formal-core.md`](spec/12-formal-core.md).
2. **An empirical dominance contract.** On a pre-registered benchmark, Cerulean must meet explicit success/cost thresholds against strong baselines, including restricted Rust, TypeScript strict, Go, and Python. The protocol, metrics, ablations, and kill criteria are in [`spec/13-evaluation.md`](spec/13-evaluation.md).

If the dominance contract fails, the design is wrong, not the benchmark.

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
├── compiler/                         Python reference implementation and tests
├── ceru                              `ceru` command launcher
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
```

See [`compiler/README.md`](compiler/README.md) for the implemented subset,
known deviations, commands, and test instructions.

## Status and versioning

- Specification version: **0.1.0**.
- The reference implementation supports a declared subset of Levels 0–6; it does not claim full conformance. See [`compiler/README.md`](compiler/README.md#supported-subset-and-deviations).
- A native code-generation backend, full manifest/lockfile build system, and SMT contract prover are not implemented.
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
