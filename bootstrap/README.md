# Cerulean bootstrap compiler

This directory contains a **compiler written in Cerulean**. It parses,
loads modules, resolves names, performs conservative semantic checks, and
emits textual LLVM IR or portable C. Native builds are **freestanding by
default**: they link `runtime/freestanding.c` instead of libc/crt0, start at a
Cerulean-owned `_start`, allocate from an mmap arena, and use raw Linux
syscalls. `--link-c` opts back into the dynamic C runtime for programs that need
libc, pthreads, sockets, or foreign libraries (GTK/VLC). `build`/`run` use the
LLVM IR backend (`llc` + host linker) by default; `--backend c` selects the C
emitter, which remains the bootstrap fixpoint reference. It also supports native
C and C++ foreign modules, closures, native test/property harnesses, directory
applications, and `pkg-config` link discovery.

The compiler's own module graph includes `std.collections`, `std.path`, and
`std.text`, so the fixpoint exercises standard-library source compilation as
well as the compiler's own sources.

### Direct machine-code backend (milestones 1-3)

`build`/`run` first try the self-contained machine-code backends
(`src/machinegen.ceru`, `src/machinegen2.ceru`). They write static x86-64 ELF
images directly: no C source, no `cc`/`gcc`/`clang`, no assembler, and no
linker. Supported programs use Cerulean-owned startup, an mmap bump allocator,
text/value objects, structs/enums, `Result`/`Option`, lists and arrays,
`Map`/`Set`-style maps, f64 arithmetic and formatting, closures, threads,
process execution, loopback sockets, fstrings, contracts
(`requires`/`ensures`/`old`), filesystem capability scopes, and a
test/property harness for `ceru test`.

```bash
python3 tests/cfree/run_gate.py      # milestone 1: hello
python3 tests/cfree/run_m2_gate.py   # milestone 2: values, maps, floats, contracts
python3 tests/cfree/run_m3_gate.py   # milestone 3: threads, process execution, HTTP loopback
python3 tests/cfree/run_m4_gate.py   # milestone 4: raw ELF loader and dynamic foreign calls
```

The gates poison `cc`, `gcc`, `clang`, `as`, `ld`, `opt`, and `llc`, build the
examples and fixtures, and check for static ELFs with no dynamic section or
undefined symbols. Unsupported programs fall back to the existing LLVM/C
pipeline; `--backend machine` forces the machine backend and reports its subset
diagnostic. The C-free gates exclude sources that deliberately embed foreign
C/C++/Rust/asm or invoke external-language binaries.

Milestone 4 adds a raw ELF64 loader (`rt_dlopen`): page-aligned `PT_LOAD`
mapping, `PT_DYNAMIC` parsing, SysV and GNU hash dynamic-symbol lookup,
`R_X86_64_RELATIVE`/`GLOB_DAT`/`JUMP_SLOT`/`64`/`IRELATIVE`, RELR, and
`TPOFF64`/`DTPMOD64`/`DTPOFF64` relocations, PT_TLS template setup with
`arch_prctl(ARCH_SET_FS)`, and C-ABI foreign calls from a `foreign "c"` block.
It maps and calls `/usr/lib/x86_64-linux-gnu/libc.so.6` `getpid` without libc
startup. The
M4 gate assembles two shared objects byte-for-byte (SysV and GNU hash, with a
RELATIVE-relocated GOT slot) and calls their exports with poisoned C tools.
`DT_NEEDED` is loaded recursively through a 32-object registry, skipping
`ld-linux`, with relative and `/lib`/`/usr/lib` soname search, a basename-hash
registry that deduplicates sonames and terminates dependency cycles, global
SysV lookup with a GNU-hash fallback for undefined `GLOB_DAT`/`JUMP_SLOT`
relocations, a shared multi-object static-TLS area, dependent constructors, and
two-pass `IRELATIVE` resolvers. The M4 gate resolves `dep_value` through a
GNU-hash-only dependency whose constructor writes 88, invokes a cyclic
dependency without reloading it, and calls an IFUNC-resolved function returning
42. Objects that need `ld-linux` (for example glibc) still skip constructors and
IFUNC resolvers, so glibc allocation is not yet initialized. Remaining limits:
no symbol versioning, hash-only (not full-path) soname dedup, glibc
initialization, pure-Cerulean GTK/VLC bindings, multi-module constants and
foreign blocks, and the self-hosted machine-code fixpoint. Foreign blocks with
inline C still fall back to the LLVM/C path. Milestone-3 limits also stand: closures take at most one parameter;
threads use clone/futex with synchronous scope joins; sockets accept loopback
`host:port` endpoints and return one read per `read_text`; process execution
runs an absolute program path with inherited environment; float formatting
prints at most nine fractional digits.

