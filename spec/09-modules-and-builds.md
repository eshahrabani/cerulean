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

`Caps` carries the explicit filesystem, network, process, environment, clock, randomness, spawn, argument, and stdin handles. There is no separate `argv` parameter and no ambient environment. A library has no `main`.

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
trust = "native"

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
- Foreign modules declare languages, sources, headers, include paths, link libraries, target, and trust mode. They are part of the build graph.
- No dependency or foreign module may execute an arbitrary build script. Compilers are invoked with declarative source lists and pinned flags.
- Features are declared in the manifest and are the only values available to `@cfg(feature = "...")`. There are no ambient environment-variable features.
- `ceru vendor` creates an offline, read-only dependency tree. Builds never fetch from the network.
- `ceru add`, `ceru remove`, and `ceru update` are the only dependency mutation commands.
- A dependency may be a source package or a precompiled foreign library with a declared ABI manifest. Precompiled native libraries are a trust boundary and are audited.

## 9.4 Determinism and reproducibility

A build is a pure function of:

```
(source files, lockfile, toolchain versions, target triple, profile, policy)
```

There is no network access, wall-clock time, random seed, locale, hostname, or absolute path in the output. The compiler:

- remaps source paths;
- sorts diagnostics and symbol tables deterministically;
- emits stable symbol hashes;
- pins foreign compiler versions and flags;
- records `SOURCE_DATE_EPOCH` for archive metadata;
- caches by content hash, not timestamps;
- includes capability and foreign trust decisions in the build certificate.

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
9. **Optimize and codegen** through LLVM, C, or WASM.
10. **Link** foreign islands and produce the artifact and build certificate.

The IR must not erase:

- ownership modes and drop responsibilities;
- capability requirements;
- contract checks;
- unsafe/foreign/asm boundaries;
- source spans for diagnostics and debug info.

A backend that silently drops a safety check is non-conforming.

## 9.6 Backends and targets

- **LLVM** is the primary optimized native backend.
- **C** is a bootstrap and portability backend. It must preserve semantics, including capability checks at the boundary and contract checks.
- **WASM** is the sandbox backend for untrusted foreign modules and portable plugins.
- Initial targets: `x86_64`, `aarch64`, `wasm32`. More targets may be added with `@cfg` and ABI manifests.
- Cross-compilation uses the target triple and target-specific `@cfg`. Foreign toolchains must be pinned per target.
- Debug info maps Cerulean source and foreign `code` blocks. Foreign diagnostics map to the raw block’s file/line offsets.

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
- Emit a dependency graph that `ceru test --affected` and `ceru impact` can use.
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
