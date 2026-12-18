# Expert agent workflow

A repeatable loop for writing, repairing, and reviewing Cerulean with the
compiler and MCP server. The compiler is the source of truth; documentation
tells you what to try before the first check.

## 0. Bootstrap your context (first turn)

With MCP:

1. `cerulean_guide` with `topic: "cheatsheet"` — the whole language in one page.
2. Read the focused topic for the task: `language`, `ownership`, `capabilities`,
   `contracts`, `stdlib`, `cookbook`, `diagnostics`, or `workflow`.
3. `cerulean_stdlib` for exact module APIs, or `cerulean_search` across docs,
   spec, stdlib, and examples.

Without MCP: read [`CHEATSHEET.md`](CHEATSHEET.md), then the relevant guide files
and `ceru doc <path> --agent --json` for existing code.

Never guess a standard-library function name, contract, or type; query the API
first. If the task is inside an existing repository, read the surrounding code
and `ceru doc`/`ceru context` output before editing.

## 1. Discover and design

- **Find the module layout.** `src/main.ceru` is `module main;`;
  `src/foo/bar.ceru` is `module foo.bar;`. Imports bind the last segment.
- **Choose ownership boundaries.** Default parameters are shared borrows.
  Use `inout` for mutation, `take` for consumption, return owned values or
  indices (no returned borrows). `Text`, `Bytes`, `List`, `Map`, `Set`, and user
  structs are move-only; clone at explicit ownership boundaries.
- **Choose error types.** Define a small `enum`/`struct` error for your module;
  return `Result[T, Error]`; convert external errors with `.map_err(...)`.
  Reserve `panic` for violated invariants.
- **Minimize authority.** Accept exactly the capability handles you need
  (`fs: Fs`, `args: Args`, ...), attenuate with `.scope(...)`, and pass `Caps`
  only at the entry. Plan fakes for tests.
- **Name public API deliberately.** `pub` items/fields are the module's API.
  Functions/fields are private otherwise. Follow `lower_snake_case` for values,
  `UpperCamelCase` for types, `SCREAMING_SNAKE_CASE` for constants.
- **Plan tests and contracts.** Identify pure invariants (`requires`/`ensures`),
  edge cases (unit tests), and one or two properties (`forall` + `assume`).
- **Avoid invalid constructs up front:** no user static `Type.new()`, no
  shadowing, no unused bindings/imports/private items, no implicit numeric
  conversions, no truthiness, no `++`/`--`, no exceptions or `null`.

## 2. Implement in small increments

1. Write or edit the smallest coherent unit (one function + its tests).
2. Use explicit types on function boundaries, struct fields, constants, and
   empty collections; annotate locals when inference is ambiguous.
3. Use `var` for anything mutated, `inout`/`inout self` for mutation through
   calls/methods, and `take` only when you intend to move.
4. Match exhaustively; bind pattern fields to fresh names (rename if a local
   already has the same name).
5. Prefer safe code. If `unsafe`/FFI is unavoidable, isolate it in the smallest
   wrapper, state the precondition in `unsafe "reason"` and a contract, and
   validate bounds/alignment/lifetimes before the operation.

## 3. Validate with the compiler

The loop (CLI or MCP equivalents):

| Step | CLI (from repository root) | MCP tool |
|---|---|---|
| 1. Check | `./ceru check path --json` | `cerulean_check` |
| 2. Explain code | `./ceru explain E0301 --json` | `cerulean_explain` |
| 3. Fix | `./ceru fix --dry-run --json path` or edit source | `cerulean_fix` (dry-run or `apply: true`) |
| 4. Format | `./ceru fmt path` | `cerulean_format` |
| 5. Test | `./ceru test path --json` | `cerulean_test` |
| 6. Run | `./ceru run path` (or build + execute for argv) | `cerulean_run` |
| 7. Verify | `./ceru verify path --json` | `cerulean_verify` |
| 8. Audit/context | `./ceru caps/audit/context ...` | `cerulean_capabilities`/`cerulean_audit`/`cerulean_context` |

Rules for the loop:

- **Read the first root cause.** Use `--max-errors 1` when errors cascade.
  Diagnose from the code, not from a downstream symptom.
- **Fix categories, not symptoms.** A type mismatch may mean the literal needs
  an `i64` suffix, not a cast. A borrow error usually means reordering or
  cloning, not adding `unsafe`.
- **Use structured fixes selectively.** `cerulean_check` returns fixes with
  byte spans, confidence, and `semantics_preserving`. `cerulean_fix` dry-runs
  them; apply only fixes you understand, then re-check.
- **Format before verify.** `ceru verify` fails when source is not canonical.
- **Run tests and verify after the last edit.** A passing check is not a
  passing gate; tests, formatting, and policy are part of verification.

## 4. Common failure patterns and fast diagnoses

