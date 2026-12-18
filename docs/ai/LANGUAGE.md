# Cerulean language reference (B0 compiler)

This is the practical language reference for writing Cerulean with the
self-hosted B0 compiler (`./ceru`). It covers everything accepted by the compiler
and calls out where B0 is narrower than the normative specification under
[`spec/`](../../spec). When a snippet here and the compiler disagree, the
compiler is what runs; when the compiler and the specification disagree, B0 is
partial and the specification remains the normative target.

## 1. Source files and modules

- UTF-8 source; declarations only (no top-level statements).
- One file is one module. The first non-attribute declaration must be
  `module <path>;` and must match the file path under `src/` (or the file stem
  outside `src/`):
  - `src/main.ceru` -> `module main;`
  - `src/util/text.ceru` -> `module util.text;`
  - `/tmp/hello.ceru` -> `module hello;`
  - mismatch: `E0106`.
- Identifiers are ASCII `[A-Za-z_][A-Za-z0-9_]*`. Naming conventions are
  enforced (`E0113`): modules/files `lower_snake_case`; values, functions,
  parameters `lower_snake_case`; types, interfaces, enum variants
  `UpperCamelCase`; constants/statics `SCREAMING_SNAKE_CASE`.
- Comments: `//` line, `/* ... */` block (non-nesting), `///` doc comments.
- Imports: `import path.to.module;` binds the last segment. There are no
  aliases, wildcard imports, symbol imports, or re-exports. Unused imports are
  errors (`E0107`); import cycles are errors (`E0104`).
- Visibility: `pub` exposes an item/field outside its module; items and fields
  are private by default. There is no `pub(crate)`. B0 enforces private
  cross-module functions (`E0111`) but does not reliably reject private field
  access; mark fields `pub` only when they are API and do not rely on B0 field
  privacy.
- Entry point: an executable has `fn main(_caps: Caps)` (infallible) or
  `fn main(caps: Caps) -> Result[(), dyn Error]` (fallible), or a narrower
  concrete error type. `fn main()` with no parameter also compiles in B0, but
  preferred code takes `Caps`. Libraries have no `main`.
- No shadowing: a local, parameter, or match-pattern binding may not reuse an
  enclosing/local/item name (`E0105`). Unused locals and parameters are errors
  (`E0112`); prefix intentionally unused names with `_` (`_caps`, `_unused`).
  Unused private items are errors (`E0116`); `pub` items are not flagged.
- Statements after a terminating statement are `E0115`; all paths must return
  a value (`E0209`); definite initialization is checked (`E0302`, `E0312`).

## 2. Lexical elements

| Form | Examples / rules |
|---|---|
| Booleans | `true`, `false` |
| Integers | `123`, `1_000`, `0xFF`, `0b1010`, `0o755`; suffixes `i8 i16 i32 i64 isize u8 u16 u32 u64 usize`. Default type `i32`. |
| Floats | `1.0`, `1e9`, `0.5f32`; suffixes `f32`, `f64`. Default type `f64`. |
| Character | `'a'`, `'\n'`, `'\u{1F600}'` (type `char`; most text APIs use one-character `Text`, not `char`). |
| Text | `"..."` single line; escapes `\n \t \r \\ \" \0 \u{...}`. `+` concatenates `Text`. |
| Raw text | `r"..."` no escapes; may span lines (line endings normalize to LF); ends at the first following `"`. |
| Interpolated text | `f"...{expr}..."`; `{{` and `}}` are literal braces; single line. Use `f"{x}"` instead of printf-style formatting. |
| Bytes literal | `b"..."` ASCII only with `\xNN` escapes; also `Bytes.from_utf8("...")` and `Bytes.new()`. |
| Comments | `//`, `/* ... */`, `///` doc comments extracted by `ceru doc`. |

Keywords and reserved words include `as async await break const continue dyn
else enum false fn for foreign if impl import in inout interface is let loop
match module move pub requires ensures invariant return self static struct take
test property forall true try type unsafe unknown var while`, plus primitive
type names (`bool char i8..u64 isize usize f32 f64 Text Bytes Option Result List
Map Set Never`) and prelude names (`Some None Ok Err print eprint assert assume
panic`). Contextual words: `include link code end C C++ Rust Asm old result
implies mut`.

