# 05 — Types

## 5.1 Optional annotations, mandatory checking

**Cerulean has optional type annotations, not optional type checking.** Every expression is statically typed. The compiler never inserts an implicit `any`.

Annotations are optional for:

- local `let` and `var` bindings;
- closure parameters when an expected function type is available;
- array literal element types when inferable from context.

Annotations are mandatory for:

- every function parameter and return type;
- every struct and enum field;
- every interface method signature;
- every constant and static;
- every foreign declaration;
- every public item.

This is deliberately stricter than TypeScript. TypeScript lets agents write signatures that are absent, `any`, or unsound. Cerulean keeps local code light but makes every boundary an explicit, machine-readable contract.

There is no whole-program inference. A function body is checked independently against its declared signature. Generic call arguments are inferred from argument types and the expected result type.

## 5.2 Local inference

Local inference is bidirectional and flow-sensitive. It uses the expected type, the initializer, and subsequent uses within the function.

```cerulean
fn main(_caps: Caps) {
  let n = 1;                             // i32
  let ratio: f64 = 0.5;                  // explicit when needed
  var total = 0i64;                      // literal suffix
  let shape = Shape.Circle { r: 2.0 };   // Shape
  let xs = [1, 2, 3];                    // [i32; 3]
  let slice: [i32] = xs;                 // array-to-slice view at the call/assignment
  print(f"{n} {ratio} {total} {shape} {slice.len()}");
}
```

Rules:

- Integer literals default to `i32`; float literals default to `f64`.
- A literal is checked against its expected type. If the value does not fit, that is an error.
- If a local’s type cannot be determined from the initializer or expected type, the compiler reports the competing constraints and asks for an annotation.
- Closures may omit parameter types only when the expected function type supplies them.
- There is no turbofish. Generic functions are inferred; if inference is ambiguous, annotate the binding or use a non-generic wrapper. Type arguments are not written in expression position; use an expected type, for example `let xs: List[i32] = List.new();`.
- A function’s declared return type is authoritative; the body must conform to it.

## 5.3 Type categories

| Category | Forms |
|---|---|
| Primitives | `bool`, `char`, `i8`–`i64`, `u8`–`u64`, `isize`, `usize`, `f32`, `f64` |
| Text/bytes | `Text` (owned immutable UTF-8), `Bytes` (owned mutable byte buffer) |
| Products | named-field `struct`, tuples `(T, U)`, unit `()` |
| Sums | `enum` with named or positional variants; exhaustive `match` |
| Collections | `[T; N]` array, `[T]` borrowed slice, `List[T]`, `Map[K, V]`, `Set[T]` |
| Optional/result | `Option[T]` (sugar `T?`), `Result[T, E]` |
| Functions | `fn(T, U) -> V`; closures capture by shared borrow by default, `move` closures capture by value |
| Async/concurrency | `Future[T]`, `Task[T]` (built-in), `Send`/`Sync` auto traits |
| Interfaces | `dyn Interface`; generic bounds `T: Interface` |
| Dynamic data | `unknown` for untrusted external data; no `any` |
| Divergence | `Never` for expressions that do not return normally |
| Unsafe | `*const T`, `*mut T`, `extern "C" fn(...) -> ...` only in `unsafe`/foreign contexts |

`Option` and `Result` are prelude enums:

```cerulean
enum Option[T] {
  None,
  Some(T),
}

enum Result[T, E] {
  Ok(T),
  Err(E),
}
```

`T?` is exactly `Option[T]`. There is no nullable reference type.

## 5.4 Optional chains and error propagation

- `??` coalesces an `Option`: `user.nickname ?? "anonymous"`.
- `?.` short-circuits field/method access: `user.address?.city?.len()`.
- `try expr` is prefix error propagation. It requires the function to return `Result[_, E]` and the expression’s error type to be exactly `E`, or coercible to `dyn Error` at an entry boundary.
- `?` is not an expression operator; it is only the optional-type suffix.
- There are no exceptions.

```cerulean
fn load(fs: Fs, path: Text) -> Result[Config, LoadError] {
  let text = try fs.read_text(path).map_err(LoadError.Io);
  let cfg = try Config.parse(text).map_err(LoadError.Parse);
  return Ok(cfg);
}
```

If the error type differs, the compiler emits a fix that inserts `.map_err(...)`. There is no implicit `From` conversion, except concrete error types to `dyn Error` at an entry boundary.

## 5.5 Nominal typing and interfaces

Cerulean is nominal. Two structurally identical types are not interchangeable. Interfaces are explicit and implemented explicitly.

