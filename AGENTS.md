# Repository Guidelines

Cerulean is the v0.1 specification of an agent-first systems programming language plus a self-hosted compiler under `bootstrap/` and the retained first-generation Python implementation under `legacy/compiler/`. The product of the specification is normative design text plus machine-readable contracts; the reference implementation is non-normative and declares its supported subset. Read `README.md`, `legacy/compiler/README.md`, and `spec/README.md` before editing. `docs/IMPLEMENTATION.md` is an informative build plan.

## Project Overview

Cerulean targets a C-like surface with sound static typing, optional local annotations, place-based ownership without lifetime syntax, capability-secured authority, contract checking, C-ABI-first FFI, deterministic builds, and a stable machine-readable protocol for coding agents.

The repository exists to make that design implementable and falsifiable:

- `spec/` is normative; an implementation that disagrees with it is non-conforming.
- `docs/IMPLEMENTATION.md` is informative; the spec wins on conflict.
- `.ceru` files under `examples/` are illustrative, not conformance fixtures.

The two project claims are mechanical guarantees (`spec/12-formal-core.md`) and an empirical dominance contract (`spec/13-evaluation.md`). If the latter fails, the design is wrong, not the benchmark.

## Architecture & Data Flow

Current artifact dependency flow:

```text
README.md
└── spec/README.md                  index, normative terminology, change process
    ├── 00–16 chapters              normative semantics and rationale
    ├── grammar.ebnf                normative syntax
    ├── diagnostics.schema.json     normative ceru check --json contract
    ├── verify.schema.json          normative ceru verify/run/test --json contract
    ├── diagnostics/catalog.md      stable codes, severity, fix rules
    ├── fixtures/                   schema/golden examples
    └── CONFORMANCE.md              levels 0–7 and required test categories
```

Diagnostics flow: compiler phase → catalogued code → structured `Diagnostic` → JSON validated against `spec/diagnostics.schema.json` → sorted deterministic output. `ceru verify` aggregates fmt/parse/types/ownership/caps/contracts/tests/policy into one `cerulean.verify.v1` report.

Implement pipeline (`legacy/compiler/ceru/`): lexer → AST/parser → canonical formatter → module/name resolution → type checker → ownership checker → capability/policy checker → contracts/tests → typed AST interpreter (with C/C++ FFI) → textual LLVM IR code generation → `llc` object → native link through a checked-in C runtime. The portable C backend remains available with `--backend c`; the WASM backend emits a checked core subset. Manifests/lockfiles resolve local content-addressed dependencies. Native task scopes use pthread workers; contract proving covers a linear subset. A lossless CST and the full LSP remain future work. The source standard library is under `stdlib/src/std/` and is loaded on demand for `std.*` imports. The CLI and JSON-RPC `ceru agent` subset share one analysis driver; they are not separate engines.

## Key Directories

| Path | Purpose |
|---|---|
| `spec/` | Normative specification: chapters, grammar, schemas, catalog, conformance. |
| `spec/diagnostics/` | Stable diagnostic code catalog and ranges. |
| `spec/fixtures/` | Deterministic fixtures for normative JSON schemas. |
| `docs/` | Informative design/implementation notes. |
| `examples/` | Illustrative `.ceru` programs, kept canonical; not conformance fixtures. Includes the GTK4 `gui_studio/` app, the `vlc_cerulean/` media player, and process-interop drivers. |
| `stdlib/` | Source standard library (`stdlib/src/std/`), loaded for `std.*` imports; app logic is Cerulean except platform bindings. |
| `legacy/compiler/` | First-generation Python implementation and historical test suite. |
| `bootstrap/` | Self-hosted compiler written in Cerulean, fixpoint/install script, positive corpus, negative checker fixtures, and replacement matrix. |
| `benchmark/` | Standardized Cerulean/C/C++/Rust runtime kernels and self-hosted-compiler benchmarks, runners, schemas, and checked-in results. |
| `.idea/` | Local IDE state, gitignored. Do not edit or commit. |

## Development Commands

The Python reference implementation is run through `./ceru`; it has no build step and no third-party runtime dependencies.

