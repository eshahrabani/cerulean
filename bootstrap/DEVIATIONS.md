# Resolved replacement deviations

The self-hosted compiler is the product compiler behind `./ceru`. This file
tracks capabilities originally accepted as outside the self-hosted surface.
A new gap must be fixed or explicitly approved as a spec change.

Count: **0** — all originally listed replacement deviations are resolved and
implemented by the self-hosted compiler:

1. **WASM backend.** `ceru build --backend wasm` and `ceru run --backend wasm`
   emit and execute the self-hosted WASM subset (`src/wasmgen.ceru`).
2. **Manifest, lockfile, vendor, and package commands.** `ceru lock`, `update`,
   `add`, `remove`, `vendor`, manifest validation, local content-addressed
   dependencies, and foreign manifest metadata are handled by
   `src/manifest.ceru`.
3. **Agent JSON-RPC methods.** The self-hosted `agent` implements `check`,
   `verify`, `context`, `capabilities`, `type_at`, `borrow_state`, `explain`,
   `fix`, `impact`, `valid_next`, `checkpoint`, and `restore`, together with
   the matching CLI queries.

Specification-conformance gaps outside this replacement list (for example
partial alias/lifetime inference and partial least-authority capability flow)
are tracked in [`README.md`](README.md#resolved-replacement-deviations-and-gaps).
