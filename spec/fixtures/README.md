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
- The `verify-minimal.json` fixture has no diagnostics, so it does not exercise the cross-schema reference in `verify.schema.json`. Add a failing verify fixture when the test harness supports schema registries.
- The identity, slice, patch, and attest fixtures reference the diagnostics schema by absolute `https://cerulean.dev/...` URI, so offline validation needs a preloaded schema registry (see the note above).
- Fixtures under `spec/fixtures/` are hand-written minimal documents. They are schema fixtures, not captured command output.
