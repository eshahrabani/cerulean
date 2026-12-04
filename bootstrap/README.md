# Cerulean bootstrap compiler

This directory contains a **compiler written in Cerulean**. It parses,
loads modules, resolves names, performs conservative semantic checks, and
emits either textual LLVM IR or portable C, both linked against the checked-in
dynamic runtime in `compiler/ceru/runtime/`. `build`/`run` use the LLVM IR
backend (`llc` + host linker) by default; `--backend c` selects the C emitter,
which remains the bootstrap fixpoint reference. It also supports native C and
C++ foreign modules, closures, native test/property harnesses, directory
applications, and `pkg-config` link discovery.

The compiler's own module graph includes `std.collections`, `std.path`, and
`std.text`, so the fixpoint exercises standard-library source compilation as
well as the compiler's own sources.

The bootstrap chain is:

```text
Python reference implementation (stage 0)
        │  builds bootstrap/src/main.ceru with the C backend
        ▼
stage 1: ceru-self binary
        │  builds bootstrap/src/main.ceru with itself
        ▼
stage 2: ceru-self binary
        │  builds the same sources again
        ▼
stage1.c == stage2.c (fixpoint evidence)
```

`stage1.c` and `stage2.c` must be byte-identical for the same source, flags,
runtime, and host toolchain. The script below checks that and then uses stage 2
to compile and run test programs.

## Commands

From the repository root:

```bash
# Build the bootstrap compiler with the reference implementation.
./ceru build bootstrap/src/main.ceru --backend c --out build/bootstrap/ceru-self0

# Check a program with the bootstrap compiler.
./build/bootstrap/ceru-self0 check examples/hello.ceru

# Emit C, emit LLVM IR, or build a native executable (LLVM by default).
./build/bootstrap/ceru-self0 emit examples/hello.ceru --out build/bootstrap/hello.c
./build/bootstrap/ceru-self0 build examples/hello.ceru --emit llvm --out build/bootstrap/hello.ll
./build/bootstrap/ceru-self0 build examples/hello.ceru --out build/bootstrap/hello
./build/bootstrap/ceru-self0 run examples/hello.ceru
./build/bootstrap/ceru-self0 test examples/contracts.ceru --out build/bootstrap/contracts
./build/bootstrap/ceru-self0 build examples/gui_studio --out build/bootstrap/gui-studio
./build/bootstrap/ceru-self0 build examples/vlc_cerulean --out build/bootstrap/vlc

# Rebuild the compiler with itself and verify the C fixpoint.
./build/bootstrap/ceru-self0 build bootstrap/src/main.ceru --backend c --out build/bootstrap/stage1
./build/bootstrap/stage1 build bootstrap/src/main.ceru --backend c --out build/bootstrap/stage2
cmp build/bootstrap/stage1.c build/bootstrap/stage2.c
```

A third stage is optional extra evidence; the conformance requirement is the
stage-1/stage-2 comparison. The fixpoint is defined on the C backend, so the
stage builds pass `--backend c` explicitly.

The full script builds and checks the fixpoint, then installs the stage-2
binary as `bootstrap/build/ceru-self` and mirrors it to
`build/selfhost/ceru-self` for `./ceru` routing:

```bash
bootstrap/bootstrap.sh
```

The installed compiler can be invoked directly:

```bash
./ceru-self check examples/hello.ceru
./ceru-self run examples/hello.ceru
```

`./ceru` routes compiler core commands `check`, `build`, `run`, `test`, and
`agent` to the installed self-hosted binary unconditionally; unsupported core
flags are rejected by the self-hosted compiler rather than falling back to
Python. `fmt` and `verify` also use the self-hosted implementation for files,
directories, and their `--check`/`--json` forms. Flags outside the B0 command
subset fall back to the reference. The Python implementation is the stage-0
seed, conformance reference, and non-compiler tooling fallback.

```bash
./ceru check examples/hello.ceru          # self-hosted when installed
CERULEAN_REFERENCE=1 ./ceru check ...     # force the reference
CERULEAN_SELFHOST=1 ./ceru check ...      # require self-hosted, error if absent
```

The replacement matrix is in [`REPLACEMENT.md`](REPLACEMENT.md).

## Supported subset

The bootstrap profile (`B0`) supports:

- modules, imports (local and `std.*`), functions, structs, enums, constants,
  type aliases, `test` and `property` declarations;
- `let`, `var`, assignment and compound assignment, `if`, `match`, `while`,
  `for`, `loop`, `return`, `break`, `continue`, `assume`;
- `Text`, numeric and boolean literals, f-strings, arrays, tuples, calls,
  field/index access, casts (`as`, `as?`, `as!`), `is`, ranges, `try`, `&`;
- closures (`||`, `|x|`, `move |x|`) with captured environments;
- primitive types, `Text`, `Bytes`, `List`, `Map`, `Set`, `Option`, `Result`,
  `Caps` and capability values;
- C and C++ foreign modules, including `code` blocks, includes, link names,
  `pkg-config` discovery, and C-ABI conversion wrappers;
- interfaces and `impl` blocks with runtime method registration, including
  generic impl targets and `self` dispatch;
