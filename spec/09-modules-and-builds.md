# 09 — Modules, packages, and builds

## 9.1 Module model

- One file is one module.
- The module path is derived from the file path under `src/`:
  - `src/main.ceru` → `module main;` (executable entry)
  - `src/lib.ceru` → `module lib;` (library entry)
  - `src/config.ceru` → `module config;`
  - `src/http/request.ceru` → `module http.request;`
- The module declaration must match the path exactly. A mismatch is a compile error.
- All module names are lowercase `snake_case`; file names match the last segment.
- There are no `mod` declarations, directory-level package blocks, or multiple modules per file.
- There are no top-level statements. A module contains declarations only.
- There are no mutable globals. `static` is immutable; `static mut` is unsafe and audited. `OnceLock[T]` handles one-time initialization.

### 9.1.1 Entry point

An executable has exactly one entry point:

```cerulean
fn main(caps: Caps) -> Result[(), dyn Error] { ... }
```

or the infallible form:

```cerulean
fn main(caps: Caps) { ... }
```

`Caps` carries the explicit filesystem, network, process, environment, clock, randomness, spawn, argument, stdin, and accelerator/device handles. There is no separate `argv` parameter and no ambient environment. A library has no `main`.

## 9.2 Imports and visibility

```cerulean
module http.request;

import config;
import http.headers;
```

Rules:

- `import` names a module, not symbols. `import config;` binds `config`; use `config.load()`.
- If two imports have the same last segment, use the full module path at the use site. There are no aliases.
- No wildcard imports, no symbol imports, no re-exports, no barrel files.
- `pub` exposes an item from its defining module. There is no `pub(crate)` or `pub(super)`; the module is the visibility unit.
- A symbol’s public path is the module that defines it. This keeps grep, `ceru impact`, and context packets exact.
- Imports must be acyclic. A cycle is a compile error with the full cycle path.
- The module graph is the build graph. Independent modules compile in parallel.

## 9.3 Package manifest

The manifest is declarative TOML. There is no build script and no arbitrary code execution during dependency resolution or build.

```toml
[package]
name = "app"
version = "0.1.0"
edition = "2026"
license = "MIT"

[dependencies]
http = { version = "1.2.0", hash = "sha256:..." }
toml = { version = "0.8.2", hash = "sha256:..." }

[foreign.sqlite]
lang = "c"
sources = ["vendor/sqlite/sqlite3.c"]
headers = ["vendor/sqlite/sqlite3.h"]
include = ["vendor/sqlite"]
link = ["m"]
trust = "sandbox"

[foreign.asm_cpu]
lang = "asm"
sources = ["vendor/cpu/rdtsc.S"]
target = "x86_64-unknown-linux-gnu"
abi = "x86_64-unknown-linux-gnu"
runtime = "freestanding"
trust = "native"

[foreign.cuda]
lang = "abi"
dynamic = true
optional = true
soname = "libcuda.so.1"
abi = "x86_64-unknown-linux-gnu"
runtime = "host"
trust = "native"
symbols = [
  { name = "cuInit" },
  { name = "cuDeviceGet" },
  { name = "cuMemAlloc_v2" },
]

[policy]
deny = ["net", "proc"]
require_least_authority = true

[profile.release]
opt = 3
contracts = "public"
debug = false
```

Rules:

- Dependencies declare a version and content hash. The lockfile records the exact resolved graph and hashes.
- Foreign modules declare languages, sources, headers, include paths, logical link library names/sonames, target, ABI, runtime profile, optional/dynamic status, exact symbol requirements, and trust mode. They are part of the build graph.
- Foreign `link` entries and dynamic library declarations MUST use logical library names or SONAMEs, never paths or path-like host references (for example, entries containing `/` or `\`, or beginning with `~`). A compiler that sees an absolute or path-like entry in a manifest, foreign block, or lockfile reports `E0806` (or the target profile's equivalent invalid-manifest diagnostic).
- A dynamic foreign library declaration MUST set `trust = "native"`; `optional = true` means an unavailable library or symbol is reported as a typed runtime result by the safe wrapper rather than causing a link failure. `runtime` selects `freestanding` or `host`; when omitted, the target profile's published default applies. A foreign module requiring a runtime service unavailable in the selected profile is rejected with `E0810` before code generation.
- Exact symbol names and symbol versions are declarative. A declaration MUST NOT rely on a toolchain or loader silently substituting a legacy alias for a versioned symbol (for example `cuMemAlloc` for `cuMemAlloc_v2`).
- A precompiled or dynamically loaded foreign library uses `lang = "abi"` (no foreign source compilation) and declares its ABI profile, SONAME, trust, runtime profile, and required symbols. It is a native trust boundary and is audited like compiled native foreign code.
- No dependency or foreign module may execute an arbitrary build script. Compilers are invoked with declarative source lists and pinned flags.
- Features are declared in the manifest and are the only values available to `@cfg(feature = "...")`. There are no ambient environment-variable features.
- `ceru vendor` creates an offline, read-only dependency tree. Builds never fetch from the network.
- `ceru add`, `ceru remove`, and `ceru update` are the only dependency mutation commands.
- A dependency may be a source package or a precompiled foreign library with a declared ABI manifest. Precompiled native libraries are a trust boundary and are audited.

### 9.3.1 Lockfile format and resolution

`cerulean.lock` is declarative TOML. It records the root package and every
resolved dependency exactly once:

```toml
version = 1

[[package]]
name = "app"
version = "0.1.0"
source = "."
hash = "sha256:..."
dependencies = ["http"]

[[package]]
name = "http"
version = "1.2.0"
source = "vendor/http"
hash = "sha256:..."
```

- `source` is a relative package root (`.`, `vendor/...`, or a declared local
  path). Absolute host paths are not permitted in a lockfile.
- `hash` is the package content hash over sorted source files and the package
  manifest. Timestamps, host names, and absolute paths are excluded.
- Resolution reads only local package roots. If a lockfile exists, the
  resolved graph MUST match it byte-for-byte after canonicalization; a stale
  lockfile is an error (`E0806`) until `ceru lock` or `ceru update` rewrites
  it.
- `ceru build` uses the lockfile when present and never fetches from the
  network. `ceru vendor` copies local path dependencies into `vendor/` for an
  offline tree. `ceru add` and `ceru remove` mutate only the manifest and
  refresh the lockfile. No command executes package build scripts.
- The build certificate records `manifest_hash`, `lockfile_hash`, and the
  resolved package list.

## 9.4 Determinism and reproducibility

A build is a pure function of:

```
(source files, lockfile, toolchain versions, target triple, runtime profile, ABI manifest, fast-math mode, profile, policy, Lean toolchain and formalization version, Lean proof digests for verified builds)
```

There is no network access, wall-clock time, random seed, locale, hostname, or absolute path in the output. The compiler:

- remaps source paths;
- sorts diagnostics and symbol tables deterministically;
- emits stable symbol hashes;
- pins foreign compiler versions and flags;
- records `SOURCE_DATE_EPOCH` for archive metadata;
- caches by content hash, not timestamps;
- includes capability and foreign trust decisions, runtime profile, declared ABI/symbol/SONAME requirements, intrinsic inventory, and active fast-math mode in the build certificate;
- for a Level 9/verified claim, records the Lean proof digest, Lean toolchain version, formalization version, and the compiler/backend/runtime refinement proof identities whose proofs were checked, so the build certificate cannot claim unproved verification.

Runtime-loaded system libraries and JIT compilers are outside the build artifact's byte identity. Their declared SONAME/ABI requirements are in the build certificate; execution, verification, and benchmark reports record the actually loaded runtime/driver version when available (§13.11).

`ceru build --repro` builds twice and compares hashes. `ceru verify` fails if the build is non-reproducible under the declared environment. Platform linkers may need a deterministic mode; the language does not accept “works on my machine” as a build model.

## 9.5 Compilation model

1. **Lex and parse** into a lossless CST.
2. **Format** from the CST; canonical form is checked.
3. **Resolve modules and names**; validate path/module agreement and acyclic imports.
4. **Type-check** with bidirectional local inference.
5. **Check ownership and borrows** with place-based, flow-sensitive analysis.
6. **Check capabilities and policy** with a call-graph fixpoint.
7. **Elaborate contracts and tests** into typed IR.
8. **Lower to typed IR** preserving ownership modes, capabilities, contracts, foreign boundaries, and source spans.
9. **Optimize and codegen** through one of the machine, LLVM, C, or WASM backends.
10. **Link** foreign islands and produce the artifact and build certificate.

The IR must not erase:

- ownership modes and drop responsibilities;
- capability requirements;
- contract checks;
- unsafe/foreign/asm boundaries;
- source spans for diagnostics and debug info.

A backend that silently drops a safety check is non-conforming. For a Level 9
claim, every compilation phase in this section MUST carry a Lean refinement
proof connecting it to the formal model in [`12-formal-core.md`](12-formal-core.md)
and [`19-lean-verification.md`](19-lean-verification.md) §19.3; lowering is
proved to preserve annotations (`lower_preserves_annotations`), and a phase or
backend without its refinement proof is a declared unverified path that MUST
NOT be reported as verified.

## 9.6 Backends and targets

- **Machine** is the direct C-free x86-64 Linux native backend used by the self-hosted bootstrap compiler; it is the default for `ceru build`, `ceru run`, and `ceru test`.
- **LLVM** is the optimized native backend for cross-platform and foreign forms.
- **C** is a bootstrap and portability backend. It must preserve semantics, including capability checks at the boundary and contract checks.
- **WASM** is the sandbox backend for untrusted foreign modules and portable plugins.
- Initial targets: `x86_64`, `aarch64`, `wasm32`. More targets may be added with `@cfg` and ABI manifests.
- Reference-profile status (B0): the self-hosted compiler's default machine backend targets x86-64 Linux; LLVM, C, and WASM are selected explicitly with `--backend`, and `ceru run --backend wasm` requires Node.js. See [`../bootstrap/README.md`](../bootstrap/README.md) for the current backend support matrix.
- Cross-compilation uses the target triple and target-specific `@cfg`. Foreign toolchains must be pinned per target.
- Every backend/profile MUST publish a support matrix covering target ABI profile, supported runtime profiles (`freestanding`/`host`), intrinsics and target predicates, floating-point width and fast-math support, foreign/dynamic loading, TLS/threads, SIMD, and accelerator/GPU support. Unsupported constructs MUST fail with catalogued diagnostics (`E0809`, `E0613`, or `E0810` as applicable); a backend MUST NOT silently widen `f32`, omit an unsafe check, or ignore an unsupported foreign runtime requirement.
- A backend claimed as Lean-verified MUST carry a Lean proof refining its emitted artifact behavior to the verified runtime semantics (`BackendVerification`/`runtimeBehaviorPreserved` in `spec/lean/Cerulean/Verification.lean`); missing or stale proofs are trust gaps and MUST NOT be covered by Level 9 or formal-verification claims.
- Debug info maps Cerulean source and foreign `code` blocks. Foreign diagnostics map to the raw block’s file/line offsets.

### 9.6.1 WASM profile

The reference WASM backend, implemented by both the self-hosted B0 compiler and
the retained legacy compiler, emits a self-contained binary for the checked
core subset:

- primitive integer, float, and boolean values;
- top-level functions with primitive parameters/results, local bindings,
  assignments, calls, `if`/`while`, and explicit returns;
- a linear-memory data segment for string literals;
- host imports `env.ceru_print(i32 ptr, i32 len)`,
  `env.ceru_print_i64(i64)`, and `env.ceru_print_f64(f64)`;
- exported `main` plus primitive-signature public functions and `memory`.

The module has no ambient filesystem or file-mapping, network, process, clock, or accelerator/device authority.
Unsupported constructs (structs, enums, closures, foreign blocks, async, and
unlowered collection operations) MUST produce `E0809`; a backend MUST NOT
silently omit a value or check. `ceru run --backend wasm` requires Node.js and
supplies the host imports through the JavaScript/WebAssembly host.

Target latency goals:

- under 150 ms for an incremental check of a changed function in a 100k-line project;
- under 2 s for a clean build of a 10k-line project, excluding cold foreign compilers;
- no full-repository recheck for a local change.

These are design targets, not current claims.

## 9.7 Incremental compilation

- Use a query-based compiler with content-addressed inputs.
- A change rechecks the changed function, callers whose signatures/contracts/capabilities changed, affected tests, and foreign units whose headers/sources changed.
- Cache type, ownership, capability, contract, and foreign-compilation results separately.
- Invalidate on toolchain, target, profile, policy, and lockfile changes.
- Emit a dependency graph that `ceru impact` and the target `ceru test --affected` (not yet implemented by the self-hosted B0 compiler; see [`07-errors-contracts.md`](07-errors-contracts.md) §7.3) can use.
- Never use mtimes for correctness; content hashes only.

## 9.8 One command

`ceru verify` is the single gate:

- format check;
- parse;
- name resolution;
- types;
- ownership;
- capabilities;
- contracts;
- tests;
- policy;
- Lean proof-certificate check for Level 9/verified claims (missing, stale,
  forged, or non-Lean-checkable proof digests fail verification);
- reproducibility check where requested.

It returns one exit code and one JSON report. `ceru run` and `ceru test` run the same checks first. See [`11-agent-interface.md`](11-agent-interface.md) for the command and schema details.

## 9.9 Package registry principles

- Packages are content-addressed and signed.
- Publishing includes source hash, manifest, lockfile, SBOM, and build certificate.
- No package may execute code during resolution or build.
- Native precompiled packages declare ABI, target, trust, and capability surface; they are audited.
- Yanking a version does not change existing lockfiles.
- The registry serves metadata and source, not arbitrary install scripts.

## 9.10 Build edge cases

- **Missing foreign toolchain:** error before compilation with the required version and target.
- **Header change:** invalidate the foreign cache and recheck declarations.
- **ABI mismatch:** error with the foreign symbol and Cerulean declaration spans.
- **Policy denial:** error before code generation; no artifact is produced.
- **Non-reproducible output:** `ceru build --repro` reports the differing inputs/artifacts; `ceru verify` fails if reproducibility is required.
- **Cyclic imports:** error with the full cycle, not a generic “dependency failure.”
- **Path/module mismatch:** error with the expected module declaration and a fix.
- **Stale lockfile:** error before code generation; the message names the
  lockfile and instructs `ceru lock`.
- **Dependency hash mismatch:** error with expected/actual hashes; no artifact
  is produced.
- **WASM unsupported construct:** `E0809` names the construct and span; the
  partial module is not written.
