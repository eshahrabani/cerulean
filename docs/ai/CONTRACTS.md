# Contracts, tests, properties, and verification

Cerulean treats correctness obligations as part of the language: contracts sit
on signatures, invariants live in structs, tests and property tests are
top-level declarations, and `ceru verify` is the single verification gate.

## 1. Function contracts

Contracts follow the return type and precede the body:

```cerulean
module contracts_demo;

fn clamp(x: i64, lo: i64, hi: i64) -> i64
  requires lo <= hi
  ensures result >= lo && result <= hi
{
    if (x < lo) {
        return lo;
    }
    if (x > hi) {
        return hi;
    }
    return x;
}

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

struct Account {
    balance: u64,
}

enum BankError {
    Overdraft { needed: u64 },
}

fn main(_caps: Caps) {
    var acct = Account { balance: 10 };
    match (withdraw(inout acct, 4)) {
        Ok(_) => print(f"balance={acct.balance}"),
        Err(_) => print("error"),
    }
    print(f"{clamp(10i64, 0i64, 5i64)}");
}
```

- `requires expr` is a caller obligation checked at entry; `ensures expr` is a
  callee obligation checked at every return (including early returns and `try`
  propagation). Expressions must have type `bool` (`E0401`).
- `old(expr)` refers to the entry-state value (available in `ensures`; the
  compiler also accepts simple uses in `requires` but canonical style is
  `ensures`). `old` snapshots the entry value; it is not recomputed after
  mutation.
- `result` is the return value inside `ensures` (`E0411` if used elsewhere;
  `E0410` for misplaced `old`).
- `implies` is boolean implication (`a implies b` is `(!a) || b`).
- Contract expressions must be pure, total, allocation-free, and panic-free
  (`E0402`, `E0403`): no `print`, no `List.new`/allocation, no `unwrap`, no
  calls to impure functions, no capability access. They may use arithmetic and
  comparisons on parameters/fields plus `old`/`result`/`implies`, and may call
  `@pure` functions.
