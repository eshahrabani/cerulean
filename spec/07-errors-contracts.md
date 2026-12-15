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
- Safe wrappers over `std.raw`, `std.sys`, or native platform bindings MUST translate raw syscall/errno/status values into a typed `Result[T, E]`. Exposing a bare sentinel status or raw negative error code from a safe API is an error.
- Process termination is not a safe library primitive. Programs terminate by returning from `main`, panicking, aborting, or calling an audited unsafe `std.process.exit` wrapper; there is no ambient `Raw.exit`.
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
- `ceru test --coverage` reports line and branch coverage.
- `ceru test --mutate` runs mutation testing and reports surviving mutants.
- `ceru test --affected` runs only tests whose dependency closure is impacted by a change.
- Tests are isolated and may run in parallel. A test that needs a temporary directory receives a scoped `Fs` capability from the harness, not the real home directory.

## 7.4 Resource analyses

- `@no_alloc` verifies that a function and its transitive callees perform no heap allocation. `List.new`, `Text.clone`, `Map.insert`, and allocation-capable foreign calls are errors. Useful for embedded, interrupt, and real-time code.
- `@no_panic` verifies that a function cannot panic: no checked-arithmetic overflow, division by zero, out-of-bounds indexing, `unwrap`, `expect`, `panic`, `assert`, or panicking callees. Foreign calls are conservatively treated as possibly panicking unless marked.
- `@pure` implies no capabilities, no unsafe, no I/O, no mutable global state, no allocation, and no panic. Contract expressions may call only `@pure` functions.
- Violations report the full call path, not just the immediate call site.
- These are static analyses over the typed IR, not annotations that trust the programmer.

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

`ceru verify --certificate out.json` emits a proof-carrying build record:

- source hashes;
- toolchain, target, runtime profile, and declared ABI profile;
- capability graph;
- unsafe/foreign/intrinsic/asm inventory, including foreign symbol requirements, declared dynamic libraries/sonames, and runtime profile requirements;
- active fast-math mode;
- contract results;
- test results and seeds;
- policy status;
- build reproducibility hash.

Agents can attach the certificate to a pull request; reviewers can verify it without rerunning every tool. The certificate is evidence, not a proof of functional correctness.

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
- `ceru verify` must run all phases unless `--fail-fast` is requested; the JSON report includes per-phase status and timing.
