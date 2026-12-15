# Declared replacement deviations

The self-hosted compiler is the product compiler behind `./ceru`. This file is
the fixed list of capabilities accepted at the start of the replacement that
remain outside the self-hosted surface. It does not grow: a new gap must be
fixed or explicitly approved as a spec change.

Count: **3**.

1. **WASM backend.** The self-hosted compiler emits C-free machine ELF,
   textual LLVM IR, and portable C; it does not emit WebAssembly. `--backend
   wasm` remains available only through the legacy compiler
   (`python3 legacy/ceru`).
2. **Manifest, lockfile, vendor, and package commands.** The self-hosted
   compiler resolves source directories and the source standard library.
   `cerulean.toml` resolution, content-addressed dependencies, `add`, `remove`,
   `update`, `lock`, and `vendor` remain legacy-only via `python3 legacy/ceru`.
3. **Agent JSON-RPC methods beyond the supported subset.** The self-hosted
   `agent` implements `check`, `verify`, `context`, `capabilities`, and
   `valid_next`. `type_at`, `borrow_state`, `explain`, `fix`, and `impact`
   remain legacy-only methods.

Because `./ceru` has no Python fallback, these capabilities are not reachable
through `./ceru`; use `python3 legacy/ceru`. The differential parity corpus
(`tests/parity/run_parity.py`) covers compiler commands, diagnostics, formatter
bytes, execution, tests, verification, identity, attestation, slicing, patch
checking/application, and the supported agent-adjacent tooling. WASM, package
management, and the additional agent methods are not exercised by the
self-hosted binary.

This list is separate from specification-conformance gaps such as the not-yet
enforced 2026-12 intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`);
those are tracked in [`README.md`](README.md#declared-deviations-and-gaps).
