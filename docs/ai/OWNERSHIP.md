# Ownership, borrowing, and memory safety

Cerulean has place-based ownership without lifetime annotations. The compiler
tracks ownership states per **place** (local, parameter, field, array/slice
element, temporary) and computes borrow extents from last use. You reason about
ownership locally; there are no lifetime parameters, no returned borrows, and
no reference-counted GC in the core language.

B0 implements the core checks: moves (`E0301`), definite initialization
(`E0302`, `E0312`), move-while-borrowed (`E0303`), returned/stored views
(`E0304`, `E0309`, `E0310`), mutation while borrowed (`E0305`), conflicting
exclusive borrows (`E0306`), `take`/`inout` place requirements (`E0307`,
`E0308`), and field-granular moves. Some alias/lifetime inference beyond
last-use extents remains partial; see "B0 notes" at the end.

## 1. Ownership states and Copy vs move-only

Each place is in one state:

| State | Meaning |
|---|---|
| owned | The place owns its value; may be read, borrowed, moved, or dropped. |
| moved | Value moved out; the place is unusable until reassigned (`E0301`). |
| shared | One or more shared borrows are live; cannot mutate or move it. |
| exclusive | An `inout` borrow is live; no other access through this path. |
| uninit | Declared without a value; must be assigned before use (`E0302`/`E0312`). |
| dropped | Consumed by an explicit drop or move; cannot drop twice (`E0311`). |

Primitive numbers, `bool`, `char`, and `()` copy on assignment/use. `Text`,
`Bytes`, `List`, `Map`, `Set`, and user structs/enums containing move-only
values are **move-only**: `let b = a;` moves `a`; using `a` afterwards is
`E0301`. Copy explicitly with `.clone()` when the type supports it (e.g.
`@derive(Clone)` structs and standard collections/text) or borrow instead.
`Copy` types are never dropped.

```cerulean
module moves_demo;

struct Packet {
    payload: Text,
}

fn send(packet: take Packet) -> usize {
    return packet.payload.byte_len();
}

fn main(_caps: Caps) {
    let packet = Packet { payload: "hello" };
    let n = send(take packet);
    print(f"{n}");
}
```

```cerulean-bad
module move_bad;

fn send(packet: take Text) -> usize {
    return packet.len();
}

fn main(_caps: Caps) {
    let packet = "hello";
    let _n = send(take packet);
    print(packet); // E0301: use after move
}
```

## 2. Parameter modes and call sites

Every parameter has an explicit mode. The default is a **shared borrow for the
duration of the call**. Mutation is explicit in both declaration and call.

| Declaration | Call site | Meaning |
|---|---|---|
| `fn f(x: T)` | `f(x)` | Shared borrow; caller keeps ownership; callee cannot mutate or store the borrow. |
| `fn f(x: inout T)` | `f(inout x)` | Exclusive borrow; `x` must be a mutable (`var`) place; caller regains it after the call. |
| `fn f(x: take T)` | `f(take x)` | Ownership transfer; `x` becomes moved and unusable. Callee owns and drops it. |
| `fn m(self)` | `x.m()` | Shared receiver. |
| `fn m(inout self)` | `x.m()` | Exclusive receiver; `x` must be a `var` place. |
| `fn m(take self)` | `x.m()` | Consumes the receiver; `x` becomes moved. |

Examples:

```cerulean
module ownership_demo;

struct Counter {
    n: i64,
}

fn bump(c: inout Counter, by: i64) {
    c.n += by;
}

fn describe(c: Counter) -> Text {
    return f"count={c.n}";
}

fn consume(label: take Text) -> usize {
    return label.len();
}

fn main(_caps: Caps) {
    var c = Counter { n: 0 };
    bump(inout c, 2);
    let label = "temporary";
    let n = consume(take label);
    print(f"{describe(c)} {n}");
}
```

Key rules:

- To mutate through a function parameter, declare `inout` and pass `inout x`.
  The argument must be a mutable local (`var`) or a mutable projection; `let`
  bindings are not mutable (`E0308`).