```bash
./ceru check examples
./ceru fmt --check examples
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru
./ceru verify examples
./ceru build examples/hello.ceru --out build/hello
./ceru build examples/hello.ceru --emit llvm --out build/hello.ll
./ceru run examples/hello.ceru --native
./ceru build examples/gui_studio --out build/gui-studio
bootstrap/bootstrap.sh
python3 -m unittest discover -s legacy/compiler/tests -p 'test_bootstrap.py' -v
python3 -m unittest discover -s tests -v
python3 tests/parity/run_parity.py

python3 benchmark/run_benchmarks.py --quick
python3 benchmark/run_benchmarks.py --validate-only
python3 -m unittest discover -s legacy/compiler/tests -v
```

Native builds use LLVM (`llc`) plus a host C compiler and link the checked-in
runtime. The C backend remains available with `--backend c`. GTK4/Cairo
standard-library bindings are discovered through `pkg-config`.

Do not add or invoke `npm`, `bun`, `cargo`, or `make` unless a future implementation task requires them. LLVM and host C/C++ toolchain invocations are part of native builds.

Useful specification checks:

```bash
# Whitespace/conflict sanity
git diff --check

# JSON syntax
python3 -m json.tool spec/diagnostics.schema.json >/dev/null
python3 -m json.tool spec/verify.schema.json >/dev/null

# Validate fixtures (requires Python jsonschema; not pinned by this repo)
python3 - <<'PY'
import json, jsonschema
d = json.load(open("spec/diagnostics.schema.json"))
for f in ("spec/fixtures/e0305.json", "spec/fixtures/diagnostics-empty.json"):
    jsonschema.validate(json.load(open(f)), d)
    print("ok", f)
v = json.load(open("spec/verify.schema.json"))
jsonschema.validate(json.load(open("spec/fixtures/verify-minimal.json")), v)
print("ok verify-minimal")
PY
```

`spec/verify.schema.json` references the diagnostics schema by absolute `https://cerulean.dev/...` URI. Offline validation may need a preloaded schema registry; `spec/fixtures/README.md` documents this known gap.

The `ceru` commands in `spec/11-agent-interface.md` are partially runnable through `./ceru`; `legacy/compiler/README.md` lists the legacy implementation's subset and deviations. Commands absent from both tables are not implemented.

## Code Conventions & Common Patterns

### Specification writing

- Use RFC 2119 keywords exactly: **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, **MAY**.
- Mark normative statements as such. Keep rationale and external evidence informative unless explicitly labeled normative.
- State each rule once. Link to the owning chapter instead of duplicating it; do not copy normative rules into examples or implementation comments.
- Default to rejecting features that add hidden context, non-local inference, a second syntax for the same meaning, or unchecked escape hatches.
- Every normative change must include: problem statement, smallest decision, evidence, artifact updates, compatibility impact, and how the change could be falsified (`spec/README.md`). “It feels nicer” is not evidence.

### Machine-readable artifacts

- JSON Schemas use draft 2020-12 and `additionalProperties: false` on top-level objects. Do not add fields without a schema version/constant bump.
- Spans use UTF-8 byte offsets: `start` inclusive, `end` exclusive.
- Diagnostic codes are stable forever: deprecate, never reuse. New codes go in the correct range (`E0xxx` lex/parse … `R0xxx` runtime) and require a catalog entry, a schema-valid fixture, and a conformance test.
- Fixes are structured data: deterministic, non-overlapping edits with title, confidence, and `semantics_preserving`. `ceru fix --safe` applies only confident semantics-preserving fixes.
- Fixtures must be deterministic, contain no absolute local paths, and are reviewed as specification changes.

### Cerulean source style (`.ceru`)

- UTF-8 source; ASCII-only identifiers. Module paths are lowercase `snake_case`, derived from file paths under `src/`.
- Types `UpperCamelCase`; values `snake_case`; constants `SCREAMING_SNAKE_CASE`.
- Braces, semicolons, mandatory parentheses for conditions; no ASI, truthiness, null, exceptions, macros, or implicit conversions.
- Function/field/interface/foreign signatures are explicit; local binding types may be inferred. There is no `any`.
- Function parameters are shared borrows by default; `inout` is exclusive; `take` moves. Views from `&place` are second-class and cannot escape.
- Capabilities are values (`Caps`, `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`); safe code has no ambient authority over them except documented stdout/stderr, allocation, and panic.
- Canonical form is `ceru fmt` output; formatting is deterministic and idempotent.

## Important Files

