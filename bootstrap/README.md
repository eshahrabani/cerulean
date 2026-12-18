# Cerulean bootstrap compiler

This directory contains the **self-hosted Cerulean compiler** and the checked-in
stage-0 seed. It parses, loads modules, resolves names, performs conservative
semantic checks, formats source, verifies projects, proves a linear contract
subset, and emits native executables. On x86-64 Linux the default build path is
**C-free**: the machine backend emits static ELF binaries with a Cerulean-owned
`_start`, an mmap arena, and raw Linux syscalls, with no C source, C runtime,
libc, assembler, or linker. The compiler itself bootstraps through that backend
to a byte-identical static ELF fixpoint using the checked-in self-hosted seed.

Four backends are available. The machine backend (default on x86-64
Linux) emits static ELF directly and loads C ABI shared libraries through its
raw ELF loader, including SysV stack arguments beyond six; it supports only
`rdtsc`/`nop`/`pause` inline assembly without `inout`, and rejects other
inline asm with `E0809`. The retained LLVM backend
(`--backend llvm`/`--emit llvm`, using `opt`/`llc` and a host toolchain over
`runtime/`) supports C, C++, Rust, and asm foreign modules and rejects inline
asm with `E0809`. The portable C backend (`--backend c`, compiling generated C
plus `runtime/freestanding.c`) supports C, C++, Rust, and asm foreign modules
plus inline GCC asm. The self-hosted WASM backend (`--backend wasm`) emits the
checked core subset; `run --backend wasm` requires Node.js. Rust and asm
foreign modules require their host toolchains (`rustc`, `cc`, `as`).
`--link-c` opts into the host C runtime. The default build falls back from the
machine backend to the C backend with `--link-c` when foreign forms are present
that the machine backend cannot handle.

The compiler's own build graph includes `std.collections`, `std.path`,
`std.text`, and `std.json`, so the fixpoint exercises standard library source
compilation as well as the compiler's own sources.