- directory entries containing several modules and application `src/` trees;
- native `run` and `test` commands, including deterministic property sampling
  and native `FakeFs`;
- a self-hosted textual LLVM IR backend: `build`/`run` emit IR, assemble it
  with `llc`, and link the runtime plus foreign C/C++ objects with the host
  toolchain; `--emit llvm` writes the IR. The C backend remains available with
  `--backend c`. Programs without a `main` are rejected with `E0806`; inline
  assembly, Rust/assembly foreign modules, and other non-C/C++ foreign ABIs are
  rejected with `E0809`, matching the reference LLVM backend;
- a JSON-RPC `agent` subset with `check`, `verify`, `valid_next`, `capabilities`, and `context` methods and JSONL responses;
- a canonical `fmt` command over files and directories, including `--check`
  and `--json`; a `verify` report over files and directories that gates
  formatting, checks, and per-source native tests with a schema-valid
  `cerulean.verify.v1` report;
- capability-policy checks for `--deny <cap>`: direct `caps.<cap>` use is
  propagated to callers; capability-type flow and least authority remain
  unavailable;
- inactive `@cfg` item filtering and `is`-narrowing in `if` branches;
- shadowing (`E0105`), unused-local (`E0112`), and unknown-method (`E0102`)
  validation;
- field naming validation (`E0113`), private cross-module function rejection (`E0111`) and required-return
  checking (`E0209`);
- interface conformance checks for missing/extra methods and arity, type, and
  return compatibility, plus generic-bound name and method resolution;
- `@pure`, `@no_alloc`, and `@no_panic` attribute checks with call-graph
  fixpoints, plus `@must_use` warnings promoted by `verify`;
- contract checks for purity, boolean result types, and `old` placement;
  allocation/panic propagation remains reference-only;
- ownership checks: use after move (`E0301`), including field-granular moves,
  stored/rebound/passed-view rejection (`E0309`/`E0310`),
  move-out-of-index (`E0313`), use before initialization
  (`E0302`), move while borrowed (`E0303`), returned view (`E0304`), mutation
  while borrowed (`E0305`), `take` requires an owned place (`E0307`), `inout`
  requires a mutable place (`E0308`), borrow of a temporary (`E0314`), and
  definite initialization across both branches of an `if`;
- generic functions are erased: values are represented dynamically, so one C
  function serves every instantiation.

It does **not** support `async`, inline assembly, foreign Rust/assembly
execution, `static mut`, full borrow-conflict/lifetime checking, capability or
contract-purity checking. Interface method bodies are compiled and dispatched
dynamically; interface conformance is not statically proved by the bootstrap
checker. Ownership checking covers moves, definite initialization, borrow conflicts
  through a view's last use, and `inout`/`take` places; field-granular moves
  and returned/stored view analysis remain incomplete. `requires` clauses are emitted as runtime checks; `ensures`,
`old`, and `result` are parsed but not evaluated by the bootstrap backend.
These limits are listed in the specification's self-hosting chapter.

The checker is conservative. It rejects unknown names/modules, duplicate
definitions, wrong arity, assignment to a `let`, non-boolean conditions,
missing fields, non-exhaustive matches over known enums/`Option`/`Result`, and
obviously incompatible primitive types. It deliberately does not reject
programs whose ownership, capability, or interface properties it cannot
prove; those remain the reference implementation's responsibility.

## Memory and output bounds

The dynamic runtime allocates without a general collector, so peak memory is
proportional to source size and AST shape. Checking the bootstrap compiler peaks at roughly 0.8 GB RSS; emitting C peaks
at roughly 1.3 GB RSS in the development environment. Compiling the GUI and
VLC applications peaks below 0.2 GB RSS. Diagnostics are capped at 200 entries, and every
parser loop has a progress guard. If you run the bootstrap in a constrained
environment, cap virtual memory:

```bash
(ulimit -v 1600000; bootstrap/bootstrap.sh)
```

## Tests

`bootstrap/tests/` contains positive feature programs and negative checker
fixtures. `compiler/tests/test_bootstrap.py` builds the compiler, verifies the
fixpoint, compiles/runs the feature fixture with stage 2, checks C FFI, and
asserts the negative fixtures and unsupported foreign ABIs fail with the
expected catalog codes.

`benchmark/native/` is the comprehensive Cerulean-only suite: ten standardized
Computer Language Benchmarks Game tasks, nine systems kernels, and three
compiler workloads, all compiled by the self-hosted compiler. The checked-in
report is [`../benchmark/native/results/latest.md`](../benchmark/native/results/latest.md).
`benchmark/comparative/` runs the same 19 workloads against the ten major
general-purpose languages plus Cerulean. Its checked-in result is
[`../benchmark/comparative/results/latest.md`](../benchmark/comparative/results/latest.md);
the self-hosted C backend is roughly 28–34x slower than Rust/C++/C/Go on the
geometric mean, so this bootstrap profile is not a native-performance claim.
`benchmark/compiler/` separately measures check, emit, examples, application
builds, tests, runtime kernels, and the stage-1/stage-2 fixpoint; see
[`../benchmark/compiler/README.md`](../benchmark/compiler/README.md).
