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
The standard library is never injected implicitly.

| Module | Contents |
|---|---|
| `std.core` | ordering, min/max/clamp, signs, range helpers |
| `std.math` | constants and C `libm` wrappers for sqrt/pow/trig/exp/log/rounding |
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
| `std.interop` | C ABI/process interop helpers for external language runtimes |
| `std.net` | capability-preserving TCP connect/listen/scope helpers |
| `std.http` | HTTP/1.1 URL, request, host, and header model |
| `std.media` | libvlc playback, seek, volume, and decoded frame bindings |
| `std.json` | recursive JSON value, parser, stringifier, and access helpers |
| `std.log` | clock-stamped stderr logging |
| `std.testing` | small assertion helpers |
| `std.gui` | GTK4 + Cairo native desktop bindings (window, events, drawing, images, headless screenshots) |

## Native capabilities

The LLVM/C native runtime implements `Fs`, `Net`, `Args`, `Clock`, `Rng`,
`Env`, `Stdin`, and `Proc` handles. `std.net` exposes TCP connect/listen and
connection read/write/close; `std.http.fetch` performs a real HTTP/1.1
request through the capability. The interpreter implements the same `Net`
surface; `Proc` remains interpreter-only-unavailable as documented by the
reference implementation.

## Platform requirements

`std.math` links `libm`. `std.gui` needs GTK4 and Cairo development files and
is linked through `pkg-config` (`gtk4`, `cairo`). `std.media` dynamically
loads the host libvlc codec engine (`libvlc.so.5`), and the checked-in
`tests/fixtures/media/` WAV/OGG/MP4 files provide deterministic playback
tests. The reference executable uses the checked-in runtime; no package
manager or registry is required for the core language or GUI stdlib.
