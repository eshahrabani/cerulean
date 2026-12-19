# Examples

These files are illustrative Cerulean programs. They are **not** conformance
fixtures; they make the specification concrete and seed the example corpus. On
x86-64 Linux every single-file example builds with the default self-contained
machine backend into a static C-free ELF without build-time external
libraries, toolkits, or native bindings.

`examples/qwen4_infer/` is the exception to that statement: it contains an
optional `foreign "c" cuda` block that links the logical library name
`libcuda.so.1`, uses `std.raw` intrinsic wrappers, and has no `cerulean.toml`
manifest. Its CPU path needs no driver, but the example is an application
prototype that is not conformance evidence;
[`examples/qwen4_infer/README.md`](qwen4_infer/README.md) records its scope and
its relationship to [`spec/10-foreign-and-asm.md`](../spec/10-foreign-and-asm.md)
and [`spec/appendix-d-abi-and-runtime.md`](../spec/appendix-d-abi-and-runtime.md).

Caveats:

- Module declarations are illustrative; a file under a package `src/` must declare the matching module path.
- Some examples assume prelude types such as `Option`, `Result`, `Text`, `List`, `TaskError`, and `IoError`.
- The examples deliberately use explicit signatures even where local inference is allowed, except where demonstrating inference.
- If an example and the specification disagree, the specification wins.

`ffi-c.ceru`, `ffi-cpp.ceru`, `ffi-rust.ceru`, `ffi-asm.ceru`, and
`inline-asm.ceru` are retained pure-Cerulean equivalents of former native
FFI/assembly demos; they use no foreign declarations or inline assembly.

| File | Demonstrates |
|---|---|
| `hello.ceru` | Module, `main`, `print`, `Result` |
| `overview.ceru` | Structs, enums, contracts, `inout`, `try`, optional locals |
| `types.ceru` | `unknown`, type patterns, `as?`, `Option`, `Result` |
| `ownership.ceru` | Slices, `inout`, `List`, scoped `&place` view |
| `capabilities.ceru` | Capability parameter, attenuation, fake-friendly `Fs` |
| `contracts.ceru` | `requires`/`ensures`, tests, property tests |
| `proofs.ceru` | `ceru prove` linear postcondition proof |
| `ffi-c.ceru` | Pure Cerulean Newton square root with contracts |
| `ffi-cpp.ceru` | Pure Cerulean geometry calculations |
| `ffi-rust.ceru` | Pure Cerulean FNV-1a hashing |
| `ffi-asm.ceru` | Pure Cerulean 64-bit mixing and checksum |
| `inline-asm.ceru` | Pure Cerulean deterministic counter |
| `concurrency.ceru` | Structured scope, tasks, borrowed slices |
| `call_interop.ceru` | Pure Cerulean command dispatch over `Args` |
| `gui_studio/` | Pure Cerulean software-rendered dashboard and PNG export (see [`gui_studio/README.md`](gui_studio/README.md)) |

Additional applications:

| Path | Demonstrates |
|---|---|
| `vlc_cerulean/` | Pure Cerulean native Wayland media cockpit: decorated viewport-scaled live window with titlebar controls, system TrueType text, fixture header checks, playlist, transport, seeking, volume, shared-memory rendering through `std.gui`, headless PNG screenshots, and self-tests (see [`vlc_cerulean/README.md`](vlc_cerulean/README.md)) |
| `qwen4_infer/` | GGUF/Qwen4 LLM inference engine: mmap reader, byte-level BPE tokenizer, dequantizers, Qwen4 forward pass, optional CUDA-driver GPU acceleration with CPU fallback, greedy and sampled generation (see [`qwen4_infer/README.md`](qwen4_infer/README.md)) |

The `gui_studio` CLI renders frames, screenshots, or runs self-tests and exits;
its library includes key/click handlers for host integration. The
`vlc_cerulean` CLI opens a live native Wayland window with keyboard and mouse
input by default, with headless screenshot/self-test flags when no display is
available. Application-specific scope and features live in each application's
README.