Check `spec/04-lexical-and-syntax.md` for the complete lexical rules. B0
accepts `@cfg` attributes and inactive `@cfg` items are skipped before checking.

## 3. Declarations

### Functions and contracts

```cerulean
pub fn add(a: i64, b: i64) -> i64
  requires a >= 0 && b >= 0
  ensures result >= a
{
    return a + b;
}
```

- Every parameter and return type is explicit; return type `()` may be omitted
  on `fn f() { ... }` style declarations (`fn main(_caps: Caps)`).
- Contracts (`requires` / `ensures`) follow the return type and precede the
  body. See [`CONTRACTS.md`](CONTRACTS.md).
- `async fn` and `await` are accepted; B0 lowers async/await synchronously.
- `unsafe fn` requires callers to use `unsafe "reason" { ... }`.
- Function values have type `fn(T, U) -> V`. There are no variadics, default
  arguments, overloading, or methods declared inside structs.

### Structs and invariants

```cerulean
pub struct Point {
    pub x: i64,
    pub y: i64,
}
```

- Fields are named; newtypes use a named field (`struct UserId { value: u64 }`).
- Struct literals use `Point { x: 1, y: 2 }` (trailing comma allowed).
- Structs may include a field `invariant expr,` inside the braces; invariants
  are checked after construction and after public mutating methods.
- User structs are move-only unless copied explicitly; use `.clone()` when the
  type derives `Clone`, or reconstruct the value.
- `@derive(Clone, Eq, Hash, Ord, Default)` generates `.clone()`, `.eq(other)`,
  `.hash()`, `.cmp(other)` and `Type.default()`; `@derive(Copy)` makes a POD
  struct bitwise-copyable instead of move-only (verified in B0).

### Enums and patterns

```cerulean
pub enum Route {
    Direct,
    Via { hops: usize },
    Pair(i64, i64),
}
```

- Variants are unit, named-field (`Route.Via { hops: 2 }`), or positional
  (`Route.Pair(1, 2)`).
- Matching must be exhaustive over known enums, `Option`, and `Result`
  (`E0204`). Wildcard `_` is allowed.

### Interfaces, impls, generics

```cerulean
pub interface Area {
    fn area(self) -> f64;
}

pub struct Square {
    side: f64,
}

impl Area for Square {
    fn area(self) -> f64 {
        return self.side * self.side;
    }
}

pub fn measure[T: Area](shape: T) -> f64 {
    return shape.area();
}
```

- `impl Type { ... }` adds inherent methods; `impl Interface for Type { ... }`
  implements an interface. One impl per interface/type per program; impls live
  with the type or interface (orphan/incoherent impls are `E0109`/`E0110`).
- Methods take `self`, `inout self`, or `take self`. A `var` receiver is
  required for `inout self`; `take self` consumes the receiver.
- **No user static/associated functions:** `Counter.new()` on a user type is
  `E0102 unknown static`. Write a free function (`fn new_counter(...) -> Counter`).
  Built-in constructors exist for `List.new()`, `List.filled(n, v)`,
  `List.with_capacity(n)`, `Map.new()`, `Map.with_capacity(n)`, `Set.new()`,
  `Bytes.new()`, `Bytes.from_utf8(s)`, `Text.from_utf8(bytes)`, `s.to_text()`
  on bytes, and `Fake*` / `OpenMode` / `CString` constructors.
- Generics use square brackets: `struct Box[T] { value: T }`,
  `fn identity[T](v: T) -> T`, `T: Interface + Other`. Call arguments are
  inferred; there is no turbofish (`::<T>` is invalid). Annotate a binding when
  inference is ambiguous: `let xs: List[i64] = List.new();`.
- `impl Box[i64] { ... }` is accepted for concrete generic instantiations.
- `dyn Interface` is an object-safe interface value; `take self` methods are
  not callable on `dyn` values. Generic bounds and interface conformance are
  checked (`E0207`, `E0208`, interface signature mismatch).
