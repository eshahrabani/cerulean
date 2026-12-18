# Cerulean cheat sheet (v0.1, self-hosted B0)

Everything an agent needs for a first working program. Details are in the other
guide files. If you use MCP, call `cerulean_guide("cheatsheet")` to get this.

## Minimal program

```cerulean
module main;

fn main(_caps: Caps) {
    print("hello, cerulean");
}
```

A file's `module` declaration must match its path under `src/`:
`src/main.ceru` -> `module main;`, `src/io/net.ceru` -> `module io.net;`.
A file outside `src/` uses its file stem (`hello.ceru` -> `module hello;`).

Infallible and fallible entry points:

```cerulean
module entrypoints;

fn helper() -> i64 {
    return 41;
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let value = helper() + 1i64;
    print(f"value={value}");
    return Ok(());
}
```

## Commands

```bash
./ceru check path/to/file.ceru --json   # diagnostics JSON (exit 1 on errors)
./ceru check path/to/src                # directory check
./ceru fmt path/to/file.ceru            # rewrite canonical form
./ceru fmt --check --json path/...      # check formatting (multi-path)
./ceru run path/to/file.ceru --out /tmp/prog
./ceru test path/to/file.ceru --json    # unit + property tests
./ceru verify path/... --json           # fmt+check+contracts+tests+policy (multi-path)
./ceru explain E0301 --json             # meaning of a diagnostic code
./ceru fix --dry-run --json path        # structured fixes from checker
./ceru doc path --agent --json          # API signatures/contracts
./ceru context path --for mod.fn --format json
./ceru caps path --json                 # capability graph
./ceru audit path --json                # unsafe/foreign/caps inventory
```

Run compiler commands with the repository root as cwd (or pass
`--stdlib /path/to/stdlib` to check/build/run/test/verify) so `std.*` imports
resolve. From another directory, invoke the absolute `/path/to/ceru` launcher.

## Declarations

```cerulean
module syntax;

import std.math;
import std.text;

const LIMIT: i64 = 100;
type Count = i64;

struct Point {
    pub x: i64,
    pub y: i64,
}

enum Route {
    Direct,
    Via { hops: usize },
    Pair(i64, i64),
}

interface Area {
    fn area(self) -> f64;
}

impl Area for Square {
    fn area(self) -> f64 {
        return self.side * self.side;
    }
}

struct Square {
    side: f64,
}

fn add(a: i64, b: i64) -> i64
  requires a >= 0
  ensures result >= a
{
    return a + b;
}

fn main(_caps: Caps) {
    let p = Point { x: 1, y: 2 };
    let _route = Route.Via { hops: 2 };
    let count: Count = LIMIT;
    let sq = Square { side: 3.0 };
    print(f"{add(2i64, 3i64)} {p.x} {count} {sq.area()} {math.sqrt(4.0)} {text.trim(" x ")}");
}
```

- `pub` exposes an item or field across modules. There is no `pub(crate)`.
- Functions are free functions or `impl` methods. **No user static/associated
  functions** (`Type.new` is only built in for `List`, `Map`, `Set`, `Bytes`,
  `Fake*`, etc.).
- Methods: `fn m(self)` shared receiver, `fn m(inout self)` mutates receiver,
  `fn m(take self)` consumes it.
- `impl Interface for Type { ... }` implements interfaces; `dyn Interface` is a
  value type; generic bounds use `T: Interface`.
- Attributes sit above items: `@derive(Clone, Eq, Hash, Ord, Default)`,
  `@pure`, `@no_alloc`, `@no_panic`, `@must_use`, `@deprecated("...")`,
  `@allow(W0103, "reason")`, `@repr("C")`,
  `@cfg(target_os = "linux", feature = "x")`, `@fastmath`, `@unchecked("reason")`.
- `///` doc comments are extracted by `ceru doc`.

## Types

