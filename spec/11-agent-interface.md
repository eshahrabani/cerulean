# 11 — Agent interface and tooling

## 11.1 Architecture

```mermaid
flowchart LR
  A["Agent / human"] --> B["ceru CLI + JSON-RPC"]
  B --> C["Parser + canonical formatter"]
  C --> D["Type, ownership, capability checker"]
  D --> E["Contracts + tests + policy"]
  E --> F["Typed IR"]
  F --> G["Machine / LLVM / C / WASM backends"]
  G --> H["Native or sandboxed artifact"]
  D --> I["Diagnostics, fixes, context, impact"]
  I --> B
```

The agent-facing surface is the CLI and a JSON-RPC endpoint. The LSP is an optional adapter; it is not required to get semantic information. Agents often work from individual files, snippets, or repository snapshots without starting an editor.

## 11.2 Commands

| Command | Purpose |
|---|---|
| `ceru check [paths]` | Parse, type-check, ownership-check, capability-check, contract-check. JSON diagnostics. |
| `ceru parse <entry>` | Parse and report module/function counts; front-end validation without checking. |
| `ceru build` | Check plus code generation. Emits artifact, build manifest, and build certificate; backends are machine (direct C-free ELF on x86-64 Linux), LLVM, C, WASM, and backend-declared profiles. Native executables link a freestanding runtime by default; `--link-c` or `--runtime-profile host` opts into the host C runtime for foreign libraries and host-threaded services. `--release` selects the wrapping-arithmetic profile described in §5.9; `--fast-math` explicitly enables §5.9.2 floating-point relaxations and is recorded in the build certificate. The target ABI and runtime profile are named in build output. |
| `ceru emit` | Emit lowered source for a target backend (`--emit c|llvm|ir`, `--out`); defaults to the C backend when no backend is selected. |
| `ceru prove` | Prove supported linear contract clauses; returns `proved`, structured `counterexample`, or `unknown`. |
| `ceru lock` / `ceru update` | Resolve local packages and write the deterministic lockfile. |
| `ceru vendor` | Copy local path dependencies into an offline `vendor/` tree. |
| `ceru add` / `ceru remove` | Mutate only the declarative dependency manifest, then refresh the lockfile. |
| `ceru run` | Check, build, run. Refuses to run ill-typed safe code. |
| `ceru test` | Check, build, and run unit/property/contract tests. JSON results, seeds, minimized counterexamples. |
| `ceru verify` | Format check, check, tests, policy. One exit code, one JSON report. |
| `ceru fmt` | Canonical formatter; `--check` for CI. |
| `ceru fix` | Apply machine-applicable fixes. `--dry-run`, `--safe`, `--all`. |
| `ceru doc` | Generate docs; `--agent` emits token-efficient signatures/contracts/examples. |
| `ceru context` | Emit the minimal context packet for a symbol or task. |
| `ceru impact` | Semantic diff and change impact since a revision. |
| `ceru explain` | Explain an error code or diagnostic; `--json` for agents. |
| `ceru audit` | Unsafe, foreign, intrinsic, asm, ABI/runtime-profile, dynamic-library, foreign-thread, and capability inventory; SARIF/JSON. |
| `ceru caps` | Capability graph per public function. |
| `ceru checkpoint` | Content-addressed verified snapshot. |
| `ceru restore` | Restore a checkpoint. |
| `ceru diff --semantic` | AST-level diff, ignoring formatting. |
| `ceru agent` | JSON-RPC server; optional MCP wrapper. |
| `ceru intrinsics` | List the machine-readable intrinsic registry; `--json` and `--target` filters. |
| `ceru doctor` | Toolchain, foreign compiler, target ABI, supported runtime profiles, dynamic-library availability, and accelerator/device status. |
| `ceru identity` | Content-addressed symbol identity: `program_hash`, `artifact_hash`, and per-symbol hashes bound to exact bytes and resolved effects. |
| `ceru slice` | Semantic context slice recompiled standalone, with a certificate that the target's interface hash is preserved. |
| `ceru patch` | Byte-range patch bound to a base hash; rejects stale bases and undeclared authority, contract, API, or test changes; applies atomically or not at all; emits a change certificate. |
| `ceru attest` | Deterministic whole-program attestation, independently recheckable with `--verify`. |
| `ceru --help` / `ceru --version` | Print CLI usage or the compiler version. |