- `call(inout x)` borrows `x` for the call; after the call, `x` is usable
  again. You cannot pass `inout` twice simultaneously or while a shared borrow
  is live (`E0305`, `E0306`).
- Method calls do not write `inout` at the call site; the method signature
  controls whether the receiver must be mutable or is consumed. Mutating
  collection methods (`push`, `set`, `insert`, `remove`, `pop`, `clear`,
  `sort`, `reverse`, `append`, `fill`) require a `var` receiver (`E0308`), and
  you cannot call them on a shared-borrow parameter.
- `take` requires an owned place, not a view/borrow (`E0307`). Moving out of an
  indexed collection element is rejected (`E0313`); use `.remove(i)`/`.pop()`
  or `.clone()`.
- Fields can be moved individually; after moving `p.a`, `p.b` remains usable
  (field-granular moves) and the whole `p` cannot be used unless reinitialized.
- `return expr` moves the result out. Locals drop in reverse declaration order;
  fields drop in declaration order.

## 3. Scoped views (`&place`)

`&place` creates a read-only, second-class view with a dynamic extent ending at
its last use. It is not a nameable type: you cannot store it in a field,
collection, or global, return it, rebind it, pass it as `take`/`inout`, or
capture it in an escaping closure. B0 also rejects borrowing a temporary
(`&make()` is `E0314`).

```cerulean
module borrow_ok;

fn main(_caps: Caps) {
    var names: List[Text] = List.new();
    names.push("ada");
    names.push("grace");

    let first = &names[0];
    print(first);
    // `first` is not used after this point, so the borrow ends here.
    names.push("katherine");
    print(f"{names.len()}");
}
```

```cerulean-bad
module borrow_bad;

fn main(_caps: Caps) {
    var names: List[Text] = List.new();
    names.push("ada");
    let first = &names[0];
    print(first);
    names.push("grace"); // E0305: cannot mutate while shared borrow is live
    print(first);
}
```

Rules:

- Shared borrows can coexist. A place with a live shared borrow cannot be
  mutated or moved.
- An exclusive borrow (`inout` call or `inout self` method) excludes all other
  reads/mutations/moves of that place for its duration.
- The borrow checker is flow-sensitive: a local `&place` view ends at its last
  use, not at the end of the block. Reordering uses can fix borrow errors.
- `for (x in xs)` shared-borrows `xs` for the loop; `match (place)` shared-borrows
  the scrutinee (bindings are scoped views); `match (take place)` consumes it.
- There are no `&mut` local views in v0.1. Mutation goes through `inout`
  parameters/`inout self` methods or direct assignment to a mutable local.
- To return data from a borrowed input, return an owned value, a copy, an
  index, or a handle: e.g. `fn first_text(xs: [Text]) -> Text { return xs.get(0) ?? ""; }`
  or `return xs[0].clone();`.

## 4. `Drop` and resources

Types may implement `Drop`:

```cerulean
impl Drop for Handle {
    fn drop(inout self) {
        unsafe "close is valid exactly once for an owned handle" {
            self.raw_close();
        }
    }
}
```

- `Drop::drop` runs exactly once when an owned place dies, including on early
  return, `break`, `continue`, and `try` error propagation. Drop order is
  deterministic: locals in reverse declaration order, fields in declaration
  order. Moves transfer drop responsibility; a moved-from place is not dropped.
- `Copy` types cannot implement `Drop`; a panic inside `Drop` aborts.
- `Mapping` (owned read-only file mapping from `Fs`) has `Drop` that unmaps;
  `ByteView` from `mapping.view()` is call-scoped and cannot escape.
- Resource wrappers (file handles, GPU buffers, FFI handles) should own their
  resource and encapsulate closing in `Drop`/safe methods with `unsafe` reasons.

## 5. `unsafe`

`unsafe "reason" { ... }` is a lexical block with a mandatory, non-empty reason
string. It is audited (`ceru audit`) and recorded in build metadata. Unsafe is
required for:

- raw-pointer dereference, byte offset/arithmetic, address/pointer casts;
- foreign function calls, intrinsic calls, and calls to `unsafe fn`;
- inline assembly;
- unchecked conversions (`as!`), `transmute`, `assume`;
- uninitialized memory and `static mut` access;
- task detach and other unsafe runtime boundaries.

