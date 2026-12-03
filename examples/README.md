# Examples

These files are illustrative Cerulean programs. They are **not** conformance fixtures; they make the specification concrete and seed the future example/conformance corpus. The reference implementation parses, checks, and (where a `main` exists and the host toolchain permits) runs them; `ceru verify examples` is green. They are kept in canonical `ceru fmt` form.

Caveats:

- Module declarations are illustrative; a file under a package `src/` must declare the matching module path.
- Some examples assume prelude types such as `Option`, `Result`, `Text`, `List`, `TaskError`, and `IoError`.
- `ffi-*.ceru` examples require the corresponding foreign toolchain and are not portable to every target.
- `inline-asm.ceru` is x86_64-specific.
- The examples deliberately use explicit signatures even where local inference is allowed, except where demonstrating inference.
- If an example and the specification disagree, the specification wins.

| File | Demonstrates |
|---|---|
| `hello.ceru` | Module, `main`, `print`, `Result` |
| `overview.ceru` | Structs, enums, contracts, `inout`, `try`, optional locals |
| `types.ceru` | `unknown`, type patterns, `as?`, `Option`, `Result` |
| `ownership.ceru` | Slices, `inout`, `List`, scoped `&place` view |
| `capabilities.ceru` | Capability parameter, attenuation, fake-friendly `Fs` |
| `contracts.ceru` | `requires`/`ensures`, tests, property tests |
| `proofs.ceru` | `ceru prove` linear postcondition proof |
| `ffi-c.ceru` | Inline C, safe wrapper, unsafe reason |
| `ffi-cpp.ceru` | Inline C++ with `extern "C"`, safe wrapper |
| `ffi-rust.ceru` | Inline Rust with `extern "C"` |
| `ffi-asm.ceru` | Assembly module and C ABI symbol |
| `inline-asm.ceru` | Inline asm expression, outputs, options |
| `concurrency.ceru` | Structured scope, tasks, borrowed slices |
| `gui_studio/` | High-complexity native GTK4 desktop application using `std.gui` |

Additional ecosystem examples:

| Path | Demonstrates |
|---|---|
| `call_interop.ceru` | Checked-in process interop driven through `std.interop` and `Proc` |
| `vlc_cerulean/` | Native GTK4 VLC-style player: playlist, transport, seeking, volume, decoded video frames, and headless screenshot tests |

The VLC application uses `std.media`/libvlc for codec/container decoding; all
application policy and UI logic is Cerulean. See the app README for commands.
