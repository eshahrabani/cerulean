# 14 — Comparison

## 14.1 Comparison table

| Language | Optional annotations | Sound checking | Memory safety | Lifetime annotations | Capabilities | Macros | C/C++/Rust/asm interop | Agent diagnostics |
|---|---|---|---|---|---|---|---|---|
| **Cerulean (target)** | Yes, local; explicit boundaries | Yes | Yes, no GC, no lifetime syntax | No | Yes, values + policy | No | C ABI; foreign islands; C++/Rust shims; asm | First-class JSON, fixes, context, impact |
| Rust | Local inference; explicit signatures | Yes | Yes, `unsafe` | Yes | No | Yes | C/C++ via bindgen/cxx; asm | Good human diagnostics; no agent protocol |
| TypeScript | Yes | No (`any`, assertions) | GC | No | No | No (decorators) | N/A | Good `tsc` diagnostics; emit-not-gated |
| C | No | No | No | Manual | No | Preprocessor | Native | Poor |
| C++ | No | No | No | Manual/RAII | No | Preprocessor, templates | Native | Poor |
| Go | Local inference | Mostly | GC | No | No | No | cgo | Good, simple |
| Python | Dynamic | No | GC | No | No | Metaprogramming | ctypes/C extensions | Runtime errors |
| Hylo | MVS, annotation-light | Yes | Yes, no GC | No | No | No | Limited | Closest prior art |

The table is about design goals, not a benchmark. Cerulean’s rows are design
targets; the reference implementations are partial and the CADS evaluation has
not run. Runtime performance is measured separately: the legacy cross-language
suite measures the reference LLVM pipeline, the Cerulean-only
[`native` suite](../benchmark/native/README.md) records self-hosted absolute
timings, and the [`comparative` benchmark](../benchmark/comparative/README.md)
measures the self-hosted backends against other languages. The checked-in
comparative records predate the default machine backend. None makes the design
table a performance claim.

## 14.2 Closest prior art

- **Rust** proves that ownership and borrowing can provide memory safety without GC. Cerulean keeps the ownership idea but removes lifetime annotations and returned borrows, trading zero-copy expressiveness for local reasoning.
- **Hylo/Val** demonstrates mutable value semantics and annotation-light ownership. Cerulean shares the “no lifetime variables” goal but adds capabilities, contracts, C ABI foreign islands, and an agent protocol.
- **TypeScript** demonstrates optional type annotations at scale. Cerulean keeps the lightweight local surface but makes checking mandatory and removes `any`.
- **Carbon** demonstrates the scale of C++ interop. Cerulean deliberately does not attempt full C++ ABI interop in v0.1; it uses C ABI shims.
- **Austral** demonstrates linear types and explicit capabilities. Cerulean uses ownership modes and capability values with a more familiar C-like surface.
- **Pony** demonstrates reference capabilities and data-race freedom. Cerulean uses ownership plus `Send`/`Sync` and structured tasks.
- **Koka/Eff** demonstrate effect typing. Cerulean chooses capabilities as values rather than a full effect row system, to keep inference and signatures simple.
- **Unison** demonstrates content-addressed code and deterministic builds. Cerulean uses content-addressed builds and semantic hashes, not content-addressed source.
- **Zig** demonstrates explicit allocators and inline assembly. Cerulean uses capabilities and `unsafe` instead of ambient allocator parameters for I/O, and models asm as an unsafe expression.
- **Mojo** demonstrates ownership and Python-like syntax for AI-era systems programming. Cerulean chooses a C-like surface and a capability/agent protocol rather than Python compatibility.

## 14.3 What is novel

No single feature is unprecedented. The novelty is the combination and the contract:

1. Optional annotations with mandatory, sound checking.
2. Ownership without lifetime annotations.
3. Authority as values with attenuation and policy.
4. C ABI foreign islands for C, C++, Rust, and asm in one language.
5. Compiler-generated context, impact, valid-next, and checkpoints as part of the language protocol.
6. A pre-registered dominance contract instead of a vague “AI-friendly” claim.
7. A proof-carrying change protocol: standalone-checked slices, an
   authority-delta gate, obligation integrity, and recheckable attestations, all
   derived from the checker's capability map and contract surface
   ([18-agent-trust.md](18-agent-trust.md)).

The combination must be justified by the evaluation. If individual features do not contribute, remove them.

### 14.3.1 Proof-carrying change protocol

This is a **design comparison, not a measured tooling survey**. Each cell states
whether the shipped language toolchain provides the property as a language
guarantee. “No” includes “possible with external tooling”, which is named where
it matters; “Yes” means the compiler itself refuses to produce the artifact
when the property fails.

