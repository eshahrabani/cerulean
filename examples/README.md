# Examples

These files are illustrative Cerulean programs. They are **not** conformance
fixtures; they make the specification concrete and seed the future
example/conformance corpus. On x86-64 Linux every example builds with the
default self-contained machine backend into a static C-free ELF without
build-time external libraries, toolkits, or native bindings. `ceru verify
examples` is green and files are kept in canonical `ceru fmt` form.

`examples/qwen4_infer/` is the exception to the "no foreign declarations"
statement: it contains an optional CUDA-driver foreign block and machine-backend
`Raw.*` intrinsics for GPU acceleration and GGUF mmap. Its CPU path is pure
Cerulean and needs no driver, but the example is an application prototype that
predates and does not satisfy the declared intrinsic/ABI rules in
[`spec/10-foreign-and-asm.md`](../spec/10-foreign-and-asm.md) and
[`spec/appendix-d-abi-and-runtime.md`](../spec/appendix-d-abi-and-runtime.md).

Caveats:

- Module declarations are illustrative; a file under a package `src/` must declare the matching module path.
- Some examples assume prelude types such as `Option`, `Result`, `Text`, `List`, `TaskError`, and `IoError`.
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
| `ffi-c.ceru` | Pure Cerulean Newton square root with contracts |
| `ffi-cpp.ceru` | Pure Cerulean geometry calculations |
| `ffi-rust.ceru` | Pure Cerulean FNV-1a hashing |
| `ffi-asm.ceru` | Pure Cerulean 64-bit mixing and checksum |
| `inline-asm.ceru` | Pure Cerulean deterministic counter |
| `concurrency.ceru` | Structured scope, tasks, borrowed slices |
| `call_interop.ceru` | Pure Cerulean command dispatch over `Args` |
| `gui_studio/` | Pure Cerulean software-rendered dashboard and PNG export |

Additional applications:

| Path | Demonstrates |
|---|---|
| `vlc_cerulean/` | Pure Cerulean media cockpit: fixture header checks, playlist, transport, seeking, volume, software drawing, and PNG screenshots |
| `qwen4_infer/` | GGUF/Qwen4 LLM inference engine: mmap reader, byte-level BPE tokenizer, dequantizers, Qwen4 hyper-connection/GDN/full-attention/MoE/PLE forward pass, optional CUDA-driver GPU acceleration with CPU fallback, greedy and sampled generation |

The GUI applications use their own pure Cerulean `gui_canvas`/`vlc_canvas`
module for software rendering and a self-contained indexed-PNG writer built on
`Bytes` and `Fs`. The inference engine uses machine-backend `Raw` intrinsics for
mmap/syscalls and loads the CUDA driver only when a usable device is present.
