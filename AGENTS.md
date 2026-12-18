# Repository Guidelines

Cerulean is the v0.1 specification of an agent-first systems programming language plus a self-hosted compiler under `bootstrap/` and the retained first-generation Python implementation under `legacy/compiler/`. The product of the specification is normative design text plus machine-readable contracts; the reference implementations are non-normative and declare their supported subsets. Read `README.md`, `bootstrap/README.md`, `legacy/compiler/README.md`, `spec/README.md`, and `docs/ai/README.md` before editing. `docs/IMPLEMENTATION.md` is an informative build plan.

## Project Overview

Cerulean targets a C-like surface with sound static typing, optional local annotations, place-based ownership without lifetime syntax, capability-secured authority, contract checking, C-ABI-first FFI, deterministic builds, and a stable machine-readable protocol for coding agents.

The repository exists to make that design implementable and falsifiable:

- `spec/` is normative; an implementation that disagrees with it is non-conforming.
- `docs/IMPLEMENTATION.md` and benchmark reports are informative; the spec wins on conflict.
- `.ceru` files under `examples/` are illustrative, not conformance fixtures.

The two project claims are mechanical guarantees (`spec/12-formal-core.md`) and an empirical dominance contract (`spec/13-evaluation.md`). If the latter fails, the design is wrong, not the benchmark.

## Architecture & Data Flow

Current artifact dependency flow:

```text
README.md
└── spec/README.md                  index, normative terminology, change process
    ├── 00–18 chapters              normative semantics and rationale
    ├── grammar.ebnf                normative syntax
    ├── diagnostics.schema.json     normative ceru check --json contract
    ├── verify.schema.json          normative ceru verify/run/test --json contract
    ├── identity/slice/patch/attest.schema.json
    ├── diagnostics/catalog.md      stable codes, severity, fix rules
    ├── fixtures/                   schema/golden examples
    └── CONFORMANCE.md              levels 0–7 and Level 8 self-hosting profile
```

Diagnostics flow: compiler phase → catalogued code → structured `Diagnostic` → JSON validated against `spec/diagnostics.schema.json` → sorted deterministic output. `ceru verify` aggregates fmt/parse/types/ownership/caps/contracts/tests/policy into one `cerulean.verify.v1` report.

