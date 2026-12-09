# Legacy: the first-generation Cerulean compiler

This directory retains the original Python implementation of Cerulean. It was
the first-generation compiler and the stage-0 seed that brought the
self-hosted compiler up; it is no longer the product compiler.

The product compiler is written in Cerulean and lives in `bootstrap/`. The
repository launcher `./ceru` executes the installed self-hosted binary at
`build/selfhost/ceru-self` and never invokes Python.

## What is retained

- `legacy/compiler/ceru/` — lexer, parser, canonical formatter, name resolver, type
  and ownership checkers, interpreter, capability/contract tooling, and the
  LLVM/C/WASM backends that seeded the bootstrap.
- `compiler/ceru/runtime/` was moved to the repository-level `runtime/`
  directory because it is part of the self-hosted compiler's trust base.
- `legacy/compiler/tests/` — the historical unittest suite, updated to import from
  this directory.

## Running the legacy implementation

```bash
python3 legacy/ceru check examples/hello.ceru
python3 legacy/ceru verify --json examples
python3 -m unittest discover -s legacy/compiler/tests -v
```

`legacy/ceru` is the only supported entry point; `./ceru` is the self-hosted
compiler. The legacy implementation remains useful as the differential parity
oracle (`tests/parity/run_parity.py`), the stage-0 seed for
`bootstrap/bootstrap.sh`, and the implementation of tooling that the B0
profile does not yet provide.

## Documentation carried over

`legacy/compiler/README.md` describes the implementation as it existed during
the transition. Statements there about `./ceru` routing refer to the historical
state; the current routing is documented in the repository `README.md` and
`bootstrap/README.md`.
