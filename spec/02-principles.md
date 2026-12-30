# 02 — Principles

The principles are normative for feature admission. A feature that violates one of them requires an explicit, measured exception recorded in the roadmap or a design note.

## P1 — Predictable surface

There is one canonical way to express a construct.

- No user macros, preprocessor, or token pasting.
- No operator overloading or function overloading.
- No implicit numeric or string conversions.
- No exceptions, null, truthiness, `any`, `++`, `--`, ternary `?:`, or automatic semicolon insertion.
- No significant whitespace or indentation-sensitive blocks.
- No default arguments or varargs.
- Braces and semicolons are mandatory where the grammar says so.

Rationale: each alternative form is another branch in the model’s next-token distribution. It increases the chance of a plausible but invalid continuation, and it makes review harder because two identical behaviors look different.

## P2 — Explicit boundaries, inferred interiors

Public function signatures, fields, interfaces, constants, contracts, capabilities, and foreign declarations are explicit. Local binding types may be inferred.

- Function parameters and return types MUST be written.
- Struct/enum fields, interface methods, and foreign declarations MUST be typed.
- Local `let`/`var` types MAY be omitted when the initializer and uses determine the type.
- Closure parameter types MAY be omitted when an expected function type exists.
- There is no whole-program inference and no inference across function bodies.
- Generic call type arguments are inferred from arguments and the expected result; there is no turbofish.

Rationale: interfaces are what agents read and call. Hiding them behind inference saves tokens at the point of definition but costs far more at every call site and in every context packet. Local inference keeps the interior cheap without making the boundary ambiguous.

## P3 — Local reasoning

A function should be understandable from its signature, body, and imports.

- No lifetime annotations, no returned borrows, no borrowed struct fields.
- No ambient filesystem or file-mapping, network, process, environment, clock, randomness, spawn, argument, stdin, or accelerator/device authority; dynamic native loading is a declared trust boundary.
- No mutable globals; `static` is immutable, `static mut` is unsafe.
- No re-exports, barrel files, import aliases, or symbol imports.
- One file = one module; the module path is the file path.
- No macros or build scripts that generate hidden code.
- No implicit initialization order or top-level statements.

Rationale: agents work with partial context. A function that depends on hidden global state, distant lifetime constraints, or a barrel file cannot be safely edited from a local view.

## P4 — Machine-checkable safety

Safety properties must be enforced by a tool, not by review convention.

- Ownership, moves, borrows, and drops are checked.
- Exhaustive matching is required.
- Nullability is explicit through `Option`.
- Capability use is checked by data flow.
- Contracts are checked or statically proved; unchecked contracts are audited.
- `unsafe` and foreign calls are explicitly marked and audited.
- `ceru run` and `ceru test` refuse to execute ill-typed safe code.
- Every safety rule and language feature is formalized and machine-checked in Lean 4 (`spec/lean/`), with `lake build` passing and no `sorry`/`admit`/project-declared axioms; accepted safe programs carry a Lean-checked `AllProperties` certificate and claimed compiler/backend/runtime paths carry Lean refinement proofs (Chapter [`19-lean-verification.md`](19-lean-verification.md), Level 9).
- `ceru verify` refuses to report safe code as formally verified without a valid Lean proof certificate.

Rationale: human review does not scale to agent-generated volume, and agents are poor at catching subtle state and aliasing bugs without tooling. A checker is only as trustworthy as its correspondence to the language model; the Lean formalization makes that correspondence machine-checked from syntax through runtime behavior, while unsafe/native/foreign boundaries remain explicit trust assumptions.

## P5 — Authority is a value

External authority is not ambient. It is passed as unforgeable capability values.

- Filesystem and file-mapping, network, process, environment, clock, randomness, spawn, and accelerator/device authority are capabilities.
- `main` receives a `Caps` bundle; functions receive only the capabilities they need.
- Capabilities can be attenuated but not widened.
- Tests receive fakes, not the real world.
- Policy can deny capabilities and native foreign modules before execution.
- Native foreign code is outside static capability confinement and must be explicitly trusted or sandboxed.

Rationale: agent-generated code is untrusted code. The safest default is least authority, and the language should make least authority the path of least resistance.

## P6 — One command, one truth

There is a single verification gate.

- `ceru verify` runs formatting, parsing, type/ownership checking, capability checking, contracts, tests, and policy.
- `ceru run` and `ceru test` perform the same checks first.
- One exit code, one versioned JSON report.
- No separate linter, formatter, bundler, or test framework with conflicting configuration.
- Diagnostics are deterministic, ordered, stable, and machine-applicable.

Rationale: agents fail when different tools disagree or when a program runs despite failing type checks. One gate eliminates that failure class.