| Language | Standalone-checked slice | Authority-delta gate | Obligation integrity | Recheckable attestation |
|---|---|---|---|---|
| Cerulean (target) | Yes | Yes | Yes | Yes |
| Rust | No | No | No | No (external tooling) |
| TypeScript | No | No | No | No (external tooling) |
| C / C++ | No | No | No | No (external tooling) |
| Go | No | No | No | No (external tooling) |
| Python | No | No | No | No (external tooling) |
| Hylo | No | No | No | No |

Column meanings:

- **Standalone-checked slice** — the tool emits a subset of the program plus a
  certificate that recompiling it standalone preserves the target's interface.
- **Authority-delta gate** — the tool computes the change in ambient authority
  or trust from the compiler's own effect analysis and rejects an undeclared
  increase.
- **Obligation integrity** — the tool detects a removed or weakened contract,
  public signature, public type, or test and requires an explicit declaration.
- **Recheckable attestation** — the tool emits one deterministic record over
  source, semantic artifact, authority, trust, contracts, tests, seeds, and
  toolchain that an independent party recomputes without trusting the agent.

The matrix is falsified by a language whose shipped toolchain does one of these
as a compiler guarantee. It is not evidence of runtime performance,
expressiveness, or ecosystem quality.

## 14.4 What Cerulean does not claim

- It does not claim to replace Rust for all systems programming.
- It does not claim full C++ compatibility.
- It does not claim to be the fastest language.
- It does not claim to make agents infallible.
- It does not claim universal superiority over all languages or tasks.
- It does not claim that a new syntax alone improves model reasoning.

The claim is narrower: on specified agent tasks and costs, the combination should reduce whole classes of failure and improve success per unit cost. The evaluation can prove it wrong.

## 14.5 Design tradeoffs

| Tradeoff | Cerulean choice | Cost | Benefit |
|---|---|---|---|
| No lifetimes | No returned borrows, no borrowed fields | Clones, indices, arenas, some `unsafe` | Simpler ownership, fewer repair loops, local reasoning |
| Mandatory signatures | More tokens at definitions | Slight verbosity | Explicit interfaces, reliable context, better error localization |
| Capabilities | More parameters for effectful code | Token/plumbing overhead | Least authority, testability, policy, sandboxing |
| No macros | Less compile-time code generation | Some boilerplate | Source means what it says; diagnostics point to real code |
| C ABI FFI | Shims for C++/Rust | Wrapper work | Stable, auditable boundary; no ABI magic |
| No exceptions | Explicit `Result` plumbing | Verbosity | Visible error paths; agents do not over-catch |
| One module per file | More files for large modules | File sprawl | Path-defined symbols, grep, impact analysis |
| Canonical format | No style freedom | Formatter gate | Stable diffs, fewer token variants |
| One verification gate | Less tool flexibility | Less customization | No “it runs but does not type-check” failure |

The tradeoffs are the design. A feature that removes one cost but adds a larger hidden cost fails the principles.

## 14.6 Why Cerulean if it is not fastest?

Because raw runtime is not the claim, and because the language is designed for a
different constraint set:

- safe ownership without lifetime annotations removes a class of agent repair
  loops and human review burden;
- capability values make authority explicit and attenuable, which is useful for
  audited tools, sandboxing, and policy denial;
- contracts and property tests are part of the compiler workflow rather than an
  external framework;
- the compiler protocol exposes stable diagnostics, fixes, context, impact, and
  checkpoints to agents;
- C ABI foreign islands keep an escape hatch for measured hot paths.

The current evidence does not show a native-performance win. The checked-in
comparative records show the self-hosted C backend (2026-12-04) **28–34x
slower** than the per-workload best of Rust, C++, C, and Go on the geometric
mean (baseline/Cerulean ratio **0.029–0.036**), and the optimized self-hosted
LLVM backend (2026-12-07) at **1.37x slower** than the per-workload best of
C/C++/Rust (Cerulean/baseline 1.15x C, 1.19x C++, 1.25x Rust). The current
default machine backend has no checked-in comparative report yet. Separately,
the legacy reference LLVM pipeline measured **0.942x** Cerulean/best in the
legacy cross-language suite (interval [0.795, 1.073]); that historical pipeline
is distinct from the self-hosted `--backend llvm`, which does not meet the
target. A workload that requires native throughput should use a foreign island
or another language, or the legacy reference-LLVM pipeline where available,
until the self-hosted backends close the gap.

The honest selection rule is therefore:

- choose Cerulean when its safety, authority, contract, C ABI, and agent
  properties reduce total cost enough to outweigh the current runtime gap;
- do not choose it for latency- or throughput-bound systems work today;
- treat the benchmark as a falsification tool, not as evidence that the
  language is fast.
