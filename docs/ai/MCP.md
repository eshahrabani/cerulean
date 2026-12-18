# Cerulean MCP server

`mcp/server.py` is a zero-dependency Model Context Protocol server for
Cerulean. It exposes the AI-agent documentation, the source standard library,
the diagnostic catalog, illustrative examples, and the Cerulean compiler's
check/format/run/test/verify/fix/context/audit tools over stdio.

- Transport: stdio, newline-delimited JSON-RPC 2.0 (MCP standard).
- Protocol versions: negotiates `2025-06-18`, `2025-03-26`, or `2024-11-05`.
- Server name/version: `cerulean` 0.1.0.
- Runtime requirements: Python 3.10+ (stdlib only) and a built Cerulean compiler
  (`build/selfhost/ceru-self` via `./ceru`; run `bootstrap/bootstrap.sh` once).
- No network, package manager, or third-party libraries are required.
- The server never writes non-protocol output to stdout; debug logs go to
  stderr when `--debug` or `CERULEAN_MCP_DEBUG=1` is enabled.

## 1. Start it

From the repository root:

```bash
python3 mcp/server.py                      # MCP stdio server
python3 mcp/server.py --workspace /path/to/my/project
python3 mcp/server.py --root /path/to/cerulean --workspace /path/to/project
python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md
python3 mcp/server.py --version
```

Configuration:

| Option / env | Meaning |
|---|---|
| `--root DIR` / `CERULEAN_ROOT` | Cerulean repository root (auto-detected from the server script's location by default). |
| `--workspace DIR` / `CERULEAN_WORKSPACE` | Base directory for resolving relative `path`/`paths` tool arguments (default: server process cwd). |
| `--compiler PATH` / `CERULEAN_BIN` | Compiler executable (default: `<root>/ceru`, then installed self-hosted binary). |
| `--debug` / `CERULEAN_MCP_DEBUG=1` | Log compiler invocations and errors to stderr. |

The server runs the compiler with `cwd=<root>` so `std.*` imports always
resolve, while relative user paths are resolved against the workspace. Pass
absolute paths if you need files outside the workspace.

## 2. Client configuration

Most MCP clients accept a stdio server entry. Replace `/path/to/cerulean` with
the absolute repository path (and optionally set the workspace):

```json
{
  "mcpServers": {
    "cerulean": {
      "command": "python3",
      "args": ["/path/to/cerulean/mcp/server.py"],
      "env": {
        "CERULEAN_ROOT": "/path/to/cerulean",
        "CERULEAN_WORKSPACE": "/path/to/your/project"
      }
    }
  }
}
```

- **Claude Desktop**: add the entry under `mcpServers` in
  `claude_desktop_config.json` and restart the app.
- **Claude Code**: register the same stdio command, e.g.
  `claude mcp add cerulean -- python3 /path/to/cerulean/mcp/server.py`
  (adjust per your CLI version/environment).
- **Cursor / other MCP clients**: add the same `mcpServers` entry to the
  client's MCP configuration (`.cursor/mcp.json` or equivalent).
- `CERULEAN_WORKSPACE` is useful when the client does not start the server in
  your project directory. If omitted, relative paths use the server's cwd.

After connecting, the server advertises instructions telling the model to read
the `cheatsheet` first, discover APIs with `cerulean_stdlib`/`cerulean_search`,
and verify with `cerulean_check`/`cerulean_verify`.

## 3. Tools

All tool calls return MCP content blocks (`type: "text"` with readable
Markdown or pretty JSON) and set `isError: true` only for tool/usage/environment
failures. Compiler findings (`ok: false`, diagnostics, failing tests) are
returned as normal results (`isError: false`) so the model can read and repair
them. `structuredContent` carries the parsed JSON object for JSON-returning
tools.

**Source snippets:** tools accepting `source` treat it as a complete module
unless it already has a `module ...;` declaration; if missing, the server
prepends `module main;` (or `module <module>;` if you pass `module`). The
snippet is written to a temporary file under `build/mcp-*` with a matching
`src/<module path>.ceru` layout, compiled, and removed. Diagnostics include
catalog `meaning`, `fixable`, and `source_line` enrichment.

### Documentation and discovery

| Tool | Inputs | Returns |
|---|---|---|
| `cerulean_guide` | `topic?` (index, cheatsheet, quickstart, language, ownership, capabilities, contracts, stdlib, stdlib-api, cookbook, diagnostics, workflow, mcp, prompt; aliases syntax/types/api/errors) | Full Markdown guide file. Start with `cheatsheet`. |
| `cerulean_search` | `query`, `scope?` (`all`/`docs`/`spec`/`stdlib`/`examples`/`diagnostics`), `limit?` | Ranked file/line matches with nearest heading context. |
| `cerulean_stdlib` | `module?`, `query?`, `full?`, `limit?` | Module index, exact public API markdown (signatures, contracts, docs, types), search matches, or full module source. |
| `cerulean_examples` | `name?` | Examples README + source list, or one file/directory contents. |
| `cerulean_explain` | `code?` | Meaning/rule/category/fixability/docs of a diagnostic code, or the full catalog. |
| `cerulean_doc` | `path`/`paths`/`source`, `module?` | `cerulean.doc.v1` JSON: symbols, signatures, doc comments, contracts, capabilities. |
| `cerulean_intrinsics` | `target?`, `namespace?`, `query?` | Filtered intrinsic registry entries (`ceru intrinsics --json`). |
| `cerulean_doctor` | — | Toolchain/backend report (`ceru doctor`). |

### Compiler loop

| Tool | Inputs | Returns / behavior |
|---|---|---|
| `cerulean_check` | `source` or `path`/`paths`; `module?`; `max_errors?`; `deny?`; `least_authority?`; `manifest?`; `target?`; `runtime_profile?`; `feature?` | `cerulean.diagnostics.v1` JSON (single path) or `cerulean.mcp.check.v1` wrapper with `reports` (multiple paths). Includes structured fixes, meanings, source lines. |
| `cerulean_format` | `source` or `path`/`paths`; `module?`; `write?` | For `source`: `{ok, changed, module_added, formatted_source}`. For paths: `cerulean.fmt.v1` check JSON by default, or in-place rewrite with `write: true`. |
| `cerulean_run` | `source`/`path`; `module?`; `args?`; `backend?`; `link_c?`; `sandbox?`; `deny?`; `timeout_seconds?` | Builds and executes the program (with program argv), returning `{ok, exit_code, stdout, stderr, timed_out, build_output?}`, or build-phase diagnostics on failure. `backend: "wasm"` uses the compiler's Node.js harness. |
| `cerulean_test` | `source`/`path`; `module?`; `seed?`; `timeout_seconds?`; `deny?`; `least_authority?` | `cerulean.verify.v1` JSON including `tests[]` statuses/seeds. Runner is `ceru test --json`. |
| `cerulean_verify` | `source` or `path`/`paths`; `module?`; `seed?`; `deny?`; `least_authority?`; `manifest?`; `target?`; `runtime_profile?`; `feature?`; `certificate?` | Full `cerulean.verify.v1` report (fmt, parse, names, types, ownership, caps, contracts, tests, policy). Remember formatting is checked; format first. |
| `cerulean_fix` | `source` or `path`/`paths`; `module?`; `apply?` (default false) | `cerulean.mcp.fix.v1`: selected structured fixes from check diagnostics (first semantics-preserving fix per diagnostic), `applied_count`, `skipped_count`; with `apply: true`, returns `fixed_source` for `source` or rewrites files and lists `files_changed`. Dry-run default. |
| `cerulean_context` | `path`/`source`; `symbol?` or `task?`; `budget?`; `module?` | Context packet JSON: signature, contracts, capabilities, callers/callees, tests, hashes. Symbols are `<module>.<function>` (e.g. `overview.withdraw`). |
| `cerulean_capabilities` | `path`/`source`; `deny?`; `manifest?`; `target?`; `runtime_profile?` | Per-public-function capability graph JSON (`ceru caps --json`). |
| `cerulean_audit` | `path`/`source`; `deny?`; `least_authority?`; `manifest?`; `target?`; `runtime_profile?` | Audit inventory JSON: unsafe/foreign/asm/capabilities/policy. |
| `cerulean_impact` | `path`; `since?` (default `HEAD`) | Impact set JSON from git changes: changed modules/files/symbols, callers, affected tests. |

Notes:

- `cerulean_check` on multiple paths loops the compiler's single-path check
  (the CLI accepts one path) and returns a `reports` array; `cerulean_verify`
  passes multiple paths directly to `ceru verify`.
- `cerulean_run` performs `ceru build` and executes the built binary directly
  with Python subprocess capture so stdout/stderr/exit codes and argv are exact.
  Build notices (for example a backend fallback) are returned in `build_output`.
  Default program cwd is the workspace directory. Build failures include
  `check_report` diagnostics when available.
- `cerulean_fix` applies byte-span edits from `cerulean_check` JSON in UTF-8
  byte offsets, choosing one semantics-preserving fix per diagnostic and
  skipping overlapping edits. It does not edit when `apply` is false.
- `cerulean_verify` writes a certificate only when `certificate` is provided
  (resolved relative to the workspace). `cerulean_format` writes files only when
  `write: true`; `cerulean_fix` writes files only when `apply: true`.
- Timeouts: compiler calls default to 60s; program runs default to 30s (max
  240s); tests default to 90s (max 300s). A timed-out program returns
  `timed_out: true`.
- `Proc.run` output capture and host-thread/foreign features require
  `link_c: true` (or `backend: "c"` with host linking); the default C-free
  runtime has no process pipes.
- `cerulean_impact` needs a git worktree and the requested revision.
- `cerulean_context` returns an error for unknown symbols; symbol names are
  `<module>.<function>` (not prefixed with the directory name).

## 4. Resources

Resources expose the same content without a tool call. `resources/list` returns
the documentation topics and static resources; `resources/templates/list`
returns templated URIs for dynamic lookup.

| URI | Content |
|---|---|
| `cerulean://docs` or `cerulean://docs/index` | AI guide index. |
| `cerulean://docs/{topic}` | Guide topic: cheatsheet, quickstart, language, ownership, capabilities, contracts, stdlib, stdlib-api, cookbook, diagnostics, workflow, mcp, prompt. |
| `cerulean://examples` | Examples README and source list. |
| `cerulean://examples/{name}` | One example file or directory (e.g. `hello.ceru`, `gui_studio`). |
| `cerulean://stdlib` | Standard library module index. |
| `cerulean://stdlib/{module}` | Extracted public API for a module (`std.math` or `math`). |
| `cerulean://diagnostics` | Normative diagnostic catalog Markdown. |
| `cerulean://diagnostics/{code}` | Explanation JSON for a code (`E0301`). |
| `cerulean://spec/grammar` | Normative EBNF grammar. |
| `cerulean://spec/{chapter}` | Spec chapters/resources by name: `grammar`, `diagnostics-catalog`, `diagnostics-schema`, `verify-schema`, `agent-interface`, `trust-protocol`, `types`, `ownership`, `errors-contracts`, `capabilities`, `modules-builds`, `foreign-asm`, `self-hosting`, `conformance`. (Not file stems like `05-types`.) |
| `cerulean://spec/` | Index of spec resources. |

MIME types are `text/markdown`, `text/x-cerulean`, `application/json`, or
`text/plain` as appropriate. Unknown resources return a JSON-RPC resource error.

## 5. Prompts

`prompts/list` advertises workflow prompts; `prompts/get` returns ready-to-send
user messages:

| Prompt | Arguments | Purpose |
|---|---|---|
| `write_cerulean` | `task` (required), `path?` | Guides discovery, rules, implementation, checking, formatting, tests, verify. |
| `fix_cerulean` | `path?`, `diagnostics?` | Root-cause repair loop using check/explain/fix/format/verify. |
| `review_cerulean` | `path?`, `source?` | Expert review checklist (ownership, authority, contracts, safety, B0 quirks). |
| `learn_cerulean` | `topic?` | Structured self-study path through docs and compiler practice. |
| `test_cerulean` | `path?` | Guide for unit/property tests and capability fakes. |

Example client flow:

1. `prompts/get` `write_cerulean` with `{"task": "Add a port parser with tests"}`.
2. Model calls `cerulean_guide("cheatsheet")` and `cerulean_stdlib({"module":
   "std.text"})`.
3. Writes code, calls `cerulean_check`, `cerulean_format`, `cerulean_test`,
   `cerulean_verify`, and reports results.

## 6. Recommended loops

### New feature from scratch

1. `cerulean_guide` `cheatsheet` + relevant topic.
2. `cerulean_stdlib`/`cerulean_search` for exact APIs.
3. Write source (or edit files with your client's file tools).
4. `cerulean_check` → `cerulean_explain` for any unknown code →
   `cerulean_fix` dry-run/apply or manual edit → repeat until `ok: true`.
5. `cerulean_format` (or `write: true` on paths).
6. `cerulean_test` (add tests/properties).
7. `cerulean_verify`; report the final JSON summary.

### Repair an existing failing file

1. `cerulean_check` with `path` (and `max_errors: 1` if noisy).
2. `cerulean_explain` for each unfamiliar code.
3. Use `cerulean_fix` with `apply: false` to see structured fixes; with
   `source` + `apply: true` to preview the fixed text before writing it.
4. Apply fixes, format, test, verify.

### Understand or change a symbol safely

1. `cerulean_doc` / `cerulean_context` with
   `symbol: "<module>.<function>"` (or `task` text).
2. Inspect callers/tests/contracts/capabilities from the packet.
3. Edit; run `cerulean_impact` (`since` a git revision) to find affected
   callers/tests; run `cerulean_capabilities`/`cerulean_audit` if authority or
   unsafe boundaries changed; rerun targeted check/tests/verify.

## 7. Limits and safety notes

- The server is a local compiler wrapper: tools run the compiler and, for
  `cerulean_run`, execute the compiled program with the server's environment
  and workspace as cwd. Only run code you intend to execute.
- Capability checks are compile-time; `sandbox: true` applies the compiler's
  static deny list (`fs,net,proc,env,clock,rng,spawn,args,stdin,gpu,foreign,
  unsafe`) but is not an OS sandbox. `link_c` / `backend: "c"` foreign code is
  a native trust boundary.
- Source snippets are compiled as a single module under a temporary directory;
  local imports from other files require projecting them into paths/workspace
  or passing a `path` instead. `module` mismatch is reported as `E0106`.
- Outputs larger than ~240k characters are truncated with a notice; diagnostics
  are capped by `max_errors`.
- The server keeps no persistent state between requests; checkpoints and
  certificates are written by the compiler only when requested.
- `cerulean_format` on `source` returns text including an auto-added
  `module main;` if one was missing (`module_added: true`), so the result is a
  complete compilable module.
- Protocol and tool behavior are tested by `tests/test_mcp_server.py`; docs
  examples are compiled by `tests/test_agent_docs.py`. Regenerate
  `docs/ai/STDLIB_API.md` with `python3 mcp/server.py --print-stdlib-api >
  docs/ai/STDLIB_API.md` after changing the standard library.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Cerulean compiler is not built or not found` | Run `bootstrap/bootstrap.sh` or set `CERULEAN_BIN=/path/to/ceru`. |
| `E0101` / missing `stdlib/src/...` | Start the server from the repository or set `CERULEAN_ROOT`; the server already uses the repo root as compiler cwd. |
| `verify` fails with `fmt.ok: false` | Source is not canonically formatted; call `cerulean_format` (or `write: true` on files) and verify again. |
| `context` unknown symbol | Use `<module>.<function>`, e.g. `overview.withdraw` for `examples/overview.ceru`, or pass `task`. |
| `Proc.run` reports unsupported process pipes | Pass `link_c: true` (host C runtime) to `cerulean_run`/`ceru run --link-c`. |
| `FakeFs.with_file` fails at runtime `R0007` | B0 test harness limitation; use `var fs = FakeFs.new(); fs.write_text(path, text)` in the test. |
| Tool call returns `isError: true` | Usage/environment error (missing path/tool/compiler/timeout). Read the message; compiler diagnostics themselves are `isError: false`. |
| Resource read errors | Check the URI against the resource table/templates; spec resources use the exact names listed above. |
| Docs mention a spec feature not accepted by B0 | Consult [`LANGUAGE.md`](LANGUAGE.md) §10 (B0 differences); the compiler is the immediate target and the spec is normative for future conformance. |
