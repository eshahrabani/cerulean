# Appendix B — Diagnostics

## B.1 Normative artifacts

- [`diagnostics.schema.json`](diagnostics.schema.json) — JSON Schema for `ceru check --json` and diagnostics in `ceru verify --json`.
- [`verify.schema.json`](verify.schema.json) — JSON Schema for the outer verification report.
- [`diagnostics/catalog.md`](diagnostics/catalog.md) — stable codes, meanings, severity, and fixability.
- [`fixtures/`](fixtures/) — example documents that validate against the schemas.

## B.2 Diagnostic fields

| Field | Type | Meaning |
|---|---|---|
| `code` | string `^[A-Z][0-9]{4}$` | Stable code. |
| `severity` | `error`, `warning`, `note` | Error fails the check. |
| `category` | string | Machine category, e.g. `ownership.exclusive`. |
| `message` | string | Short human-readable summary. |
| `primary` | span | The main source span. |
| `labels` | array of label | Secondary spans and messages. |
| `expected` | object | Structured expected value/type/state. |
| `found` | object | Structured actual value/type/state. |
| `rule` | string | Stable rule identifier. |
| `fixes` | array of fix | Machine-applicable edits. |
| `related` | array of related | Related diagnostics or declarations. |
| `docs` | string | `ceru://diagnostics/<code>` or an HTTPS URL. |

A span has `file`, `start`, `end`, optional `line`, and optional `column`. `start` is inclusive; `end` is exclusive; both are UTF-8 byte offsets. Line and column are one-based convenience fields.

A fix has `title`, `confidence`, `semantics_preserving`, and `edits`. An edit has `file`, `start`, `end`, and `replacement`.

## B.3 Ordering and deduplication

- Diagnostics are sorted by file path, primary start, code, then message.
- The compiler suppresses cascades with poison types. A type error does not produce ten downstream mismatches.
- The same root cause produces one diagnostic with multiple labels, not multiple diagnostics.
- `--max-errors N` limits output; the summary still reports the total count.
- Identical inputs produce byte-identical JSON (modulo no timestamps or absolute paths).

## B.4 Severity policy

- Errors fail `ceru check` and `ceru verify`.
- Correctness warnings `W0102`, `W0103`, and `W0301` are promoted to errors by the default `ceru verify` policy.
- Deprecation and broad-authority warnings are reported; policy may deny them.
- `@allow(W####, "reason")` suppresses a warning with an audited reason. It cannot suppress an error.
- A warning-free build is recommended but not required unless policy says so.

## B.5 Fixes

Fixes are data, not prose. The CLI applies them atomically:

```
ceru fix --dry-run
ceru fix --safe
ceru fix --all
```

- `--safe` applies only high-confidence, semantics-preserving fixes.
- `--all` applies behavior-changing fixes after reporting them.
- `--dry-run` prints the edits without writing.
- A fix is rejected if any edit falls outside the file, overlaps another selected edit, or would produce a parse error that the fixer cannot repair.
- The compiler never silently modifies source during `check`, `run`, or `test`.
- Reference-profile status (B0): the current self-hosted CLI accepts `--dry-run`, `--safe`, and `--all`, but does not yet distinguish `--safe` from `--all`; both select the same fixable set, which is currently semantics-preserving. `--dry-run` previews without writing. See [`../bootstrap/README.md`](../bootstrap/README.md). The mode semantics above remain normative.

## B.6 Diagnostic lifecycle

1. **Parse** produces `E00xx` diagnostics with spans.
2. **Resolve** produces `E01xx` for modules, names, visibility, and impl coherence.
3. **Type-check** produces `E02xx`.
4. **Ownership** produces `E03xx` with borrow/place labels.
5. **Contracts/analyses** produce `E04xx`.
6. **Capabilities/policy** produce `E05xx`.
7. **FFI/unsafe/intrinsics/ABI** produce `E06xx` and `F0xxx`.
8. **Concurrency/async** produce `E07xx`.
9. **Build/package/profile** produce `E08xx`, including `E0810` for runtime/ABI profile mismatches.
10. **Runtime/tests** produce `R0xxx`.

A diagnostic is emitted by the earliest phase that can prove the problem. Later phases do not re-report the same root cause.

## B.7 `ceru explain`

`ceru explain E0305` prints:

- the code and meaning;
- a minimal failing example;
- the rule;
- common fixes;
- links to the spec chapter and catalog.

`ceru explain E0305 --json` returns the same content in a stable structure. Explanations are versioned with the catalog.

## B.8 Verification report

`ceru verify --json` validates against [`verify.schema.json`](verify.schema.json). The report includes:

- `schema: "cerulean.verify.v1"`;
- `ok`;
- `toolchain`, `target`;
- `checks` with per-phase `ok`, `duration_ms`, and optional message;
- `diagnostics` using the diagnostics schema;
- `tests` with name, status, duration, seed, and minimized counterexample;
- optional `certificate`.

`ceru run` and `ceru test` return the same outer report. An agent does not need to parse different formats for compile and test failures.

## B.9 Stability and versioning

- Codes are stable. Do not reuse a code with a different meaning.
- The `docs` URI is stable: `ceru://diagnostics/<code>`.
- The schema constant is `cerulean.diagnostics.v1`. A breaking change requires a new constant and a new conformance level.
- Adding optional fields is allowed only in a minor version and only if old consumers ignore them safely. In practice, prefer a new schema version.
- The catalog is the source of truth for code meanings.

## B.10 Conformance

A conforming implementation must:

1. emit JSON that validates against both schemas;
2. use codes with the catalogued meanings;
3. sort deterministically;
4. suppress cascades;
5. provide fixes where the catalog says fixable, or explicitly mark them unavailable with a reason;
6. accept `ceru explain --json`;
7. include foreign toolchain spans for `F0xxx`.

The fixtures under `fixtures/` are minimal conformance examples. A full suite must add one fixture per code and per fix shape.
