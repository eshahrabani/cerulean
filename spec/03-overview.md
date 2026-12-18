# 03 — Overview

Cerulean is a compiled, C-like, statically and soundly typed systems language with optional local type annotations, ownership without lifetime annotations, capability-secured authority, contracts, deterministic builds, and a first-class agent protocol.

## 3.1 The language in one page

```cerulean
module main;

struct Account { balance: u64 }

enum BankError { Overdraft { needed: u64 } }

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

fn main(caps: Caps) -> Result[(), dyn Error] {
  var acct = Account { balance: 100 };
  try withdraw(inout acct, 30);
  print(f"balance={acct.balance}");
  return Ok(());
}
```

Visible properties:

- `fn`, `struct`, `enum`, braces, semicolons, parenthesized conditions.
- Local `var` has no type annotation; the compiler infers it. Function parameters, return types, and fields are explicit.
- `inout` is an exclusive borrow of the caller’s place. The caller writes `withdraw(inout acct, 30)`.
- `try` is a prefix error-propagation expression. It commits to the error path before the fallible expression is generated.
- Contracts are part of the signature.
- `caps` is a capability bundle. The function can use only the authority reachable from it.
- `main` returns `Result[(), dyn Error]`; a concrete error coerces to `dyn Error` at the entry boundary.

## 3.2 Optional annotations and local inference

```cerulean
fn area(shape: Shape) -> f64 {
  match (shape) {
    Shape.Circle { r } => 3.141592653589793 * r * r,
    Shape.Rect { w, h } => w * h,
  }
}

fn main(_caps: Caps) {
  let n = 1;                             // i32
  let ratio: f64 = 0.5;                  // explicit when needed
  var total = 0i64;                      // suffix fixes the literal type
  let shape = Shape.Circle { r: 2.0 };   // Shape
  print(f"{n} {ratio} {total} {area(shape)}");
}
```

Every expression has a static type. Annotations are optional on local bindings and closure parameters with an expected type. They are mandatory on every function parameter and return type, every field, every interface method, every constant, and every foreign declaration. There is no `any` and no whole-program inference.

## 3.3 Ownership without lifetimes

```cerulean
fn sum(xs: [i64]) -> i64 {
  var total: i64 = 0;
  for (x in xs) {
    total += x;
  }
  return total;
}

fn push_all(xs: inout List[i32], ys: [i32]) {
  for (y in ys) {
    xs.push(y);
  }
}

fn main(_caps: Caps) {
  var xs: List[i32] = List.new();
  push_all(inout xs, [1, 2, 3]);
  print(f"{xs.len()}");
}
```

- `[i64]` is a borrowed slice.
- `List[i32]` is owned.
- `inout xs` is exclusive access for the call.
- `for (x in xs)` shares the slice; `for (x in inout xs)` mutates; `for (x in take xs)` consumes.
- Borrows are second-class: they may be used locally, cannot be stored in fields, and cannot be returned. There are no lifetime annotations.

## 3.4 Authority as a value

```cerulean
fn load_config(fs: Fs, path: Text) -> Result[Config, ConfigError] {
  let text = try fs.read_text(path).map_err(ConfigError.Io);
  let cfg = try parse_config(text).map_err(ConfigError.Parse);
  return Ok(cfg);
}

fn main(caps: Caps) -> Result[(), dyn Error] {
  let fs = try caps.fs.scope("config/");
  let cfg = try load_config(fs, "app.toml");
  print(f"loaded {cfg.name}");
  return Ok(());
}
```

`load_config` cannot open a socket, spawn a process, read the environment, or access the clock. It does not receive those capabilities. Tests pass a `FakeFs` instead of the real filesystem. The same rule covers file memory mapping through `Fs` and accelerator/device access through `Gpu`; a runtime may supply an unavailable `Gpu` handle so callers transparently use a CPU fallback.

## 3.5 Contracts and exhaustive matching

```cerulean
fn clamp(x: i64, lo: i64, hi: i64) -> i64
  requires lo <= hi
  ensures result >= lo && result <= hi
{
  if (x < lo) { return lo; }
  if (x > hi) { return hi; }
  return x;
}
```

Contracts are visible in signatures, context packets, and documentation. `match` is exhaustive; adding an enum variant produces compile errors at every missing match, which is exactly the refactoring propagation agents are good at.

## 3.6 Foreign code is a boundary

```cerulean
foreign "c" fastmath {
  pub fn fast_sqrt(x: f64) -> f64;

  code C
    #include <math.h>
    double fast_sqrt(double x) { return sqrt(x); }
  end C
}

pub fn sqrt(x: f64) -> f64
  requires x >= 0.0
{
  unsafe "fast_sqrt is total for x >= 0; it reads no pointers and retains no state" {
    return fastmath.fast_sqrt(x);
  }
}
```