- Interfaces cannot be implemented for `dyn` values; there is no inheritance.

### Type aliases, constants, statics, foreign, tests

- `type UserId = u64;` is transparent.
- `const NAME: T = expr;` is immutable, module-scoped; must be used (or `pub`).
- `static` is immutable; `static mut` is unsafe (`unsafe` block required).
- `foreign "c" name { ... }` declares FFI (see §11 below and
  [`spec/10-foreign-and-asm.md`](../../spec/10-foreign-and-asm.md)); `foreign "intrinsic"` declares intrinsics and
  is reserved for `std.raw`/`std.platform` wrappers. There is no ambient
  `Raw.*`.
- `test "name" { ... }` and `property "name" forall (a: T, ...) { ... }` are
  top-level declarations. See [`CONTRACTS.md`](CONTRACTS.md).

### Attributes

Attributes start with `@` and may precede the module or items:

| Attribute | Effect in B0 |
|---|---|
| `@derive(Clone, Eq, Hash, Ord, Default)` | Closed-set generated methods; `Default` enables `Type.default()`. |
| `@cfg(key = "value", ...)` | Compile-time filtering; keys `target_arch`, `target_os`, `target_family`, `feature`, `debug`, `test`. Inactive items are ignored. |
| `@pure` | Call-graph check: no capabilities, allocation, formatting, closures, checked arithmetic (`+ - * / % << >>`), indexing, `unwrap`/`expect`/`panic`/`trunc_*`, I/O, or calls to impure functions (`E0408`, `E0505`). |
| `@no_alloc` | Rejects allocation reachable through calls (`List`/`Map`/`Set`/`Bytes` creation, clone, formatting, closures, foreign calls, ...) (`E0406`). |
| `@no_panic` | Rejects panicking operations reachable through calls (`E0407`). |
| `@must_use` | Ignoring the result produces a warning (`W0102`), promoted by policy. |
| `@deprecated("msg")` | Use produces `W0101`. |
| `@allow(W0103, "reason")` | Suppresses a specific warning code with an audited reason. |
| `@repr("C")` | Declares C layout for FFI structs/enums. |
| `@unchecked("reason")` | Audited elision of private contract checks; reason required. |
| `@fastmath` | Recorded across backends; B0 applies relaxations only in the machine backend. |
| `@inline`, `@cold` | Optimization hints. |

## 4. Types and values

### Primitives and numbers

- Integers: `i8 i16 i32 i64 isize u8 u16 u32 u64 usize`; floats: `f32 f64`;
  `bool`, `char`, `()`.
- Literals default to `i32` / `f64`. There are **no implicit numeric
  conversions**: `1u8 + 1u32` is a type error. Use matching types or explicit
  conversions.
- Safe integer arithmetic (`+ - * / % << >>`) traps on overflow, division by
  zero, or invalid shifts; indexing panics out of bounds. Use `.get(i)` for a
  safe `Option[T]`.
- `as` is only for lossless conversions (`small as i64`, `u8 as u32`, `f32 as
  f64`); lossy conversions are `E0217`. `as?` returns `Option[T]` for checked
  narrowing (`value as? u16`). `as!` is unchecked and only allowed inside
  `unsafe`. Explicit methods: `x.to_f64()`, `x.to_f32()`,
  `f.to_f32()`, `f.trunc_i64()` (and `trunc_i8`..`trunc_u64`), `f.to_bits()`,
  `f32.from_bits(bits)`, `f64.from_bits(bits)`, `f.is_nan()`,
  `f.is_infinite()`, `f.is_finite()`.
- Floating-point defaults are IEEE-754; `@fastmath` is opt-in and never implied
  by `--release`.

### Text and Bytes

