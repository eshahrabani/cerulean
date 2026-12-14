# Cerulean source standard library

This tree contains the source standard library shipped with the reference
implementation. Modules are ordinary Cerulean sources rooted under
`stdlib/src/`; a program imports them by module path:

```cerulean
import std.math;
import std.text;
import std.json;

fn main(_caps: Caps) {
    print(f"{math.sqrt(9.0)} {text.trim("  hi  ")}");
}
```

The loader resolves `std.*` imports from this tree after user package roots.
The standard library is never injected implicitly. Every module is pure
Cerulean source: there are no `foreign` blocks, inline C code, linker
libraries, or native runtime bindings in this tree.

| Module | Contents |
|---|---|
| `std.core` | ordering, min/max/clamp, signs, range helpers |
| `std.math` | constants and pure-Cerulean sqrt/pow/trig/exp/log/rounding |
| `std.text` | join, repeat, trim, replace, split helpers, integer parsing, padding |
| `std.collections` | slice/List helpers, sums, extrema, reverse, fill |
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
| `std.gui` | pure software raster canvas, drawing primitives, PNG writer, and headless event/handle helpers |

## Native capabilities

The self-hosted machine runtime implements `Fs`, `Net`, `Args`, `Clock`, `Rng`,
`Env`, `Stdin`, `Proc`, and `Spawn` with direct Linux syscalls and no C
runtime. `std.net` exposes TCP connect/listen and connection read/write/close;
`std.http.fetch` performs an HTTP/1.1 request through the capability. The
interpreter implements the same `Net` surface; `Proc` remains
interpreter-only-unavailable as documented by the reference implementation.

`std.math` implements its algorithms directly in Cerulean; `std.gui` renders
to an in-memory software canvas and writes indexed PNG files through the `Fs`
capability; `std.media` parses WAV/OGG/MP4 headers and advances a deterministic
playback state model in Cerulean. No display server, codec engine, math
library, package manager, or registry is required.

## Platform requirements

Only the host operating system and toolchain needed to build and run Cerulean
programs are required. The checked-in `tests/fixtures/media/` WAV/OGG/MP4 files
provide deterministic media fixtures for header and state tests.
