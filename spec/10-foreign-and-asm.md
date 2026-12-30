# 10 — Foreign code and assembly

## 10.1 Boundary model

Cerulean’s foreign boundary is **C ABI first**. C++ and Rust do not expose their native ABIs to Cerulean in v0.1:

- C is called directly through the platform C ABI.
- C++ is compiled as C++ but exposes `extern "C"` shim functions. Classes, templates, and exceptions are handled inside the shim.
- Rust is compiled as Rust but exposes `extern "C"` shim functions. Panics do not cross; the shim catches them.
- Assembly exposes C ABI symbols. Inline assembly is a separate, local mechanism.

Full C++ ABI interop is out of scope for v0.1; Cerulean provides C-level interop and lets agents write shims rather than pretending C++ templates and exceptions are seamless.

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
- `foreign "intrinsic" <name> { ... }` declares compiler/runtime intrinsics (§10.14). Its block contains only function signatures; `include`, `link`, and `code` items are invalid in an intrinsic block (`E0609`). A misplaced, undeclared, or target-unsupported intrinsic is `E0613` (§10.14).
- `include "..."` and `link "..."` are declarative build metadata. They are not preprocessor includes in Cerulean source. `link` entries are logical library names or SONAMEs (for example `"m"` or `"libcuda.so.1"`), never paths or path-like host references; any path-like entry is `E0806`.
- `pub fn` exposes an unsafe foreign function to other modules. Without `pub`, it is private to the current module.
- `code LANG ... end LANG` is a raw, explicitly terminated block. The terminator must be a line whose first non-space token is `end` followed by the same language tag. The block is not a string literal; agents can edit it without escaping, and it cannot be confused with surrounding Cerulean code.
- The compiler runs the foreign compiler, maps diagnostics back to the `code` block, and checks the declared signature against the compiled symbol where the language permits.
- Foreign declarations are unsafe to call. A safe wrapper must be written in Cerulean, must validate arguments and check capabilities where authority is involved, and must translate foreign status/error codes into a typed `Result` (or a documented total contract when no error is possible). A raw status or negative error code MUST NOT escape a safe API.
- The selected target ABI profile, runtime profile (`freestanding` or `host`), exact symbol names/versions, and optional dynamic-library requirements are manifest metadata and are recorded in the build certificate; see [`appendix-d-abi-and-runtime.md`](appendix-d-abi-and-runtime.md).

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
  - `ByteView` for a call-scoped borrowed contiguous byte buffer, or an explicit pointer-plus-length pair in a foreign declaration;
  - an explicit `@repr("C")` struct for ABI records.
- `CStr` and `ByteView` are borrowed views; they cannot escape the call, be stored, be returned, or be captured by an escaping closure. `CString` is owned and drops its buffer. A `ByteView` obtained from `Bytes`, a slice, or `Mapping` is valid only for the dynamic extent of the call; the foreign callee MUST NOT retain its pointer or length after the call returns.
- Raw pointers may be null only when an unsafe contract explicitly models and checks nullability. Safe code cannot dereference raw pointers. Before entering `unsafe`, wrappers validate nullability, alignment, bounds, and length; raw pointed-to memory must be live, initialized for reads, and valid for writes.
- Raw pointers carry provenance and are not interchangeable with integer addresses in safe signatures. Pointer arithmetic is byte-based and unsafe; address conversion is unsafe. `usize` is pointer-width for the selected ABI profile, but foreign declarations MUST use fixed-width integers where the ABI requires them.
- Callbacks use `extern "C" fn(...) -> ...` types. They cannot capture state. Pass an explicit `*mut u8` context pointer and recover it in the callback. Callbacks and callbacks from foreign threads are unsafe and audited; a callback from a foreign thread must use initialized TLS and must not touch borrowed Cerulean state.
- Calling convention, argument/return classification, stack alignment, symbol versioning, and dynamic-library rules are defined by the target ABI profile in Appendix D.

## 10.9 Foreign modules in the build graph