`ceru identity`, `ceru slice`, `ceru patch`, and `ceru attest` are the
**proof-carrying operations**. Their documents, rejection rules, and
guarantees are defined in [`18-agent-trust.md`](18-agent-trust.md); they are
not a second verification gate but a change protocol built on the same
checker.

## 11.3 Diagnostics

Every diagnostic has a stable code, a rule identifier, exact spans, expected/found values, and structured fixes. Cascades are suppressed: the compiler reports the root cause first and poison types suppress follow-on errors.

```json
{
  "schema": "cerulean.diagnostics.v1",
  "ok": false,
  "toolchain": "cerulean 0.1.0",
  "diagnostics": [
    {
      "code": "E0305",
      "severity": "error",
      "category": "ownership.exclusive",
      "message": "cannot mutate `names` while it is borrowed",
      "primary": { "file": "src/main.ceru", "start": 214, "end": 226 },
      "labels": [
        {
          "file": "src/main.ceru",
          "start": 150,
          "end": 160,
          "message": "shared borrow starts here"
        },
        {
          "file": "src/main.ceru",
          "start": 214,
          "end": 226,
          "message": "mutation requires exclusive access"
        }
      ],
      "expected": { "borrow": "none" },
      "found": { "borrow": "shared" },
      "rule": "ownership.exclusive",
      "fixes": [
        {
          "title": "move the mutation after the last use of `first`",
          "confidence": 0.97,
          "semantics_preserving": true,
          "edits": [
            {
              "file": "src/main.ceru",
              "start": 214,
              "end": 226,
              "replacement": ""
            },
            {
              "file": "src/main.ceru",
              "start": 240,
              "end": 240,
              "replacement": "names.push(\"katherine\");\n"
            }
          ]
        },
        {
          "title": "clone the borrowed value",
          "confidence": 0.72,
          "semantics_preserving": false,
          "edits": [
            {
              "file": "src/main.ceru",
              "start": 156,
              "end": 160,
              "replacement": ".clone()"
            }
          ]
        }
      ],
      "docs": "ceru://diagnostics/E0305"
    }
  ],
  "summary": { "errors": 1, "warnings": 0 }
}
```

Normative rules:

- The JSON conforms to [`diagnostics.schema.json`](diagnostics.schema.json).
- Codes are stable and documented in [`diagnostics/catalog.md`](diagnostics/catalog.md).
- Spans are UTF-8 byte offsets; line/column are optional convenience fields.
- Fixes are structured edits, not prose. Each fix has a confidence and a `semantics_preserving` flag.
- `ceru fix --safe` applies only high-confidence, semantics-preserving fixes. `ceru fix --all` is explicit about behavior-changing edits. The compiler never silently edits source.
- The default error limit is 20; `--max-errors 1` gives the first root cause only. This prevents agents from chasing cascades.
- Borrow errors include the conflicting borrows, the place path, and a suggested restructure. Capability errors include the missing capability and its propagation path.
- Diagnostics are sorted deterministically. Identical inputs produce identical JSON.

## 11.4 Context packets

`ceru context` emits only what an agent needs, not a whole file:

```json
{
  "symbol": "app.config.load_config",
  "signature": "fn load_config(fs: Fs, path: Text) -> Result[Config, ConfigError]",
  "requires": ["path.byte_len() > 0"],
  "ensures": ["result.is_err() implies result.error is ConfigError.Io"],
  "capabilities": ["Fs"],
  "callers": ["app.main.main"],
  "callees": ["app.config.parse_toml"],
  "tests": ["app.config.test_load_missing", "app.config.test_load_valid"],
  "source_hash": "sha256:...",
  "program_hash": "sha256:...",
  "symbol_hash": "sha256:...",
  "test_hashes": {
    "app.config::test::test_load_missing": "sha256:...",
    "app.config::test::test_load_valid": "sha256:..."
  },
  "open_diagnostics": []
}
```