| Symptom | Usually means | Do this |
|---|---|---|
| `E0201` type mismatch on numeric arg | literal defaulted to `i32` | suffix literal (`1i64`, `0u64`, `0.5f32`) or annotate local |
| `E0102 unknown static` | tried `Type.new()` on a user type | write a free constructor function; built-in `List.new()` etc. allowed |
| `E0102`/`E0105`/`E0112` names | unknown/ shadowed/ unused binding | check module imports; rename; prefix unused with `_` |
| `E0106` module mismatch | `module` path vs file path | match `src/<path>.ceru` exactly |
| `E0204` non-exhaustive match | missing enum/`Option`/`Result` arm | add arms or `_` |
| `E0210` optional chain/`??` | chained `?.` or non-Option left side | use `match`; ensure left is `Option` |
| `E0217` invalid conversion | lossy `as` | use `as?` + match, or explicit `.to_f64()`/`trunc_*` |
| `E0301` use after move | used `Text`/struct after move/take | `.clone()` before move, reorder last use, or borrow |
| `E0305`/`E0306` borrow conflict | mutation while shared borrow live or double `inout` | end borrow (last use) before mutate; avoid overlapping `inout` |
| `E0308` mutability | `let` receiver/argument for `inout`/mutating method | bind with `var`; pass `inout x` |
| `E0310` view stored/returned | stored `&place` or returned borrow | return owned value/`clone()`; keep view local |
| `E0402`/`E0403` contract | contract calls impure/allocating code | move computation into pure/simple expression; mark helper `@pure` if appropriate |
| `E0407`/`E0408` attributes | `@no_panic`/`@pure` reachable panic/arith/alloc | remove attribute or use non-panicking operations; B0 `@pure` rejects arithmetic |
| `E0501`/`E0502` capabilities | missing/denied capability | add narrow capability param; remove denied authority or adjust policy |
| `E0507` fake outside test | `Fake*.new()` in `main` | move test code into `test "..." { ... }` |
| `E0601`/`E0611`/`E0612` unsafe | foreign/raw/asm outside unsafe | wrap with `unsafe "why valid" { ... }` |
| `fmt` check fails in verify | unformatted source | run `ceru fmt` / `cerulean_format` |
| test runtime `R0007` on `FakeFs.with_file` | B0 harness limitation | use `var fs = FakeFs.new(); fs.write_text(...)` |

Full code meanings are in [`DIAGNOSTICS.md`](DIAGNOSTICS.md) and
`ceru explain --json`.

## 5. Test design checklist

- Unit tests: one `test "name" { ... }` per behavior and error branch; use
  `assert(cond)`/`assert(cond, "message")` with useful messages.
- Properties: `property "name" forall (x: i64, ...) { assume ...; assert ...; }`.
  Keep constraints easy for the generator (`assume x >= 0 && x <= 100`).
- Capabilities: pass fakes (`FakeFs` seeded with `write_text`, `FakeClock`,
  `FakeRng`, ...) only inside tests; never touch real home/network.
- Error paths: assert `.is_err()` and inspect the error variant where useful.
- Reproduce failures with `ceru test path --json --seed N` or MCP
  `cerulean_test` with `seed`.
- Avoid flaky input: no ambient clock/randomness/filesystem in tests.

## 6. Review and finish

Before reporting completion:

1. `cerulean_check` clean (or `ceru check ... --json`).
2. `cerulean_format` applied (`ceru fmt`), then `cerulean_verify` returns
   `"ok": true` (or `ceru verify ... --json`).
3. Relevant tests and properties pass; no tests deleted/weakened to pass.
4. No `unsafe`/foreign/intrinsics added without a contract and reason; run
   `cerulean_audit` when relevant.
5. Public API changed? Check `cerulean_doc` signatures and `ceru impact --since
   HEAD --json` for callers/affected tests; update them.
6. Report exactly what changed, the commands/tools run, and their results
   (including `"ok": true` verify output). Do not claim checks you did not run.

## 7. Working with existing code and trust tooling

- `ceru context <entry> --for <module>.<symbol>` returns signature, contracts,
  capabilities, callers/callees, tests, and hashes; use it before editing a
  symbol to avoid broad context dumps.
- `ceru doc <path> --agent --json` lists signatures/contracts/doc comments for
  a module or directory.
- `ceru impact --since <rev> --json <entry>` lists changed modules/symbols,
  callers, and affected tests (requires a git worktree).
- `ceru caps <entry> --json` and `ceru audit <entry> --json` expose authority
  and unsafe/foreign inventories.
- The compiler also exposes `ceru agent`, a JSON-RPC 2.0 server over stdio with
  `check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`,
  `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, and `restore`
  methods. The MCP server in `mcp/server.py` wraps the CLI/compiler for MCP
  clients; see [`spec/11-agent-interface.md`](../../spec/11-agent-interface.md)
  for the RPC method semantics.
- `ceru checkpoint` / `ceru restore` snapshot verified states locally;
  `identity`/`slice`/`patch`/`attest` provide the proof-carrying change protocol
  (identity hashes, standalone context slices, authority/trust-gated atomic
  patches, whole-program attestations). Normative details:
  [`spec/18-agent-trust.md`](../../spec/18-agent-trust.md). These tools prove
  staleness/integrity/authority declarations, not functional correctness.
- For large or risky edits, work in small verified steps; checkpoint after a
  green `ceru verify`; use `impact` before changing public signatures or
  contracts.

## 8. Command and environment notes

- Run CLI compiler commands from the Cerulean repository root so `std.*`
  resolves; otherwise pass `--stdlib /path/to/stdlib` to check/build/run/test/
  verify. The MCP server handles cwd automatically.
- `ceru check` and `ceru test` accept one path/directory; use `ceru verify` or
  MCP `cerulean_check` for multiple paths.
- Prefer JSON (`--json`) for machine parsing; human output is for quick reads.
- To run a program with argv or capture exact stdout/stderr, build and execute
  the binary (`ceru build entry --out /tmp/app && /tmp/app arg...`), or use MCP
  `cerulean_run` with `args`. `ceru run` executes without extra argv.
- `Proc.run` output capture and host-thread/foreign cases need `--link-c`
  (`link_c: true` in MCP); default builds are C-free static ELF when possible.
- The compiler's default backend falls back to C with a notice for unsupported
  forms; check `ceru doctor` if builds fail due to missing `cc`/`llc`/Node.
- Never use `npm`, `bun`, `cargo`, or `make` as part of this repository's
  workflow unless a task explicitly requires them; the MCP server has no
  third-party dependencies.
