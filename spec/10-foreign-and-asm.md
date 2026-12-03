# 10 — Foreign code and assembly

## 10.1 Boundary model

Cerulean’s foreign boundary is **C ABI first**. C++ and Rust do not expose their native ABIs to Cerulean in v0.1:

- C is called directly through the platform C ABI.
- C++ is compiled as C++ but exposes `extern "C"` shim functions. Classes, templates, and exceptions are handled inside the shim.
- Rust is compiled as Rust but exposes `extern "C"` shim functions. Panics do not cross; the shim catches them.
- Assembly exposes C ABI symbols. Inline assembly is a separate, local mechanism.

This is a deliberate limitation. Full C++ ABI interop is a multi-year language program; Carbon’s design work demonstrates the scale. Cerulean v0.1 gives reliable, auditable C-level interop and lets agents write shims rather than pretending C++ templates and exceptions are seamless.

## 10.2 Foreign block syntax

```cerulean
foreign "c" fastmath {
  include "math.h";
  link "m";

  pub fn fast_sqrt(x: f64) -> f64;

  code C
    #include <math.h>
    double fast_sqrt(double x) { return sqrt(x); }
  end C
}
```

- `foreign "c" <name> { ... }` declares a foreign module. `<name>` is its namespace: `fastmath.fast_sqrt`.
- `include "..."` and `link "..."` are declarative build metadata. They are not preprocessor includes in Cerulean source.
- `pub fn` exposes an unsafe foreign function to other modules. Without `pub`, it is private to the current module.
- `code LANG ... end LANG` is a raw, explicitly terminated block. The terminator must be a line whose first non-space token is `end` followed by the same language tag. The block is not a string literal; agents can edit it without escaping, and it cannot be confused with surrounding Cerulean code.
- The compiler runs the foreign compiler, maps diagnostics back to the `code` block, and checks the declared signature against the compiled symbol where the language permits.
- Foreign declarations are unsafe to call. A safe wrapper must be written in Cerulean.

## 10.3 C example with a safe wrapper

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
  ensures result >= 0.0
{
  unsafe "fast_sqrt is total for x >= 0; it reads no pointers and retains no state" {
    return fastmath.fast_sqrt(x);
  }
}
```

The foreign call is not safe by declaration. The Cerulean wrapper is safe because it states and checks the precondition, and the unsafe block documents why the call satisfies it. This is the pattern agents should generate.

## 10.4 C++ example

```cerulean
foreign "c++" geometry {
  pub fn circle_area(r: f64) -> f64;

  code C++
    extern "C" double circle_area(double r) {
      return 3.141592653589793 * r * r;
    }
  end C++
}
```

Rules for C++:

- The exposed function must have C linkage. The compiler rejects a declaration that resolves to a mangled C++ symbol without a shim.
- C++ exceptions must not cross the boundary. The shim catches exceptions and returns an error code or a `Result`-compatible struct; unwinding across the boundary is rejected.
- C++ classes and templates are wrapped by shim functions with opaque handles. Cerulean does not model C++ inheritance, templates, or constructors directly in v0.1.
- The C++ compiler version and flags are pinned in the manifest. Header changes invalidate the cache.
- Function-like C++ macros are not Cerulean syntax. Write a shim function if a macro must be called.

## 10.5 Rust example

```cerulean
foreign "rust" hashing {
  pub fn fnv1a(data: *const u8, len: usize) -> u64;

  code Rust
    #[no_mangle]
    pub extern "C" fn fnv1a(data: *const u8, len: usize) -> u64 {
      let bytes = unsafe { std::slice::from_raw_parts(data, len) };
      let mut h: u64 = 0xcbf29ce484222325;
      for b in bytes {
        h ^= *b as u64;
        h = h.wrapping_mul(0x100000001b3);
      }
      h
    }
  end Rust
}
```

Rules for Rust:

- The shim uses `#[no_mangle] pub extern "C"` and C-compatible types.
- Panics must not cross the boundary. The compiler can wrap the shim in `catch_unwind` and convert a panic to an error code, or require the Rust code to handle it. Unwinding across C is rejected.
- Direct Rust ABI calls, trait objects, closures, and Rust generics across the boundary are not supported. Write a C ABI shim.
- The Rust compiler version and edition are pinned.

## 10.6 Assembly module example

```cerulean
@cfg(target_arch = "x86_64")
foreign "asm" cpu {
  pub fn rdtsc() -> u64;

  code Asm
    .globl rdtsc
    rdtsc:
      rdtsc
      shl $32, %rdx
      or %rdx, %rax
      ret
  end Asm
}
```

Rules for assembly modules:

- Symbols must follow the platform C ABI, including calling convention, register preservation, stack alignment, and return type.
- The assembler and dialect are pinned per target. The manifest can select `.S` preprocessing, but no Cerulean preprocessor is involved.
- The compiler checks that the symbol exists and that the declared signature is ABI-compatible. It cannot verify clobbers or semantic correctness; tests and audit are required.
- Assembly is inherently unsafe to call. Safe wrappers state their contracts and use `unsafe`.

## 10.7 Inline assembly

Inline assembly is a built-in expression, not a macro:

```cerulean
@cfg(target_arch = "x86_64")
fn read_tsc() -> u64 {
  unsafe "rdtsc is available on x86_64 and has no memory operands" {
    let (lo, hi) = asm(
      "rdtsc",
      out("eax") -> lo: u32,
      out("edx") -> hi: u32,
      options(nostack, nomem),
    );
    return ((hi as u64) << 32) | (lo as u64);
  }
}
```