```cerulean
interface Area {
  fn area(self) -> f64;
}

impl Area for Shape {
  fn area(self) -> f64 {
    match (self) {
      Shape.Circle { r } => 3.141592653589793 * r * r,
      Shape.Rect { w, h } => w * h,
    }
  }
}

fn total_area(shapes: [dyn Area]) -> f64 {
  var sum = 0.0;
  for (s in shapes) {
    sum += s.area();
  }
  return sum;
}
```

Rules:

- Implementations are coherent: one implementation of an interface for a type per program. No overlapping impls, specialization, or orphan impls. An impl must live in the module that defines the type or the interface.
- Interfaces used as values are object-safe. Methods may take `self`, `inout self`, or `take self`; `take self` methods are not available on `dyn` values.
- Generic bounds are written inline: `fn sort[T: Ord](xs: inout List[T])`. There is no `where` clause.
- Generics are invariant. There is no variance annotation, higher-kinded type, associated type, or generic associated type in v0.1.
- No inheritance. Composition, interfaces, and sum types cover the use cases that would otherwise pull in class hierarchies.
- Type aliases are transparent: `type UserId = u64;`. Use a newtype struct when nominal distinction matters.
- There are no tuple structs. A newtype uses a named field: `struct UserId { value: u64 }`.

## 5.6 Generic functions

```cerulean
fn map[T, U](xs: [T], f: fn(T) -> U) -> List[U] {
  var out: List[U] = List.new();
  for (x in xs) {
    out.push(f(x));
  }
  return out;
}
```

- Type parameters are declared in `[]` after the function name.
- Bounds use `T: Interface + OtherInterface`.
- Generic calls infer type arguments from arguments and the expected return type.
- There is no explicit turbofish and no explicit call-site type application. If inference fails, annotate the binding:
  ```cerulean
  let out: List[Text] = map(xs, to_text);
  ```
- Monomorphization is the default implementation strategy. The compiler may use dictionary passing for large generic instantiations if it preserves semantics and performance targets. This is an implementation choice, not a language guarantee.
- Recursive generic instantiations are rejected if they do not terminate; the compiler reports the instantiation cycle.

## 5.7 Function values and closures

`fn(T, U) -> V` is the function value type.

```cerulean
fn apply(x: i32, f: fn(i32) -> i32) -> i32 {
  return f(x);
}

fn main(_caps: Caps) {
  let inc = |x: i32| x + 1;
  let add = |x: i32, y: i32| x + y;
  let owned = move |x: i32| x + add(1, 2);
  print(f"{apply(1, inc)} {apply(2, owned)}");
}
```

Rules:

- A non-`move` closure captures by shared borrow and cannot escape the borrow’s extent.
- A `move` closure captures by value and may be stored or returned if its captures are owned and storable.
- A non-capturing closure/function item is `Copy`.
- A closure that captures a `take` value owns it and drops it when the closure dies.
- `fn` types do not encode lifetimes because borrows are second-class; escaping borrow captures are rejected.
- There are no variadic functions and no default arguments. Use a slice or an option struct.

## 5.8 `unknown`: the only dynamic data type

TypeScript’s `any` disables checking. Cerulean replaces it with two explicit boundaries:

- `dyn Interface` is runtime dispatch over a known interface. Calls are type-checked against that interface. There is no downcast; add a method to the interface if a caller needs behavior.
- `unknown` is a closed dynamic data type for FFI, JSON, environment data, and other untrusted input. Its values are `Null`, `Bool`, `Int(i64)`, `Float(f64)`, `Text`, `Bytes`, `List[unknown]`, or `Map[Text, unknown]`.

`unknown` supports only:

- `is` type tests, with flow-sensitive narrowing;
- `as?` checked casts returning `Option`;
- `match` with type patterns;
- equality and formatting.

```cerulean
if (v is Text) {
  print(v);                  // v is Text in this branch
}
```

`is` is allowed only when the left operand has type `unknown`; it is not a general downcast for `dyn`.

Field access, indexing, arithmetic, and calls require narrowing first.

```cerulean
fn decode(v: unknown) -> Result[Config, DecodeError] {
  let obj = match (v) {
    Map(m) => m,
    _ => { return Err(DecodeError.ExpectedObject); },
  };
  let name = match (obj.get("name")) {
    Some(raw) => match (raw as? Text) {
      Some(n) => n,
      None => { return Err(DecodeError.MissingName); },
    },
    None => { return Err(DecodeError.MissingName); },
  };
  let port = match (obj.get("port")) {
    Some(raw) => match (raw as? i64) {
      Some(p) => p,
      None => { return Err(DecodeError.MissingPort); },
    },
    None => { return Err(DecodeError.MissingPort); },
  };
  if (port < 1 || port > 65535) {
    return Err(DecodeError.BadPort { value: port });
  }
  let port16 = match (port as? u16) {
    Some(p) => p,
    None => { return Err(DecodeError.BadPort { value: port }); },
  };
  return Ok(Config { name: name, port: port16 });
}
```

