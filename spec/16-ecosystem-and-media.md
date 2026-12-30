# 16 — Ecosystem, interop, and media

## 16.1 Problem

A systems language is only useful if ordinary applications can be built from
its own libraries, while still using the code and tools that already exist in
the surrounding ecosystem. Two failure modes are rejected:

1. a standard library that is a thin alias for another language's runtime, so
   Cerulean programs do not actually exercise Cerulean; and
2. an application story that cannot call the major language ecosystems at all,
   so agents must leave the language to do real work.

This chapter defines the source-first library boundary, language interop, and
the media application profile that a conforming implementation exposes.

## 16.2 Source-first standard library

The standard library is a set of ordinary Cerulean modules under
`stdlib/src/std/`. Modules MUST be loaded by module path and MUST NOT be
injected implicitly.

Application logic in the standard library MUST be written in Cerulean. A module MAY contain a `foreign` declaration only when the declaration is a platform or runtime binding that cannot be expressed in Cerulean:

- `std.math` provides mathematical functions; target instruction intrinsics or a host math-library binding MAY implement them only under the accuracy and special-value contract in §16.2.1;
- `std.gui` provides window, canvas, and drawing APIs; a target MAY bind a native window system, or implement them purely in Cerulean as the reference software canvas does;
- `std.media` provides container and playback APIs; a target MAY bind a host media codec/container engine, or implement a pure model as the reference implementation does;
- `std.sys`/`std.raw` bind low-level OS/runtime operations and compiler intrinsics behind typed, capability-aware, unsafe wrappers;
- `std.gpu` binds optional accelerator drivers and kernel submission behind the `Gpu` capability and unsafe wrappers.

All module policy, data structures, parsing, formatting, control flow, and error mapping MUST be Cerulean source. A module MUST NOT delegate its application-level algorithms to a foreign callback merely to shorten the implementation. Low-level OS and device operations MUST NOT use an ambient intrinsic namespace or bypass capabilities; the safe wrapper validates inputs, checks capabilities, and converts raw status codes to typed `Result` errors. `std.raw` is the low-level unsafe boundary; safe APIs MUST be capability-aware typed `Result` wrappers around it. Pure-Cerulean implementations are permitted. The reference source standard library contains 27 modules under `stdlib/src/std/`; all are Cerulean source, with no C/C++/Rust/asm foreign code or linker libraries. `std.raw` and `std.platform` declare registry-backed `foreign "intrinsic"` blocks behind unsafe wrappers. `std.simd`, `std.gpu`, `std.sys`, and `std.platform` are present; the machine runtime implements `Fs`, `Net`, `Args`, `Clock`, `Rng`, `Env`, `Stdin`, `Proc`, `Spawn`, and `Gpu` with deterministic CPU/unavailable fallback.

The required source modules cover at least:

- core values, text, collections, sorting, and encoding;
- math, SIMD, time, random, paths, IO, filesystem and memory-mapping wrappers;
- optional GPU/accelerator wrappers with a CPU fallback;
- environment, arguments, processes, networking, and HTTP message handling;
- JSON, logging, testing, and GUI bindings;
- process interop and media playback.

### 16.2.1 Math contract

`std.math` exposes `sqrt`, `exp`, `log`, trigonometric, hyperbolic, rounding,
and activation-style functions as documented signatures. The library MUST
provide a portable Cerulean scalar implementation for every required function;
a target instruction or host math-library binding MAY replace it only when it
meets the same documented contract.

- `sqrt` for `f32` and `f64` MUST be correctly rounded under IEEE-754 default
  semantics.
- Every other transcendental or approximation function MUST publish its domain,
  special-value behavior, and maximum error bound (ULP or relative error) in
  its API documentation. Edge cases such as `exp(+inf)`, `exp(-inf)`, NaN,
  signed zero, and domain errors MUST be specified and tested.
- Accuracy bounds are conformance requirements for the declared profile; an
  implementation MUST NOT leave accuracy “platform-dependent” without stating
  a bound and testing it.
- `std.math` functions are library APIs. They are not ambient `Raw.*` methods;
  math intrinsics are internal registry entries used only by the library.

### 16.2.2 SIMD contract

`std.simd` provides portable vector operations with a scalar Cerulean reference
semantics. Target SIMD intrinsics MAY implement these operations, but a scalar
fallback MUST exist and pass the same tests. Operations covered by the default
IEEE profile MUST match their scalar reference semantics; reductions that
change evaluation order MUST declare their order and tolerance. Vector types
and intrinsics are a library/target contract, not core language syntax.

### 16.2.3 Accelerator and GPU boundary

`std.gpu` is optional. Device discovery, memory allocation, upload/download,
and kernel submission require a reachable `Gpu` capability; safe callers receive
typed errors or an unavailable result when no device or driver exists and MUST
be able to fall back to the CPU path. Driver loading, JIT compilation, and
kernel launch happen in audited unsafe wrappers around a manifest foreign module
with `trust = "native"` and a declared `host` runtime profile. CUDA, PTX, and
other vendor kernel languages are not core Cerulean syntax. Cross-backend
correctness and performance reports follow §13.11.1.

### 16.2.4 Model and format boundary

GGUF parsing, quantized tensor formats, inference kernels, and model-specific
algorithms are application/library concerns. They MUST NOT add core syntax,
prelude namespaces, or mandatory compiler intrinsics. Optional profile-declared
extension intrinsics in the implementation's intrinsic registry MAY back
`std.raw` and `std.gpu`; they do not add core syntax, prelude namespaces, or
mandatory portable intrinsics. A pure-Cerulean engine may implement model logic
above `std.raw`, `std.math`, `std.simd`, `std.gpu`, and `Fs` using the
unsafe/capability rules in this specification.

