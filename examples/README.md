# Examples

These files are illustrative Cerulean programs. They are **not** conformance fixtures yet, because there is no reference parser or compiler. They exist to make the specification concrete and to seed the future example/conformance corpus.

Caveats:

- Module declarations are illustrative; the final module path must match the file path under `src/`.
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
| `ffi-c.ceru` | Inline C, safe wrapper, unsafe reason |
| `ffi-cpp.ceru` | Inline C++ with `extern "C"`, safe wrapper |
| `ffi-rust.ceru` | Inline Rust with `extern "C"` |
| `ffi-asm.ceru` | Assembly module and C ABI symbol |
| `inline-asm.ceru` | Inline asm expression, outputs, options |
| `concurrency.ceru` | Structured scope, tasks, borrowed slices |
