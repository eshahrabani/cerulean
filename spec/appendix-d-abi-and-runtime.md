# Appendix D — ABI profiles and runtime profiles

## D.1 Purpose and scope

This appendix defines the normative target ABI and runtime-profile rules used by
foreign declarations, compiler intrinsics, dynamic libraries, and foreign
threads. It does not replace a platform's published ABI; it makes the profile
the compiler and runtime claim explicit and testable.

A target triple selects an **ABI profile**. v0.1 defines one native ABI profile
normatively:

- `x86_64-unknown-linux-gnu` — System V AMD64 ABI for Linux, with the
  clarifications in §D.2.

Other targets MAY be supported, but an implementation MUST publish a named ABI
profile for each target and satisfy the same requirements: calling convention,
argument/return classification, stack alignment, aggregate layout, symbol
naming, and optional dynamic-library behavior must be specified, not inferred
from the host compiler's default flags. WASM targets use the selected WASM C
ABI profile and its declared imports; native and WASM profiles MUST NOT share
foreign declarations silently.

## D.2 x86-64 System V calling convention

The `x86_64-unknown-linux-gnu` profile follows the System V AMD64 psABI with
these mandatory properties:

- INTEGER-class scalar arguments (`bool`, integers, `usize`/`isize`, pointers,
  and C-compatible enums) use `rdi`, `rsi`, `rdx`, `rcx`, `r8`, and `r9` in
  order. SSE-class scalar arguments (`f32`, `f64`) use `xmm0` through `xmm7`
  in order. The two register sequences are independent; an eight-argument call
  may use registers from both.
- Aggregates use the psABI's eightbyte classification. Aggregates classified
  MEMORY, and all arguments beyond the available registers of their class, are
  passed in the stack argument area in declaration order. Implementations MUST
  support arbitrary argument counts; a six-argument host-call limit is
  non-conforming.
- Immediately before a `call`, `%rsp` MUST be 16-byte aligned. At callee entry,
  `[%rsp]` is the return address and the first stack argument is at
  `[%rsp + 8]`; subsequent stack arguments follow in increasing addresses.
- INTEGER-class results return in `rax` (with `rdx` for a second eightbyte).
  SSE-class results return in `xmm0` (with `xmm1` for a second eightbyte).
  MEMORY-class results use a caller-allocated return buffer passed as a hidden
  return pointer and the callee returns that pointer in `rax`. The hidden
  return pointer consumes the first INTEGER-class argument register (`rdi`)
  per the psABI, shifting subsequent user INTEGER arguments to later registers.
- Callee-saved registers are `rbx`, `rbp`, `rsp`, and `r12`–`r15`. The
  direction flag is clear on entry and return. Floating-point control state
  follows the psABI; an implementation MUST preserve the default control state
  unless the wrapper explicitly documents another mode.
- Variadic functions receive the number of vector registers used in `al`, as
  required by the psABI. Cerulean declarations do not have C varargs; variadic
  C functions are called only through a fixed-arity C shim.
- Function pointers, callbacks, and returned functions use the same
  convention. Exceptions, panics, and `longjmp` MUST NOT cross a Cerulean
  foreign boundary; a foreign library that unwinds across it violates the ABI
  contract.
- Struct and enum layouts passed across the boundary MUST satisfy
  `@repr("C")` and the ABI profile's size, alignment, field-offset, and enum
  representation rules. Layout mismatch is `E0604`/`F0005`.

## D.3 Symbols, versions, and optional dynamic libraries

- A foreign declaration names an exact ABI symbol. The compiler MUST NOT
  silently resolve an undeclared alias or substitute a legacy symbol for a
  versioned symbol. For example, a declaration of `cuMemAlloc_v2` must resolve
  to that symbol, not to the legacy `cuMemAlloc` entry point.
- Symbol versions, virtual addresses, and ABI hashes are declared in the
  foreign ABI manifest and recorded in the build certificate. A dynamic loader
  resolves only the declared symbols and versions; a missing symbol is an error
  in a required declaration and a typed unavailable result in an `optional = true`
  declaration.
- `link` entries in source and manifests are logical library names or SONAMEs,
  such as `m` or `libcuda.so.1`. Path-like or absolute host entries are not
  permitted in source, manifests, lockfiles, or build certificates and are
  rejected with `E0806`; they break deterministic builds and host portability.
  Library search order is part of the target runtime profile and MUST be
  documented.
