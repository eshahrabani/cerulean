# Legacy: the first-generation Cerulean compiler

This directory retains the original Python implementation of Cerulean. It was
the first-generation compiler and the stage-0 seed that brought the
self-hosted compiler up; it is no longer the product compiler.

The product compiler is written in Cerulean and lives in `bootstrap/`. The
repository launcher `./ceru` executes the installed self-hosted binary at
`build/selfhost/ceru-self` and never invokes Python.

## What is retained

- `legacy/compiler/ceru/` — lexer, parser, canonical formatter, name resolver,
  type and ownership checkers, interpreter, capability/contract tooling,
  proof-carrying trust commands, manifest/lockfile support, and the LLVM/C/WASM
  backends that seeded the bootstrap.
- `runtime/` — the checked-in C runtime, LLVM handle shim, and freestanding
  runtime shared by the retained backends (moved to the repository root because
  it is part of the self-hosted compiler's trust base as well).
- `legacy/compiler/tests/` — the historical unittest suite, updated to import
  from this directory.

WASM emission, manifest/lockfile and package commands, and the full agent
JSON-RPC surface (including `checkpoint`/`restore`) are implemented by the
self-hosted compiler; [`../bootstrap/DEVIATIONS.md`](../bootstrap/DEVIATIONS.md)
records 0 resolved replacement deviations. The legacy compiler retains its own
historical implementations of these features but its `agent` surface is the
earlier 10-method subset without `checkpoint`/`restore`, and it does not
enforce the newest intrinsic/ABI/numeric rules (`E0217`, `E0613`, `E0810`).
Its known limitations include no `Drop` execution or full field-granular move
tracking, no Rust/asm execution, and inline asm being checked but not executed.

## Running the legacy implementation

```bash
python3 legacy/ceru check examples/hello.ceru
python3 legacy/ceru verify --json examples
python3 legacy/ceru lock tests/fixtures/manifest/app
python3 -m unittest discover -s legacy/compiler/tests -v
```

`legacy/ceru` is the only supported legacy entry point; `./ceru` is the
self-hosted compiler. The legacy implementation remains useful as the
differential parity oracle (`tests/parity/run_parity.py`) and the optional
stage-0 seed for `bootstrap/bootstrap.sh` when no self-hosted seed exists.

See [`compiler/README.md`](compiler/README.md) for the legacy layout, command
summary, supported subset, known deviations, and tests.