C, C++, Rust, and assembly can be embedded or compiled as modules. Calls are unsafe by default; safe wrappers state and enforce contracts. C++ and Rust expose C ABI shims. Compiler/runtime intrinsics are declared through `foreign "intrinsic"` blocks, resolved against a target registry, and likewise unsafe to call. The platform C ABI, exact symbol versions, runtime profile (`freestanding` or `host`), and optional dynamic libraries are explicit in the manifest; see [`appendix-d-abi-and-runtime.md`](appendix-d-abi-and-runtime.md). Native foreign code is a trust boundary; sandboxed WASM is the default for untrusted foreign code.

## 3.7 Agent protocol

The compiler is an API:

- `ceru check --json` returns stable diagnostic codes, spans, expected/found values, and structured fixes.
- `ceru context` returns a token-budgeted packet with signature, contracts, capabilities, callers, and tests.
- `ceru impact` returns the semantic change set and affected tests.
- `ceru agent` exposes the 12-method RPC surface (`check`, `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`, `checkpoint`, `restore`); `valid_next` returns grammar state, valid categories, expected types, symbols, and borrow state.
- `ceru checkpoint` records a verified snapshot; `ceru restore` returns to it.
- `ceru verify` is the one gate: format, types, ownership, capabilities, contracts, tests, policy.

## 3.8 Feature summary

| Area | Decision |
|---|---|
| Surface | C-like braces, semicolons, mandatory parentheses, `fn`/`let`/`var` |
| Optional types | Local inference; mandatory signatures/fields/interfaces; sound checking; no `any` |
| Memory | Ownership with shared borrow/`inout`/`take`; second-class views; no lifetime annotations; no GC by default |
| Errors | `Result` and `Option`; prefix `try`; no exceptions; panic for bugs |
| Contracts | `requires`/`ensures`/`invariant`; runtime checked or SMT-proved subset; property tests |
| Authority | Capability values; attenuation; policy; sandbox; no ambient fs/mapping/net/proc/env/clock/rng/spawn/args/stdin/gpu |
| Concurrency | `Send`/`Sync`, structured scopes, native thread-backed tasks, no safe detach; foreign threads under native trust and TLS lifecycle; async with no borrow across `await` |
| Modules | One file = one module; path-defined names; no re-exports or aliases; acyclic imports |
| Build | Declarative manifest; no build scripts; deterministic lockfile, ABI/runtime-profile declarations, content hashes, fast-math mode; LLVM/C/WASM/machine backends; reproducible artifacts |
| FFI | C ABI profile; symbol versions; optional dynamic libraries; `foreign "intrinsic"` registry; C++/Rust shims; assembly modules; inline asm; explicit trust boundary and runtime profiles |
| Numbers | `f32`/`f64` IEEE-754 default; explicit numeric conversions; opt-in `@fastmath`; endian-explicit raw memory; scalar reference `std.math`/`std.simd` |
| Interop | `Proc`-governed calls to major language runtimes; source-first stdlib; explicit toolchain provenance |
| Tooling | Stable JSON diagnostics, fixes, context, impact, valid-next, checkpoints, one verification gate |

## 3.8.1 Ecosystem and media

The standard library is written in Cerulean, with foreign code limited to
platform/runtime bindings. Its math, SIMD, raw-memory, system, and GPU
surfaces are specified library contracts rather than core syntax:
`std.math` and `std.simd` have scalar Cerulean reference semantics, and
`std.gpu` uses the `Gpu` capability with a CPU fallback. Applications call the
broader ecosystem through two explicit paths: C ABI foreign modules for
C/C++ shims, and `Proc` capability-governed process interoperability for the
major language runtimes. GGUF, quantized formats, CUDA, and PTX are application
or library concerns and are not part of the core language. The reference
source standard library provides 27 modules, including `std.simd`, `std.gpu`,
`std.sys`, `std.raw`, and `std.platform`; its source is Cerulean with no
C/C++/Rust/assembly code, and `std.raw`/`std.platform` declare registry-backed
`foreign "intrinsic"` blocks behind `unsafe` wrappers. The machine runtime
implements `Fs`, `Net`, `Args`, `Clock`, `Rng`, `Env`, `Stdin`, `Proc`,
`Spawn`, and `Gpu` (unavailable/fallback). See
[`../stdlib/README.md`](../stdlib/README.md).
The reference implementation includes a pure Cerulean VLC-style media cockpit
whose playlist, transport, drawing, and test logic are Cerulean, validating
WAV/OGG/MP4 headers and modeling playback without a host codec engine; full
host-codec decoding remains a Level 7 target. See
[`16-ecosystem-and-media.md`](16-ecosystem-and-media.md).

## 3.9 What Cerulean is not

- It is not a C++ successor with seamless C++ ABI interop.
- It is not a dynamically typed language with optional checking.
- It is not a proof assistant.
- It is not a finished ecosystem.
- It is not “better for all agents” by assertion; it is a design with a falsifiable evaluation contract.

The remaining chapters define the normative details. [`04-lexical-and-syntax.md`](04-lexical-and-syntax.md) starts with the surface.