Unsafe **does not disable** type, ownership, capability, or contract checking.
A safe wrapper around unsafe code must state and enforce its contract
(`requires`/`ensures`), validate pointers/bounds/alignment/lifetimes before the
operation, and avoid leaking raw error sentinels. Every unsafe block should
state why the operation is valid, e.g. `unsafe "checked index < len above"`.

## 6. Concurrency and async

- `Spawn` is a capability. `caps.spawn.scope(|s| { ... })` creates a structured
  scope that joins all tasks before returning. `s.task(|| ...)` returns
  `Task[T]`; `task.join()` returns `Result[T, TaskError]`. A panic in a task is
  converted to `TaskError.Panic` at join.
- `caps.spawn.limited(n)` attenuates concurrency. Safe code cannot detach tasks;
  `detach` requires `unsafe`.
- Shared mutable state requires synchronization primitives; safe data-race
  freedom follows from ownership + `Send`/`Sync` + structured scopes.
- `async fn`/`await` is synchronous lowering in B0. `await` requires an async
  function (`E0703`); blocking capability calls inside async functions are
  rejected (`E0706`); borrows may not live across `await` (`E0703`).

```cerulean
module concurrency_demo;

fn sum(xs: [i64]) -> i64 {
    var total: i64 = 0;
    for (x in xs) {
        total += x;
    }
    return total;
}

fn parallel_sum(xs: [i64], spawn: Spawn) -> Result[i64, TaskError] {
    return spawn.scope(|s| {
        let (left, right) = xs.split_at(xs.len() / 2);
        let a = s.task(|| sum(left));
        let b = s.task(|| sum(right));
        return Ok(try a.join() + try b.join());
    });
}

fn main(caps: Caps) -> Result[(), dyn Error] {
    let total = try parallel_sum([1i64, 2, 3, 4], caps.spawn);
    print(f"{total}");
    return Ok(());
}
```

## 7. Error codes and typical repairs

| Code | Meaning | Typical fix |
|---|---|---|
| `E0301` | Use after move | Clone before moving, reorder so the last use precedes the move, or borrow instead of `take`. |
| `E0302` / `E0312` | Use before/missing initialization | Assign on every path before use; initialize at declaration. |
| `E0303` | Move while borrowed | End the borrow first (last use) or clone. |
| `E0304` / `E0309` / `E0310` | View escapes / stored / returned | Return an owned value (`get`/clone), keep view local, do not store in fields/collections. |
| `E0305` | Mutation while shared borrow live | Move mutation after last use of the view, or finish using the view first. |
| `E0306` | Conflicting exclusive borrow | Do not pass the same place as `inout` twice or while borrowed. |
| `E0307` | `take` requires owned place | Call `take` on an owned local/field, not a view or borrowed parameter. |
| `E0308` | `inout` requires mutable place | Bind with `var`; pass `inout x`; arrays/lists need mutable receivers. |
| `E0313` | Move out of indexed collection | Use `.remove(i)`, `.pop()`, or `.clone()`. |
| `E0314` | Borrow of temporary | Bind the value to a local, then borrow `&local`. |

When you see a borrow error, read the `labels` array in `cerulean_check` JSON:
it points at the start of the conflicting borrow and the conflicting use. The
fix is usually reordering, using `inout` consistently, or cloning at a clear
ownership boundary—not inserting `unsafe`.

## 8. B0 notes

- The checker tracks last-use borrow extents and field-granular moves, but
  alias/lifetime inference beyond last-use line extents is partial and some
  escape paths may not be rejected. Treat the rules above as required design
  discipline even where the checker is conservative in the other direction.
- `for (x in inout xs)` parses but does not mutate `xs` in B0. Use an index loop
  with `xs.set(i, value)`.
- Optional chains and complex closure captures can confuse type inference; use
  explicit types and `match` when the checker reports `unknown` or ambiguous
  inference.
- The normative ownership model (places, modes, views, Drop, concurrency, the
  memory-safety theorem) is in [`spec/06-ownership.md`](../../spec/06-ownership.md).
