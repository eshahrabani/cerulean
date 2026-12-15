# Examples

These files are illustrative Cerulean programs. They are **not** conformance
fixtures; they make the specification concrete and seed the future
example/conformance corpus. Every program under this directory is pure
Cerulean and builds with the default self-contained x86-64 machine backend
into a static ELF with no external libraries, toolkits, codecs, or native
bindings. `ceru verify examples` is green and files are kept in canonical
`ceru fmt` form.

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
| `qwen4_infer/` | Pure Cerulean native LLM inference engine: GGUF mmap reader, byte-level BPE tokenizer, exact dequantizers, Qwen4 hyper-connection/GDN/full-attention/MoE/PLE forward pass, automatic CUDA-driver GPU acceleration with CPU fallback, greedy and sampled generation |

The GUI applications use their own pure Cerulean `gui_canvas`/`vlc_canvas`
module for software rendering and a self-contained indexed-PNG writer built on
`Bytes` and `Fs`. The inference engine reads model weights directly through
`mmap` and raw Linux syscalls.