- A precompiled or dynamically loaded foreign library uses `lang = "abi"` with
  `dynamic = true`, `soname`, `abi`, `runtime`, `trust = "native"`, and explicit
  `symbols`. `optional = true` requires the safe wrapper to return a `Result`
  when the library or symbol is unavailable; the compiler and runtime MUST NOT
  abort merely because an optional accelerator driver is absent.
- The build certificate records the declared SONAME, ABI profile, symbol
  requirements, and manifest hash. Execution, verification, and benchmark reports
  record the actually loaded library or driver version when available. Dynamic
  library bytes are not part of the built artifact's reproducibility hash.

## D.4 Runtime profiles

Every execution or foreign declaration selects a **runtime profile**. A
manifest foreign entry may set `runtime = "freestanding"` or `runtime = "host"`;
if omitted, the target profile's published default applies. A foreign
declaration written only in source carries no manifest fields and is interpreted
under the target's published default ABI and runtime profiles unless a manifest
foreign module entry selects another profile for it. A target/backend profile
(such as the machine profile's raw ELF loader extension) MAY define the default
runtime services it provides; those services are part of the selected profile
and MUST be published. An implementation MUST publish which runtime profiles
each target and backend supports. Sandboxed WASM modules use the selected WASM
host-import profile; the native host-runtime services in the `host` row apply
to them only when that WASM profile explicitly imports them.

| Profile | Contract |
|---|---|
| `freestanding` | No host C runtime, libc, dynamic loader, or thread runtime is assumed. Foreign declarations may call only self-contained/static C-ABI functions and runtime services explicitly listed in the profile. Dynamic libraries, host TLS, libc constructors, and host threads MUST be rejected with `E0810` unless the profile explicitly provides and documents them. |
| `host` | The runtime provides the host C runtime services required by linked and dynamically loaded foreign libraries: relocation and symbol resolution, supported TLS models, thread creation/join and TLS initialization for new threads, constructors/destructors, and process-wide exit. The runtime and loader version are deployment inputs recorded by execution reports. |

### D.4.1 Initialization and shutdown

In the `host` profile:

- Constructors (`DT_INIT`, `DT_INIT_ARRAY`) run in dependency order before the
  first call into a foreign module and before `main` for statically linked
  modules. The runtime initializes TLS and loader metadata before invoking a
  constructor.
- Destructors (`DT_FINI_ARRAY`, `DT_FINI`) run in reverse order on normal
  program termination when the runtime supports orderly shutdown. Panic,
  abort, or a forced process exit may skip destructors; unwinding across a
  foreign boundary is still forbidden.
- When native foreign code may have created unmanaged threads, normal
  termination MUST use process-wide exit semantics (on Linux, `exit_group`
  rather than a main-thread-only `exit`) so unmanaged threads cannot keep the
  process alive. Foreign threads are outside structured `Spawn` and are
  permitted only under `trust = "native"`; they are reported by `ceru audit`.
- A callback from a foreign thread into Cerulean MUST use the declared
  `extern "C"` ABI, run with initialized TLS, and follow the same ownership and
  synchronization rules as any other callback. It must not access borrowed
  Cerulean state whose extent has ended.

A `freestanding` implementation that supplies any of these services MUST list
them explicitly in its published profile. Hidden reliance on host loader,
pthread, or libc internals is non-conforming.

## D.5 Conformance and falsification

An implementation claiming a target ABI/runtime profile MUST pass:

- calls with more than six integer arguments and mixed integer/SSE arguments,
  including stack alignment and return conventions;
- `@repr("C")` aggregate pass/return, including MEMORY-class and hidden return
  pointer cases;
- callbacks with context pointers and correct callee-saved register behavior;
- exact symbol-version resolution and rejection of an undeclared legacy alias;
- an optional dynamic library whose absence returns a typed error/fallback,
  with no loader crash;
- a `freestanding` rejection (`E0810`) for a foreign module requiring host
  runtime, TLS, dynamic loading, or constructors;
- in `host` mode, constructor/destructor ordering, TLS initialization,
  foreign-thread creation/join, callback entry, and process-wide exit with an
  unmanaged thread present.

Falsification is any silent use of a host runtime service in `freestanding`
mode, any accepted absolute library path, any implicit symbol alias fallback,
any argument-count limit below the declared ABI, or any foreign-thread/exit
behavior that leaves the process hung or accesses invalid TLS.
