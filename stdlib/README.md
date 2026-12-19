# Cerulean source standard library

This tree contains the source standard library shipped with the self-hosted
compiler and the retained legacy compiler. Modules are ordinary Cerulean
sources rooted under `stdlib/src/`; a program imports them by module path:

```cerulean
import std.math;
import std.text;
import std.json;

fn main(_caps: Caps) {
    print(f"{math.sqrt(9.0)} {text.trim("  hi  ")}");
}
```

The loader resolves `std.*` imports from this tree after user package roots.
The standard library is never injected implicitly. Every module is Cerulean
source with no inline C/C++/Rust/asm, linker libraries, or external runtime
dependencies. `std.raw` and `std.platform` declare registry-backed
`foreign "intrinsic"` blocks behind unsafe wrappers.

| Module | Contents |
|---|---|
| `std.core` | ordering, min/max/clamp, signs, range helpers |
| `std.math` | constants and pure-Cerulean sqrt/pow/trig/exp/log/rounding |
| `std.text` | join, repeat, trim, replace, split helpers, integer parsing, padding |
| `std.collections` | slice/List/Map helpers, sums, extrema, reverse, fill |
| `std.sort` | insertion sort for `i64`, `i32`, and `Text`, binary search, sorted checks |
| `std.encoding` | hex encode/decode and padded base64 encoding |
| `std.path` | join, basename, dirname, stem, extension, separator normalization |
| `std.io` | print/read wrappers over `Fs`, `Stdin`, and `Text` |
| `std.fs` | filesystem capability wrappers and append/read helpers |
| `std.time` | `Duration` constructors, clock reads, sleep, elapsed time |
| `std.random` | bounded random values, shuffling, random byte buffers |
| `std.env` | environment lookups and scoped environments |
| `std.args` | argument lookup, flags, and following values |
| `std.proc` | process execution wrappers over `Proc` |
| `std.interop` | process capability helpers for external language runtimes |
| `std.net` | capability-preserving TCP connect/listen/scope helpers |
| `std.http` | HTTP/1.1 URL, request, host, and header model |
| `std.media` | pure container-header inspection, media state model, and compatibility handle API |
| `std.json` | recursive JSON value, parser, stringifier, and access helpers |
| `std.log` | clock-stamped stderr logging |
| `std.testing` | small assertion helpers |
| `std.gui` | raster canvas, PNG writer, decorated HiDPI Wayland window backend, drawing primitives, input events, viewport scaling, and TrueType fonts |
| `std.simd` | portable scalar reference vector arithmetic and reductions |
| `std.gpu` | optional accelerator wrappers behind the `Gpu` capability with deterministic CPU fallback |
| `std.sys` | capability-aware wrappers for filesystem, environment, clock, randomness, process, network, and stdin services |
| `std.raw` | registry-backed low-level intrinsic wrappers behind explicit unsafe contracts |
| `std.platform` | declared compiler/runtime intrinsic signatures for target profiles |

## Runtime capabilities

The self-hosted C-free machine runtime implements `Fs`, `Net`, `Args`, `Clock`,
`Rng`, `Env`, `Stdin`, `Proc`, `Spawn`, and `Gpu` with direct Linux syscalls and
no C runtime; `Gpu` uses a deterministic CPU or unavailable fallback. `std.net`
exposes TCP connect/listen and connection read/write/close; `std.http.fetch`
performs an HTTP/1.1 request through the capability. The retained legacy
interpreter provides `Fs`, `Net`, `Clock`, `Rng`, `Env`, `Args`, and `Stdin`;
its `Proc` returns an explicit error. The legacy native C and LLVM runtimes
implement `Fs`, `Net`, `Args`, `Clock`, `Rng`, `Env`, `Stdin`, and `Proc`.
Fake capability handles are interpreter-only.

`std.raw` is the low-level unsafe boundary over registry-backed intrinsics;
safe wrappers in the other modules provide capability handles and `Result`
validation.

`std.math` implements its algorithms directly in Cerulean; `std.gui` renders
to an in-memory software canvas or a live decorated Wayland window (with
client-side controls and optional anti-aliased TrueType system fonts) and
writes RGB PNG files through the `Fs` capability; `std.media` parses WAV/OGG/MP4
headers and advances a deterministic playback state model in Cerulean.
Headless use needs no display server; no external GUI toolkit, codec engine,
math library, package manager, or registry is required.

## Platform requirements

Native Wayland windows require a running Wayland compositor (`WAYLAND_DISPLAY`
and `XDG_RUNTIME_DIR`); headless canvas rendering requires no display. On
x86-64 Linux, the default C-free machine backend needs no host C toolchain
to build or run these modules. The retained LLVM/C backends need `llc`/`opt` or
a host C/C++ toolchain and the checked-in `runtime/`; the legacy compiler also
needs Python 3.10+. The checked-in `tests/fixtures/media/` WAV/OGG/MP4 files
provide deterministic media fixtures for header and state tests.