| File | Role |
|---|---|
| `README.md` | Project pitch, status, core decisions, contribution checklist. |
| `spec/README.md` | Normative index, terminology, normative artifacts, versioning, change process. |
| `spec/CONFORMANCE.md` | Levels 0–7 plus the Level 8 self-hosting profile, required artifacts, determinism/performance rules, test-suite layout. |
| `spec/grammar.ebnf` | Normative grammar; hand-written recursive-descent/Pratt parser, not an LR(1) claim. |
| `spec/04-lexical-and-syntax.md` | Lexing, §4.6.1 statement/expression disambiguation, canonical formatting. |
| `spec/06-ownership.md` | Places, moves, borrows, `inout`/`take`, scoped views. |
| `spec/08-capabilities.md` | Capability types, attenuation, policy, sandboxing. |
| `spec/11-agent-interface.md` | CLI, diagnostics JSON, fixes, context, impact, checkpoints, JSON-RPC. |
| `spec/12-formal-core.md` | Judgments, theorems, proof strategy, non-guarantees. |
| `spec/13-evaluation.md` | CADS dominance contract, baselines, ablations, kill criteria. |
| `spec/17-self-hosting.md` | Self-hosting bootstrap profile, fixpoint requirements, declared deviations, falsification. |
| `bootstrap/README.md` | B0 subset, bootstrap commands, memory/output bounds, and fixpoint evidence. |
| `spec/diagnostics.schema.json` | `cerulean.diagnostics.v1` contract. |
| `spec/verify.schema.json` | `cerulean.verify.v1` contract. |
| `spec/diagnostics/catalog.md` | Codes, severity policy, fix rules, code-addition workflow. |
| `docs/IMPLEMENTATION.md` | Informative compiler blueprint, milestones, risks. |

## Runtime/Tooling Preferences

- The reference implementation requires Python 3.10+ and a C compiler (`cc`/`gcc`) for native builds; C++ foreign execution additionally needs `g++`.
- No package manager, lockfile, CI, or formatter configuration is required or present.
- Documentation is UTF-8 Markdown; machine contracts are JSON Schema 2020-12; grammar is EBNF.
- Python 3 with `jsonschema` is available for ad-hoc validation but is **not** a pinned project dependency.
- Git branch is `main`. Commit messages are imperative and scoped (example: `Add initial Cerulean language specification`).
- The product compiler is the self-hosted implementation under `bootstrap/`; the first-generation Python compiler is retained under `legacy/compiler/`.
- The benchmark suite uses `rustc` directly for the Rust baseline; no Cargo manifest or third-party benchmark dependency is required.

## Testing & QA

The compiler test suite runs with `python3 -m unittest discover -s legacy/compiler/tests -v` and covers the lexer, parser, formatter, checker, ownership, contracts/capabilities, interpreter, FFI, ten-language process interop, LLVM/C/WASM build and run, manifest/lockfile resolution, contract proving, native parallel execution, cross-language benchmark validation and report schema, standard-library behavior, VLC media playback/screenshot tests, GTK4 GUI build/self-test, CLI JSON, schemas, agent subset, and the self-hosted bootstrap fixpoint/checker corpus (skip with `CERULEAN_SKIP_BOOTSTRAP=1`). The retained suite is historical; the product gate is `python3 -m unittest discover -s tests -v` (self-hosted acceptance) plus `python3 tests/parity/run_parity.py` (differential parity against the legacy compiler). `./ceru verify examples` must stay green. GUI/stdlib tests skip when host libraries are unavailable, but the checked-in example must remain buildable on a GTK4 host.

Specification QA also means keeping normative artifacts consistent:

- A change to syntax requires matching edits to `spec/grammar.ebnf`, the relevant chapter, and Appendix A.
- A change to diagnostics requires `spec/diagnostics/catalog.md`, `spec/diagnostics.schema.json` if the shape changes, a fixture, and a conformance test.
- A change to a normative type, ownership, capability, or contract rule requires an example update where applicable.
- Conformance is defined by `spec/CONFORMANCE.md` Levels 0–7 plus the Level 8 self-hosting profile. Never claim a level without publishing supported levels, deviations, toolchain versions, targets, and test results. Level 8 is a profile, not a cumulative language level; do not treat it as evidence for Levels 0–7.
- Future test-suite layout is fixed in `spec/CONFORMANCE.md`: `tests/conformance/{lexer,parser,formatter,names,types,ownership,contracts,capabilities,ffi,concurrency,build,agent}`, plus `tests/golden/{diagnostics,verify}` and `tests/fixtures/`.
- A test that only checks an exit code is insufficient for a language conformance claim; golden files and schema-validated diagnostics are required.