| Type | Meaning / notes |
|---|---|
| `bool`, `char` | `char` is a character literal type; most text APIs use one-character `Text`, not `char`. |
| `i8 i16 i32 i64 isize`, `u8 u16 u32 u64 usize` | Integer widths. Literals default to `i32`; suffix with `1i64`, `0xffu8`, etc. No implicit conversions. |
| `f32`, `f64` | IEEE-754; literals default to `f64`; suffix `0.5f32`. |
| `Text` | Owned immutable UTF-8 string. `"..."`, raw `r"..."` (may span lines, no escapes or `"`), `f"...{expr}..."`. `+` concatenates. |
| `Bytes` | Owned mutable byte buffer; `Bytes.new()`, `Bytes.from_utf8(s)`, `.push(u8)`, `.get(i)`, `.len()`, `.to_text()`. |
| `()` | Unit type. |
| `T?` | Sugar for `Option[T]`: `None`, `Some(v)`. |
| `Result[T, E]` | `Ok(v)`, `Err(e)`. |
| `[T]` | Borrowed slice (read-only view). `[T; N]` fixed array. |
| `List[T]` | Owned growable list; `List.new()`, `List.filled(n, value)`. |
| `Map[K, V]` | Owned map; `Map.new()`, `.insert(k, v)`, `.get(k)` -> `Option[V]`, `.keys()` -> `[K]`, `.values()` -> `[V]`. |
| `Set[T]` | Owned set; `.insert`, `.contains`, `.remove`, `.len`. |
| `(T, U)` | Tuple; destructure with `let (a, b) = ...;`. |
| `fn(T) -> U` | Function value / closure type. |
| `dyn Interface` | Runtime-dispatched interface value. |
| `unknown` | Closed dynamic data from FFI/JSON; narrow with `is` or `as?` before use. |
| `*const T`, `*mut T`, `extern "C" fn(...) -> ...` | Raw/FFI types; operations require `unsafe "reason" { ... }`. |
| `Caps`, `Fs`, `Net`, `Proc`, `Env`, `Clock`, `Rng`, `Spawn`, `Args`, `Stdin`, `Gpu` | Capabilities and the bundle. |

## Statements and expressions

- `let x = expr;` immutable; `var x = expr;` mutable. Optional annotation:
  `let xs: List[i64] = List.new();` (needed for empty/ambiguous collections).
- Deferred initialization is allowed: `let x: i64; if (c) { x = 1; } else { x = 2; }`.
- Tuple destructuring: `let (q, r) = divmod(17, 5);`. `_` ignores a value.
- `x = v;`, `x += v;`, `x -= v;`, `x *= v;`, `x /= v;`, `x %= v;`. There is
  no `++`/`--`.
- Conditions require `bool` and parentheses: `if (x > 0) { ... } else { ... }`,
  `while (i < n) { ... }`, `for (x in xs) { ... }`, `loop { break; }`.
- `if` and `match` are expressions; the last expression of a block is its
  value. Statements end in `;`; block-like statements (`if`, `match`, `while`,
  `for`, `loop`, `unsafe`) do not take a semicolon when used as statements.
- `match (value) { Pattern => expr, ... }` is exhaustive; arms end with `,`.
  Patterns: `_`, literals, ranges `1..=5`, tuples `(a, b)`, enum variants
  `Route.Via { hops }`, `Some(x)`, `Ok(v)`, type patterns (`Text(t)`, `Int(n)`,
  `Bool(b)`, `Float(f)`, `Bytes(b)`, `List(xs)`, `Map(m)`), guards
  `x if x > 10 => ...`.
- Closures: `|x| x + 1`, `|a, b| { let s = a + b; s }`, `|| 0`,
  `move |x| x + offset`. Functions are called indirectly through `fn(...)`-typed
  values.
- `unsafe "reason" { ... }` is required for foreign calls, raw pointers,
  `as!`, `static mut`, and inline assembly. The reason must be non-empty.
- `async fn f() -> T { ... }` and `await expr` work inside async functions
  (`async fn main` is allowed). B0 lowers async/await synchronously.
- `try expr` propagates `Err` early; the function must return `Result[_, E]`
  with matching error type (or `dyn Error` at the entry). Use
  `.map_err(MyError.Io)` to convert.