| Expression | Result / notes |
|---|---|
| `"abc"`, `r"raw"`, `f"{x}"` | `Text` (owned immutable UTF-8) |
| `text.len()` | number of Unicode code points (`usize`) |
| `text.byte_len()` | UTF-8 byte length (`usize`) |
| `text.is_empty()` | `bool` |
| `text.bytes()` / `.as_bytes()` | `Bytes` view/copy of the UTF-8 bytes |
| `text.chars()` | `List[Text]` of single Unicode code points |
| `text.graphemes()` | `List[Text]` of extended grapheme clusters |
| `text.split(sep)` | `List[Text]`; `sep == ""` yields chars |
| `text.lines()` | `List[Text]` split on `"\n"` |
| `text.trim()`, `.trim_start()`, `.trim_end()` | `Text` |
| `text.to_upper()`, `.to_lower()` | `Text` |
| `text.contains(s)`, `.starts_with(s)`, `.ends_with(s)` | `bool` |
| `text.find(s)` | `Option[usize]` (byte offset) |
| `text.replace(a, b)` | `Text` |
| `text.slice(start, end)`, `.substring(start, end)` | B0 uses byte offsets; may split UTF-8 code points! Prefer `.chars()`/`std.text` for non-ASCII. |
| `text.parse_i64()`, `.parse_u64()`, `.parse_f64()` | `Result[T, ParseError]` |
| `text.clone()` | explicit copy (Text is move-only) |
| `Bytes.new()`, `Bytes.from_utf8(s)` | `Bytes` (owned mutable) |
| `bytes.push(u8)`, `.get(i) -> Option[u8]`, `.len()`, `.is_empty()`, `.clone()` | byte operations |
| `bytes.to_text()` | `Result[Text, IoError]` (validates UTF-8) |
| `b"a\x00b"` | `Bytes` literal (single line, ASCII + `\xNN`) |

`Text` is not indexable by integer; use `.bytes()`, `.chars()`, or `.get` on the
resulting `List`/`Bytes`. `Text + Text` concatenates; formatting a value uses
`f"{value}"`.

### Collections, arrays, slices, tuples

- Arrays: `[T; N]`; literals `[1, 2, 3]`. Type must be inferable: annotate
  `let xs: List[i64] = List.new();` for empty collections or ambiguous literals
  (`[1i64, 2]`, `1u8`).
- Slices: `[T]` is a borrowed read-only view; an array or list-like value can
  be passed where `[T]` is expected (`fn sum(xs: [i64]) -> i64`).
- `List[T]` is owned and growable; `Map[K, V]` and `Set[T]` are owned hash
  collections (ordered iteration of map keys is by insertion/keys order returned
  by the runtime; do not rely on cross-backend hash order if determinism
  matters—sort keys first).
- Tuples: `(T, U)`, literals `(1, "two")`, destructuring `let (a, b) = ...;`.
  Functions return one value; return a tuple for multiple results.
- Methods (verified signatures):

| Receiver | Methods |
|---|---|
| `List[T]` | `.push(v)`, `.pop() -> Option[T]`, `.get(i) -> Option[T]`, `.set(i, v)`, `.insert(i, v)`, `.remove(i) -> T`, `.len()`, `.is_empty()`, `.contains(v)`, `.clear()`, `.clone()`, `.sort()`, `.reverse()`, `.append(other)`, `.split_at(n) -> ([T], [T])` |
| `Map[K, V]` | `.insert(k, v) -> Option[V]`, `.get(k) -> Option[V]`, `.remove(k) -> Option[V]`, `.contains_key(k)`, `.keys() -> [K]`, `.values() -> [V]`, `.len()`, `.is_empty()`, `.clear()`, `.clone()` |
| `Set[T]` | `.insert(v) -> bool`, `.contains(v) -> bool`, `.remove(v) -> bool`, `.len()`, `.is_empty()`, `.clear()`, `.clone()` |
| slices/arrays/`List` | `.len()`, `.is_empty()`, `.get(i) -> Option[T]`, indexing `xs[i]` (panics on OOB), `.split_at(n)` (list), `.clone()` (list), iteration `for (x in xs)` |

- Lists and maps are move-only values; pass `inout` to mutate through a
  function (`fn fill(xs: inout List[i64])`), or call methods on a `var` local.