Foreign code may be inline in a `foreign` block or declared as separate sources in the manifest:

```toml
[foreign.sqlite]
lang = "c"
sources = ["vendor/sqlite/sqlite3.c"]
headers = ["vendor/sqlite/sqlite3.h"]
include = ["vendor/sqlite"]
link = ["m"]
abi = "x86_64-unknown-linux-gnu"
runtime = "host"
trust = "sandbox"

[foreign.cuda]
lang = "abi"
dynamic = true
optional = true
soname = "libcuda.so.1"
abi = "x86_64-unknown-linux-gnu"
runtime = "host"
trust = "native"
symbols = [
  { name = "cuInit" },
  { name = "cuMemAlloc_v2" },
]
```

- The compiler parses C headers with libclang and checks declarations where possible.
- Function-like macros are not imported. Use a shim.
- C++ sources are compiled with a pinned C++ compiler and expose `extern "C"` symbols.
- Rust sources are compiled with a pinned Rust toolchain and expose `extern "C"` symbols.
- Assembly sources are assembled with the target assembler.
- A precompiled/dynamic library uses `lang = "abi"`, `dynamic = true`, `soname`, `abi`, `runtime`, `trust = "native"`, and exact `symbols`; no absolute or path-like host paths are allowed.
- Exact symbol names and versions are checked; a legacy alias is never substituted silently. Optional libraries (`optional = true`) return a typed unavailable result from the safe wrapper when absent.
- A foreign module whose runtime profile or ABI is incompatible with the selected target/profile is rejected with `E0810` before code generation. `freestanding` forbids host-runtime dependencies such as libc, dynamic loading, TLS, and host threads unless the profile explicitly provides them.
- The build cache key includes source hash, headers, include paths, compiler version, target, ABI profile, runtime profile, symbol declarations, flags, and trust mode.
- Foreign diagnostics use `F####` codes and include both the foreign source span and the Cerulean declaration span.

## 10.10 Trust and sandboxing

- `trust = "native"` means the foreign code runs in-process with the process’s authority. It is a trust boundary. `ceru audit` reports it; policy can forbid it. Dynamic native libraries and foreign-thread creation require this trust mode.
- `trust = "sandbox"` requires compiling the foreign module to WASM and importing only the capabilities declared in the manifest. It cannot access the filesystem, network, or processes unless those imports are granted; undeclared imports MUST be rejected at link time (§10.12).
- Agent-generated C/C++ should default to `trust = "sandbox"` unless the task requires native hardware or performance.
- Native foreign code cannot be statically capability-confined. A safe wrapper cannot claim the foreign module has no I/O; the trust decision is explicit. Native foreign threads and callbacks are recorded by `ceru audit`; policy may deny `foreign` or `gpu`.
- Sandboxed foreign code still uses the same ABI declarations; the compiler generates the WASM host imports.
- A conforming `ceru run --sandbox` MUST enforce the selected policy at runtime for both Cerulean capabilities and sandboxed foreign imports.

> **Reference-profile status (B0).** The current self-hosted reference compiler does not implement sandboxed foreign compilation or the WASM sandbox foreign-import allowlist. `ceru run --sandbox` currently adds only a static check-policy deny list (`fs`, `net`, `proc`, `env`, `clock`, `rng`, `spawn`, `args`, `stdin`, `gpu`, `foreign`, `unsafe`); it does not provide runtime enforcement for sandboxed foreign imports. Conforming implementations MUST implement the normative sandbox model above; this note records the reference profile's gap and does not weaken the requirement.

## 10.11 What is not guaranteed