Type-pattern matching:

```cerulean
match (v) {
  Text(t) => print(f"text: {t}"),
  Int(n) => print(f"int: {n}"),
  List(items) => print(f"list of {items.len()}"),
  _ => print("other"),
}
```

There is no general RTTI, no reflection, and no `eval`. User types can implement `FromUnknown` with a method of the same shape as `decode` above; implementations must narrow every field before use.

## 5.9 Numeric semantics

- Integer arithmetic is checked in safe code. `+`, `-`, `*`, `/`, `%`, shifts, and conversions trap on overflow, division by zero, or invalid shift counts.
- The explicit `ceru build --release` profile MAY lower `+`, `-`, and `*` on signed and unsigned integers to wrapping two's-complement operations. Release still checks indexing, division, remainders, shifts, and all memory operations, and is opt-in; the default profile remains fully checked. A report using release MUST name the profile.
- Explicit alternatives are methods: `checked_add() -> Option[T]`, `wrapping_add() -> T`, `saturating_add() -> T`. There are no wrapping operators.
- Indexing is checked and panics on out-of-bounds. `get(i) -> Option[T]` is the non-panicking form.
- `as` is a lossless, total conversion only: widening integers, `u8` to `u16`, `f32` to `f64`, and similar. `i64` to `f64` is not allowed because it is not exact.
- `as?` is a checked narrowing conversion returning `Option[T]`.
- `as!` is an unchecked conversion and is only allowed inside `unsafe`.
- There are no implicit numeric conversions. `u32 + u64` is a type error; write `x as u64` or change the type. The diagnostic gives the exact conversion.
- `Text` is not indexable by integer. Use `text.bytes()`, `text.chars()`, `text.graphemes()`, or `text.byte_len()`. This prevents UTF-8 boundary bugs.
- `Bytes` is indexable by `usize` and is not UTF-8-validated.

## 5.10 Allowed implicit coercions

Cerulean permits only lossless coercions:

1. `[T; N]` to `[T]` (array to borrowed slice) at a call or assignment where a slice is expected.
2. A concrete type implementing an interface to `dyn Interface`.
3. A concrete error type to `dyn Error` at an entry boundary or `try` propagation.
4. `Never` to any type.
5. A view `&place` to a shared-borrow parameter.

No numeric, string, boolean, null, or user-defined implicit conversions are permitted.

## 5.11 Derives

`@derive` is a closed set, not a macro. It generates field-wise implementations with documented semantics:

- `Eq`, `Ord`: lexicographic over fields in declaration order.
- `Hash`: consistent with `Eq`.
- `Clone`: explicit deep clone; not `Copy`.
- `Copy`: bitwise copy; only for types with no `Drop` and only `Copy` fields.
- `Debug`: structural formatting.
- `Default`: zero/empty values; only for types where every field has a default.

No custom derive. If a type needs custom equality or ordering, write an explicit `impl`.

## 5.12 Soundness

The safe core satisfies progress and preservation:

- A well-typed safe expression is either a value or can take a step.
- A well-typed safe expression never reaches a stuck state except `panic`, `abort`, divergence, or an out-of-memory fault.
- There is no `any`, no unchecked downcast, no null, no implicit conversion, and no unchecked array indexing.
- `unknown` is eliminated by checked narrowing before use.
- `unsafe` is outside the theorem. Foreign code is outside the theorem.
- Exhaustive matching and definite initialization are part of type checking.

The type system does not prove functional correctness, termination, or absence of logic bugs. Contracts and tests address those separately.

## 5.13 Type-system implementation notes

- Use stable `TypeId`s and a canonical type interner.
- Check function bodies against declared signatures; do not infer signatures from bodies.
- Use bidirectional checking with expected types for literals, closures, `match`, `if`, and generic calls.
- Store `unknown` as a closed tagged union, not as an erased pointer.
- Reserve `dyn` for interface objects; do not allow downcasts.
- Emit `E02xx` diagnostics with expected/found types, source spans, and fixes.
- Record type/borrow/capability information in the typed IR so `valid_next` and context packets can query it.