- `for (x in xs)` iterates by shared reference/value in B0; mutating the loop
  binding does not update the collection. Use an index loop:
  `var i = 0usize; while (i < xs.len()) { xs.set(i, new); i += 1; }` or
  `for (i in 0..xs.len()) { ... }`.

### Option, Result, and combinators

- `T?` is `Option[T]`: `None`, `Some(value)`.
- `Result[T, E]`: `Ok(value)`, `Err(error)`.
- Methods: `Option`: `.is_some()`, `.is_none()`, `.unwrap()`,
  `.expect("msg")`, `.unwrap_or(default)`, `.unwrap_or_else(|| ...)`,
  `.map(|v| ...)`, `.and_then(|v| ...)`. `Result`: `.is_ok()`, `.is_err()`,
  `.unwrap()`, `.unwrap_err()`, `.expect("msg")`, `.unwrap_or(default)`,
  `.unwrap_or_else(|e| ...)`, `.map(|v| ...)`, `.map_err(|e| ...)`,
  `.and_then(|v| ...)`, `.ok() -> Option[T]`, `.err() -> Option[E]`.
- `??` unwraps `Option` with a fallback; `?.` optional field/method access is
  supported in simple cases but deep chains are unreliable in B0—prefer
  `match`.
- `try expr` is prefix propagation. The enclosing function must return
  `Result[_, E]` with the same error type, or `dyn Error` at an entry boundary;
  convert with `.map_err(...)`. `try` also runs drops for live locals.
- `unwrap()` / `expect("...")` panic; `@no_panic` rejects them and library-code
  use produces warning `W0103`.
- Built-in error carriers include `ParseError { message: Text }` and
  `IoError { message: Text }` (also `ProcError`, `NetError`, `GpuError`,
  `TaskError`, `JoinError`). Define your own enum/struct errors for library
  APIs and convert at boundaries.

### `unknown` (dynamic external data)

`unknown` is a closed dynamic value used for JSON/FFI/untrusted input. It
supports `is` type tests with flow narrowing, `as?` checked casts, `match` type
patterns (`Text(t)`, `Int(n)`, `Bool(b)`, `Float(f)`, `Bytes(b)`, `List(xs)`,
`Map(m)`), equality, and formatting. It does not support field access,
indexing, arithmetic, or calls without narrowing. There is no `any` and no
reflection/`eval`. `dyn Interface` is a type-checked interface value, not
`unknown`; narrowing does not apply.

```cerulean
module unknown_demo;

fn describe(v: unknown) -> Text {
    if (v is Text) {
        return v;
    }
    return match (v) {
        Int(n) => f"int {n}",
        Bool(flag) => if (flag) { "true" } else { "false" },
        _ => "other",
    };
}

fn main(_caps: Caps) {
    print(f"{describe(Text("hi"))} {describe(Int(7))} {describe(Bool(true))}");
}
```

### Function values and closures

- Type `fn(T, U) -> V`. Functions can be passed and stored in locals/fields.
- Non-capturing closures: `|| expr`, `|x| expr`, `|x, y| { ... }`.
- Captures default to shared borrow; `move |x| ...` captures by value. A
  non-`move` closure borrowing a local cannot escape the borrow extent; use
  `move` for a closure stored or returned. B0 closure parameter types may be
  omitted when the expected `fn` type supplies them.

```cerulean
module closures_demo;

fn apply(x: i64, f: fn(i64) -> i64) -> i64 {
    return f(x);
}

fn main(_caps: Caps) {
    let add = |a: i64, b: i64| a + b;
    let inc = |x: i64| add(x, 1);
    let base = 10i64;
    let shifted = move |x: i64| x + base;
    print(f"{apply(4, inc)} {apply(5, shifted)}");
}
```

### Capabilities and `Caps`

`Caps` is the runtime capability bundle passed to `main`: `fs: Fs`, `net: Net`,
`clock: Clock`, `rng: Rng`, `env: Env`, `proc: Proc`, `spawn: Spawn`,
`args: Args`, `stdin: Stdin`, `gpu: Gpu`. Capabilities are values; functions
receive only the handles they declare. See [`CAPABILITIES.md`](CAPABILITIES.md).

