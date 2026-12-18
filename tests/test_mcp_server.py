#!/usr/bin/env python3
"""Protocol and tool integration tests for the Cerulean MCP server."""

from __future__ import annotations

import json
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp" / "server.py"
SELF = ROOT / "build" / "selfhost" / "ceru-self"


class MCPClient:
    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._id = 0

    def send_raw(self, line: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 90.0) -> dict[str, Any]:
        self._id += 1
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            message["params"] = params
        self.send_raw(json.dumps(message))
        return self.read_response(timeout)

    def read_response(self, timeout: float = 90.0) -> dict[str, Any]:
        assert self.proc.stdout is not None
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            self.close()
            raise AssertionError("MCP server response timed out")
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise AssertionError(f"MCP server closed stdout; stderr:\n{stderr}")
        return json.loads(line)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.send_raw(json.dumps(message))

    def tool(self, name: str, arguments: dict[str, Any] | None = None, timeout: float = 90.0) -> dict[str, Any]:
        response = self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        if "result" not in response:
            raise AssertionError(f"tool {name} returned protocol error: {response}")
        return response["result"]

    def close(self) -> None:
        if self.proc.poll() is None:
            if self.proc.stdin:
                self.proc.stdin.close()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)


def result_json(result: dict[str, Any]) -> Any:
    if "structuredContent" in result:
        return result["structuredContent"]
    text = result["content"][0]["text"]
    return json.loads(text)


def result_text(result: dict[str, Any]) -> str:
    return "\n".join(item.get("text", "") for item in result.get("content", []))


