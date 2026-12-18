# Cerulean for AI agents

This directory is the complete onboarding and working manual for an AI agent
that has **no training data on Cerulean**. It documents the language as the
self-hosted v0.1 B0 compiler implements it, the standard library, diagnostics,
the expert repair loop, and the bundled MCP server in [`mcp/server.py`](../../mcp/server.py).

Normative semantics live under [`spec/`](../../spec/README.md). This guide is
written for the compiler you will actually run (`./ceru`, built from
`bootstrap/`). Where B0 is narrower than the specification, the difference is
called out explicitly under "B0 notes" so you do not write code the compiler
cannot accept.

## Read in this order

| # | Document | What it gives you |
|---|---|---|
| 1 | [`CHEATSHEET.md`](CHEATSHEET.md) | One-page syntax, types, stdlib, ownership, capabilities, pitfalls. Read this first. |
| 2 | [`QUICKSTART.md`](QUICKSTART.md) | Commands, module/file layout, first program, multi-file layout, repair loop. |
| 3 | [`LANGUAGE.md`](LANGUAGE.md) | Full language reference: declarations, types, statements, patterns, methods, generics, attributes, B0 limits. |
| 4 | [`OWNERSHIP.md`](OWNERSHIP.md) | Places, moves, borrows, `inout`/`take`, `Drop`, `unsafe`, concurrency. |
| 5 | [`CAPABILITIES.md`](CAPABILITIES.md) | `Caps`, capability APIs, attenuation, fakes, policy, audit. |
| 6 | [`CONTRACTS.md`](CONTRACTS.md) | `requires`/`ensures`/`invariant`, tests, properties, `@pure`/`@no_alloc`/`@no_panic`, proving. |
| 7 | [`STDLIB.md`](STDLIB.md) | Curated guide to the 27 standard-library modules and task recipes. |
| 7b | [`STDLIB_API.md`](STDLIB_API.md) | Generated complete public API (every `pub` signature and type definition). |
| 8 | [`COOKBOOK.md`](COOKBOOK.md) | Complete, compiler-checked programs for common tasks. |
| 9 | [`WORKFLOW.md`](WORKFLOW.md) | The expert agent loop, review checklist, when to use each compiler command. |
| 10 | [`DIAGNOSTICS.md`](DIAGNOSTICS.md) | Diagnostic JSON shape, code families, high-frequency errors and exact repairs. |
| 11 | [`MCP.md`](MCP.md) | How to configure and use the bundled MCP server (18 tools, resources, prompts). |
| 12 | [`PROMPT.md`](PROMPT.md) | A drop-in system prompt for agents working without MCP. |

If you can only read one thing, read [`CHEATSHEET.md`](CHEATSHEET.md). If you
are using MCP, call `cerulean_guide` with topic `cheatsheet`, then
`cerulean_guide` with the topic you need.

## The 60-second mental model

- **C-like surface, not C.** Braces, semicolons, mandatory parentheses around
  conditions, `fn`/`let`/`var`, explicit signature types. No preprocessor,
  macros, exceptions, `null`, truthiness, `++`, or implicit conversions.
- **One file = one module.** `src/main.ceru` is `module main;`,
  `src/util/text.ceru` is `module util.text;`. Imports bind the last module
  segment: `import std.math;` is called as `math.sqrt(x)`.
- **Types are checked; locals can infer.** Function parameters and returns,
  struct/enum fields, constants, and interface methods are explicit. `let x = 1`
  is `i32`; use `1i64`, `1u64`, `0.5f32`, or an annotation when the width
  matters.
- **Errors and absence are values.** Use `Result[T, E]` with `try`/`match`, and
  `Option[T]` (`T?`) with `??`/`match`. `try expr` requires the enclosing
  function to return a matching `Result` (or `dyn Error` at the entry).
- **Ownership without lifetimes.** Parameters are shared borrows by default;
  mutation is `inout` at declaration and call site (`f(inout x)`); moves are
  `take` (`f(take x)`); `&place` creates a read-only view that ends at its last
  use. Returning borrowed data requires `.clone()` where the checker demands it.
