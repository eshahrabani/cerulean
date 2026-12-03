# Cerulean bootstrap compiler

This directory contains a **compiler for the Cerulean bootstrap subset written
in Cerulean**. It is deliberately a bring-up self-hosting stage, not a second
full implementation: it parses, resolves, checks a conservative subset, and
emits portable C that is linked against the checked-in dynamic runtime in
`compiler/ceru/runtime/`.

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

# Emit C, or emit C and invoke cc through the Proc capability.
./build/bootstrap/ceru-self0 emit examples/hello.ceru --out build/bootstrap/hello.c
./build/bootstrap/ceru-self0 build examples/hello.ceru --out build/bootstrap/hello

# Rebuild the compiler with itself and verify the fixpoint.
./build/bootstrap/ceru-self0 build bootstrap/src/main.ceru --out build/bootstrap/stage1
./build/bootstrap/stage1 build bootstrap/src/main.ceru --out build/bootstrap/stage2
cmp build/bootstrap/stage1.c build/bootstrap/stage2.c
```

A third stage is optional extra evidence; the conformance requirement is the
stage-1/stage-2 comparison.

The full script:

```bash
bootstrap/bootstrap.sh
```

## Supported subset

The bootstrap profile (`B0`) supports:

- modules, imports (local and `std.*`), functions, structs, enums, constants,
  type aliases, `test`/`property` declarations (parsed, not run);
- `let`, `var`, assignment and compound assignment, `if`, `match`, `while`,
  `for`, `loop`, `return`, `break`, `continue`, `assume`;
- `Text`, numeric and boolean literals, f-strings, arrays, tuples, calls,
  field/index access, casts (`as`, `as?`, `as!`), `is`, ranges, `try`, `&`;
- primitive types, `Text`, `Bytes`, `List`, `Map`, `Set`, `Option`, `Result`,
  `Caps` and capability values;
- generic functions are erased: values are represented dynamically, so one C
  function serves every instantiation.

It does **not** support interfaces/`impl`, closures, `async`, inline assembly,
foreign blocks, `static mut`, or ownership/capability/contract *checking*.
`requires` clauses are emitted as runtime checks; `ensures`, `old`, and
`result` are parsed but not evaluated by the bootstrap backend.  These limits
are listed in the specification's self-hosting chapter.

The checker is conservative. It rejects unknown names/modules, duplicate
definitions, wrong arity, assignment to a `let`, non-boolean conditions,
missing fields, non-exhaustive matches over known enums/`Option`/`Result`, and
obviously incompatible primitive types. It deliberately does not reject
programs whose ownership, capability, or interface properties it cannot
prove; those remain the reference implementation's responsibility.

## Memory and output bounds

The dynamic runtime allocates without a general collector, so peak memory is
proportional to source size and AST shape. Compiling the bootstrap compiler
including `std.path` and `std.text` peaks at roughly 0.6 GB RSS in the
development environment. Diagnostics are capped at 200 entries, and every
parser loop has a progress guard. If you run the bootstrap in a constrained
environment, cap virtual memory:

```bash
(ulimit -v 1600000; bootstrap/bootstrap.sh)
```

## Tests

`bootstrap/tests/` contains positive feature programs and negative checker
fixtures. `compiler/tests/test_bootstrap.py` builds the compiler, verifies the
fixpoint, compiles/runs the feature fixture with stage 2, and asserts the
negative fixtures fail with the expected catalog codes.
