# Declared replacement deviations

The self-hosted compiler is the product compiler behind `./ceru`. This file is
the fixed list of capabilities accepted at the start of the replacement that
remain outside the self-hosted surface. It does not grow: a new gap must be
fixed or explicitly approved as a spec change.

Count: **3**.

1. **WASM backend.** `bootstrap/src` emits textual LLVM IR and C; it does not
   emit WebAssembly. `--backend wasm` remains reference-only.
2. **Manifest, lockfile, vendor, and package commands.** The self-hosted
   compiler resolves source directories and the source standard library.
   `cerulean.toml` resolution, content-addressed dependencies, `add`, `remove`,
   `update`, `lock`, and `vendor` remain reference-only.
3. **Agent JSON-RPC methods beyond the supported subset.** The self-hosted
   `agent` implements `check`, `verify`, `context`, `capabilities`, and
   `valid_next`. `type_at`, `borrow_state`, `explain`, `fix`, and `impact`
   remain reference-only methods.

The differential parity corpus (`tests/parity/run_parity.py`) covers compiler
commands, diagnostics, formatter bytes, execution, tests, verification,
identity, attestation, slicing, patch checking/application, and the supported
agent-adjacent tooling. WASM, package management, and the additional agent
methods are not exercised by the self-hosted binary.
