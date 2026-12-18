# 12 — Formal core and guarantees

## 12.1 Purpose

This chapter defines the formal core used to state and prove Cerulean’s safety properties. It is deliberately smaller than the full language:

- primitives, products, sums, functions, references/views, `Result`, `Option`, capabilities;
- ownership, moves, `inout`, `take`, drop;
- unsafe and foreign calls as explicit trust boundaries;
- no macros, no reflection, no dynamic field access, no exceptions.

The standard library and foreign toolchains are outside the proof core. They are modeled as trusted or uninterpreted interfaces with contracts.

## 12.2 Judgments

The core has four judgments:

\[
\Gamma \vdash e : T
\qquad
\Gamma \vdash p : T @ m
\qquad
\Gamma; K \vdash e : T
\qquad
\Gamma \vdash s : \Gamma'
\]

- \(\Gamma\) is the typing context, including local bindings and their ownership state.
- \(p\) is a place; \(m \in \{\text{own}, \text{shared}, \text{exclusive}, \text{moved}, \text{uninit}\}\).
- \(K\) is the capability context: the set of capability values in scope.
- The expression judgment is ownership-aware through the place judgment.
- A program is *safe* when it satisfies the definition in §12.4.

## 12.3 Representative rules

| Rule | Premise | Conclusion |
|---|---|---|
| Var | \(x : T \in \Gamma\), state not moved/uninit | \(\Gamma \vdash x : T\) |
| Move | \(\Gamma \vdash p : T @ \text{own}\), \(T\) not `Copy` | using \(p\) in a value position consumes it; \(p\) becomes `moved` |
| Copy | \(\Gamma \vdash p : T @ \text{own}\), \(T\) is `Copy` | using \(p\) copies it; \(p\) remains `own` |
| Borrow | \(\Gamma \vdash p : T @ \text{own}\) | \(\Gamma \vdash \&p : \text{view } T\); the view cannot escape |
| Call-borrow | parameter is `x: T` | argument place is shared-borrowed for the call |
| Call-inout | parameter is `x: inout T` | argument place must be mutable and exclusively borrowed for the call |
| Call-take | parameter is `x: take T` | argument place is moved into the callee |
| Capability | \(c : C \in K\), \(m\) is a method of \(C\) | \(\Gamma; K \vdash c.m(\ldots) : T\) |
| Match | scrutinee is a place with mode \(m\) | bindings inherit \(m\); a shared place yields shared bindings; `take` consumes |
| Try | \(e : \text{Result}[T,E]\), function returns \(\text{Result}[U,E]\) | `try e` yields \(T\) or returns `Err(e)` |
| Unsafe | operation is in the unsafe set | allowed only inside `unsafe "reason"`; reason recorded; typing continues |
| Foreign | declaration is in a `foreign` block | call requires `unsafe`; ABI/runtime profile and types are checked |
| Intrinsic | declaration is registered in the target intrinsic registry | call requires `unsafe`; signature/effects/target availability are checked; no ambient intrinsic namespace |
| Drop | place is `own` and goes out of scope | drop runs exactly once; place becomes `dropped` |

