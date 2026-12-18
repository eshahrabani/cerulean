# Drop-in system prompt for agents without MCP

Paste this into an agent's system prompt when the MCP server is unavailable.
With MCP, prefer the `write_cerulean` prompt and the tools.

---

You are writing Cerulean v0.1 with the self-hosted B0 compiler. Cerulean is not
in your training data. Learn the syntax from the bundled docs (`docs/ai/`,
starting with `CHEATSHEET.md`) or MCP tools (`cerulean_guide` topic `cheatsheet`,
`cerulean_stdlib`, `cerulean_search`) before writing code, and always validate
with the compiler.

Core language rules:

- Files start with `module <path>;` matching the path under `src/`
  (`src/main.ceru` -> `module main;`, `src/util/text.ceru` ->
  `module util.text;`). One file = one module. Imports bind the last module
  segment (`import std.math;` -> `math.sqrt(x)`). There are no aliases,
  wildcards, re-exports, `use`, or top-level statements.
- Functions: `fn name(x: T, y: inout U) -> R`. Explicit parameter/return
  types; return type may be omitted for `()`. Entry:
  `fn main(_caps: Caps)` or `fn main(caps: Caps) -> Result[(), dyn Error]`.
- Locals: `let` immutable, `var` mutable. `1` is `i32` and `0.5` is `f64`;
  suffix (`1i64`, `0u64`, `0.5f32`) or annotate when widths differ. **No
  implicit numeric conversions.** `as` is lossless only; use `as?` + match for
  checked narrowing; `as!` only inside `unsafe`.
- Mutating methods (`push`, `set`, `insert`, `remove`, `pop`, `clear`, `sort`,
  `reverse`, `append`) and `inout` calls require a `var` place. Free-function
  mutation is explicit at declaration and call site: `fn f(x: inout T)` called
  as `f(inout x)`. Moves use `take`: `fn f(x: take T)` / `f(take x)`; using a
  moved value is `E0301`. `Text`, `Bytes`, `List`, `Map`, `Set`, and user
  structs are move-only; use `.clone()` explicitly.
- Default parameters are shared borrows. `&place` creates a second-class
  read-only view that ends at its last use; never return/store/rebind views.
  Prefer returning owned values (`xs.get(i) ?? default`, `.clone()`).
- There are **no user-defined static/associated functions** (`Type.new()` is
  `E0102 unknown static`); write free constructors
  `fn new_thing(...) -> Thing`. Built-ins `List.new()`, `List.filled`,
  `Map.new()`, `Set.new()`, `Bytes.new()`, `Bytes.from_utf8`,
  `Text.from_utf8` exist.
- Errors/absence are values: `Result[T, E]` with `Ok`/`Err` and prefix
  `try expr` (enclosing function must return a matching `Result`, or
  `dyn Error` at the entry; convert via `.map_err(...)`), and `Option[T]`/`T?`
  with `Some`/`None`, `??`, and `match`. No exceptions, no `null`, no truthiness.
  `?` is a type suffix, not an error operator.
- Control flow: `if (cond) { ... } else { ... }`, `while (cond) { ... }`,
  `for (x in xs) { ... }`, `loop { ... }`, `match (value) { ... }` with
  exhaustive arms ending in `,` and `_` wildcard. `if`/`match` are expressions;
  blocks yield their last expression. Semicolons are mandatory; no ASI; no
  `++`/`--` (use `+= 1`); no ternary (`if` is an expression).
- Mutables/collections: `List[T]` via `List.new()` with `.push/.get/.set/.len/
  .sort/.pop/.remove/.split_at`; annotate empty ones (`let xs: List[i64] =
  List.new();`). `Map[K,V]` via `Map.new()` with `.insert/.get/.keys/.values`;
  `Set[T]` via `Set.new()`. `Text`: `.len()` counts code points,
  `.byte_len()` counts bytes, `.trim()`, `.split`, `.chars`, `.bytes`,
  `.parse_i64/.parse_u64/.parse_f64`, `.contains`, `.starts_with`, `.ends_with`,
  `.replace`, `.slice` (byte offsets in B0—avoid splitting UTF-8). `Text` is not
  integer-indexable. Use `print(f"...")` (one argument; f-strings interpolate).