### Raw pointers and FFI types

`*const T`, `*mut T`, `CStr`, `ByteView`, `CString`, `Mapping`, and
`extern "C" fn(...) -> ...` exist for the unsafe/FFI boundary. Safe code exchanges
`Text`, `Bytes`, slices, `ByteView`, and owned `Mapping`; pointer arithmetic,
dereference, address casts, foreign calls, and intrinsics require
`unsafe "reason" { ... }`. Matching does not dereference raw pointers; validate
lifetimes, alignment, bounds, and ownership in the unsafe contract. See
`spec/10-foreign-and-asm.md` and Appendix D for the ABI/runtime profiles.

## 5. Statements and control flow

```cerulean
module control_demo;

fn main(_caps: Caps) {
    var total = 0i64;
    for (i in 0..5) {
        total += i;
    }
    var n = 0i64;
    while (n < 3) {
        n += 1;
    }
    loop {
        break;
    }
    let label = if (total > 5) { "big" } else { "small" };
    print(f"{total} {n} {label}");
}
```

- `let` binds immutably; `var` mutably. Assignment to a `let` is `E0308`.
  `let x: T;` may be assigned later if every path initializes it before use.
- `if (cond) { ... } else { ... }`, `while (cond) { ... }`,
  `for (pattern in expr) { ... }`, `loop { ... }`; `break;` and `continue;`.
- Parentheses around `if`/`while`/`for`/`match` scrutinees are mandatory;
  braces are mandatory. Semicolons terminate `let`, `var`, expression
  statements, `return`, `break`, and `continue`; there is no ASI.
- A block's final expression (without `;`) is its value. Functions may use a
  tail expression instead of `return`, but explicit `return` is clearer and
  canonical in this guide.
- `if` and `match` expressions require compatible branch types. A statement
  `if`/`match` does not need a trailing semicolon; adding one is `E0002`.
- `match (scrutinee) { pat => value, ... }`: arms end with `,`; patterns may
  have guards (`x if x > 10 => ...`); `_` is the wildcard; ranges use
  `1..=5` (inclusive) or `1..5` (exclusive); tuple destructuring in patterns.
  `match (take x)` consumes `x`.
- `unsafe "reason" { ... }` is an expression; `asm(...)` inline assembly is
  only inside unsafe/asm contexts and supported forms depend on the backend.
- `async fn` / `await`: `await` is valid only inside `async fn` (`E0703`);
  `async fn main` is accepted and B0 executes it synchronously. Blocking
  capability calls inside an `async fn` are rejected (`E0706`).

### Operators

From lowest to highest precedence (see `spec/grammar.ebnf` and Appendix A):

1. `??` (right-associative coalesce)
2. `..`, `..=` ranges
3. `||`
4. `&&`
5. `==`, `!=`
6. `is` (type test/narrowing; left operand must be `unknown`)
7. `<`, `<=`, `>`, `>=`
8. `|` bitwise or
9. `^` bitwise xor
10. `&` bitwise and (note: unary `&place` borrow is prefix)
11. `<<`, `>>`
12. `+`, `-`
13. `*`, `/`, `%`
14. `as`, `as?`, `as!`
15. prefix `!`, unary `-`, `&`, `try`, `await`
16. postfix call `(args)`, index `[i]`, field `.name`, optional field `?.name`,
    struct literal `{ field: value }`

Semantics: `&&`/`||` short-circuit; conditions must be `bool` (no truthiness);
there is no operator overloading; `=` and compound assignments are statements,
not expressions; there is no ternary (`if` is an expression). Bitwise operations
require integer operands of the same type.

## 6. Patterns

Supported patterns: `_`, literals, ranges (`1..=5`), tuple patterns
(`(a, b)`, `(a, _, c)`), path patterns with named fields
(`Route.Via { hops }`), positional variant patterns (`Route.Pair(a, b)`),
prelude variants (`Some(x)`, `None`, `Ok(v)`, `Err(e)`), and type patterns for
`unknown` (`Text(t)`, `Int(n)`, `Bool(b)`, `Float(f)`, `Bytes(b)`, `List(xs)`,
`Map(m)`). Field patterns can rename (`Route.Via { hops: h }`).