Bootstrap profile **B0** is partial and does not claim Levels 0–7 conformance.
The normative rules added in the 2026-12 intrinsic/ABI/numeric tightening
(`E0217`, `E0613`, `E0810`, retiring ambient `Raw.*`, path-like `link`
rejection `E0806`, and the declared intrinsic registry) are enforced by B0; remaining
gaps are listed under [Resolved replacement deviations and gaps](#resolved-replacement-deviations-and-gaps).

## C-free direct machine-code backend

`build`/`run` try the self-contained machine backends (`src/machinegen.ceru`,
`src/machinegen2.ceru`) first when no backend is specified. They write static
x86-64 ELF images directly. Supported programs use Cerulean-owned startup, an
mmap bump allocator, text/value objects, structs/enums, `Result`/`Option`,
lists and arrays, maps, f64 arithmetic and formatting, closures, threads,
process execution, loopback sockets, f-strings, contracts
(`requires`/`ensures`/`old`), filesystem capability scopes, a test/property
harness for `ceru test`, and dynamic C ABI loading. The bootstrap compiler
itself is built this way, and `bootstrap/bootstrap.sh` compares the resulting
ELF binaries byte-for-byte.

```bash
python3 tests/cfree/run_gate.py      # milestone 1: hello
python3 tests/cfree/run_m2_gate.py   # milestone 2: values, maps, floats, contracts
python3 tests/cfree/run_m3_gate.py   # milestone 3: threads, process execution, HTTP loopback
python3 tests/cfree/run_m4_gate.py   # milestone 4: raw ELF loader and dynamic foreign calls
```

The gates poison `cc`, `gcc`, `clang`, `as`, `ld`, `opt`, and `llc`, build the
examples and fixtures, and check for static ELFs with no dynamic section or
undefined symbols. The C-free gates exclude sources that embed foreign
C/C++/Rust/asm or invoke external-language binaries. Unsupported programs fall
back to the LLVM/C pipeline unless `--backend machine` is forced, in which case
the backend reports its subset diagnostic.

Milestone 4 adds a raw ELF64 loader (`rt_dlopen`): page-aligned `PT_LOAD`
mapping, `PT_DYNAMIC` parsing, SysV/GNU hash lookup, RELA/RELR/IRELATIVE and TLS
relocations, `DT_NEEDED` resolution through a 32-object registry, constructors,
and IFUNC resolvers. It maps and calls `/usr/lib/x86_64-linux-gnu/libc.so.6`
`getpid` without libc startup. Objects that need `ld-linux` (for example glibc)
still skip constructors and IFUNC resolvers, so glibc allocation is not yet
initialized. Remaining limits: no symbol versioning, hash-only (not full-path)
soname dedup, glibc initialization, or inline C in machine builds. Milestone-3
limits also stand: closures take at most one parameter; threads use
clone/futex with synchronous scope joins; sockets accept loopback `host:port`
endpoints and return one read per `read_text`; process execution runs an
absolute program path with inherited environment; float formatting prints at
most nine fractional digits.

## Bootstrap chain

```text
stage 0: checked-in self-hosted seed (or installed seed / legacy fallback)
        │  builds bootstrap/src/main.ceru with --backend machine
        ▼
stage 1: C-free static x86-64 ELF compiler
        │  builds bootstrap/src/main.ceru with --backend machine
        ▼
stage 2: C-free static x86-64 ELF compiler
        │  builds bootstrap/src/main.ceru with --backend machine
        ▼
stage 3: C-free static x86-64 ELF compiler
stage2 == stage3 (byte-identical ELF fixpoint evidence)
```

No C source or C runtime participates in stages 1–3. The script verifies the
stage2/stage3 binary fixpoint, rejects `stage2.c`/`stage3.c`, and uses stage 3
to compile and run the feature fixture and negative checker fixtures. The
recorded fixpoint is 26 modules and 1,934 functions; identical stage 1/2/3
static ELFs are 4,782,944 bytes (SHA-256 `2578d932…`). See
[`fixpoint.md`](fixpoint.md) for the canonical measurements and reproduction.

## Commands

From the repository root:

```bash
# Build stage 0 -> stage 1 -> stage 2 -> stage 3, verify the C-free ELF
# fixpoint, and install the self-hosted binary.
bootstrap/bootstrap.sh

# Check/run/test with the installed C-free self-hosted compiler.
./ceru check examples/hello.ceru
./ceru run examples/hello.ceru
./ceru test examples/contracts.ceru --out build/bootstrap/contracts
./ceru verify examples

# Build a static C-free x86-64 ELF with the machine backend.
./build/bootstrap/ceru-self0 build examples/hello.ceru --backend machine --out build/bootstrap/hello
./build/bootstrap/ceru-self0 build bootstrap/src/main.ceru --backend machine --out build/bootstrap/stage1
./build/bootstrap/stage1 build bootstrap/src/main.ceru --backend machine --out build/bootstrap/stage2
cmp build/bootstrap/stage1 build/bootstrap/stage2

# Retained backend paths (host toolchain required).
./build/bootstrap/ceru-self0 build examples/hello.ceru --backend c --out build/bootstrap/hello-c
./build/bootstrap/ceru-self0 build examples/hello.ceru --emit llvm --out build/bootstrap/hello.ll
./build/bootstrap/ceru-self0 build examples/gui_studio --backend c --out build/bootstrap/gui-studio
./build/bootstrap/ceru-self0 build examples/vlc_cerulean --backend c --out build/bootstrap/vlc
```

The script installs the stage-3 binary as `bootstrap/build/ceru-self` and
mirrors it to `build/selfhost/ceru-self` for `./ceru` routing. `./ceru` executes
the installed self-hosted binary for every command and has no Python fallback.
The legacy compiler remains available as a stage-0 seed and parity oracle via
`python3 legacy/ceru`. `bootstrap/bootstrap.sh` prefers the checked-in
self-hosted seed at `bootstrap/build/ceru-self`, then the installed
`build/selfhost/ceru-self`, and uses the legacy Python compiler only when
neither seed exists.

```bash
./ceru check examples/hello.ceru               # self-hosted compiler
./ceru-self check examples/hello.ceru          # direct entry point
python3 legacy/ceru check examples/hello.ceru  # retained first-generation compiler
```

The replacement acceptance record is in [`REPLACEMENT.md`](REPLACEMENT.md);
resolved replacement deviations are listed in [`DEVIATIONS.md`](DEVIATIONS.md).

## Supported subset

Bootstrap profile (`B0`) supports:

- modules, imports (local and `std.*`), functions, structs, enums, constants,
  type aliases, `test` and `property` declarations;
- `let`, `var`, assignment and compound assignment, `if`, `match`, `while`,
  `for`, `loop`, `return`, `break`, `continue`, `assume`;
  `Text`, numeric and boolean literals, f-strings, arrays, tuples, calls,
  field/index access, casts (`as`, `as?`, `as!`), `is`, ranges, `try`, `&`;
- closures (`||`, `|x|`, `move |x|`) with captured environments;
- primitive types, `Text`, `Bytes`, `List`, `Map`, `Set`, `Option`, `Result`,
  `Caps` and capability values;
- generic functions (erased to dynamic values), interfaces and `impl` blocks
  with runtime method registration and dynamic `self` dispatch;
- directory entries containing several modules and application `src/` trees;
- native `run` and `test` commands, deterministic property sampling, and
  native `FakeFs`;
- a self-contained C-free x86-64 Linux machine backend used by default for
  `build`/`run`/`test`, emitting static ELFs with direct syscalls; the textual
  LLVM IR backend and portable C backend remain available with `--backend
  llvm`/`--backend c`. Programs without a `main` are rejected with `E0806`.
  `--backend machine` rejects inline asm other than `rdtsc`/`nop`/`pause`
  without `inout`, and rejects Rust/asm foreign modules, with `E0809`;
- a JSON-RPC `agent` server with `check`, `verify`, `context`, `capabilities`,
  `type_at`, `borrow_state`, `explain`, `fix`, `impact`, `valid_next`,
  `checkpoint`, and `restore` methods and JSONL responses;
- self-hosted WASM emission (`--backend wasm`; `run --backend wasm` requires
  Node.js), declarative manifest/lockfile
  (`lock`, `update`, `add`, `remove`, `vendor`) workflows, `doc`, `intrinsics`,
  structured `run --json`/`test --json` verification reports, and
  `verify --certificate` report emission alongside a build manifest certificate;
- a full-layout canonical `fmt` over files and directories (`--check`,
  `--json`), and a `verify` report over files and directories that gates
  formatting, checks, and per-source native tests with a schema-valid
  `cerulean.verify.v1` report;
- `prove` over the straight-line linear contract subset, plus `explain`,
  `caps`, `audit`, `context`, `impact`, `fix`, `checkpoint`/`restore`,
  `identity`, `slice`, `patch`, and `attest`;
- contract checks for purity, boolean result types, and `old` placement;
  `requires`/`ensures` (including `old`/`result`) are runtime-checked by the
  current native backends;
- `@pure`, `@no_alloc`, and `@no_panic` call-graph fixpoint checks (including
  transitive propagation), `@must_use` warnings promoted by `verify`, and
  scoped `@allow` warning suppression;
- capability-policy checks for `--deny <cap>`: direct `caps.<cap>` use is
  propagated to callers, and capability-type flow covers aliases, aggregates,
  and `impl` methods; least-authority analysis is partial and does not yet
  cover indirect or dynamic dispatch;
- inactive `@cfg` item filtering and `is`-narrowing in `if` branches;
- naming and visibility checks (shadowing `E0105`, unused local `E0112`,
  unknown method/name `E0102`, field naming `E0113`, private cross-module
  function `E0111`, required return `E0209`);
- interface conformance checks for missing/extra methods and arity, parameter
  type, and return type compatibility, plus generic-bound name and method
  resolution;
- ownership checks: use after move (`E0301`) including field-granular moves,
  use before initialization (`E0302`), move while borrowed (`E0303`), returned
  view (`E0304`), mutation while borrowed (`E0305`), `take` requires owned
  place (`E0307`), `inout` requires mutable place (`E0308`), stored/passed/
  rebound view rejection (`E0309`/`E0310`), move-out-of-index (`E0313`), borrow
  of a temporary (`E0314`), and definite initialization across both branches of
  an `if`;
- C, C++, Rust, and assembly foreign modules plus inline asm, as described in
  the backend summary above; the machine backend dynamically loads C ABI
  shared libraries, and inline C includes, link names, and `pkg-config`
  discovery work through the retained C backend. Rust and asm modules require
  host toolchains.

The self-hosted compiler supports synchronous `async`/`await` lowering,
`static mut` behind `unsafe`, foreign C/C++/Rust/assembly modules, and inline
asm subject to the backend matrix above. Ownership checking includes
flow-sensitive last-use borrow extents but still has partial alias and
lifetime inference; interface method bodies compile and dispatch dynamically.
The checker is
conservative: it rejects unknown names/modules, duplicate definitions, wrong
arity, assignment to a `let`, non-boolean conditions, missing fields,
non-exhaustive matches over known enums/`Option`/`Result`, and obviously
incompatible primitive types, and deliberately does not reject programs whose
ownership, capability, or interface properties it cannot prove.

## Resolved replacement deviations and gaps

Replacement deviations are resolved; see [`DEVIATIONS.md`](DEVIATIONS.md)
(count 0). WASM emission, manifest/lockfile/vendor/package commands, and the
full agent JSON-RPC surface are implemented by the self-hosted compiler.

The 2026-12 intrinsic/ABI/numeric rules are enforced by the self-hosted
compiler: the published intrinsic registry (`ceru intrinsics --json`,
target-filterable), `E0613` for undeclared/misplaced/target-unsupported
intrinsics and ambient `Raw.*`, `E0217` for lossy `as` conversions and
implicit numeric conversion rejection, `E0810` for manifest/foreign
runtime-profile or ABI mismatch, path-like `link` rejection
(`E0806`), `as?`/`as!` checked/unchecked conversions, default IEEE-754
width/NaN semantics for `f32`/`f64`, opt-in `@fastmath` / `--fast-math`
recording (applied by the machine backend only; C, LLVM, and WASM do not lower
it), and default machine-code dynamic library SONAME search. The legacy Python
compiler does not enforce these newest rules.

Remaining B0 gaps are:

- partial alias and lifetime inference beyond last-use line extents;
- partial least-authority capability analysis for indirect and dynamic
  dispatch (capability flow covers aliases, aggregates, and `impl` methods);
- no sandboxed foreign-compilation or WASM-import allowlist for
  `run --sandbox`, which currently enforces a static capability deny list;
- retained machine raw-loader limits: no symbol versioning, glibc
  initialization skipped, and hash-only soname deduplication.

The examples are illustrative, not conformance evidence. Treat these gaps as
pending implementation work rather than conforming profile claims.

## Memory and output bounds

The dynamic runtime allocates without a general collector, so peak memory is
proportional to source size and AST shape. Diagnostics are capped at 200
entries, and every parser loop has a progress guard. If you run the bootstrap
in a constrained environment, cap virtual memory:

```bash
(ulimit -v 2000000; bootstrap/bootstrap.sh)
```

## Tests

`bootstrap/tests/` contains positive feature programs and negative checker
fixtures (40 `err_*.ceru` fixtures plus 10 positive `ok_*.ceru` programs).
`tests/test_selfhost.py` (12 tests) drives the installed C-free compiler
through check/fmt/run/test/verify, verifies the static ELF fixpoint and
no-libc/no-C-runtime properties, and runs all four `tests/cfree` gates. The
retained `legacy/compiler/tests/test_bootstrap.py` checks the historical
C-backend bootstrap profile and negative fixtures.

Checked-in benchmark reports predate the machine-backend default and are
historical evidence rather than current dominance claims; no checked-in
comparative report measures the machine backend. See
[`../docs/BENCHMARKS.md`](../docs/BENCHMARKS.md) for provenance and the
report index, and [`../benchmark/compiler/README.md`](../benchmark/compiler/README.md)
for compiler timings.