## 16.3 Language interoperability

Cerulean interop has two specified forms.

### 16.3.1 In-process C ABI foreign modules

C and C++ code follows [`10-foreign-and-asm.md`](10-foreign-and-asm.md).
Foreign functions are unsafe, are called only through checked `unsafe`
blocks, and are wrapped by safe Cerulean APIs with stated contracts. C++
exposes `extern "C"` shims. A foreign module MUST NOT expose its native ABI
directly, and exceptions or panics MUST NOT cross the C ABI boundary.

### 16.3.2 Process interoperability

Tools and language runtimes that do not provide a stable C ABI are called as
processes through the `Proc` capability. A process program and each argument
MUST be explicit; the capability records the invocation and the resulting
`Output` (status, stdout, and stderr). Process execution is not safe ambient
authority: it requires a `Proc` capability.

The reference ecosystem profile supports observable calls to code or binaries
from:

`C`, `C++`, `Rust`, `Go`, `Python`, `Java`, `JavaScript/TypeScript`,
`C#/.NET`, `Swift`, and `Zig`.

For compiled targets, the language toolchain produces a C ABI shim or an
executable; for interpreted or managed targets, it produces an executable
wrapper or invokes the documented launcher. The Cerulean program supplies the
invocation through `Proc`. Toolchain discovery, wrapper construction, and
output assertions MUST be covered by automated tests. A missing required
toolchain is a verification stop condition, not a passing skip.

Process interop MUST preserve the seal of the capability boundary: the
Cerulean program cannot acquire `Proc` without a configured capability, and
the runtime MUST NOT silently search `PATH` for an extra authority.

## 16.4 Media application profile

A Cerulean media application MUST keep its application logic in Cerulean.
Playlist state, selection, transport state, seeking, volume policy, UI
drawing, event handling, and test assertions are Cerulean code. A native
codec/container engine MAY be used where decoding is not practical to
reimplement; that engine is a foreign trust boundary and MUST be isolated in
a platform binding such as `std.media`.

The reference profile requires:

- load, play, pause, stop, resume, seek, volume, and playlist operations;
- WAV/PCM, OGG/Vorbis, and MP4/H.264+AAC fixtures;
- a headless playback test that reports duration, player state, and a decoded
  frame for video;
- a headless or native screenshot assertion with non-zero dimensions;
- no external application code: the player is `examples/vlc_cerulean/`, built
  with `ceru build`.

The media engine MUST expose an opaque handle and a frame buffer with explicit
ownership. Frame buffers are read under a lock; the UI copies the current
frame before releasing the lock. The engine MUST NOT retain a Cerulean
pointer after a call returns. The checked-in `examples/vlc_cerulean` validates
container magic and WAV duration, exercises playlist/transport/volume state and
software preview, and writes PNG screenshots; its CLI only renders
frames/screenshots and runs self-tests. Decoded audio/video frames and
host-codec integration remain an open Level 7 target.

## 16.5 Verification requirements

An implementation claiming this profile MUST pass:

- `ceru check examples`, `ceru fmt --check examples`;
- `ceru check stdlib`, `ceru fmt --check stdlib`;
- `ceru verify examples`;
- the compiler test suite, including process interop for all ten language
  families in §16.3.2 and media playback for all three fixture formats;
- `ceru build examples/vlc_cerulean --out build/vlc_cerulean` and its
  `--self-test` mode.

The tests MUST assert observable output, not only an exit code. Missing
toolchains or codec engines are reported as unavailable prerequisites; the
implementation MUST NOT claim the profile when a required path was skipped.

The standard-library profile additionally requires:

- math accuracy and special-value tests for every declared `std.math` function,
  including correctly rounded `sqrt`;
- scalar-reference versus target-SIMD equivalence tests for `std.simd`, with
  declared tolerances for any order-sensitive reductions;
- if an accelerator path is claimed, a `Gpu` capability check, CPU-fallback
  test, and cross-backend comparison reporting device, driver, fast-math mode,
  and explicit tolerance; if no device is available, report that prerequisite
  and still pass the CPU path;
- negative tests showing that raw OS/device operations cannot be reached
  through an ambient intrinsic namespace or without the required capability
  and unsafe wrapper;
- for a Level 9/verified claim, every safe Cerulean standard-library module
  and safe media/application code claimed as verified MUST carry the
  Lean-checked `AllProperties` certificate and be covered by the compiler/
  backend/runtime refinement proofs; platform/foreign/intrinsic unsafe
  wrappers remain declared trust boundaries and MUST NOT be reported as
  formally verified safe code (Chapter [`19-lean-verification.md`](19-lean-verification.md)).

## 16.6 Trust and non-guarantees

Foreign code and external programs are outside the safe Cerulean proof
boundary. The compiler checks ABI declarations and wrapper contracts; it does
not prove C/C++/Rust memory safety, process outputs, codec correctness, or
the absence of hostile behavior. Native process interop inherits the host
authority of the process, even when launched by a capability value. Media
parsers are a hostile-input boundary; production players SHOULD sandbox the
codec engine. Accelerator drivers, JIT compilers, and host math libraries are
also deployment trust inputs: their version and behavior are recorded by
reports and are not guaranteed to be bit-identical across hosts.

## 16.7 Change process

Adding or removing a required ecosystem family or media format requires:

1. a concrete agent/application failure or measurable capability gap;
2. the smallest interop or library change that addresses it;
3. automated fixtures and an observable acceptance signal;
4. a compatibility statement for existing programs and toolchains;
5. a falsification test showing that the new path is not a thin skip.

The default remains C ABI first, source-first standard library, and explicit
capability boundaries.