The bootstrap chain is:

```text
Python reference implementation (stage 0)
        │  builds bootstrap/src/main.ceru with the C backend
        ▼
stage 1: ceru-self binary
        │  builds bootstrap/src/main.ceru with itself (--link-c)
        ▼
stage 2: ceru-self binary
        │  rebuilds the same sources (--link-c)
        ▼
stage 3: ceru-self binary
stage2.c == stage3.c (fixpoint evidence)
```

`stage2.c` and `stage3.c` must be byte-identical for the same source, flags,
runtime, and host toolchain; both are emitted by the new compiler generation.
The script checks that and then uses stage 3 to compile and run test programs.

## Commands

From the repository root:

```bash
# Build stage 0 -> stage 1 -> stage 2, verify the fixpoint, and install the
# self-hosted binary. Stage 0 prefers the installed self-hosted seed; the
# legacy first-generation compiler is the fallback when no seed exists.
bootstrap/bootstrap.sh

# Check a program with the installed self-hosted compiler.
./ceru check examples/hello.ceru

# Emit C, emit LLVM IR, or build a native executable (LLVM by default).
./build/bootstrap/ceru-self0 emit examples/hello.ceru --out build/bootstrap/hello.c
./build/bootstrap/ceru-self0 build examples/hello.ceru --emit llvm --out build/bootstrap/hello.ll
./build/bootstrap/ceru-self0 build examples/hello.ceru --out build/bootstrap/hello
./build/bootstrap/ceru-self0 run examples/hello.ceru
./build/bootstrap/ceru-self0 test examples/contracts.ceru --out build/bootstrap/contracts
./build/bootstrap/ceru-self0 build examples/hello.ceru --out build/bootstrap/hello-c --link-c
./build/bootstrap/ceru-self0 build examples/gui_studio --out build/bootstrap/gui-studio --link-c
./build/bootstrap/ceru-self0 build examples/vlc_cerulean --out build/bootstrap/vlc --link-c

# Rebuild the compiler with itself and verify the C fixpoint. The compiler
# itself uses host services, so self-builds pass --link-c.
./build/bootstrap/ceru-self0 build bootstrap/src/main.ceru --backend c --out build/bootstrap/stage1 --link-c
./build/bootstrap/stage1 build bootstrap/src/main.ceru --backend c --out build/bootstrap/stage2 --link-c
./build/bootstrap/stage2 build bootstrap/src/main.ceru --backend c --out build/bootstrap/stage3 --link-c
cmp build/bootstrap/stage2.c build/bootstrap/stage3.c
```

The fixpoint is defined on the C backend, so the stage builds pass `--backend c`
explicitly. Programs that use foreign modules, pthreads, sockets, or process
pipes are rejected in freestanding mode with a diagnostic that names `--link-c`.

The full script builds and checks the fixpoint, then installs the stage-3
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

`./ceru` executes the installed self-hosted binary for every command; the
Python implementation is not on the product path. The legacy compiler remains
available as the stage-0 seed and parity oracle through
`python3 legacy/ceru`. `bootstrap/bootstrap.sh` uses it for stage 0 when it is
present, or the installed self-hosted binary otherwise.

```bash
./ceru check examples/hello.ceru          # self-hosted compiler
python3 legacy/ceru check examples/hello.ceru  # retained first-generation compiler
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
fixtures. `legacy/compiler/tests/test_bootstrap.py` builds the compiler, verifies the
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
