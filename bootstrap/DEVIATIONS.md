# Declared replacement deviations

The self-hosted compiler is the product compiler behind `./ceru`. This file is
the fixed list of capabilities accepted at the start of the replacement that
remain outside the self-hosted surface. It does not grow: a new gap must be
fixed or explicitly approved as a spec change.

Count: **0**.

All three originally listed replacement deviations are now implemented by the
self-hosted compiler:

1. **WASM backend.** `ceru build --backend wasm` and `ceru run --backend wasm`
   emit and execute the self-hosted WASM subset (see `src/wasmgen.ceru`).
2. **Manifest, lockfile, vendor, and package commands.** `ceru lock`, `update`,
   `add`, `remove`, `vendor`, manifest validation, local content-addressed
   dependencies, and foreign manifest metadata are handled by
   `src/manifest.ceru`.
3. **Agent JSON-RPC methods.** The self-hosted `agent` implements `check`,
   `verify`, `context`, `capabilities`, `valid_next`, `type_at`, `borrow_state`,
   `explain`, `fix`, and `impact`, together with the matching CLI queries.

Specification-conformance gaps outside this replacement list (for example
full alias/lifetime analysis and complete least-authority capability flow) are
tracked in [`README.md`](README.md#declared-deviations-and-gaps).