## P7 — Interop is a boundary, not a culture

Foreign code is compiled as a foreign island behind a C ABI and an explicit safety manifest.

- C is called through the platform C ABI.
- C++ is compiled as C++ but exposes `extern "C"` shims.
- Rust is compiled as Rust but exposes `extern "C"` shims.
- Assembly exposes C ABI symbols; inline asm is a local unsafe expression.
- No C++ exceptions or Rust panics cross the boundary.
- Native foreign code is a trust boundary; sandboxed WASM is the default for untrusted foreign code.
- Foreign declarations and compiler intrinsics are unsafe to call; safe wrappers are written in Cerulean with contracts and translate raw errors into `Result`.
- The target C ABI, symbol names and versions, runtime profile (`freestanding` or `host`), and optional dynamic-library requirements are explicit in the manifest and build certificate.

Rationale: “seamless” interop imports the other language’s complexity. Cerulean keeps its semantics intact and makes the boundary auditable.

## 2.1 Feature-admission test

A proposed feature must pass all of these:

1. **Failure mode.** What specific agent or implementation failure does it remove?
2. **No second way.** Does it add a second syntax or semantics for something already expressible? If yes, reject unless it replaces the old form.
3. **Local context.** Can the feature be understood from the function and its imports, without hidden global state or whole-program analysis?
4. **Checkability.** Can the compiler enforce its core rule, or is it a convention?
5. **Token cost.** Does it reduce the total tokens an agent must read and write for realistic tasks, not just the definition?
6. **Repair.** Does it produce a stable diagnostic and a machine-applicable fix when misused?
7. **Security.** Does it widen authority or trust boundaries? If yes, make the widening explicit and auditable.
8. **Evidence.** Is there a benchmark, formal argument, or usability study? If not, mark it experimental and put it behind an edition or feature flag.
9. **Removal.** Can an existing feature be deleted instead of adding a new one?

If a feature fails 1, 2, 3, 4, or 7, it is rejected.

## 2.2 The one-way rule

When two forms have the same meaning, one is removed. Examples:

- `if` is an expression; there is no ternary.
- `match` is the only multi-branch pattern form; there is no `switch` fallthrough.
- `for` is the only iteration statement; there is no C-style `for(;;)`.
- `fn` is the only function declaration; there is no `func`, `def`, or `function` alias.
- `Result` is the only recoverable-error form; there is no exception type.
- `Option` is the only absence form; there is no null.
- Modules are imported; symbols are not imported.
- `inout` and `take` are the only mutation/ownership modes; there is no `&mut`/`move` operator in safe code.

## 2.3 The boundary rule

Every place where unchecked behavior can enter must be a syntactic boundary:

- `unsafe "reason" { ... }`
- `foreign ... { ... }`
- `code LANG ... end LANG`
- `extern "C" fn`
- `asm(...)`
- `@unchecked("reason")` contracts
- `static mut`

A boundary must be visible in source, recorded in build metadata, and listed by `ceru audit`. No implicit boundary.

## 2.4 The local-reasoning budget

An agent should be able to answer these questions for a function without reading more than:

- the function body;
- its signature and contracts;
- its direct imports;
- the signatures of functions it calls;
- the types it names.

If answering requires the whole call graph, a macro expansion, a build script, or a lifetime constraint graph, the design is too implicit.

## 2.5 Human readability is a constraint, not the objective

Cerulean is designed to be readable by humans. C-like braces, explicit types at boundaries, named fields, and contracts all help review. But “humans find it pleasant” does not override agent correctness and cost. A feature that is pleasant but hides behavior is rejected.

## 2.6 Performance is a requirement, not an excuse

Safety checks must be optimizable:

- the optimizer may elide proven overflow, bounds, and contract checks;
- `@no_alloc` and `@no_panic` enable embedded and real-time use;
- `unsafe`/FFI provide an escape hatch for measured hot paths;
- the safe language must not impose a garbage collector by default;
- compile latency is part of the cost model, not an afterthought.

A safety feature that makes the language unusable for systems programming is not acceptable. A performance feature that silently weakens safety is also not acceptable. The escape hatch is explicit and audited.

Performance requirements are falsifiable. [`13-evaluation.md`](13-evaluation.md)
§13.10 and the benchmark READMEs define the reference and self-hosted
measurement protocols, and [`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md)
indexes the checked-in results with their compiler/backend provenance. Current
checked-in records show the self-hosted backends remain below the reference
runtime target, and the current default machine backend has no checked-in
cross-language report yet. That is a known implementation gap, not a satisfied
requirement or a reason to weaken the safety rules. Closing it is an
implementation obligation (typed/native code generation, fast paths, and
escape hatches for measured hot paths), and the result MUST be republished,
including negative results.