Exhaustiveness is checked for known enums, `Option`, and `Result` (`E0204`).
Pattern bindings cannot shadow existing locals (`E0105`). Do not reuse names
like `value` if an outer local `value` exists; rename the binding or the local.

## 7. Modules, imports, and builds

- `import std.math;` resolves `stdlib/src/std/math.ceru`; call `math.sqrt(x)`.
- Local imports resolve under the entry's `src/` root (or entry directory),
  then dependencies/lockfile roots.
- There is no package manager fetch during build; `cerulean.toml`,
  `cerulean.lock`, and `vendor/` are declarative, and no build scripts run.
  The manifest can declare dependencies, policy (`deny`, `require_least_authority`),
  and foreign modules. A minimal manifest:

  ```toml
  [package]
  name = "my_app"
  version = "0.1.0"
  edition = "2026"

  [dependencies]
  util = { path = "../util", version = "0.1.0", hash = "sha256:..." }

  [policy]
  deny = ["net", "proc"]
  require_least_authority = true
  ```

  Dependency workflow commands are `ceru lock`, `ceru update`, `ceru add`,
  `ceru remove`, and `ceru vendor`; `--manifest FILE` selects a manifest
  explicitly. Relative dependency `path`s are resolved from the manifest root;
  lockfile `source` entries are relative. See `spec/09-modules-and-builds.md`.
- Builds are deterministic by design; `--repro` builds twice and compares.
- Backends: default `machine` (C-free static x86-64 Linux ELF with raw syscalls
  and raw C ABI loader); `--backend c` (portable C + checked-in runtime);
  `--backend llvm`/`--emit llvm` (needs `opt`/`llc` and host toolchain);
  `--backend wasm` (core subset; execution needs Node.js). Default builds fall
  back from machine to C with host linking when needed (B0 prints a notice).
- `--release` opts into wrapping arithmetic for `+ - *` on integers; indexing,
  division, shifts, memory safety stay checked. `@fastmath`/`--fast-math` are
  explicit opt-ins and never implied by `--release`.

## 8. Built-in methods quick reference

- Numeric: `.to_f32()`, `.to_f64()`, `.to_bits()` (floats), `.trunc_i8..i64`,
  `.trunc_u8..u64` (floats), `.is_nan()`, `.is_infinite()`, `.is_finite()`,
  `.clone()`; `f32.from_bits(u32)`, `f64.from_bits(u64)`.
- `Option`/`Result` and collections: see the tables above.
- Strings/Bytes: see the table above.
- Capability handles: see [`CAPABILITIES.md`](CAPABILITIES.md).
- Standard library modules: see [`STDLIB.md`](STDLIB.md) and the generated
  [`STDLIB_API.md`](STDLIB_API.md) for every public signature.

## 9. Canonical formatting and naming

`ceru fmt` is deterministic and idempotent; `ceru verify` requires canonical
form. B0 formatter output uses four-space indentation, K&R braces, one statement
per line, and blank-line separation between items. The formatter requires
parseable input: fix syntax errors (missing semicolons/delimiters) first, or
`ceru fmt` exits 2 with the diagnostic and leaves the file unchanged. Always
inspect the formatted result. Do not hand-align code to match another formatter.

## 10. B0 vs specification: differences that affect code you write

The normative specification describes the full v0.1 language; the self-hosted
B0 compiler is partial and conservative. Verified differences:

- **No user static/associated functions** (`impl Type { fn new() ... }` cannot
  be called as `Type.new()`; use free functions). Built-in `List.new()`,
  `Map.new()`, `Set.new()`, `Bytes.new()`, `Text.from_utf8`, `Fake*.new`,
  `OpenMode.*`, `CString.*` work.
- **Deep optional chains** (`a?.b?.c`) often infer `Option[]`/`unknown` in B0;
  use `match` on each optional value.
- **`for (x in inout xs)`** parses but does not mutate the underlying list in
  B0; use an index loop and `.set(i, value)`.