- `??` coalesces `Option`: `opt ?? fallback`. `?.` optional access exists but
  chaining is fragile in B0; prefer `match`.
- Casts: `x as T` is lossless only; `x as? T` returns `Option[T]` for checked
  narrowing; `x as! T` is unchecked and only allowed inside `unsafe`.
  Integer conversions: `x.to_f64()`, `f.to_f32()`, `f.trunc_i64()`,
  `f.to_bits()/from_bits`; see `LANGUAGE.md`.
- No implicit numerics: `1u8 + 1u32` is an error. Make both sides the same type.

## Errors and options

```cerulean
module errors_options;

enum LoadError {
    Missing,
    Bad { value: i64 },
}

fn get(values: [i64], index: usize) -> Result[i64, LoadError] {
    return match (values.get(index)) {
        Some(v) => Ok(v),
        None => Err(LoadError.Missing),
    };
}

fn find_text(v: Text?) -> Text {
    return match (v) {
        Some(s) => s.clone(),
        None => "none",
    };
}

fn main(_caps: Caps) -> Result[(), dyn Error] {
    let values = [10i64, 20i64];
    let v = try get(values, 1);
    print(f"{v} {find_text(Some("x"))}");
    return Ok(());
}
```

Useful `Option`/`Result` methods: `.is_some()`, `.is_none()`, `.unwrap_or(v)`,
`.unwrap_or_else(|| ...)`, `.map(|v| ...)`, `.and_then(|v| ...)`,
`.is_ok()`, `.is_err()`, `.map_err(|e| ...)`, `.ok()`, `.err()`,
`.unwrap()`, `.expect("...")`. `unwrap`/`expect` panic; `@no_panic` rejects them,
library-code use warns as `W0103`, and `ceru verify` promotes that warning to
an error.

Built-in error carrier structs: `ParseError { message: Text }`,
`IoError { message: Text }`, plus `ProcError`, `NetError`, `GpuError`,
`TaskError`. Define your own `enum`/`struct` error types for APIs.

## Collections and text

```cerulean
module collections_quick;

fn main(_caps: Caps) {
    var xs: List[i64] = List.new();
    xs.push(3i64);
    xs.push(1i64);
    xs.set(1, 2i64);
    let first = xs.get(0) ?? 0i64;        // safe -> Option
    let direct = xs[0];                   // panics if out of bounds
    xs.sort();
    xs.reverse();

    var m: Map[Text, i64] = Map.new();
    m.insert("a", 1i64);
    let has = m.contains_key("a");
    for (key in m.keys()) {
        let value = m.get(key) ?? 0i64;
        print(f"{key}={value}");
    }

    var s: Set[Text] = Set.new();
    s.insert("x");
    let present = s.contains("x");

    let text = "  hello, world  ";
    let clean = text.trim();
    let pieces = clean.split(", ");
    let chars = clean.chars();
    let bytes = clean.bytes();
    print(f"{first} {direct} {has} {present} {pieces.len()} {chars.len()} {bytes.len()}");
}
```

`Text`: `.len()` (code points), `.byte_len()` (bytes), `.is_empty()`,
`.trim()`, `.trim_start()`, `.trim_end()`, `.to_upper()`, `.to_lower()`,
`.contains(s)`, `.starts_with(s)`, `.ends_with(s)`, `.split(sep)`,
`.chars()`, `.graphemes()`, `.lines()`, `.bytes()`, `.find(s) -> Option[usize]`,
`.replace(a, b)`, `.slice(start, end)` (byte offsets in B0),
`.parse_i64()/parse_u64()/parse_f64() -> Result[_, ParseError]`, `.clone()`.
Text is not indexable by integer; use `.bytes()`, `.chars()`, or slicing.

`List`: `.push`, `.pop() -> Option[T]`, `.get(i) -> Option[T]`, `.set(i, v)`,
`.insert(i, v)`, `.remove(i) -> T`, `.len()`, `.is_empty()`, `.contains(v)`,
`.clear()`, `.clone()`, `.sort()`, `.reverse()`, `.append(other)`,
`.split_at(n) -> ([T], [T])`.