- Native foreign code is not memory-safe. Cerulean checks ABI and wrapper contracts; it does not prove C, C++, or assembly correctness.
- C++ templates, exceptions, classes, and inheritance across the boundary are out of scope for v0.1; only the C-linkage shim rules of §10.4 are guaranteed.
- Direct Rust ABI interop is out of scope (§10.5); only the C ABI shim is supported.
- Inline asm is not semantically verified. It is a local, audited escape hatch (§10.7).
- Foreign capabilities cannot be statically confined for native code (§10.10). Use sandboxed modules or accept the trust boundary.
- Availability and version behavior of a host dynamic library or JIT compiler are deployment inputs, not build-time guarantees; optional dynamic libraries must be handled through typed runtime results (§10.9).
- Native foreign threads are unmanaged relative to structured `Spawn`; only the declared `host` runtime profile's TLS and process-wide exit contract applies.
- A C header may expose a macro or inline function that cannot be called directly; a shim is required (§10.9).

## 10.12 Implementation notes

- Lex `foreign` blocks as declarations, but enter raw mode only after `code LANG`.
- Represent foreign declarations in a separate namespace and check their ABI types and `@repr("C")` layout against the target ABI profile (§10.8).
- Build an ABI verifier that checks size, alignment, field offsets, enum representation, calling convention, stack argument marshalling, symbol existence, symbol versions, and optional dynamic availability.
- Lower inline asm to a target-specific IR node with explicit inputs, outputs, clobbers, and options; do not model it as an opaque string.
- Record every foreign symbol, trust mode, ABI/runtime profile, declared dynamic-library SONAME/symbol requirement, intrinsic registry entry, unsafe block, and asm block in the build certificate.
- For sandboxed modules, generate a WASM import list and reject undeclared imports at link time (§10.10).
- Resolve every intrinsic through the single machine-readable registry required by §10.14; never duplicate method-type tables in separate compiler passes.

## 10.13 Process interoperability

Language runtimes without a stable C ABI are called through the `Proc`
capability rather than an invented ABI. A process call names an executable and
an explicit argument vector; the capability returns `Output` with status,
stdout, and stderr. The reference ecosystem profile and its toolchain tests
are defined in [`16-ecosystem-and-media.md`](16-ecosystem-and-media.md) §16.3.
Process authority is not ambient: `Proc` must be supplied by the caller or an attenuated parent capability. A process boundary does not make foreign code safe, and it is audited like a native foreign island.

## 10.14 Compiler and runtime intrinsics

Compiler and runtime intrinsics are declared, checked, target-specific, and
unsafe. There is no implicit `Raw` namespace or prelude table of magical
methods, and an implementation MUST NOT special-case intrinsic return types in
one compiler pass while omitting them in another.

- An intrinsic is declared inside `foreign "intrinsic" <name> { ... }`, using
  the same `pub fn` signature form as a foreign declaration. Intrinsic blocks
  contain no `include`, `link`, or `code` items; those are `E0609`.
- Intrinsic declarations are permitted only in implementation-provided
  standard-library/runtime modules (module paths beginning with `std.` or a
  profile-declared runtime namespace), never in arbitrary application modules.
  A misplaced, undeclared, or target-unsupported intrinsic is `E0613`.
- Every implementation MUST publish a machine-readable **intrinsic registry**
  consumed by the type checker, code generator, diagnostics, and documentation.
  Each entry gives the module/name, exact signature, effect class, target
  predicate, precondition, return/error convention, and whether the operation
  may trap. Effect classes are the closed set `pure`, `mem.read`, `mem.write`,
  `alloc`, `sync`, and `target`. The registry is part of the target/profile
  contract; a backend MUST reject an intrinsic it cannot implement
  (`E0809`/`E0613`) rather than lower it incorrectly.
- Published target-profile extension intrinsics (for example, a `machine`
  namespace consumed by `std.raw` and `std.gpu`) MAY extend the registry beyond
  the portable core. They remain target/profile-specific, unsafe, and subject
  to the same registry and checking rules; high-level operations MUST NOT be
  exposed as portable core intrinsics or in an ambient namespace.
