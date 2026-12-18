# Fixtures

These documents are minimal conformance fixtures for the normative schemas.

| File | Validates against |
|---|---|
| `e0217.json` | `../diagnostics.schema.json` |
| `e0305.json` | `../diagnostics.schema.json` |
| `e0613.json` | `../diagnostics.schema.json` |
| `e0809.json` | `../diagnostics.schema.json` |
| `e0810.json` | `../diagnostics.schema.json` |
| `diagnostics-empty.json` | `../diagnostics.schema.json` |
| `verify-minimal.json` | `../verify.schema.json` |
| `identity-minimal.json` | `../identity.schema.json` |
| `slice-minimal.json` | `../slice.schema.json` |
| `patch-minimal.json` | `../patch.schema.json` |
| `attest-minimal.json` | `../attest.schema.json` |

Rules:

- Fixtures are not generated documentation; edits must be reviewed as specification changes.
- A fixture must be deterministic and contain no local absolute paths.
- New diagnostic codes require a fixture and a conformance test.
- The current harness (`tests/test_spec_fixtures.py`) schema-validates the diagnostics fixtures against `../diagnostics.schema.json` when `jsonschema` is installed, and checks every diagnostic code against `../diagnostics/catalog.md`. It does not yet validate `verify-minimal.json`, `identity-minimal.json`, `slice-minimal.json`, `patch-minimal.json`, or `attest-minimal.json`, and it does not load a schema registry.
- The `verify-minimal.json` fixture has no diagnostics, so it does not exercise the cross-schema reference in `verify.schema.json`. Add a failing verify fixture and schema-registry-backed validation of the non-diagnostic fixtures.
- The identity, slice, patch, and attest schemas reference the diagnostics schema by absolute `https://cerulean.dev/schemas/diagnostics-v1.json` URI, so offline validation needs a preloaded schema registry mapping that URI to `../diagnostics.schema.json`.
- Fixtures under `spec/fixtures/` are hand-written minimal documents. They are schema fixtures, not captured command output.