- **Authority is a value.** `main(caps: Caps)` receives capability handles
  (`Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, `Gpu`).
  Pass the narrow capability a function needs. Tests construct `Fake*` handles
  only inside `test` blocks.
- **Contracts and tests are language declarations.** `requires`/`ensures` sit
  on signatures; `test "..." { ... }` and
  `property "..." forall (...) { ... }` are top-level items; `ceru verify` is
  the one gate (format, names, types, ownership, capabilities, contracts,
  tests, policy).
- **The compiler is the feedback loop.** `ceru check --json` gives stable
  codes, byte spans, line/column, and structured fixes; `ceru explain` defines
  codes; `ceru fix`, `ceru fmt`, `ceru test`, `ceru verify`, `ceru context`,
  `ceru impact`, `ceru caps`, and `ceru audit` cover the rest. The MCP server
  wraps all of these.

## Main pitfalls (full list in the cheat sheet)

1. **Module declaration must match the file path** (`E0106`).
2. **`1` is `i32`.** Passing it to an `i64` parameter or storing it in an
   `i64` variable is a type mismatch (`E0201`). Suffix or annotate.
3. **No user-defined static/associated functions.** `Counter.new()` fails with
   `E0102 unknown static`; write a free function `fn new_counter(...) -> Counter`.
   Built-in constructors such as `List.new()`, `Map.new()`, `Set.new()`, and
   `Bytes.new()` do exist.
4. **Unused locals, parameters, imports, and private items are errors**
   (`E0112`, `E0107`, `E0116`), not warnings. Prefix intentionally unused names
   with `_`.
5. **Shadowing is forbidden** (`E0105`), including match-pattern bindings that
   reuse a local name in the same function.
6. **Mutating a collection or struct requires a `var` binding** (`E0308`), and
   a called function must declare `inout` and be called with `inout`.
7. **A moving call (`take` / move-only assignment) invalidates the source**
   (`E0301`). `Text`, `Bytes`, `List`, `Map`, and user structs are move-only
   (POD structs can opt into copying with `@derive(Copy)`); `.clone()` is
   explicit.
8. **`Text.len()` counts Unicode code points; `Text.byte_len()` counts UTF-8
   bytes.** `Text.slice(start, end)` in B0 uses byte offsets and can produce
   invalid UTF-8 if it splits a code point; prefer `.chars()` or `std.text`
   helpers. Identical rule for `Bytes.len()` (bytes).
9. **`for (x in inout xs)` does not mutate the list in B0.** Use an index
   `while` loop with `xs.set(i, value)` or `for (i in 0..xs.len())`.
10. **Deep optional chains (`a?.b?.c`) are fragile in B0.** Single `?.` works in
    simple cases; prefer `match (opt) { Some(v) => ..., None => ... }` for
    chains and anything non-trivial.
11. **`print` takes one value reliably.** It has no printf-style formatting or
    multi-argument concatenation; use `print(f"...")`.
12. **`@pure` is very strict in B0:** checked integer arithmetic (`+`, `-`, `*`,
    `/`, `%`, shifts), allocation, formatting, closures, capabilities, and I/O
    are treated as impure. Use it only for simple predicate/accessor functions.
13. **`Proc.run` output capture needs the host runtime.** Pass `--link-c` (or
    MCP `link_c: true`) for process pipes; the C-free machine runtime otherwise
    reports an unsupported process-pipes service.
14. **`ceru check` and `ceru test` take one path/directory; `ceru verify` and
    `ceru fmt` take multiple paths.** Use the MCP server if you want batch check.
15. **`ceru verify` fails if formatting is not canonical.** Run `ceru fmt` (or
    MCP `cerulean_format`) before verifying.
16. **Private cross-module functions are enforced (`E0111`), but private struct
    field access is not reliably rejected in B0.** Mark fields `pub` only when
    they are API; do not treat B0 field privacy as a security boundary.

## MCP at a glance

```bash
python3 mcp/server.py                # MCP stdio server
python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md
```

Tools: `cerulean_guide`, `cerulean_search`, `cerulean_stdlib`,
`cerulean_examples`, `cerulean_check`, `cerulean_format`, `cerulean_run`,
`cerulean_test`, `cerulean_verify`, `cerulean_fix`, `cerulean_explain`,
`cerulean_context`, `cerulean_capabilities`, `cerulean_impact`,
`cerulean_audit`, `cerulean_doc`, `cerulean_intrinsics`, `cerulean_doctor`.
Resources: `cerulean://docs/{topic}`, `cerulean://examples/{name}`,
`cerulean://stdlib/{module}`, `cerulean://diagnostics/{code}`,
`cerulean://spec/{chapter}`. See [`MCP.md`](MCP.md) for client configuration and
examples.

## Documentation maintenance convention

Complete example programs in this directory use a fenced code block tagged
```` ```cerulean ```` whose first line is a `module ...;` declaration; the test
suite (`tests/test_agent_docs.py`) compiles each one with `./ceru check`.
Multi-file examples put `<!-- project: NAME -->` before each block and start
the block with `// file: relative/path`; the test compiles the project entry
`src/main.ceru`. Intentionally invalid examples use ```` ```cerulean-bad ````
(or a different info string) and are skipped by that test. Keep code blocks
small, compilable, and free of local machine paths.
