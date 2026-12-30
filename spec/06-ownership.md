# 06 — Ownership and memory safety

## 6.1 Places, owners, moves

A **place** is a local binding, parameter, field, array element, slice element, or temporary. Every place has a type and an ownership state:

- `own`: the place owns its value and may be read, borrowed, moved, or dropped.
- `moved`: the value has been moved out; the place cannot be used until reassigned.
- `shared`: one or more shared borrows are live; the place cannot be mutated or moved.
- `exclusive`: an exclusive borrow is live; the place cannot be read, mutated, or moved through another path.
- `uninit`: declared but not initialized; any use is an error.

The compiler performs definite-initialization and drop-eligibility analysis.

`Copy` types are bitwise-copied and may be used repeatedly. All other types are move-only. Assignment to a move-only place transfers ownership; the source becomes uninitialized and cannot be used until reassigned. `return` moves the result out. Locals are dropped in reverse declaration order; fields are dropped in declaration order.

```cerulean
struct Buffer { data: Bytes }

fn consume(b: take Buffer) {
  // b is owned here; dropped at the end of the function
}

fn main(_caps: Caps) {
  let b = Buffer { data: Bytes.new() };
  consume(take b);
  // using b here is E0301: use after move
}
```

There are no implicit copies of `Text`, `Bytes`, `List`, `Map`, `Box`, or user structs/enums containing them. `.clone()` is explicit and visible in review.

## 6.2 Parameter modes

| Declaration | Call site | Meaning |
|---|---|---|
| `x: T` | `f(x)` | Shared borrow for the duration of the call. Caller retains ownership. Callee cannot mutate or store the borrow. |
| `x: inout T` | `f(inout x)` | Exclusive borrow for the duration of the call. `x` must be a mutable place. Callee can mutate. No other borrow may be live. |
| `x: take T` | `f(take x)` | Ownership transfer. `x` is moved. Callee owns and drops it. |
| `self` | `x.m()` | Shared borrow of the receiver. |
| `inout self` | `x.m()` | Exclusive borrow of the receiver; `x` must be a mutable place. |
| `take self` | `x.m()` | Receiver is moved into the method. |

Free-function calls make mutation and moves explicit with `inout` and `take`. Method calls rely on the method signature; the compiler checks the receiver’s place and mutability. This asymmetry is deliberate: `x.push(v)` is the conventional mutation form, while `f(inout x)` prevents an agent from hiding a free function’s mutation.

```cerulean
fn push_all(xs: inout List[i32], ys: [i32]) {
  for (y in ys) {
    xs.push(y);
  }
}

fn first_text(xs: [Text]) -> Text {
  if (xs.len() == 0) { return ""; }
  return xs[0].clone();       // returning a borrow is forbidden; clone explicitly
}

fn main(_caps: Caps) {
  var xs: List[i32] = List.new();
  push_all(inout xs, [1, 2, 3]);

  let texts = ["a", "b"];
  let first = first_text(texts);
  print(f"{first} {xs.len()}");
}
```

`first_text` returns `Text`, not `&Text`, because a returned borrow would escape the parameter’s dynamic extent.

## 6.3 Scoped views

Safe code has exactly one explicit borrow expression: `&place`, which creates a read-only view whose extent ends at its last use.

```cerulean
fn main(_caps: Caps) {
  var names: List[Text] = List.new();
  names.push("ada");
  names.push("grace");

  let first = &names[0];
  print(first);
  // `first` is no longer used; the borrow ends here.

  names.push("katherine"); // allowed: no live borrow of names
}
```

Rules:

- `&place` borrows a place, not a temporary. `&make()` is an error.
- The view type is not nameable. It cannot be stored in a field, enum, collection, or returned from a function.
- A view cannot be captured by a closure that escapes the view’s extent.
- A view cannot be rebound to another local. Use it in expressions or pass it to a shared-borrow parameter.
- Shared borrows may coexist. Mutation or movement of the borrowed place is forbidden while a shared borrow is live.
- The borrow checker is flow-sensitive: a borrow ends at its last use, not at the end of the lexical block. This is the useful part of non-lexical lifetimes without lifetime syntax.
- `for (x in xs)` shared-borrows `xs`; `for (x in inout xs)` exclusively borrows it; `for (x in take xs)` consumes it.
- `match (place)` shared-borrows the place; bindings are scoped views. `match (take place)` consumes the place. Pattern matching does not move out of a borrowed place.
- There are no `&mut` local views in v0.1. Mutation goes through `inout` parameters, `inout self` methods, or direct assignment to a mutable place.

## 6.4 No lifetime annotations: rules and price

Cerulean has no lifetime parameters, no `'a`, no `where 'a: 'b`, and no returned borrows. This is not Rust with different syntax; it is a smaller ownership model:

1. Borrows are second-class. They may be passed to callees, used for reads, and used in loops and matches. They may not escape their dynamic extent.
2. Function signatures mention only shared borrow (default), `inout`, and `take`; they never mention lifetimes.
3. A function cannot return a reference to a parameter. To return data from a borrowed input, return an owned value, a copy, an index, or a handle.
4. Structs cannot contain borrowed fields. There are no self-referential structs in safe code.
5. There are no lending iterators. `for` is the built-in iteration form; custom iteration yields owned items, indices, or handles.
6. There are no borrowed closures that escape their scope. `move` closures capture owned values; non-`move` closures may borrow only while they cannot escape.

The price is real:

- Zero-copy string/slice-returning APIs are limited. Use `Text`/`Bytes` ownership, indices, or a `&place` local view.
- Graph-like data uses arena plus indices, `Rc`/`Arc` with an explicit cycles policy, or `unsafe`/FFI.
- Some high-performance APIs need `unsafe` wrappers.
- Some iterator-heavy code will clone or use indices instead of lending references.

The benefit is also real:

- No lifetime errors or lifetime annotations.
- No cross-function lifetime constraints.
- A place-based, flow-sensitive borrow checker that agents can reason about locally.
- Function signatures cannot impose hidden borrow relationships.

## 6.5 Drop and resource management

Types may implement `Drop`:

```cerulean
impl Drop for FileHandle {
  fn drop(inout self) {
    unsafe "close is valid exactly once for an owned handle" {
      self.raw_close();
    }
  }
}
```

- `Drop::drop` runs exactly once when an owned place dies, including on early return, `break`, `continue`, and unwinding from a panic.
- Drop order is deterministic: locals in reverse declaration order; fields in declaration order.
- `Copy` types cannot implement `Drop`.
- A panic inside `Drop` aborts the process. `@no_panic` checks for this.
- Moves transfer drop responsibility. A moved-from place is not dropped.
- FFI resources are wrapped in owned types with `Drop`; the unsafe close call has a mandatory reason.
- `Mapping` is an owned read-only file mapping. Its `Drop` unmaps it exactly once. A `ByteView` returned by `mapping.view()` is valid only for the dynamic extent of the call or expression that requested it; it cannot be stored, returned, or captured, and no callee may retain its pointer after return.
- `Rc`/`Arc` cycles are not collected. Use `Weak` or arena ownership; the standard library documents the cycle policy.

## 6.6 Unsafe

```cerulean
unsafe "mmap returns a page-aligned mapping of at least `len` bytes; no other alias exists" {
  let p = raw.as_mut_ptr();
  *p = 0;
}
```

`unsafe "reason" { ... }` is a lexical block. The reason string is mandatory, non-empty, stored in the build metadata, and printed by `ceru audit`. An `unsafe fn` declaration requires callers to use an `unsafe` block; there is no implicit propagation.

Unsafe permits only these operations:

- raw-pointer dereference, byte offset/arithmetic, address conversion, and casts;
- calls to foreign functions, compiler/runtime intrinsics declared with `foreign "intrinsic"`, and `unsafe fn`;
- inline assembly;
- unchecked casts `as!`, `transmute`, and `assume`;
- uninitialized memory and `static mut` access;
- detaching a task or otherwise escaping structured concurrency;
- reading/writing memory not owned by a safe type;
- invoking an OS/driver/host-runtime operation through an unsafe library binding.

Unsafe does **not** disable type checking, ownership checking, capability checking, or contract checking. It adds operations; it does not turn off the language. A safe wrapper around unsafe code must state and enforce its contracts in Cerulean.

A raw pointer or register intrinsic carries explicit preconditions:

- a non-null pointer is valid and non-null unless the unsafe contract states a nullable representation and checks it before use;
- an access is aligned to `align_of[T]()` unless the operation is explicitly unaligned;
- the pointed allocation is live and large enough for every byte read or written;
- reads observe initialized bytes; writes do not violate aliasing or uniqueness requirements;
- pointer provenance is preserved; integer arithmetic does not fabricate a pointer outside its allocation, and a one-past-the-end pointer may not be dereferenced;
- `ByteView` pointers are valid only for their call extent and are never retained by the callee.

`Mapping` creation is a safe `Fs` operation. Raw `mmap`/driver loading/file-descriptor operations are not ambient safe primitives; they are implementation intrinsics or native foreign calls wrapped behind the contracts above. `std.raw` and `std.platform` declare registry-backed `foreign "intrinsic"` blocks behind unsafe wrappers; `std.sys`, `std.fs`, `std.net`, `std.proc`, and `std.gpu` provide capability-aware safe wrappers.

`ceru audit` produces:

- every unsafe block and its reason;
- the source span and enclosing function;
- raw-pointer and foreign-call inventory;
- capability graph;
- policy exceptions;
- SARIF and JSON for CI.

## 6.7 Concurrency

Safe concurrency is structured and data-race-free.