- Public contracts are runtime-checked by native builds; a violation prints
  `cerulean: contract failed` (or the backend's contract failure message) and
  exits non-zero. Private contracts are checked in tests/debug; `@unchecked`
  requires an audited reason.
- Contract expressions are part of the signature: they appear in `ceru doc`,
  `ceru context`, and `ceru impact` output.

## 2. Struct invariants

```cerulean
module invariant_demo;

struct Port {
    value: u16,
    invariant value > 0,
}

fn main(_caps: Caps) {
    let p = Port { value: 8080 };
    print(f"{p.value}");
}
```

- The invariant appears inside the struct body after fields, with a trailing
  comma, and must be boolean (`E0405`).
- It is checked after construction and after public mutating methods
  (`inout self`).
- Keep invariants decidable and side-effect-free (no I/O, capability use, or
  allocation).

## 3. Tests and properties

```cerulean
module test_demo;

fn add(a: i64, b: i64) -> i64 {
    return a + b;
}

test "add handles positives" {
    assert(add(2i64, 3i64) == 5i64);
}

test "assert with message" {
    assert(add(1i64, 1i64) == 2i64, "addition must hold");
}

property "addition is commutative" forall (a: i64, b: i64) {
    assume a >= 0 && b >= 0;
    assert(add(a, b) == add(b, a));
}

fn main(_caps: Caps) {
    print(f"{add(1i64, 2i64)}");
}
```

- `test "name" { ... }` is a unit test body. `property "name" forall (p: T, ...) { ... }`
  generates inputs, applies `assume` constraints, runs the body, and on failure
  reports/shrinks a counterexample with the seed. `assume` is only valid in
  property tests (`E0409`).
- `assert(cond)` panics with `R0008` on failure; `assert(cond, "message")` adds
  the message. `std.testing` provides `assert_true`, `assert_false`,
  `assert_eq_i64`, `assert_eq_text`, `assert_ne_i64`.
- Tests are deterministic when using fakes; `ceru test file --seed N` fixes the
  property seed (reported in the JSON `tests[].seed`).
- Tests receive fakes, not ambient authority: construct `FakeFs`, `FakeClock`,
  `FakeRng`, `FakeEnv`, `FakeArgs`, `FakeNet`, `FakeProc`, `FakeStdin`,
  `FakeGpu` only inside tests (`E0507`). See [`CAPABILITIES.md`](CAPABILITIES.md)
  for verified fake behavior in B0 (`FakeFs.with_file` raises `R0007` in the
  test harness; use `var fs = FakeFs.new(); fs.write_text(...)`).
- Tests are isolated units; a test needing temporary data should use a fake or
  a scoped capability provided by the harness, not the developer's home
  directory or network.
- Run tests with `ceru test <path> [--json] [--seed N]`. `--json` returns a
  `cerulean.verify.v1` report with a `tests` array (`name`, `status`, seed,
  duration, optional message/counterexample).
- `@test`-specific flags such as `--coverage`, `--mutate`, and `--affected` are
  not implemented in B0; `ceru impact` and `ceru context` provide dependency
  and test selection metadata instead.

## 4. Static analyses: `@pure`, `@no_alloc`, `@no_panic`

These attributes are call-graph fixpoint checks, not promises to trust:

| Attribute | Guarantee checked | Error |
|---|---|---|
| `@pure` | No capabilities, unsafe, I/O, mutable global, allocation, panic, checked arithmetic, indexes, closure creation, or impure callees | `E0408` / `E0505` |
| `@no_alloc` | No reachable allocation (collections/Bytes/Text formatting/clone, foreign calls, closures, etc.) | `E0406` |
| `@no_panic` | No reachable panic (checked arithmetic, indexing, division, `panic`/`assert`, `unwrap`/`expect`, `trunc_*`, panicking callees) | `E0407` |
| `@must_use` | Ignoring the result warns (`W0102`, promoted by policy) | `W0102` |
| `@deprecated("...")` | Using the item warns | `W0101` |
| `@allow(W0103, "reason")` | Suppresses a specific warning code (never errors) with an audited reason | — |

B0's `@pure` is especially strict: checked integer arithmetic (`+ - * / % <<
>>`), formatting, allocation, closures, indexing, `unwrap`/`expect`, and any
foreign/intrinsic call count as impure. Use it only for simple predicates and
accessors that need to be callable from contracts:

```cerulean
module attributes_demo;

@pure
fn is_ok_result(r: Result[i64, Text]) -> bool {
    return r.is_ok();
}

@no_alloc
fn identity(x: i64) -> i64 {
    return x;
}

@no_panic
fn same(a: i64, b: i64) -> bool {
    return a == b;
}

fn main(_caps: Caps) {
    let r: Result[i64, Text] = Ok(1);
    print(f"{is_ok_result(r)} {identity(2i64)} {same(1i64, 1i64)}");
}
```

A `@no_panic` function that computes `a + b` or indexes `xs[0]` fails with
`E0407` because those operations can trap in safe code; use checked alternatives
or remove the attribute. `@no_alloc` fails if a callee allocates (transitively).

## 5. Contract proving (`ceru prove`)

`ceru prove` checks the bounded straight-line linear subset:

```cerulean
module proof_demo;

fn increment(x: i32) -> i32
  requires x >= 0
  ensures result >= 1
{
    return x + 1;
}

fn main(_caps: Caps) {
    print(f"{increment(3)}");
}
```

```bash
./ceru prove proof_demo.ceru --json
# {"ok": true, "results":[{"clause":"ensures","function":"proof_demo.increment","status":"proved"}], ...}
```

- Supports linear arithmetic over integer/real parameters/locals, comparisons,
  boolean connectives, `implies`, straight-line bodies, `old`, and `result`.
- Returns `proved`, a structured `counterexample`, or `unknown`. Exit code 0
  when all clauses are proved, 1 for a counterexample, 2 for unknown clauses.
- Loops, branches, arrays, structs, nonlinear arithmetic, and calls outside the
  subset return `unknown`—never a false proof. A proof is not a proof of full
  functional correctness.

## 6. Verification gate and reports

`ceru verify` runs, in one report (`cerulean.verify.v1`):

| Check | What it verifies |
|---|---|
| `fmt` | Canonical formatting (run `ceru fmt` first) |
| `parse` | Lexing/parsing and module shape |
| `names` | Modules, imports, visibility, naming, unused/dead code, shadowing |
| `types` | Type checking, inference, casts, exhaustiveness, returns |
| `ownership` | Moves, initialization, borrows, views, modes |
| `caps` | Capability use and policy |
| `contracts` | Contract syntax/purity, invariants, contract tests |
| `tests` | Unit and property test execution |
| `policy` | Manifest/CLI capability deny and least-authority checks |

```bash
./ceru verify src/ --json
./ceru verify src/ --json --deny net,proc --least-authority
./ceru verify src/ --json --certificate /tmp/verify-cert.json
```

- `"ok": true` only when every required check and test passes. `ceru run` and
  `ceru test` run the same checks first; ill-typed safe code cannot run.
- `ceru verify --certificate FILE` records source/artifact hashes, toolchain,
  target, policy status, and inventories; the certificate is evidence, not a
  proof of functional correctness.
- `ceru verify` fails on unformatted files even if types pass. Always format
  first (`ceru fmt` or MCP `cerulean_format`).
- Use `ceru context <path> --for <module>.<fn>` for a symbol's contracts,
  capabilities, callers, and tests; `ceru impact --since REV --json <path>` for
  changed symbols and affected tests; `ceru doc <path> --agent --json` for
  signatures/contracts/doc comments.

## 7. Contract and test design rules

1. Use typed error enums/structs for recoverable failures; reserve `panic` for
   violated invariants.
2. Every public function with a non-obvious obligation should have `requires`/
   `ensures` that are pure and decidable by ordinary expressions; keep proving
   in mind and avoid nonlinear arithmetic when you want `ceru prove` to succeed.
3. Test both the success path and each error branch; use property tests for
   algebraic invariants and boundary cases (`assume` constraints must be easy
   for the generator to satisfy—avoid rare conjunctions).
4. Prefer fakes over real filesystem/network in tests; keep tests isolated and
   deterministic; pass `--seed` when reproducing property failures.
5. Do not add `@unchecked`, delete contract clauses, weaken `assert`s, or add
   `unsafe` to make verification green. Fix the implementation or narrow the
   contract with a documented reason.

Normative details: [`spec/07-errors-contracts.md`](../../spec/07-errors-contracts.md)
and [`spec/11-agent-interface.md`](../../spec/11-agent-interface.md).