`Bytes`: `.push(u8)`, `.get(i) -> Option[u8]`, `.len()`, `.is_empty()`,
`.clone()`, `.to_text() -> Result[Text, IoError]`.

`Map`: `.insert(k, v) -> Option[V]`, `.get(k) -> Option[V]`,
`.remove(k) -> Option[V]`, `.contains_key(k)`, `.keys() -> [K]`,
`.values() -> [V]`, `.len()`, `.is_empty()`, `.clear()`, `.clone()`.

`Set`: `.insert(v) -> bool`, `.contains(v) -> bool`, `.remove(v) -> bool`,
`.len()`, `.is_empty()`, `.clear()`, `.clone()`.

## Ownership in one table

| Declaration | Call site | Meaning |
|---|---|---|
| `fn f(x: T)` | `f(x)` | Shared borrow for the call; caller keeps ownership. |
| `fn f(x: inout T)` | `f(inout x)` | Exclusive borrow; `x` must be a `var` place. |
| `fn f(x: take T)` | `f(take x)` | Moves ownership; `x` becomes unusable. |
| `fn m(self)` | `x.m()` | Shared receiver. |
| `fn m(inout self)` | `x.m()` | Mutating receiver; `x` must be a `var` place. |
| `fn m(take self)` | `x.m()` | Consumes receiver. |

- Default parameters are shared borrows; a callee cannot mutate or store them.
- `let first = &names[0];` creates a read-only local view; it ends at its last
  use, allowing later mutation. Views cannot be returned, stored in fields or
  collections, rebound, or captured by escaping closures.
- `let x = y;` on a move-only type moves `y`; use `y.clone()` to copy a `Text`,
  `Bytes`, `List`, `Map`, or struct explicitly. A POD struct marked
  `@derive(Copy)` is copied instead of moved.
- To return `Text` from a `[Text]` slice, use `xs.get(i) ?? ""` or
  `xs[i].clone()`. B0 may accept some raw slice-index returns that the full
  specification forbids; return owned values/clones so code stays portable.
- `Drop` impls run in B0: `impl Drop for Handle { fn drop(inout self) { ... } }`.

## Capabilities

`main(caps: Caps)` exposes fields: `fs: Fs`, `net: Net`, `clock: Clock`,
`rng: Rng`, `env: Env`, `proc: Proc`, `spawn: Spawn`, `args: Args`,
`stdin: Stdin`, `gpu: Gpu`. Pass only what a function needs:

```cerulean
module capability_quick;

fn read_len(fs: Fs, path: Text) -> Result[usize, IoError] {
    let text = try fs.read_text(path);
    return Ok(text.byte_len());
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let fs = try caps.fs.scope("build");
    try fs.write_text("example.txt", "hello\n");
    let n = try read_len(fs, "example.txt");
    print(f"{n}");
    return Ok(());
}
```

- Attenuation: `caps.fs.scope("dir/")`, `caps.net.scope(host, port)`,
  `caps.env.scope(["APP_"])`, `caps.proc.scope(["git"])`,
  `caps.spawn.limited(4)`, `caps.gpu.scope(bytes)`.
- Tests use fakes: `FakeFs.new()`, `FakeClock.new()`, `FakeRng.new()`,
  `FakeEnv.new()`, `FakeArgs.new()`, `FakeNet.new()`, `FakeProc.new()`,
  `FakeStdin.new()`, `FakeGpu.new()`. Fakes can only be constructed inside
  `test` blocks (`E0507`). Seed `FakeFs` with
  `var fs = FakeFs.new(); fs.write_text("a.txt", "data");`; avoid
  `FakeFs.with_file` in B0 (it raises `R0007` at runtime in the test harness).
- Policy: `ceru check --deny net,env`, `ceru verify --deny proc`,
  `ceru caps path --json`, `ceru audit path --json`, `ceru run --sandbox`.

## Contracts and tests

