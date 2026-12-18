# Diagnostics and repair guide

Cerulean diagnostics are machine-readable and deterministic. Every diagnostic
has a stable code, a category, a message, a primary UTF-8 byte span with
line/column, optional related labels, structured fixes, and a documentation
URI (`ceru://diagnostics/CODE`).

## 1. Output formats

`ceru check <path> --json` prints `cerulean.diagnostics.v1`:

```json
{
  "schema": "cerulean.diagnostics.v1",
  "ok": false,
  "toolchain": "cerulean-self 0.1.0",
  "target": "x86_64-unknown-linux-gnu",
  "diagnostics": [
    {
      "code": "E0301",
      "severity": "error",
      "category": "ownership.move",
      "message": "`s` is used after move",
      "primary": {
        "file": "src/main.ceru",
        "start": 87,
        "end": 88,
        "line": 8,
        "column": 13
      },
      "labels": [],
      "rule": "ownership.move",
      "fixes": [
        {
          "title": "clone the moved value",
          "confidence": 0.9,
          "semantics_preserving": true,
          "edits": [
            {
              "file": "src/main.ceru",
              "start": 74,
              "end": 75,
              "replacement": "s.clone()"
            }
          ]
        }
      ],
      "docs": "ceru://diagnostics/E0301"
    }
  ],
  "summary": { "errors": 1, "warnings": 0, "notes": 0 }
}
```

- `primary.start`/`end` are UTF-8 **byte** offsets, `start` inclusive, `end`
  exclusive; `line`/`column` are 1-based convenience fields.
- `labels` may contain additional spans (for borrow conflicts, the borrow start
  and conflicting use).
- `fixes` are structured data, never prose; each edit has `file`, `start`,
  `end`, `replacement`. `ceru fix --safe` only applies high-confidence
  semantics-preserving fixes; `--all` is explicit. The CLI `fix` supports
  checker fixes; parse-time fixes are present in `check --json` fixes and are
  applied by MCP `cerulean_fix`. Always inspect edits before applying.
- Diagnostics are sorted deterministically and capped at 200 entries in B0.
  Default error limit is 20; `--max-errors 1` shows the first root cause.
- Exit codes: `check`/`verify`/`test` return non-zero when `ok` is false; `fmt
  --check` returns 1 when files need formatting and 2 on parse errors; `run`
  returns non-zero when the program fails. `ceru explain` with no code prints
  the catalog listing (or JSON with `--json`) and exits 0.
- MCP `cerulean_check` enriches diagnostics with `meaning`, `fixable`, and
  `source_line` (plus `exit_code`), and a snippet check's temp path is
  replaced by `source_line` for convenient display.

`ceru verify --json`, `ceru test --json`, and `ceru run --json` use the
`cerulean.verify.v1` report:

```json
{
  "schema": "cerulean.verify.v1",
  "ok": false,
  "toolchain": "cerulean 0.1.0",
  "target": "x86_64-unknown-linux-gnu",
  "checks": {
    "fmt": { "ok": true, "duration_ms": 0.0 },
    "parse": { "ok": true, "duration_ms": 0.0 },
    "names": { "ok": true, "duration_ms": 0.0 },
    "types": { "ok": false, "duration_ms": 0.0 },
    "ownership": { "ok": true, "duration_ms": 0.0 },
    "caps": { "ok": true, "duration_ms": 0.0 },
    "contracts": { "ok": true, "duration_ms": 0.0 },
    "tests": { "ok": false, "duration_ms": 0.0 },
    "policy": { "ok": true, "duration_ms": 0.0 }
  },
  "diagnostics": [],
  "tests": [
    { "name": "add works", "status": "failed", "message": "...", "duration_ms": 0.0 }
  ],
  "certificate": null
}
```

## 2. Code families

| Range | Area | Typical action |
|---|---|---|
| `E0xxx` | Lexing/parsing | Fix syntax: semicolons, delimiters, literals, module shape |
| `E1xxx` | Names/modules/imports/visibility | Check module path, imports, naming, unused/dead code, shadowing |
| `E2xxx` | Types/generics/inference/casts | Match types explicitly, annotate inference, fix patterns/casts |
| `E3xxx` | Ownership/moves/borrows | Reorder, clone, `var`/`inout`, remove escaping views |
| `E4xxx` | Contracts/resource analyses | Fix contract expression purity/type or attribute violations |
| `E5xxx` | Capabilities/policy | Add narrow capability, respect deny policy, move fakes to tests |
| `E6xxx` | FFI/unsafe/ABI/asm | Add `unsafe "reason"`, declare intrinsics/ABI, respect backend |
| `E7xxx` | Concurrency/async | Structured scopes, Send/Sync captures, no borrow across await |
| `E8xxx` | Build/package/reproducibility | Manifest, backend support, runtime profile, lockfile |
| `E9xxx` | Agent trust protocol | Refresh base hashes, declare authority/contract/test changes |
| `F0xxx` | Foreign toolchain errors | Fix C/C++/Rust/asm source; declaration spans included |
| `W0xxx` | Warnings | Fix or `@allow(W####, "reason")`; policy may promote |
| `R0xxx` | Runtime/test violations | Fix program logic, bounds, overflow, contract assumptions |

