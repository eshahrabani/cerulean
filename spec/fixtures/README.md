# Fixtures

These documents are minimal conformance fixtures for the normative schemas.

| File | Validates against |
|---|---|
| `e0305.json` | `../diagnostics.schema.json` |
| `e0809.json` | `../diagnostics.schema.json` |
| `diagnostics-empty.json` | `../diagnostics.schema.json` |
| `verify-minimal.json` | `../verify.schema.json` |

Rules:

- Fixtures are not generated documentation; edits must be reviewed as specification changes.
- A fixture must be deterministic and contain no local absolute paths.
- New diagnostic codes require a fixture and a conformance test.
- The `verify-minimal.json` fixture has no diagnostics, so it does not exercise the cross-schema reference in `verify.schema.json`. Add a failing verify fixture when the test harness supports schema registries.