- Every intrinsic call is unsafe and requires an `unsafe "reason"` block
  (`E0601`/`E0611`). Intrinsics do not carry authority. Safe wrappers validate
  arguments, check capabilities where authority is involved, and translate
  raw status/errno values into typed `Result` errors. A raw status or negative
  error code MUST NOT escape a safe API. The low-level wrappers in `std.raw`
  (and other boundary modules) are unsafe boundary functions, not safe APIs;
  safe APIs layered above them must enforce this validation and error
  translation.
- Required intrinsic families include endian-explicit raw loads/stores for
  fixed-width integers and IEEE bit patterns, pointer address/byte-offset
  conversion, memory allocation/deallocation or arena primitives, and
  synchronization atomics where the profile exposes them. Target math and SIMD
  instructions MAY be registry entries used only by `std.math`/`std.simd`.
- High-level operations are not core intrinsics. File open/read/write, `mmap`,
  dynamic loader calls, device initialization, process exit, dequantization,
  dot products, activations, and model formats belong to `std.sys`, `std.raw`,
  `std.gpu`, `std.math`, `std.simd`, or application libraries behind the
  capability and unsafe boundaries. In particular there is no safe ambient
  `Raw.open`, `Raw.mmap`, `Raw.exit`, `Raw.exp`, `Raw.dot_f32`, or `Raw.dequant`.
- A model declaration is illustrative of the form:

```cerulean
module std.platform;

foreign "intrinsic" raw {
  pub fn load_u32_le(ptr: *const u8) -> u32;
  pub fn store_u32_le(ptr: *mut u8, value: u32);
}

pub fn read_u32_le(view: ByteView) -> Result[u32, MemoryError] {
  if (view.len() < 4) {
    return Err(MemoryError.InvalidRange);
  }
  unsafe "view is a live borrow for this call and its length was checked to cover four initialized bytes" {
    return Ok(raw.load_u32_le(view.ptr()));
  }
}
```

The registry entry for `load_u32_le` states the pointer-validity, alignment, and
four-byte bounds precondition, little-endian interpretation, `mem.read` effect,
and target availability. The safe wrapper receives a live `ByteView` borrow,
checks its length, and passes its pointer only inside an unsafe block; the
unsafe block records why the precondition holds. An audit records the unsafe
block and intrinsic call.

## 10.15 ABI and runtime profile obligations

Every foreign declaration and intrinsic registry entry is interpreted under the
target ABI profile and selected runtime profile defined in
[`appendix-d-abi-and-runtime.md`](appendix-d-abi-and-runtime.md). The profile is
part of the build inputs and build certificate. A compiler or runtime MUST
reject a module whose ABI, runtime profile, symbol version, optional dynamic
library requirement, or TLS/thread requirement is incompatible with the selected
target with `E0810`, `E0613`, or `E0809` as applicable; intrinsic declaration
and placement errors use `E0609` and `E0613` (§10.14).

**Lean formalization.** Foreign boundaries and trust isolation are mechanized
in `spec/lean/Cerulean/Foreign.lean`: ABI-safe type checks (`text_not_abi`,
`bytes_not_abi`, `list_not_abi`, `option_not_abi`, `result_not_abi`,
`reprC_struct_is_abi`), intrinsic block well-formedness and registry closure
(`intrinsic_block_rejects_code`, `intrinsic_registry_closed`,
`intrinsic_call_requires_unsafe`, `intrinsic_call_requires_registry`),
`SafeTrustExpr`/`TrustSafeRun` isolation (`safe_program_no_trust_steps`,
`safe_run_false_no_trust`), audit completeness (`audit_complete`,
`safe_program_audit_empty`), runtime profiles and symbol versions
(`freestanding_rejects_host`, `exact_symbol_match`,
`legacy_alias_not_substituted`), optional dynamic libraries
(`optional_missing_typed`), C++/Rust shims (`cpp_requires_c_linkage`,
`rust_panic_boundary_required`), callbacks/foreign threads, sandbox imports,
and closed inline-asm options (`asm_option_in_closed_set`,
`asm_unknown_option_rejected`). Native foreign/asm code remains a trust
boundary outside the memory-safety theorem.