- `Send` and `Sync` are auto traits. A type is `Send` if it can move to another thread; `Sync` if shared references can cross threads. `Rc` is neither; `Arc` is both when `T` is `Send + Sync`.
- `Spawn` is a capability. `spawn.scope(|s| { ... })` creates a scope that joins all tasks before returning. Tasks may borrow places from the enclosing scope only if the compiler proves the borrow cannot outlive the scope.
- `scope.task(|| ...)` requires a `Send` closure and returns `Task[T]`. `task.join()` returns `Result[T, TaskError]`; a panic in the task becomes `TaskError.Panic`, not undefined behavior.
- On error, the scope cancels sibling tasks. `Task.cancel()` is cooperative; blocking operations must be cancellation-aware.
- Safe code cannot detach a task. `spawn.detach` is unsafe and audited, because it can outlive borrowed state and leak work.
- `Mutex[T]`, `RwLock[T]`, atomics, and `Chan[T]` are the synchronization primitives.
- There are no mutable globals; `static` is immutable; `static mut` is unsafe. `OnceLock[T]` handles one-time initialization.
- `async fn` and `await` use the same structured-task model. A borrow may not live across `await` in v0.1; the compiler rejects it and suggests owning the value or using `Arc`. The executor is a library and a capability, not an implicit runtime.

### 6.7.1 Native execution

The retained C/LLVM native runtime executes `scope.task` and `spawn.task` on
pthread workers; the self-hosted C-free machine runtime uses clone/futex tasks.
`Task.join()` waits for the worker and returns its value; `spawn.scope` joins
every task created through its scope before returning. Task results are
published only through the join synchronization edge, so safe code cannot
observe a partially written result. Cancellation is cooperative; the runtime
exposes no safe detach operation. The self-hosted B0 reference profile lowers
`async`/`await` synchronously. An implementation that executes structured scopes
sequentially or in parallel MUST preserve the same join and ownership
semantics.

Data-race freedom follows from ownership plus `Send`/`Sync` plus structured scopes: safe code cannot share a mutable place across threads without a synchronization type, and cannot detach a task that borrows a place.

### 6.7.2 Foreign threads and TLS

A native foreign library may create threads outside `Spawn`. This is allowed only for a foreign module declared `trust = "native"` and is recorded by `ceru audit` together with its runtime profile. Foreign threads are not Cerulean tasks: they cannot access borrowed Cerulean places, and callbacks from them into Cerulean MUST use an `extern "C"` ABI, obey the same ownership and synchronization rules, and enter through an audited unsafe wrapper. The selected runtime profile MUST initialize TLS for those threads and MUST preserve process-wide exit semantics (Appendix D), so that terminating the program does not leave unmanaged native threads keeping the process alive.

## 6.8 Memory-safety theorem

For safe Cerulean—no `unsafe` blocks, no foreign or intrinsic calls, no inline asm, no `static mut`—the following hold:

1. No use-after-free, double-free, or use-after-move.
2. No dangling borrow: every view’s extent is contained in the owner’s lifetime.
3. No mutable aliasing: an exclusive borrow excludes all other borrows.
4. `Drop` runs exactly once for every owned value.
5. No data races: shared mutable state requires a synchronization primitive, and structured tasks cannot outlive borrowed state.
6. No out-of-bounds indexing, null dereference, raw-pointer dereference, or unchecked numeric conversion.

The theorem is conditional on unsafe code satisfying its stated contracts and on foreign code satisfying the ABI and safety manifest. Those are trust boundaries, not proofs.

**Lean formalization.** The ownership state machine (`OwnState`, `PlaceState`, `WF`, `applyOp`, `runOps`, `ValidTrace`), invariant preservation (`applyOp_wf`, `runOps_wf`), use-after-move/drop exclusion (`no_use_after_move`, `no_use_after_drop`, `moved_blocks_use`), exclusive/shared borrow invariants (`exclusive_borrow_blocks_all`, `shared_borrow_blocks_mutation`), drop-once (`dropStep_once`), view extent containment (`returned_view_rejected`, `stored_view_rejected`, `within_trans`), drop ordering, parameter modes, and `Copy`/`Drop` exclusion are proved in `spec/lean/Cerulean/Ownership.lean`. The theorem above is the human-readable summary of these machine-checked theorems.

## 6.9 Implementation notes

- Represent places with a `PlaceId` and a projection path (`local`, `field`, `index`, `slice`), not just spans. The borrow checker needs place identity.
- Track borrows with `(PlaceId, mode, start, end)` extents. Extents are flow-sensitive and end at last use.
- Reject returning a view at the function boundary. There is no lifetime representation to carry it.
- Track initialization and drop state per place. A move sets `moved`; an assignment sets `own`; a drop sets `dropped`.
- Treat `inout` as an exclusive borrow for the call; treat `take` as a move at the call site.
- Reject moving out of a borrowed place, an indexed collection, or a field of a borrowed struct.
- Emit `E03xx` diagnostics with the conflicting borrow spans, the place path, and a fix that reorders, clones, or changes the mode.
- For concurrency, model `Send`/`Sync` as auto traits and check captures at `scope.task`/`spawn.task`. Reject borrows that cross `await` unless owned.
- Reference-profile status (B0): the self-hosted checker implements flow-sensitive last-use borrow extents and field-granular moves, but alias and lifetime inference beyond last-use extents remains partial. See [`../bootstrap/README.md`](../bootstrap/README.md) and [`17-self-hosting.md`](17-self-hosting.md) for the current gap list.