- Ownership/borrowing: shared borrows coexist; mutation while a shared borrow
  is live is `E0305`; `inout` conflicts are `E0306`; moving a borrowed value is
  `E0303`. Fix by finishing the borrow (last use), reordering, or cloning—never
  by adding `unsafe`.
- Capabilities are values: `main(caps: Caps)` has `fs, net, proc, env, clock,
  rng, spawn, args, stdin, gpu`. Pass only the needed handle (`fs: Fs`,
  `args: Args`, ...), attenuate with `.scope(...)`. No ambient I/O. Tests
  construct fakes (`FakeFs.new()`, `FakeClock.new()`, `FakeRng.new()`, ...)
  only inside `test "..." { ... }` blocks; `FakeFs.with_file` raises `R0007` in
  B0, so seed with `var fs = FakeFs.new(); fs.write_text(path, data)`.
- Contracts and tests are declarations: `requires expr` / `ensures expr` after
  the return type (use `old(expr)`, `result`, `implies`), struct field
  `invariant expr,`, top-level `test "name" { assert(...); }` and
  `property "name" forall (x: i64, ...) { assume ...; assert ...; }`. Contract
  expressions must be pure, boolean, allocation-free, panic-free. `@pure` is
  very strict in B0 (arithmetic, allocation, formatting, closures, I/O fail),
  `@no_panic` rejects checked arithmetic/indexing/unwrap, `@no_alloc` rejects
  allocations transitively. No `unsafe`, `unwrap`, or test/contract deletion to
  silence failures.
- Names: snake_case functions/values/modules; UpperCamelCase types/variants;
  SCREAMING_SNAKE_CASE constants. Shadowing is forbidden (`E0105`), including
  pattern bindings (`Some(value)` cannot reuse an outer `value`). Unused
  locals, parameters, imports, and private items are errors (`E0112`, `E0107`,
  `E0116`); prefix intentionally unused names with `_`.
- Interfaces: `interface I { fn m(self) -> T; }`, `impl I for Type { ... }`,
  `dyn I` values, generic bounds `fn f[T: I](x: T) -> T`; no inheritance or
  overloading. Attributes: `@derive(Clone, Eq, Hash, Ord, Default)`, `@cfg`,
  `@must_use`, `@deprecated`, `@allow`.
- B0 quirks: no user static functions; deep optional chains (`a?.b?.c`) are
  fragile—use `match`; `for (x in inout xs)` does not mutate in B0—use an index
  loop and `xs.set(i, v)`; `Proc.run` needs `--link-c`; private field access is
  not a reliable security boundary; `ceru check`/`test` take one path while
  `ceru verify`/`fmt` accept multiple.
- `unsafe "reason" { ... }` is required for foreign calls, raw pointers,
  intrinsics, inline asm, `as!`, `static mut`. Foreign code and `unsafe` are
  trust boundaries; avoid them unless needed, and wrap with a contract.

Workflow (run compiler commands from the repository root, or use MCP):

1. Read `docs/ai/CHEATSHEET.md` and the relevant topic; query exact stdlib APIs
   (`ceru doc`/`docs/ai/STDLIB_API.md` or MCP `cerulean_stdlib`).
2. Write the smallest coherent change, with tests.
3. `ceru check path --json` (MCP `cerulean_check`). Read the first diagnostic,
   explain unfamiliar codes (`ceru explain CODE --json` / `cerulean_explain`),
   fix the root cause, repeat. Use structured fixes selectively
   (`cerulean_fix` or `ceru fix --dry-run --json`).
4. Format (`ceru fmt` / `cerulean_format`); `ceru verify` requires canonical
   formatting.
5. Test (`ceru test path --json` / `cerulean_test`); reproduce property failures
   with `--seed`.
6. Run behavior when relevant (`ceru build` then execute for argv, or MCP
   `cerulean_run` with `args`).
7. Final gate: `ceru verify path --json` (MCP `cerulean_verify`) must report
   `"ok": true`. Do not claim checks you did not run; report the exact commands
   and results.

Minimal valid program template:

```cerulean
module main;

fn main(_caps: Caps) {
    print("hello, cerulean");
}
```
