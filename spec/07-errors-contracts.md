# 07 — Errors, contracts, and verification

## 7.1 Recoverable errors are values

Cerulean has no exceptions. Recoverable errors use `Result[T, E]`; absence uses `Option[T]`; bugs use `panic`.

```cerulean
enum ConfigError {
  Io(IoError),
  Parse(ParseError),
  InvalidPort { value: i64 },
}

fn load_config(fs: Fs, path: Text) -> Result[Config, ConfigError] {
  let text = try fs.read_text(path).map_err(ConfigError.Io);
  let raw = try parse_toml(text).map_err(ConfigError.Parse);
  return Ok(raw);
}
```

Rules:

- `try expr` is prefix, not postfix.
- `try` returns early with `Err(e)` and runs destructors for live locals.
- `try` requires the enclosing function to return `Result[_, E]` and the expression error type to match exactly, or be coercible to `dyn Error` at an entry boundary.
- If the error type differs, the compiler emits a fix that inserts `.map_err(...)`.
- `?` is not an operator; it is the optional-type suffix.
- `??` coalesces `Option`; `?.` short-circuits optional chains.
- `unwrap()` and `expect("...")` panic and are discouraged in library code; `@no_panic` rejects them.
- `panic("...")` is for violated invariants, not user input. It unwinds by default. Unwinding across an FFI boundary is rejected and converted to an abort or an error at the shim.
- `std.raw` and `std.platform` declare the low-level registry-backed `foreign "intrinsic"` boundary behind unsafe wrappers; there is no ambient `Raw.*`. Safe wrappers over these blocks, syscall/OS bindings (`std.sys`), or native foreign modules MUST translate raw intrinsic/syscall/errno/status values into a typed `Result[T, E]`. Exposing a bare sentinel status or raw negative error code from a safe API is an error.
- Process termination is not a safe library primitive. Programs terminate by returning from `main`, panicking, aborting, or calling an explicitly audited termination wrapper in `std.raw` (for example `std.raw.exit`); there is no ambient `Raw.exit`.
- There is no `catch` and no exception type.

## 7.2 Contracts

Contracts are part of the function signature and are visible in `ceru doc`, `ceru context`, and `ceru impact`.

```cerulean
fn withdraw(acct: inout Account, amount: u64) -> Result[(), BankError]
  requires amount > 0
  ensures result.is_ok() implies acct.balance == old(acct.balance) - amount
  ensures result.is_err() implies acct.balance == old(acct.balance)
{
  if (acct.balance < amount) {
    return Err(BankError.Overdraft { needed: amount - acct.balance });
  }
  acct.balance -= amount;
  return Ok(());
}

fn deposit(acct: inout Account, amount: u64) -> Result[(), BankError]
  requires amount > 0
  ensures acct.balance == old(acct.balance) + amount
{
  acct.balance += amount;
  return Ok(());
}
```

- `requires` is a caller obligation. `ensures` is a callee obligation.
- `old(expr)` refers to the entry state. `result` is the returned value.
- `implies` is a boolean contract operator.
- Contracts have no side effects.
- Contract expressions are pure, total, allocation-free, panic-free, and may call only `@pure` functions. A failed contract cannot cause a second failure.
- `invariant` on a struct is checked after construction and after every public method that can mutate the value.

```cerulean
struct Port {
  value: u16,
  invariant value > 0,
}
```

### 7.2.1 Checking modes

- Public contracts are runtime-checked at every call in all profiles by default.
- Private contracts are checked in debug/test. Release may elide them only when the optimizer proves them or the function is marked `@unchecked("reason")`.
- `@unchecked` is audited. It does not disable type checking or memory safety; it disables runtime contract checks only.
- A contract violation panics with a `ContractViolation` containing the function, clause, source span, and argument values. The test runner reports the minimized failing input.
- `ceru prove` checks the reference SMT subset: linear arithmetic over
  integer/real parameters and locals, comparisons, boolean connectives,
  `implies`, and straight-line function bodies with `old` and `result`.
  It returns `proved`, `counterexample`, or `unknown`; counterexamples are
  structured variable assignments. Constructs outside the subset, including
  branching, loops, arrays, structs, and nonlinear arithmetic, MUST return
  `unknown`, never a false proof. The command exits 0 when every clause is
  proved, 1 for a counterexample, and 2 for unknown clauses.
- Contracts are not a proof of functional correctness. They are checked obligations at specified boundaries.

## 7.3 Tests and properties

Tests are language declarations, not a separate framework with macros.

```cerulean
test "withdraw rejects overdraft" {
  var acct = Account { balance: 10 };
  assert(withdraw(inout acct, 20).is_err());
  assert(acct.balance == 10);
}

property "withdraw then deposit restores balance" forall (start: u64, amount: u64) {
  assume start >= amount && amount > 0;
  var acct = Account { balance: start };
  let before = acct.balance;
  assert(withdraw(inout acct, amount).is_ok());
  assert(deposit(inout acct, amount).is_ok());
  assert(acct.balance == before);
}
```

Rules:

- The test runner derives generators for primitives, structs, enums, lists, maps, options, and tuples. Custom generators implement `Gen[T]`.
- `assume` constraints generated inputs; it is not a runtime assertion.
- Property tests shrink failing inputs and print a minimal counterexample plus the seed.
- Tests are deterministic by default. Time, randomness, filesystem/memory mapping, network, processes, environment, arguments, stdin, and accelerator/device access are capabilities; tests receive fakes such as `FakeFs`, `FakeGpu`, `FakeClock`, `FakeRng`, `FakeArgs`, and `FakeStdin`.
- There is no ambient I/O in tests.
- There is no mocking framework. A fake is a real implementation of a capability interface with explicit behavior. Agents are good at writing fakes; mocks encode call assumptions and age badly.
- Target CLI surface (not implemented by the current self-hosted B0 reference compiler; see [`../bootstrap/README.md`](../bootstrap/README.md)): `ceru test --coverage` reports line and branch coverage; `ceru test --mutate` runs mutation testing and reports surviving mutants; `ceru test --affected` runs only tests whose dependency closure is impacted by a change. When these commands are provided, they MUST preserve the deterministic, isolated test semantics in this section.
- Tests are isolated and may run in parallel. A test that needs a temporary directory receives a scoped `Fs` capability from the harness, not the real home directory.