@unittest.skipUnless(SELF.is_file() or (ROOT / "ceru").is_file(), "self-hosted compiler is not built")
class MCPServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = MCPClient()
        init = cls.client.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "cerulean-tests", "version": "0"},
            },
        )
        cls.init_result = init["result"]
        cls.client.notify("notifications/initialized")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.close()

    def test_initialize(self) -> None:
        result = self.init_result
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertEqual(result["serverInfo"]["name"], "cerulean")
        self.assertIn("tools", result["capabilities"])
        self.assertIn("resources", result["capabilities"])
        self.assertIn("prompts", result["capabilities"])
        self.assertIn("cheatsheet", result["instructions"])
        ping = self.client.request("ping")
        self.assertEqual(ping["result"], {})

    def test_tools_list(self) -> None:
        response = self.client.request("tools/list")
        tools = response["result"]["tools"]
        names = {tool["name"] for tool in tools}
        expected = {
            "cerulean_guide",
            "cerulean_search",
            "cerulean_stdlib",
            "cerulean_examples",
            "cerulean_check",
            "cerulean_format",
            "cerulean_run",
            "cerulean_test",
            "cerulean_verify",
            "cerulean_fix",
            "cerulean_explain",
            "cerulean_context",
            "cerulean_capabilities",
            "cerulean_impact",
            "cerulean_audit",
            "cerulean_doc",
            "cerulean_intrinsics",
            "cerulean_doctor",
        }
        self.assertEqual(names, expected)
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object", tool["name"])
            self.assertTrue(tool.get("description"), tool["name"])

    def test_resources_and_templates(self) -> None:
        resources = self.client.request("resources/list")["result"]["resources"]
        uris = {item["uri"] for item in resources}
        self.assertIn("cerulean://docs", uris)
        self.assertIn("cerulean://docs/cheatsheet", uris)
        self.assertIn("cerulean://stdlib", uris)
        self.assertIn("cerulean://spec/grammar", uris)
        templates = self.client.request("resources/templates/list")["result"]["resourceTemplates"]
        template_uris = {item["uriTemplate"] for item in templates}
        self.assertIn("cerulean://docs/{topic}", template_uris)
        self.assertIn("cerulean://stdlib/{module}", template_uris)
        self.assertIn("cerulean://diagnostics/{code}", template_uris)
        self.assertIn("cerulean://examples/{name}", template_uris)

        cheatsheet = self.client.request("resources/read", {"uri": "cerulean://docs/cheatsheet"})
        self.assertIn("Cerulean cheat sheet", cheatsheet["result"]["contents"][0]["text"])
        stdlib = self.client.request("resources/read", {"uri": "cerulean://stdlib/std.math"})
        self.assertIn("pub fn sqrt", stdlib["result"]["contents"][0]["text"])
        example = self.client.request("resources/read", {"uri": "cerulean://examples/hello.ceru"})
        self.assertIn("module hello;", example["result"]["contents"][0]["text"])
        explain = self.client.request("resources/read", {"uri": "cerulean://diagnostics/E0301"})
        self.assertIn("Use after move", explain["result"]["contents"][0]["text"])
        grammar = self.client.request("resources/read", {"uri": "cerulean://spec/grammar"})
        self.assertIn("program", grammar["result"]["contents"][0]["text"])
        missing = self.client.request("resources/read", {"uri": "cerulean://stdlib/not_a_module"})
        self.assertIn("error", missing)
        for resource in resources:
            if resource["uri"].startswith("cerulean://docs"):
                with self.subTest(uri=resource["uri"]):
                    read = self.client.request("resources/read", {"uri": resource["uri"]})
                    self.assertIn("result", read)
                    self.assertTrue(read["result"]["contents"][0]["text"].strip())

    def test_prompts(self) -> None:
        prompts = self.client.request("prompts/list")["result"]["prompts"]
        names = {prompt["name"] for prompt in prompts}
        self.assertEqual(
            names,
            {"write_cerulean", "fix_cerulean", "review_cerulean", "learn_cerulean", "test_cerulean"},
        )
        response = self.client.request(
            "prompts/get",
            {"name": "write_cerulean", "arguments": {"task": "Write a port parser"}},
        )
        text = response["result"]["messages"][0]["content"]["text"]
        self.assertIn("Write a port parser", text)
        self.assertIn("cerulean_check", text)
        missing = self.client.request(
            "prompts/get", {"name": "write_cerulean", "arguments": {}}
        )
        self.assertEqual(missing["error"]["code"], -32602)

    def test_documentation_tools(self) -> None:
        guide = self.client.tool("cerulean_guide", {"topic": "cheatsheet"})
        self.assertFalse(guide["isError"])
        self.assertIn("Cerulean cheat sheet", result_text(guide))
        index = self.client.tool("cerulean_guide", {})
        self.assertIn("CHEATSHEET.md", result_text(index))

        search = self.client.tool("cerulean_search", {"query": "E0301", "scope": "diagnostics"})
        self.assertFalse(search["isError"])
        payload = result_json(search)
        self.assertTrue(payload["matches"], payload)
        self.assertEqual(payload["scope"], "diagnostics")

        stdlib = self.client.tool("cerulean_stdlib", {"module": "std.math"})
        self.assertIn("pub fn sqrt", result_text(stdlib))
        stdlib_query = self.client.tool("cerulean_stdlib", {"query": "hex_encode"})
        self.assertIn("std.encoding", result_text(stdlib_query))
        stdlib_index = self.client.tool("cerulean_stdlib", {})
        self.assertIn("std.json", result_text(stdlib_index))

        example = self.client.tool("cerulean_examples", {"name": "hello.ceru"})
        self.assertIn("module hello;", result_text(example))
        examples_index = self.client.tool("cerulean_examples", {})
        self.assertIn("hello.ceru", result_text(examples_index))

    def test_check_format_fix_and_explain(self) -> None:
        valid = self.client.tool(
            "cerulean_check",
            {"source": 'fn main(_caps: Caps) {\n    print("hi");\n}\n'},
        )
        self.assertFalse(valid["isError"])
        valid_report = result_json(valid)
        self.assertTrue(valid_report["ok"])
        self.assertEqual(valid_report["diagnostics"], [])

        invalid_source = (
            'fn main(_caps: Caps) {\n'
            "    let unused = 1;\n"
            '    print("hi");\n'
            "}\n"
        )
        invalid = self.client.tool("cerulean_check", {"source": invalid_source})
        self.assertFalse(invalid["isError"])
        report = result_json(invalid)
        self.assertFalse(report["ok"])
        diag = report["diagnostics"][0]
        self.assertEqual(diag["code"], "E0112")
        self.assertEqual(diag["meaning"], "Unused local or parameter")
        self.assertEqual(diag["source_line"], "let unused = 1;")
        self.assertIn("fixes", diag)

        fixed = self.client.tool("cerulean_fix", {"source": invalid_source, "apply": True})
        self.assertFalse(fixed["isError"])
        fix_payload = result_json(fixed)
        self.assertTrue(fix_payload["applied"])
        self.assertIn("let _unused = 1;", fix_payload["fixed_source"])

        dry = self.client.tool("cerulean_fix", {"source": invalid_source})
        dry_payload = result_json(dry)
        self.assertFalse(dry_payload["applied"])
        self.assertTrue(dry_payload["fixes"])

        formatted = self.client.tool(
            "cerulean_format",
            {"source": 'fn main(_caps: Caps) { print("hi"); }'},
        )
        format_payload = result_json(formatted)
        self.assertTrue(format_payload["ok"])
        self.assertTrue(format_payload["module_added"])
        self.assertIn("module main;", format_payload["formatted_source"])
        self.assertIn("    print", format_payload["formatted_source"])

        explain = self.client.tool("cerulean_explain", {"code": "E0301"})
        explain_payload = result_json(explain)
        self.assertEqual(explain_payload["meaning"], "Use after move")
        self.assertEqual(explain_payload["category"], "ownership.move")

    def test_run_and_test_tools(self) -> None:
        run = self.client.tool(
            "cerulean_run",
            {
                "source": (
                    "fn main(caps: Caps) {\n"
                    "    let values = caps.args.values();\n"
                    '    print(f"{values.len()}");\n'
                    "}\n"
                ),
                "args": ["one", "two"],
            },
        )
        self.assertFalse(run["isError"])
        run_payload = result_json(run)
        self.assertTrue(run_payload["ok"], run_payload)
        self.assertEqual(run_payload["stdout"], "2\n")
        self.assertEqual(run_payload["exit_code"], 0)

        failing_run = self.client.tool(
            "cerulean_run",
            {
                "source": (
                    "fn main(_caps: Caps) {\n"
                    '    panic("boom");\n'
                    "}\n"
                )
            },
        )
        self.assertFalse(failing_run["isError"])
        fail_payload = result_json(failing_run)
        self.assertFalse(fail_payload["ok"])
        self.assertNotEqual(fail_payload["exit_code"], 0)

        test_source = (
            "fn add(a: i64, b: i64) -> i64 {\n"
            "    return a + b;\n"
            "}\n\n"
            'test "add works" {\n'
            "    assert(add(2i64, 2i64) == 4i64);\n"
            "}\n\n"
            "fn main(_caps: Caps) {}\n"
        )
        tested = self.client.tool("cerulean_test", {"source": test_source})
        self.assertFalse(tested["isError"])
        test_report = result_json(tested)
        self.assertTrue(test_report["ok"], test_report)
        self.assertEqual(test_report["tests"][0]["status"], "passed")

        failing_test = test_source.replace("add(2i64, 2i64) == 4i64", "add(2i64, 2i64) == 5i64")
        failed = self.client.tool("cerulean_test", {"source": failing_test})
        failed_report = result_json(failed)
        self.assertFalse(failed_report["ok"])
        self.assertEqual(failed_report["tests"][0]["status"], "failed")

    def test_verify_formatted_source(self) -> None:
        canonical = (
            "module main;\n\n"
            "fn main(_caps: Caps) {\n"
            '    print("hi");\n'
            "}\n"
        )
        verified = self.client.tool("cerulean_verify", {"source": canonical})
        self.assertFalse(verified["isError"])
        report = result_json(verified)
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["checks"]["fmt"]["ok"])
        unformatted = self.client.tool(
            "cerulean_verify", {"source": 'module main;\nfn main() { print("hi"); }\n'}
        )
        unformatted_report = result_json(unformatted)
        self.assertFalse(unformatted_report["ok"])
        self.assertFalse(unformatted_report["checks"]["fmt"]["ok"])

    def test_context_capabilities_audit_doc_intrinsics_doctor(self) -> None:
        context = self.client.tool(
            "cerulean_context",
            {"path": "examples/overview.ceru", "symbol": "overview.withdraw"},
        )
        self.assertFalse(context["isError"])
        context_payload = result_json(context)
        self.assertEqual(context_payload["symbol"], "overview.withdraw")
        self.assertIn("withdraw", context_payload["signature"])

        unknown_context = self.client.tool(
            "cerulean_context",
            {"path": "examples/overview.ceru", "symbol": "examples.overview.withdraw"},
        )
        self.assertTrue(unknown_context["isError"])
        self.assertIn("module", result_text(unknown_context))

        caps = self.client.tool("cerulean_capabilities", {"path": "examples/capabilities.ceru"})
        self.assertFalse(caps["isError"])
        caps_payload = result_json(caps)
        self.assertTrue(caps_payload)
        self.assertTrue(any("capabilities" in row for row in caps_payload))

        audit = self.client.tool("cerulean_audit", {"path": "examples/capabilities.ceru"})
        self.assertFalse(audit["isError"])
        audit_payload = result_json(audit)
        for key in ("unsafe", "foreign", "asm", "capabilities", "policy"):
            self.assertIn(key, audit_payload)

        doc = self.client.tool("cerulean_doc", {"path": "examples/overview.ceru"})
        self.assertFalse(doc["isError"])
        doc_payload = result_json(doc)
        self.assertEqual(doc_payload["schema"], "cerulean.doc.v1")
        self.assertTrue(any(item["symbol"] == "overview.withdraw" for item in doc_payload["items"]))

        intrinsics = self.client.tool("cerulean_intrinsics", {"query": "load_u8"})
        self.assertFalse(intrinsics["isError"])
        intrinsic_payload = result_json(intrinsics)
        self.assertTrue(intrinsic_payload)
        self.assertTrue(any("load_u8" in item["name"] for item in intrinsic_payload))

        doctor = self.client.tool("cerulean_doctor")
        self.assertFalse(doctor["isError"])
        doctor_payload = result_json(doctor)
        self.assertIn("toolchain", doctor_payload["stdout"])

    def test_path_based_tools_and_sandbox(self) -> None:
        with tempfile.TemporaryDirectory(prefix="mcp-path-test-", dir=str(ROOT / "build")) as temp:
            base = Path(temp) / "src"
            base.mkdir(parents=True, exist_ok=True)
            first = base / "alpha.ceru"
            second = base / "beta.ceru"
            first.write_text(
                'module alpha;\n\nfn main(_caps: Caps) {\n    print("alpha");\n}\n',
                encoding="utf-8",
            )
            second.write_text(
                'module beta;\nfn main(_caps: Caps) { print("beta"); }\n',
                encoding="utf-8",
            )
            batch = self.client.tool(
                "cerulean_check", {"paths": [str(first), str(second)]}
            )
            self.assertFalse(batch["isError"])
            batch_payload = result_json(batch)
            self.assertEqual(batch_payload["schema"], "cerulean.mcp.check.v1")
            self.assertTrue(batch_payload["ok"])
            self.assertEqual(len(batch_payload["reports"]), 2)

            verify = self.client.tool(
                "cerulean_verify", {"paths": [str(first), str(second)]}
            )
            self.assertFalse(verify["isError"])
            verify_payload = result_json(verify)
            self.assertFalse(verify_payload["ok"])
            self.assertFalse(verify_payload["checks"]["fmt"]["ok"])

            formatted = self.client.tool(
                "cerulean_format", {"paths": [str(second)], "write": True}
            )
            self.assertFalse(formatted["isError"])
            self.assertTrue(result_json(formatted)["ok"])
            verified = self.client.tool(
                "cerulean_verify", {"paths": [str(first), str(second)]}
            )
            self.assertTrue(result_json(verified)["ok"], result_json(verified))

            fix_file = base / "unused_local.ceru"
            fix_file.write_text(
                "module unused_local;\n\nfn main(_caps: Caps) {\n"
                "    let z = 1;\n    print(\"hi\");\n}\n",
                encoding="utf-8",
            )
            fixed = self.client.tool(
                "cerulean_fix", {"path": str(fix_file), "apply": True}
            )
            self.assertFalse(fixed["isError"])
            fixed_payload = result_json(fixed)
            self.assertTrue(fixed_payload["applied"], fixed_payload)
            self.assertIn("let _z = 1;", fix_file.read_text(encoding="utf-8"))

            docs = self.client.tool(
                "cerulean_doc",
                {"paths": ["examples/hello.ceru", "examples/overview.ceru"]},
            )
            self.assertFalse(docs["isError"])
            doc_payload = result_json(docs)
            self.assertEqual(doc_payload["schema"], "cerulean.doc.v1")
            self.assertTrue(any(item["symbol"] == "overview.withdraw" for item in doc_payload["items"]))

            sandbox = self.client.tool(
                "cerulean_run",
                {
                    "source": (
                        "fn main(caps: Caps) {\n"
                        '    print(caps.env.get("HOME") ?? "none");\n'
                        "}\n"
                    ),
                    "sandbox": True,
                },
            )
            self.assertFalse(sandbox["isError"])
            sandbox_payload = result_json(sandbox)
            self.assertFalse(sandbox_payload["ok"])
            self.assertEqual(sandbox_payload["phase"], "build")
            self.assertEqual(sandbox_payload["diagnostics"][0]["code"], "E0502")

    def test_protocol_and_tool_errors(self) -> None:
        unknown_tool = self.client.tool("cerulean_nope")
        self.assertTrue(unknown_tool["isError"])
        self.assertIn("unknown tool", result_text(unknown_tool))

        unknown_method = self.client.request("no/such/method")
        self.assertEqual(unknown_method["error"]["code"], -32601)

        missing_path = self.client.tool("cerulean_check", {"path": "does/not/exist.ceru"})
        self.assertTrue(missing_path["isError"])
        self.assertIn("does not exist", result_text(missing_path))

        self.client.send_raw("{not valid json")
        parse_error = self.client.read_response()
        self.assertEqual(parse_error["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