Use `ceru explain CODE --json` or MCP `cerulean_explain` for the exact meaning,
rule, category, fixability, and docs URI of any code. `ceru explain --json`
with no code returns the whole catalog.

## 3. High-frequency diagnostics and exact repairs

### Syntax and modules

| Code | Meaning | Fix |
|---|---|---|
| `E0001` | Unexpected token/EOF | Check missing `;`, `)`, `}`, `,` in match arms, or stray keyword. Conditions need parentheses; blocks need braces. |
| `E0002` | Missing semicolon | Add `;`; remove `;` after a block-like statement (`if`/`match`/`while`/`for`/`loop`/`unsafe`) used as a statement. |
| `E0003` | Mismatched/missing delimiter | Balance `() [] {}`; match arms end with `,`. |
| `E0004` | Invalid literal/escape | Ordinary/f-strings are single-line; raw strings `r"..."` may be multiline and cannot contain `"`; `b"..."` is ASCII + `\xNN` only. |
| `E0007` | Reserved keyword as identifier | Rename (e.g., don't use `match`, `type`, `Result` as values). |
| `E0101` | Unknown module | Check import path; run compiler from repo root or pass `--stdlib` so `std.*` resolves; ensure local module file exists under `src/`. |
| `E0102` | Unknown symbol/method/static | Check spelling/import; **user types have no static `Type.new()`**; built-ins like `List.new()` exist. Check method name in docs/tables. |
| `E0104` | Import cycle | Remove the cycle; imports bind modules and must be acyclic. |
| `E0105` | Shadowing forbidden | Rename local/pattern binding/parameter; pattern field bindings (`Some(value)`) also count. |
| `E0106` | Module declaration mismatch | File `src/a/b.ceru` must declare `module a.b;`; standalone `foo.ceru` declares `module foo;`. |
| `E0107` | Unused import | Use the imported module in the file or remove the import. |
| `E0111` | Private item across modules | Mark the function/item `pub` in its defining module. (B0 field privacy is not reliably enforced; still design fields as API deliberately.) |
| `E0112` | Unused local/parameter | Use it or prefix with `_` (`_caps`, `_unused`); `let _ = expr;` discards. |
| `E0113` | Naming convention | snake_case values/functions/modules, UpperCamelCase types/variants, SCREAMING_SNAKE_CASE constants. |
| `E0115` | Unreachable code | Remove code after `return`/`break`/`continue`/`panic`/infinite loop. |
| `E0116` | Dead private item | Use the item or make it `pub` (public items are API, not dead). |

### Types and patterns

| Code | Meaning | Fix |
|---|---|---|
| `E0201` | Type mismatch | Usually literal width (`1i64` vs `1`), missing `.clone()`/borrow, wrong argument order, or mismatched `Result` error types. Read expected/found in message and annotate. |
| `E0202` | Unknown type | Declare/import the type or fix the name/case (`Text`, not `String`). |
| `E0203` | Missing/unknown field | Check struct definition; struct literals use all fields (unless defaults/derive); fields must be `pub` when constructed/read across modules by design. |
| `E0204` | Non-exhaustive match | Add missing enum/`Option`/`Result` arms or `_`. |
| `E0205` | Ambiguous localization inference | Add type annotation (`let xs: List[i64] = List.new();`) or suffix literal. |
| `E0206`/`E0217` | Invalid cast/conversion | `as` is lossless only; use `as?` + match for checked narrowing, explicit `.to_f64()`/`.trunc_i64()` for numeric conversions, `as!` only in `unsafe`. |
| `E0208` | Wrong argument/variant arity | Match function/method/variant signature exactly. |
| `E0209` | Missing return on a path | Return on every path or make the function return `()`. |
| `E0210` | Invalid optional chain/`??` | Left side of `?.`/`??` must be `Option`/`T?`; deep chains are fragile in B0—use `match`. |
| `E0216` | Repeated `?` suffix | `T??` is invalid; flatten to `Option[Option[T]]` if truly needed. |

### Ownership

| Code | Meaning | Fix |
|---|---|---|
| `E0301` | Use after move | Move later (after last use), borrow instead of `take`, or `.clone()` before move. |
| `E0302`/`E0312` | Use before/missing init on a path | Initialize at declaration or assign on all paths before use. |
| `E0303` | Move while borrowed | End shared borrow (last use) before moving. |
| `E0304`/`E0309`/`E0310` | Returned/stored/escaping view | Return owned data (`get(...) ?? default`, `.clone()`, index/handle); keep `&place` local. |
| `E0305` | Mutate while shared borrow live | Move mutation after the last use of the view, or stop using the view. |
| `E0306` | Conflicting exclusive borrow | Avoid passing same place twice as `inout` or while exclusively borrowed. |
| `E0307` | `take` requires owned place | Pass an owned `var`/local place, not a view/borrow. |
| `E0308` | `inout`/mutation requires mutable place | Declare `var`; call `f(inout x)`; mutating methods need `var` receiver. |
| `E0313` | Move out of indexed collection | Use `.remove(i)`, `.pop()`, or `.clone()`. |
| `E0314` | Borrow of temporary | Bind to a local, then `&local`. |

### Contracts and attributes

| Code | Meaning | Fix |
|---|---|---|
| `E0401` | Contract expression not `bool` | Make it a boolean predicate/comparison. |
| `E0402` | Contract calls impure function | Remove call; inline pure expression or mark tiny helper `@pure` (remember B0 `@pure` rejects arithmetic/allocation/IO). |
| `E0403` | Contract may allocate or panic | Remove allocation/formatting/`unwrap`/`panic` from contract. |
| `E0406` | `@no_alloc` violated | Remove allocation reachable from function or drop attribute. |
| `E0407` | `@no_panic` violated | Replace checked arithmetic/indexing/unwrap/panic with safe alternatives or drop attribute. |
| `E0408` | `@pure` violated | Remove I/O/caps/arith/allocation/closures/impure calls or drop attribute. |
| `E0409` | `assume` outside property | Use `assume` only inside `property ... forall`; use `assert` elsewhere. |
| `E0410`/`E0411` | Misplaced `old`/`result` | `old` belongs in contracts (canonically `ensures`); `result` only in `ensures`. |

### Capabilities, unsafe, backends

| Code | Meaning | Fix |
|---|---|---|
| `E0501` | Missing capability | Add a narrow parameter (`fs: Fs`) and pass it; no ambient I/O. |
| `E0502` | Capability denied by policy | Remove the denied authority or update `--deny`/manifest policy intentionally. |
| `E0507` | Real/fake capability constructed outside runtime | `Fake*.new()` only inside `test`; real capabilities come from `Caps`. |
| `E0601`/`E0610`/`E0611`/`E0612` | Unsafe operation in safe code | Wrap in `unsafe "why this is valid" { ... }` with a checked precondition. |
| `E0602` | Missing/empty unsafe reason | Add a non-empty reason string. |
| `E0613` | Undeclared/misplaced/unsupported intrinsic | Use `std.raw`/`std.platform` wrappers or declare in `foreign "intrinsic"`; no ambient `Raw.*`; check target support. |
| `E0806` | Invalid manifest/build metadata | Fix TOML, remove path-like `link`/SONAME entries; use logical library names. |
| `E0809` | Construct unsupported by backend | Choose another backend or avoid the construct (e.g., machine inline asm limits, WASM subset, LLVM rejects inline asm). |
| `E0810` | Incompatible runtime/ABI profile | Match manifest `runtime`/`abi` to target/backend; pass `--runtime-profile`. |
| `E0703`/`E0706`/`E0704` | Async/task misuse | `await` only in async fn; no blocking calls in async fn; no safe detach. |

## 4. Warnings and runtime failures

- `W0101` deprecated item, `W0102` ignored `@must_use` result, `W0103`
  panicking `unwrap`/`expect` in library code (use `match`/`unwrap_or`; tests and
  `@allow(W0103, "reason")` exempt). `W0201` broad authority, `W0202` unused
  capability parameter, `W0203` unnecessary unsafe, `W0301` unchecked/unproven
  contract, `W0302` large generated/foreign block.
- Warnings are reported in `check` JSON; `verify` policy may promote correctness
  warnings. Fix root causes rather than blanket-suppressing.
- Runtime/test codes: `R0001` contract violation, `R0002` explicit panic,
  `R0003` arithmetic overflow, `R0004` index out of bounds, `R0005` allocation
  failure, `R0006` task panic, `R0007` FFI/unsupported runtime operation
  (e.g., `FakeFs.with_file` or freestanding `Proc` pipes), `R0008` assertion
  failure, `R0009` timeout/cancel, `R0010` property counterexample.
- `ceru test --json` reports failed tests with `message` including the runtime
  code and captured output; property failures include the seed.

## 5. Repair procedure

1. Run `cerulean_check` (or `ceru check path --json`) with `max_errors: 1` if the
   output is noisy. Read the **first** diagnostic, its `primary` span/line, and
   `source_line` if present.
2. If unsure of the code, call `cerulean_explain` (or read this guide).
3. Inspect any `fixes` and `labels`; understand the root cause before applying.
   Use MCP `cerulean_fix` with `apply: false` to inspect; apply only edits you
   understand, then re-check.
4. For type mismatches, check literal widths and expected/found types; annotate
   or suffix instead of adding `as` casts.
5. For borrow/move errors, prefer reordering last uses or cloning at a clear
   ownership boundary; do not add `unsafe`.
6. After the root cause is fixed, format (`ceru fmt` / `cerulean_format`), run
   tests, and finish with `verify`.

When a diagnostic is still confusing, reduce the program to a 10-line snippet
and check that with `cerulean_check` (source snippets are auto-wrapped with
`module main;`), then compare with [`CHEATSHEET.md`](CHEATSHEET.md),
[`LANGUAGE.md`](LANGUAGE.md), and [`COOKBOOK.md`](COOKBOOK.md).