```cerulean
module contract_quick;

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

struct Port {
    value: u16,
    invariant value > 0,
}

test "clamp stays in range" {
    assert(clamp(10i64, 0i64, 5i64) == 5i64);
}

property "clamp is bounded" forall (x: i64, lo: i64, hi: i64) {
    assume lo <= hi;
    let v = clamp(x, lo, hi);
    assert(v >= lo && v <= hi);
}

fn main(_caps: Caps) {
    let p = Port { value: 8080 };
    print(f"{p.value} {clamp(10i64, 0i64, 5i64)}");
}
```

- `requires` = caller obligation; `ensures` = callee obligation; use `old(expr)`
  for the entry value and `result` for the return value; `implies` is boolean
  implication. Contracts are runtime-checked in native builds (violations print
  `cerulean: contract failed` and exit non-zero).
- Struct field `invariant expr,` is checked on construction and after public
  mutating methods.
- `test "name" { ... }` and `property "name" forall (a: i64, ...) { assume ...; assert ...; }`.
  `assume` constrains generated inputs; `assert(cond)` or `assert(cond, "msg")`.
- Analyses: `@pure`, `@no_alloc`, `@no_panic` are call-graph fixpoint checks
  (`E0406`–`E0408`). `ceru prove file --json` proves straight-line linear
  contracts and returns `proved`, structured counterexample, or `unknown`.
- Do not use `unsafe` or delete tests/contracts to make verification pass.

## Standard library quick picks

`import std.math;` -> `math.sqrt(x)`, `math.pow(x, y)`, `math.PI`.
`import std.text;` -> `text.join(parts, sep)`, `text.trim(s)`,
`text.replace(s, a, b)`, `text.parse_i64(s)`, `text.pad_left(s, w, " ")`.
`import std.collections;` -> `collections.sum_i64(xs)`,
`collections.max_i64(xs)`, `collections.reverse_i64(inout list)`.
`import std.sort;` -> `sort.sort_i64(inout list)`, `sort.binary_search_i64`.
`import std.path;` -> `path.join`, `path.basename`, `path.dirname`,
`path.extension`, `path.stem`.
`import std.encoding;` -> `encoding.hex_encode(bytes)`,
`encoding.hex_decode(text)`, `encoding.base64_encode(bytes)`.
`import std.json;` -> `json.parse(text)`, `json.stringify(value)`,
`json.get(value, key)`, `json.at(value, index)`.
`import std.fs;` -> `fs.read_text(cap, path)`, `fs.write_text(cap, path, data)`,
`fs.scoped(cap, root)`, `fs.append_text`.
`import std.args;` -> `args.get(caps.args, i)`, `args.has_flag(caps.args, "--x")`.
`import std.env;` -> `env.get(caps.env, "KEY")`, `env.get_or(...)`.
`import std.time;` -> `time.seconds(1)`, `time.now(clock)`, `time.sleep(clock, d)`.
`import std.random;` -> `random.next_bounded(rng, n)`, `random.shuffle_i64`.
`import std.proc;` -> `proc.run(caps.proc, "/bin/echo", ["hi"])` (use `--link-c`).
`import std.net;`, `import std.http;` -> TCP/HTTP model and `http.fetch(net, url)`.
`import std.log;` -> `log.info(clock, "msg")`.
`import std.testing;` -> `testing.assert_eq_i64(actual, expected)`.
`import std.simd;`, `std.gpu`, `std.sys`, `std.io`, `std.core`, `std.interop`,
`std.gui`, `std.media` also exist; see `STDLIB.md` and `STDLIB_API.md`.
`std.raw` and `std.platform` are unsafe intrinsic boundaries; do not call them
directly from safe application code. There is no ambient `Raw.*`.

## Agent checklist before saying "done"

1. `module` paths match files; imports are used; no dead private items.
2. `cerulean_format` / `ceru fmt` run; `cerulean_check` clean.
3. Tests/properties added or updated and passing (`cerulean_test`).
4. `cerulean_verify` passes (format, names, types, ownership, capabilities,
   contracts, tests, policy).
5. No `unsafe`, `unwrap`, or test/contract weakening added just to pass.
6. Report exact commands run and their results.