## 7.4 Resource analyses

- `@no_alloc` verifies that a function and its transitive callees perform no heap allocation. `List.new`, `Text.clone`, `Map.insert`, and allocation-capable foreign calls are errors. Useful for embedded, interrupt, and real-time code.
- `@no_panic` verifies that a function cannot panic: no checked-arithmetic overflow, division by zero, out-of-bounds indexing, `unwrap`, `expect`, `panic`, `assert`, or panicking callees. Foreign calls are conservatively treated as possibly panicking unless marked.
- `@pure` implies no capabilities, no unsafe, no I/O, no mutable global state, no allocation, and no panic. Contract expressions may call only `@pure` functions.
- Violations report the full call path, not just the immediate call site.
- These are static analyses over the typed IR, not annotations that trust the programmer.

**Lean formalization.** Contract evaluation and enforcement (`requires_failure_yields_violation`, `checked_success_implies_ensures`, `checked_ensures_failure_violation`, `unchecked_skips_checks`, `unchecked_has_reason`), invariant checks (`checkInvariant_sound`), `@unchecked` auditing, pure evaluation, the `ceru prove` result interface (`solver_result_sound`), deterministic property runs, and shrinking are proved in `spec/lean/Cerulean/Contracts.lean`. The effect analyses (`@pure`, `@no_alloc`, `@no_panic`, call-graph bounds, ambient exceptions) are proved in `spec/lean/Cerulean/Effects.lean` (`traceEffects_subset`, `noAlloc_forbids_alloc`, `noPanic_forbids_panic`, `pure_field_false`, `pure_excludes_ambient`).

## 7.5 One verification result

`ceru verify` is the single gate:

```
ceru verify
  fmt          ...
  parse        ...
  types        ...
  ownership    ...
  caps         ...
  contracts    ...
  tests        ...
  policy       ...
```

It returns one exit code and one JSON document. `ceru run` and `ceru test` perform the same checks first; there is no way to execute ill-typed safe code. This avoids the TypeScript failure mode where the program runs even though the type checker fails.

`ceru verify --certificate out.json` writes the verification report with a `certificate` object conforming to [`verify.schema.json`](verify.schema.json):

- required `source_hash`, `artifact_hash`, `toolchain`, `target`, and `policy_ok`;
- optional `capabilities`, `unsafe`, and `foreign` inventories.

The report separately records contract check status and test results and seeds in its `checks` and `tests` fields. The build certificate emitted by `ceru build` additionally records the runtime and declared ABI profile, `manifest_hash`, `lockfile_hash`, resolved package list, intrinsic/asm/library and foreign symbol/SONAME inventory, and active fast-math mode (see [`09-modules-and-builds.md`](09-modules-and-builds.md) §9.4).

Agents can attach the certificate to a pull request; reviewers can verify it without rerunning every tool. For a Level 9/verified claim, the `certificate` also records the Lean proof digest of the program's `AllProperties` certificate, the Lean toolchain version, the formalization version, and the compiler/backend/runtime refinement proof identities; `ceru verify` fails when the proof is missing, stale, forged, or not Lean-checkable (Chapter [`19-lean-verification.md`](19-lean-verification.md)). The certificate is evidence about one tree/toolchain, not a proof of functional correctness.

## 7.6 Error and panic policy

| Situation | Mechanism |
|---|---|
| User input is invalid | `Result` with a typed error |
| Optional value is absent | `Option` |
| Invariant is violated | `panic` with a message |
| Allocation fails | Runtime abort or a profile-selected `Result` at explicit `try_alloc` boundaries |
| Arithmetic overflow | Panic in safe code; `checked_*`, `wrapping_*`, or `saturating_*` for explicit behavior |
| Index out of bounds | Panic; `get` returns `Option` |
| Foreign code fails | Error code from the shim, converted to a typed `Result` by the safe wrapper |
| Low-level OS/intrinsic operation fails | Typed `Result` from the safe library wrapper; raw errno/status values stay inside the unsafe layer |
| Foreign code unwinds | Converted to abort/error at the boundary; unwinding across C is rejected |
| Task panics | `TaskError.Panic` from `join` |
| Contract violation | `ContractViolation` panic with clause and values |

Panic is for bugs and invariants, not expected control flow. Libraries that promise not to panic use `@no_panic`; the compiler proves or rejects the claim.

## 7.7 Implementation notes

- Elaborate contracts into typed IR checks before lowering. Contracts must be visible to `ceru prove`, `ceru doc`, and `ceru context`.
- Keep `old` values as entry snapshots; do not recompute them after mutation.
- Insert contract checks at function entry and at every return, including `try` early returns. `ensures` sees `result`.
- For `@no_panic`, compute a call-graph fixpoint. Treat unknown foreign calls conservatively.
- For `@no_alloc`, compute allocation reachability through generics and trait objects. A `dyn` call that may allocate is an error.
- For property tests, record the seed and shrink trace. A failing property without a minimized input is not actionable.
- `ceru verify` must run all phases unless `--fail-fast` is requested; the JSON report includes per-phase status and timing. (The current self-hosted B0 CLI does not implement `--fail-fast`; it runs all phases. See [`../bootstrap/README.md`](../bootstrap/README.md).)