- `asm(...)` returns a tuple of its outputs; a single output returns that value; no outputs returns `()`.
- Operands: `in("reg") expr`, `out("reg") -> name: type`, `inout("reg") name: type`, `const expr`, `sym path`, `clobber("...")`, `options(...)`.
- The template uses `{name}` placeholders. The compiler checks operand counts, register constraints, and types for the target.
- Options are a closed set: `nostack`, `nomem`, `preserves_flags`, `pure`. Omitting `nomem` implies a memory clobber. Omitting `preserves_flags` implies flags are clobbered.
- Inline asm is allowed only inside `unsafe` with a reason and under an appropriate `@cfg(target_arch = ...)`.
- It cannot be used in `@no_alloc` or `@no_panic` code unless the compiler can prove the constraints; conservatively, it is rejected.
- The compiler cannot verify semantic correctness. `ceru audit` lists every asm block, its target, operands, clobbers, and reason.

## 10.8 ABI types

- `@repr("C")` is mandatory for structs and enums passed across the boundary. The compiler checks layout and, where possible, cross-checks with the foreign compiler.
- ABI-safe types:
  - integers, floats, `bool` (C `_Bool`);
  - raw pointers `*const T`/`*mut T`;
  - `@repr("C")` structs/enums;
  - `extern "C" fn(...) -> ...` function pointers;
  - fixed-size arrays with C-compatible elements.
- `Text`, `Bytes`, `List`, `Map`, `Option`, and `Result` are not passed directly. Use:
  - `CStr` for borrowed NUL-terminated strings;
  - `CString` for owned NUL-terminated strings;
  - pointer + length for byte buffers;
  - an explicit `@repr("C")` struct for ABI records.
- `CStr` is a borrowed view; it cannot escape the call. `CString` is owned and drops its buffer.
- Raw pointers may be null. Safe code cannot dereference them; wrappers check for null and validate lengths before entering `unsafe`.
- Callbacks use `extern "C" fn(...) -> ...` types. They cannot capture state. Pass an explicit `*mut u8` context pointer and recover it in the callback. Callbacks are unsafe and audited.

## 10.9 Foreign modules in the build graph

Foreign code may be inline in a `foreign` block or declared as separate sources in the manifest:

```toml
[foreign.sqlite]
lang = "c"
sources = ["vendor/sqlite/sqlite3.c"]
headers = ["vendor/sqlite/sqlite3.h"]
include = ["vendor/sqlite"]
link = ["m"]
trust = "sandbox"
```

- The compiler parses C headers with libclang and checks declarations where possible.
- Function-like macros are not imported. Use a shim.
- C++ sources are compiled with a pinned C++ compiler and expose `extern "C"` symbols.
- Rust sources are compiled with a pinned Rust toolchain and expose `extern "C"` symbols.
- Assembly sources are assembled with the target assembler.
- The build cache key includes source hash, headers, include paths, compiler version, target, flags, and trust mode.
- Foreign diagnostics use `F####` codes and include both the foreign source span and the Cerulean declaration span.

## 10.10 Trust and sandboxing

- `trust = "native"` means the foreign code runs in-process with the process’s authority. It is a trust boundary. `ceru audit` reports it; policy can forbid it.
- `trust = "sandbox"` compiles the foreign module to WASM and imports only the capabilities declared in the manifest. It cannot access the filesystem, network, or processes unless those imports are granted.
- Agent-generated C/C++ should default to `trust = "sandbox"` unless the task requires native hardware or performance.
- Native foreign code cannot be statically capability-confined. A safe wrapper cannot claim the foreign module has no I/O; the trust decision is explicit.
- Sandboxed foreign code still uses the same ABI declarations; the compiler generates the WASM host imports.
- `ceru run --sandbox` enforces policy at runtime for both Cerulean capabilities and sandboxed foreign imports.

## 10.11 What is not guaranteed

- Native foreign code is not memory-safe. Cerulean checks ABI and wrapper contracts; it does not prove C, C++, or assembly correctness.
- Full C++ ABI interop, C++ templates, C++ exceptions, and C++ class inheritance across the boundary are out of scope for v0.1.
- Direct Rust ABI interop is out of scope; use a C ABI shim.
- Inline asm is not semantically verified. It is a local, audited escape hatch.
- Foreign capabilities cannot be statically confined for native code. Use sandboxed modules or accept the trust boundary.
- A C header may expose a macro or inline function that cannot be called directly; a shim is required.

## 10.12 Implementation notes

- Lex `foreign` blocks as declarations, but enter raw mode only after `code LANG`.
- Represent foreign declarations as a separate namespace with an ABI type checked against the C ABI layout.
- Generate a shim for C++/Rust that catches exceptions/panics and converts them to error codes; never allow unwinding across the boundary.
- Build an ABI verifier that checks size, alignment, field offsets, enum representation, calling convention, and symbol existence.
- Lower inline asm to a target-specific IR node with explicit inputs, outputs, clobbers, and options; do not model it as an opaque string.
- Record every foreign symbol, trust mode, ABI hash, unsafe block, and asm block in the build certificate.
- For sandboxed modules, generate a WASM import list and reject undeclared imports at link time.

## 10.13 Process interoperability

Language runtimes without a stable C ABI are called through the `Proc`
capability rather than an invented ABI. A process call names an executable and
an explicit argument vector; the capability returns `Output` with status,
stdout, and stderr. The reference ecosystem profile and its toolchain tests
are defined in [`16-ecosystem-and-media.md`](16-ecosystem-and-media.md) §16.3.
Process authority is not ambient: `Proc` must be supplied by the caller or an
attenuated parent capability. A process boundary does not make foreign code
safe, and it is audited like a native foreign island.