The capability context is the key authority rule: no rule introduces `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, or `Gpu` from nothing. Those values come from `Caps` or from attenuation of an existing capability. File and memory-mapping authority is derived through `Fs`; dynamic native loading and device authority are reachable only through native foreign trust/unsafe boundaries and the corresponding capability.

## 12.4 Safe program

A program is safe if:

- it contains no `unsafe` block or `unsafe fn` call;
- it contains no foreign or intrinsic call and no inline asm;
- it contains no `static mut` access;
- it contains no raw-pointer dereference or address conversion;
- any `@unchecked` contract is audited and MUST record a reason; contracts do not affect memory safety, so `@unchecked` does not disable memory-safety checks;
- all capability values originate from `Caps` or attenuation, including `Gpu`;
- all `Drop` implementations are safe (no unsafe in `drop`).

Safe code may panic, abort, allocate, and print. Those are defined effects, not undefined behavior.

## 12.5 Theorems

### T1 — Parse determinism

The grammar plus the statement/expression disambiguation rules in §4.6.1 define at most one CST per source text. The lexer is deterministic; the explicitly delimited `code LANG ... end LANG` raw block is a deterministic exception to the Cerulean grammar that captures its contents verbatim. The reference parser is a hand-written recursive-descent/Pratt parser; LR(1) is not claimed. `ceru fmt` is idempotent and semantics-preserving with respect to the AST.

### T2 — Type soundness

For the safe core, well-typed programs satisfy progress and preservation. There is no `any`, no unchecked downcast, no null, and no implicit conversion. `unknown` must be narrowed before use. `as?` is checked; `as!` is unsafe.

### T3 — Ownership safety

Safe programs have no use-after-move, use-after-free, double-drop, dangling borrow, mutable aliasing, or data race. Every owned value is dropped exactly once. Views cannot escape their extent. Structured tasks cannot outlive borrowed state.

### T4 — Authority confinement

Safe programs cannot perform filesystem, file-mapping, network, process, environment, clock, randomness, spawn, argument, stdin, or accelerator/device operations without a corresponding capability value. There is no global capability constructor. Attenuation cannot widen authority. stdout/stderr, allocation, and panic are the documented exceptions. Dynamic native loading, raw `mmap`, raw syscalls, and driver initialization are reachable only through unsafe/foreign boundaries.

### T5 — FFI isolation

Safe code cannot call a foreign function, a compiler/runtime intrinsic, inline asm, or an unsafe function without an `unsafe` block. Foreign declarations use checked ABI types, declared ABI/runtime profiles, exact symbol versions, and the target intrinsic registry. The boundary is recorded in the audit manifest. Foreign code’s own memory safety is a trust assumption, not a theorem.

### T6 — Build determinism

Given the same source, lockfile, toolchain versions, target triple, runtime profile, ABI manifest, fast-math mode, profile, and policy, the build output and diagnostics are identical. No network, clock, randomness, locale, hostname, or absolute path influences the result. `ceru build --repro` verifies it. Host dynamic libraries, JIT compilers, and accelerators are runtime deployment inputs; reports name them and their version when available, and cross-backend comparisons use the tolerance declared in §13.11.1.

### T7 — Default numeric semantics

In the default profile, safe floating-point expressions obey the IEEE-754 binary32/binary64 rules of §5.9.2: no silent `f32` widening, round-to-nearest ties-to-even, preserved signed zero and subnormals, and no implicit contraction or reassociation. `@fastmath`/`--fast-math` explicitly relaxes these rules and is recorded in reports. NaN payload bits and cross-platform fast-math/accelerator results are outside the bit-identical theorem.

## 12.6 Proof strategy

1. **Core calculus.** Define places, ownership modes, views, capabilities, `Result`, `Option`, and `unsafe` in Lean or Coq.
2. **Progress and preservation.** Prove for the safe core, with panic/abort/divergence as explicit outcomes.
3. **Ownership invariants.** Prove that a place is never read while moved/uninit, never mutated while shared-borrowed, never moved while borrowed, and never dropped twice.
4. **View confinement.** Prove that a view’s extent is contained in the owner’s lifetime and cannot escape a function, struct, or escaping closure.
5. **Capability confinement.** Model \(K\) as a map from capability types to available handles. Prove that no safe primitive introduces a capability and that attenuation only shrinks scope.
6. **FFI isolation.** Model foreign/unsafe as an uninterpreted trust predicate. Prove that safe code cannot reach it without an `unsafe` node.
7. **Determinism.** Model the build as a pure function of the declared inputs; prove that the reference pipeline has no ambient reads.
8. **Mechanization.** Extract a reference interpreter and differential-test it against the compiler on generated programs.

The proof core should stay small. If a feature cannot be modeled without exploding the core, it belongs behind an explicit trust boundary or outside the safety theorem.

## 12.7 What is not proven

Cerulean does not prove:

- functional correctness of a program;
- termination or absence of infinite loops;
- absence of logic bugs;
- memory safety of native foreign code;
- semantic correctness of inline assembly;
- constant-time or side-channel resistance;
- freedom from resource exhaustion beyond `@no_alloc`;
- C++ ABI compatibility beyond the shim;
- bitwise identity of NaN payloads or of fast-math/accelerator results across platforms or drivers;
- that host dynamic libraries or JIT compilers remain available or version-identical across deployments;
- that an AI agent will write a correct program.

Those are engineering, testing, review, and evaluation problems, not type-system theorems.

## 12.8 Relationship to implementation

The compiler should be structured so the formal core maps to real phases:

| Formal concept | Conceptual component |
|---|---|
| Place / mode / view | Ownership checker tracking places, modes, borrows, and views |
| Type judgment | Bidirectional type checker and canonical type interning |
| Capability context | Capability checker and capability graph |
| Drop | Drop elaboration and per-place drop state |
| Unsafe/foreign | Typed IR and audit manifest recording unsafe blocks, foreign declarations, and asm blocks |
| Determinism | Content-addressed query keys with no ambient inputs |

A backend that erases these concepts must preserve their checks or be non-conforming.