Product compiler pipeline (`bootstrap/src/`): lexer → AST/parser → full-layout canonical formatter → module loader (`std.*` resolved under `stdlib/src/`) → conservative checkers (names, types, ownership, capability policy, attributes, contracts, interface compatibility) → code generation. On x86-64 Linux, `build`/`run` try the direct C-free machine backend first, emitting static ELF executables with raw syscalls, an mmap arena, and a raw ELF loader for C ABI libraries; unsupported programs fall back to the self-hosted textual LLVM IR backend (`opt`/`llc` + host toolchain over `runtime/`) or portable C backend (`--backend c`). For foreign forms outside the machine subset, the default build falls back to C with `--link-c`, which selects the host C runtime. `build` also emits the self-hosted WASM core subset (`--backend wasm`; execution requires Node.js); inline asm is full on C, limited on machine (`rdtsc`/`nop`/`pause` without `inout`), and rejected by LLVM (`E0809`); `@fastmath` is recorded across backends and applied by the machine backend. The compiler also implements `fmt`, `verify`, `test`, `prove`, the trust tooling (`identity`, `slice`, `patch`, `attest`), manifest/lockfile/vendor/package commands (`lock`, `update`, `add`, `remove`, `vendor`), `intrinsics`, `doc`, `checkpoint`/`restore`, and the full JSON-RPC `agent` method set (`check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, `restore`). The source standard library under `stdlib/src/std/` has 27 pure-Cerulean modules; its only foreign declarations are registry-backed `foreign "intrinsic"` blocks in `std.raw` and `std.platform` behind unsafe wrappers, with no C/C++/Rust/asm code or linker libraries. The retained Python compiler (`legacy/compiler/ceru/`) supplies the typed-AST interpreter, optional stage-0 seed, and differential parity oracle; it has 10 agent methods (no `checkpoint`/`restore`), does not enforce the newest intrinsic/ABI/numeric rules, lacks `Drop` execution and full field-granular move tracking, does not execute Rust/asm foreign modules, and checks but does not execute inline asm.

Resolved self-hosted replacement deviations are recorded in `bootstrap/DEVIATIONS.md` (count 0). The 2026-12 normative intrinsic/ABI/numeric rules in `spec/10-foreign-and-asm.md` and `spec/appendix-d-abi-and-runtime.md` (`E0217`, `E0613`, `E0810`, declared intrinsic registry, ambient `Raw.*` rejection, path-like `link` rejection) are enforced by B0; remaining gaps are partial alias/lifetime inference, partial least-authority analysis for indirect/dynamic dispatch, and the raw-loader/sandbox limits in `bootstrap/README.md`.

## Key Directories

| Path | Purpose |
|---|---|
| `spec/` | Normative specification: chapters, grammar, schemas, catalog, conformance. |
| `spec/diagnostics/` | Stable diagnostic code catalog and ranges. |
| `spec/fixtures/` | Deterministic fixtures for normative JSON schemas. |
| `docs/` | Informative design/implementation notes, canonical benchmark index, and `docs/ai/` agent documentation (cheat sheet, language/ownership/capabilities/contracts guides, cookbook, generated stdlib API, MCP guide). |
| `mcp/` | Zero-dependency Python stdlib MCP stdio server (`server.py`) and stdlib API extractor (`stdlib_docs.py`) exposing docs, examples, diagnostics, and compiler tools to AI agents. |
| `examples/` | Illustrative `.ceru` programs, kept canonical; not conformance fixtures. Includes `gui_studio/`, `vlc_cerulean/` (header/state self-tests, no codec decode), and `qwen4_infer/` (`std.raw` wrappers plus optional `foreign "c" cuda` block; no manifest). |
| `stdlib/` | Cerulean source standard library (`stdlib/src/std/`, 27 modules), loaded for `std.*` imports; only foreign declarations are registry-backed `foreign "intrinsic"` blocks in `std.raw` and `std.platform` behind unsafe wrappers. |
| `bootstrap/` | Self-hosted compiler written in Cerulean, fixpoint/install script, positive corpus, negative checker fixtures, resolved deviations (count 0) and replacement matrix. |
| `legacy/` | Retained first-generation Python compiler, typed-AST interpreter and parity oracle, its CLI entry point, and historical test suite. |
| `runtime/` | Checked-in C runtime, LLVM handle shim, and freestanding runtime. |
| `benchmark/` | Native, comparative, compiler, and legacy reference-LLVM benchmark suites, runners, schemas, and results. |
| `tests/` | Self-hosted acceptance tests, differential parity gate, spec-fixture checks, four C-free gates, MCP protocol/tool tests (`test_mcp_server.py`), and documentation-program compilation/API-drift tests (`test_agent_docs.py`). |
| `.idea/` | Local IDE state, gitignored. Do not edit or commit. |

## Development Commands

`bootstrap/bootstrap.sh` builds the three-stage C-free machine ELF fixpoint from the checked-in seed and installs the self-hosted compiler at `build/selfhost/ceru-self`; `./ceru` requires it. The only Python fallback in bootstrap is when no self-hosted seed exists.

```bash
bootstrap/bootstrap.sh
./ceru check examples
./ceru fmt --check examples
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru
./ceru verify examples
./ceru build examples/hello.ceru --out build/hello
./ceru build examples/hello.ceru --emit llvm --out build/hello.ll
./ceru build examples/hello.ceru --backend wasm --out build/hello.wasm
./ceru lock tests/fixtures/manifest/app
./ceru intrinsics --json
./ceru build examples/gui_studio --out build/gui-studio
./build/gui-studio --self-test
./ceru build examples/qwen4_infer --out build/qwen4_infer
python3 -m unittest discover -s tests -v
python3 -m unittest tests.test_mcp_server tests.test_agent_docs -v
python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md
python3 tests/parity/run_parity.py

# Retained legacy compiler (typed-AST interpreter and parity reference)
python3 legacy/ceru run examples/hello.ceru
python3 legacy/ceru check examples/hello.ceru
python3 -m unittest discover -s legacy/compiler/tests -v
```

The default machine backend emits static x86-64 Linux ELFs with no C runtime
or libc and needs no toolchain beyond the compiler; C ABI dynamic loading uses
its raw ELF loader (no symbol versioning, glibc init skipped, hash-only soname
dedup; SysV stack args beyond six are supported). The retained LLVM path
(`--backend llvm`/`--emit llvm`) uses `opt`, `llc`, and a host C compiler; the
portable C path (`--backend c`) uses a host C/C++ compiler and the checked-in
`runtime/`; Rust/assembly foreign modules require host toolchains
(`rustc`/`cc`/`as`). WASM execution (`run --backend wasm`) requires Node.js.
The retained Python compiler requires Python 3.10+ and uses a host C compiler
for native builds; it does not execute Rust/assembly foreign modules.

Do not add or invoke `npm`, `bun`, `cargo`, or `make` unless a future implementation task requires them. LLVM and host C/C++ toolchain invocations are part of native builds.

Useful specification checks:

```bash
git diff --check
python3 -m json.tool spec/diagnostics.schema.json >/dev/null
python3 -m json.tool spec/verify.schema.json >/dev/null
python3 -m unittest tests.test_spec_fixtures -v
```

`jsonschema` is available for ad-hoc validation but is not a pinned project dependency. `spec/verify.schema.json` references the diagnostics schema by absolute `https://cerulean.dev/...` URI; offline validation may need a preloaded schema registry (`spec/fixtures/README.md`).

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
- Capabilities are values (`Caps`, `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, `Gpu`); safe code has no ambient authority over them except documented stdout/stderr, allocation, and panic.
- Canonical form is `ceru fmt` output; formatting is deterministic and idempotent.
- AI-agent docs under `docs/ai/` document the actual B0 compiler behavior; complete `cerulean` code blocks starting with a `module` declaration are compiled by `tests/test_agent_docs.py`. Regenerate `docs/ai/STDLIB_API.md` with `python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md` when public stdlib APIs change. The MCP server uses only the Python standard library and must keep stdout pure protocol JSON.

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
| `spec/10-foreign-and-asm.md` | Foreign modules, intrinsics, ABI/symbol rules, inline asm. |
| `spec/11-agent-interface.md` | CLI, diagnostics JSON, fixes, context, impact, checkpoints, JSON-RPC. |
| `spec/12-formal-core.md` | Judgments, theorems, proof strategy, non-guarantees. |
| `spec/13-evaluation.md` | CADS dominance contract, baselines, ablations, kill criteria. |
| `spec/17-self-hosting.md` | Self-hosting bootstrap profile, fixpoint requirements, declared deviations, falsification. |
| `spec/18-agent-trust.md` | Identity, slices, patches, attestations, trust diagnostics. |
| `spec/appendix-d-abi-and-runtime.md` | ABI/runtime profiles, symbols, dynamic libraries, foreign-thread lifecycle. |
| `bootstrap/README.md` | B0 subset, bootstrap commands, backend coverage, memory/output bounds, tests; links `fixpoint.md`. |
| `bootstrap/DEVIATIONS.md` | Resolved replacement deviations (count 0) and gap pointers. |
| `bootstrap/fixpoint.md` | Recorded self-hosted fixpoint measurements (current module/function counts, ELF sizes, SHA-256). |
 | `docs/BENCHMARKS.md` | Canonical benchmark index, provenance, and reproduction caveats. |
 | `docs/IMPLEMENTATION.md` | Informative compiler blueprint, milestones, risks. |
 | `docs/ai/README.md` | Entry point for AI-agent docs and `docs/ai/` reading order. |
 | `mcp/server.py` | Zero-dependency MCP stdio server (18 tools, resources, prompts) wrapping docs and compiler commands. |
 | `mcp/stdlib_docs.py` | Extracts exact public stdlib API from `stdlib/src/std/` for docs and MCP. |

## Runtime/Tooling Preferences

- The product compiler is the self-hosted implementation under `bootstrap/`; the first-generation Python compiler is retained under `legacy/`.
- No package manager, lockfile, CI, or formatter configuration is required or present.
- Documentation is UTF-8 Markdown; machine contracts are JSON Schema 2020-12; grammar is EBNF.
- Git branch is `main`. Commit messages are imperative and scoped (example: `Add initial Cerulean language specification`).
- Benchmark baselines use `rustc` directly (no Cargo) and the host C/C++ toolchains.

## Testing & QA

The product gate is `python3 -m unittest discover -s tests -v`: 12 tests in `tests/test_selfhost.py` (self-hosted acceptance, static C-free ELF checks, and the four C-free gates), 2 in `tests/test_spec_fixtures.py`, 11 in `tests/test_mcp_server.py` (MCP protocol, resources, prompts, and compiler tools), and 7 in `tests/test_agent_docs.py` (compiles every complete program embedded in `docs/ai/`, runs embedded test/property programs, validates links/no local paths, and checks `STDLIB_API.md` freshness), plus `python3 tests/parity/run_parity.py` (168-case differential parity against the legacy compiler). The parity corpus covers check 6, check_json 63, fmt_check 2, fmt_bytes 14, run 6, test 1, verify 6, cli 67, build 1, and patch_apply 2; it does not cover WASM, manifest/package commands, agent RPC, or execution of Rust/asm/inline asm. `tests/parity/run_parity.py` and `tests/test_selfhost.py` require the installed `build/selfhost/ceru-self`; run `bootstrap/bootstrap.sh` first. `bootstrap/tests/` holds 40 `err_*.ceru` negative fixtures and 10 `ok_*.ceru` positive programs.

The retained legacy suite runs with `python3 -m unittest discover -s legacy/compiler/tests -v` (23 test modules; bootstrap tests can be skipped with `CERULEAN_SKIP_BOOTSTRAP=1`). It covers the legacy lexer/parser/formatter, checker, ownership, contracts/capabilities, interpreter, C/C++/WASM builds, ten-language process interop, manifest/lockfile resolution, contract proving, native parallel execution, benchmark report schemas, stdlib, media/GUI apps, and trust tooling. Its implementation limits include 10 agent methods (no `checkpoint`/`restore`), no `Drop` execution or full field-granular move tracking, no Rust/assembly foreign execution, inline asm checked but not executed, and no enforcement of the newest intrinsic/ABI/numeric rules. Some legacy GUI/host-library checks skip when their historical prerequisites are absent.

Specification QA also means keeping normative artifacts consistent:

- A change to syntax requires matching edits to `spec/grammar.ebnf`, the relevant chapter, and Appendix A.
- A change to diagnostics requires `spec/diagnostics/catalog.md`, `spec/diagnostics.schema.json` if the shape changes, a fixture, and a conformance test.
- A change to a normative type, ownership, capability, or contract rule requires an example update where applicable.
- Conformance is defined by `spec/CONFORMANCE.md` Levels 0–7 plus the Level 8 self-hosting profile. Never claim a level without publishing supported levels, deviations, toolchain versions, targets, and test results. Level 8 is a profile, not a cumulative language level; do not treat it as evidence for Levels 0–7.
- Future test-suite layout is fixed in `spec/CONFORMANCE.md`: `tests/conformance/{lexer,parser,formatter,names,types,ownership,contracts,capabilities,ffi,concurrency,build,agent}`, plus `tests/golden/{diagnostics,verify}` and `tests/fixtures/`.
- A test that only checks an exit code is insufficient for a language conformance claim; golden files and schema-validated diagnostics are required.
