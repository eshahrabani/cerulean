# Cerulean MCP server

`server.py` is a zero-dependency Model Context Protocol (stdio, JSON-RPC 2.0)
server that gives AI agents:

- the documentation under [`docs/ai/`](../docs/ai/README.md) as guide tools and
  `cerulean://docs/...` resources;
- exact public standard-library APIs extracted from `stdlib/src/std/`;
- illustrative examples, diagnostic catalog/explain, and spec/grammar resources;
- compiler tools: `cerulean_check`, `cerulean_format`, `cerulean_run`,
  `cerulean_test`, `cerulean_verify`, `cerulean_fix`, `cerulean_context`,
  `cerulean_capabilities`, `cerulean_impact`, `cerulean_audit`, `cerulean_doc`,
  `cerulean_intrinsics`, `cerulean_doctor`, and workflow prompts.

## Run

```bash
# From the Cerulean repository (compiler must be built: bootstrap/bootstrap.sh)
python3 mcp/server.py

# Regenerate the checked-in stdlib API reference
python3 mcp/server.py --print-stdlib-api > docs/ai/STDLIB_API.md

# Version / options
python3 mcp/server.py --version
python3 mcp/server.py --workspace /path/to/project --debug
```

Configure your MCP client with a stdio server entry:

```json
{
  "mcpServers": {
    "cerulean": {
      "command": "python3",
      "args": ["/absolute/path/to/cerulean/mcp/server.py"],
      "env": {
        "CERULEAN_ROOT": "/absolute/path/to/cerulean",
        "CERULEAN_WORKSPACE": "/absolute/path/to/your/project"
      }
    }
  }
}
```

`CERULEAN_ROOT` is optional (auto-detected from `server.py`'s parent
repository); `CERULEAN_WORKSPACE` sets the base for relative `path`/`paths`
arguments (defaults to the server process cwd). Set `CERULEAN_BIN` only if the
compiler is elsewhere; the default looks for `<root>/ceru` and
`<root>/build/selfhost/ceru-self`.

## Documentation

- Full client setup, tool/resource/prompt reference, recommended loops,
  limits, and troubleshooting: [`docs/ai/MCP.md`](../docs/ai/MCP.md)
- Agent onboarding and reading order: [`docs/ai/README.md`](../docs/ai/README.md)
- One-page language sheet: [`docs/ai/CHEATSHEET.md`](../docs/ai/CHEATSHEET.md)
- Tests: `python3 -m unittest tests.test_mcp_server tests.test_agent_docs -v`

The server requires Python 3.10+ and the built self-hosted compiler; it has no
third-party dependencies and never writes non-protocol data to stdout.