- `program_hash` binds the packet to the exact tree it was generated from;
  `symbol_hash` is the target's semantic identity and `test_hashes` binds each
  selected test. Chapter [18](18-agent-trust.md) defines all three. For a
  Level 9/verified claim, the packet also carries the Lean proof digest and
  formalization/Lean versions so an agent can see exactly which verified
  certificate backs the context.
- `--budget 800` limits tokens; the tool prioritizes signature, contracts,
  capabilities, callers, and tests. Under budget pressure it trims
  `test_hashes` before `tests`.
- `--for <symbol>` selects a symbol; `--task <text>` uses symbol graphs and test impact to select a relevant slice.
- Output is deterministic and stable across runs.
- Context packets are generated from compiler metadata, not by an LLM, so they do not hallucinate types or effects.
- `ceru context --format markdown` is human-readable; `--format json` is the default for agents.

## 11.5 Impact analysis and semantic diff

`ceru impact --since HEAD` reports:

- changed symbols and their public/private status;
- callers whose signatures or contracts must change;
- capability changes;
- contract changes;
- ABI/foreign changes;
- tests that must run;
- unsafe/foreign/asm changes;
- source hashes and a semantic diff.

This directly targets the measured failure mode: agents reach the right code but thrash. A precise impact set limits the edit, and `--affected` limits the test loop. `ceru diff --semantic` separates behavior changes from formatting noise, so agents do not “fix” formatting churn.

`ceru impact` must be conservative: if it cannot prove an edit is isolated, it includes the dependent symbol and test. A missed dependency is worse than an extra test.

## 11.6 Valid-next and constrained decoding

`ceru agent` exposes a `valid_next` method:

```json
{
  "file": "src/main.ceru",
  "position": 214,
  "grammar_state": "expr.after_operator",
  "valid_categories": ["identifier", "literal", "(", "if", "match"],
  "expected_types": ["u64"],
  "borrow_state": { "names": "shared", "first": "shared" },
  "symbols": ["names.len", "names.push"]
}
```

The compiler does not expose raw tokenizer IDs; tokenizer mapping is model-specific. It exposes:

- the grammar state;
- valid terminal categories;
- expected types;
- in-scope symbols;
- borrow/ownership state;
- capability context;
- whether an `unsafe` block is required.

A decoding harness can combine this with its tokenizer to mask impossible continuations. This is the hook for grammar- and type-constrained decoding.

## 11.7 Checkpoints

`ceru checkpoint` creates a content-addressed snapshot after a green `ceru verify`:

```
ceru verify && ceru checkpoint --reason "withdraw tests pass"
```

`ceru restore <id>` restores the snapshot. This addresses the “near-correct patch destroyed by a later edit” failure mode: the agent can return to a verified state instead of reconstructing it. Checkpoints are not a replacement for version control; they are a fast local recovery mechanism.

Checkpoints record:

- source tree hash;
- canonical AST hashes;
- build artifact hash;
- verification report;
- capability/unsafe/foreign inventory.

- A checkpoint with a failed verification cannot be created. `ceru restore` refuses to overwrite a dirty worktree unless `--force` is explicit. For a Level 9/verified claim, a green verification includes the Lean proof-certificate check; checkpoints record the Lean proof digest, formalization version, and Lean toolchain version, and restoring a checkpoint with an uncheckable/stale proof digest MUST be refused.

## 11.8 Verification report

`ceru verify --json` returns a single report defined by [`verify.schema.json`](verify.schema.json). The diagnostics array uses `cerulean.diagnostics.v1`; the outer report is `cerulean.verify.v1`:

```json
{
  "schema": "cerulean.verify.v1",
  "ok": false,
  "toolchain": "cerulean 0.1.0",
  "target": "x86_64-unknown-linux-gnu",
  "checks": {
    "fmt": { "ok": true, "duration_ms": 3 },
    "parse": { "ok": true, "duration_ms": 2 },
    "types": { "ok": false, "duration_ms": 18 },
    "ownership": { "ok": false, "duration_ms": 9 },
    "caps": { "ok": true, "duration_ms": 4 },
    "contracts": { "ok": true, "duration_ms": 1 },
    "tests": { "ok": false, "duration_ms": 41 },
    "policy": { "ok": true, "duration_ms": 1 }
  },
  "diagnostics": [],
  "tests": [],
  "certificate": null
}
```

