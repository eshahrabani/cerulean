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

Application logic in the standard library MUST be written in Cerulean. A
module MAY contain a `foreign` declaration only when the declaration is a
platform or runtime binding that cannot be expressed in Cerulean:

- `std.math` binds the host math library;
- `std.gui` binds the native window and drawing API;
- `std.media` binds the host media codec/container engine.

All module policy, data structures, parsing, formatting, control flow, and
error mapping MUST be Cerulean source. A module MUST NOT delegate its
application-level algorithms to a foreign callback merely to shorten the
implementation.

The required source modules cover at least:

- core values, text, collections, sorting, and encoding;
- math, time, random, paths, IO, and filesystem wrappers;
- environment, arguments, processes, networking, and HTTP message handling;
- JSON, logging, testing, and GUI bindings;
- process interop and media playback.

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
pointer after a call returns.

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

## 16.6 Trust and non-guarantees

Foreign code and external programs are outside the safe Cerulean proof
boundary. The compiler checks ABI declarations and wrapper contracts; it does
not prove C/C++/Rust memory safety, process outputs, codec correctness, or
the absence of hostile behavior. Native process interop inherits the host
authority of the process, even when launched by a capability value. Media
parsers are a hostile-input boundary; production players SHOULD sandbox the
codec engine.

## 16.7 Change process

Adding or removing a required ecosystem family or media format requires:

1. a concrete agent/application failure or measurable capability gap;
2. the smallest interop or library change that addresses it;
3. automated fixtures and an observable acceptance signal;
4. a compatibility statement for existing programs and toolchains;
5. a falsification test showing that the new path is not a thin skip.

The default remains C ABI first, source-first standard library, and explicit
capability boundaries.