- **`@pure`** treats checked arithmetic and many operations as panicking, so
  most arithmetic functions cannot be marked `@pure` in B0. Simple predicates
  (field access, comparisons on parameters, `.is_ok()`, `.is_err()`) pass.
- **`print`** reliably formats one argument; a second argument is not a
  concatenation/stream feature. Use `print(f"...")`.
- **Private struct field access** is not reliably rejected across modules in
  B0; private functions are rejected. Do not rely on field privacy as a
  security boundary.
- **`Fake*` constructors** are allowed only inside `test` blocks (`E0507`).
  `FakeFs.new()` works with `write_text`, `read_text`, `exists`, and `scope`;
  `FakeFs.with_file(path, content)` type-checks but raises runtime `R0007` in
  the B0 test harness, so seed a fake with `write_text` instead. Other fakes
  provide basic/empty or error-returning behavior.
- **`Proc.run` output capture** requires the host runtime (`--link-c`) in B0;
  the freestanding machine runtime reports unsupported process pipes. Machine
  process execution expects absolute program paths; machine-runtime sockets are
  loopback-only and `Conn.read_text` performs one read per call.
- **Machine backend float formatting** prints at most nine fractional digits;
  do not rely on printed floats for full-precision round trips (use explicit
  integer scaling or bit operations when exactness matters).
- **`ceru check` / `ceru test`** take one path or directory; `ceru verify` and
  `ceru fmt` accept multiple paths. `ceru doc` also accepts one path/directory
  per invocation (MCP `cerulean_doc` merges multiple paths). `ceru fix
  --dry-run` reports checker fixes; parse fixes are present in `check --json`
  diagnostics and applied by MCP `cerulean_fix`.
- **Async/await** is lowered synchronously; there is no parallel async executor
  in B0. Structured `Spawn` scopes/tasks are the concurrency mechanism.
- **WASM backend** supports a core subset; structs, enums, closures, foreign
  blocks, and unlowered collection operations return `E0809`.
- **Machine backend** loads C ABI libraries via its raw ELF loader with limits
  (no symbol versioning, glibc init/TLS limitations, hash-only soname dedup);
  inline asm is limited to `rdtsc`/`nop`/`pause` without `inout`, other asm
  returns `E0809`. The C backend supports inline GCC asm and C/C++/Rust/asm
  foreign modules; LLVM rejects inline asm with `E0809`.
- **Raw memory / intrinsics** must be declared in `std.platform`/`std.raw` or
  user `foreign "intrinsic"` blocks and called inside `unsafe`; ambient `Raw.*`
  is `E0613`. Path-like `link` entries are rejected (`E0806`).

When in doubt, write the simplest safe Cerulean pattern from this guide, run
`cerulean_check`, and consult [`DIAGNOSTICS.md`](DIAGNOSTICS.md).

## 11. Foreign code and unsafe (minimal shape)

```cerulean
module ffi_demo;

foreign "c" mathx {
    pub fn c_sqrt(x: f64) -> f64;
    code C
    #include <math.h>
    double c_sqrt(double x) { return sqrt(x); }
    end C
}

fn safe_sqrt(x: f64) -> f64
  requires x >= 0.0
{
    return unsafe "non-negative input; c_sqrt is pure and reads no memory" {
        mathx.c_sqrt(x)
    };
}

fn main(_caps: Caps) {
    print(f"{safe_sqrt(16.0)}");
}
```

- Foreign calls are unsafe by default; wrap them in a safe function with a
  contract and a non-empty `unsafe "reason"` block stating the precondition.
- `foreign "c"` blocks support `include`, `link` (logical library name/SONAME
  only, no paths), `pub fn` declarations, and `code C/C++/Rust/Asm ... end LANG`
  blocks. Default builds fall back to the C backend with `--link-c` for forms
  the machine backend cannot handle; `cc` is required.
- Avoid FFI, `unsafe`, and raw intrinsics unless a safe Cerulean/stdlib path
  does not exist. Never write a safe wrapper that returns raw sentinel errno
  values; convert to a typed `Result[T, E]`.