- `ok` is true only if every required check and test passes; for a Level 9/verified claim this includes the Lean proof-certificate and refinement-proof checks. A report MUST NOT claim verified safety while the Lean proof digest is missing, stale, or not Lean-checkable.
- Diagnostics are deduplicated across phases.
- Tests include name, status, duration, seed, and minimized counterexample where applicable.
- `certificate` is present when `--certificate` is requested; for a Level 9/
  verified claim it carries the Lean proof digest, Lean toolchain version,
  formalization version, and refinement proof identities, and verification
  fails if the certificate is missing, stale, forged, or not Lean-checkable
  (Chapter [`19-lean-verification.md`](19-lean-verification.md)).
- `ceru run` and `ceru test` use the same report so an agent sees one failure model.

## 11.9 LSP and MCP

- The LSP supports standard navigation, hover, completion, diagnostics, and code actions, plus Cerulean extensions for capabilities, borrow state, contracts, and valid-next.
- The CLI exposes the same semantic queries. There is no “LSP-only” information.
- `ceru agent` is a JSON-RPC server over stdio. An MCP wrapper is optional.
- The canonical protocol is CLI JSON, because every agent can run a command; not every agent can hold an LSP session.
- `ceru doc --agent` emits Markdown or JSON with signatures, contracts, examples, and error codes.

### JSON-RPC methods

| Method | Result |
|---|---|
| `check` | Diagnostics |
| `type_at` | Type, expected type, and definition |
| `borrow_state` | Live borrows and ownership state at a position |
| `capabilities` | Capability graph for a symbol/module |
| `context` | Token-budgeted context packet |
| `impact` | Semantic impact set |
| `valid_next` | Grammar/type/borrow-valid continuations |
| `fix` | Structured fixes, optionally applied |
| `explain` | Error-code documentation |
| `checkpoint` | Create a content-addressed verified snapshot |
| `restore` | Restore a checkpoint |
| `verify` | Full verification report |

All methods are read-only except `fix`, `checkpoint`, and `restore`. The server never edits source without an explicit `fix --apply`.

## 11.10 Documentation

- `ceru doc` extracts doc comments, signatures, contracts, capabilities, and examples.
- Doc examples are compiled and tested; a broken example fails `ceru verify`.
- `ceru doc --agent` emits compact Markdown or JSON, not HTML.
- Symbol ordering is deterministic. No timestamps, absolute paths, or random IDs.
- Error-code documentation lives in `ceru explain` and is versioned with the catalog.

## 11.11 Why this matters

The tooling is not “nice to have”; it is the language’s agent interface. The compiler must be:

- **fast enough** that an agent can iterate in seconds;
- **deterministic** so identical inputs produce identical diagnostics;
- **structured** so agents do not parse ANSI art;
- **repairable** so errors come with machine-applicable edits;
- **local** so agents do not need the whole repository in context;
- **single-gated** so “tests pass” cannot coexist with type errors.

If the reference tooling is slow, chatty, or ambiguous, the language fails the dominance contract regardless of its semantics.

## 11.12 Conformance for the agent protocol

An implementation claiming Agent Protocol conformance must:

1. emit diagnostics that validate against `diagnostics.schema.json`;
2. use codes from the catalog with their specified meanings;
3. produce deterministic ordering and spans;
4. implement `ceru check`, `ceru context`, `ceru impact`, `ceru explain`, `ceru fix --dry-run`, and `ceru verify`;
5. refuse to run or test ill-typed safe code;
6. support `ceru agent` with at least `check`, `context`, `valid_next`, and `verify`;
7. produce a verification report with per-phase status;
8. include machine-applicable fixes where the catalog marks a diagnostic as fixable.

The agent protocol is part of the language, not an optional IDE plugin.
