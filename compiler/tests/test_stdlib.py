from __future__ import annotations

import http.server
import re
import shutil
import subprocess
import threading
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli


SOURCE = '''module stdlib_tour;

import std.math;
import std.text;
import std.core;
import std.collections;
import std.sort;
import std.encoding;
import std.path;
import std.json;
import std.testing;

fn main(_caps: Caps) {
    let joined = text.join(["native", "stdlib"], " ");
    print(f"{joined} {math.sqrt(9.0)} {core.clamp_i64(12, 0, 10)}");
    let parsed = match (text.parse_i64("-42")) {
        Ok(value) => value,
        Err(_) => 0i64,
    };
    print(f"{parsed} {text.trim("  hello  ")} {path.basename("a/b.txt")}");
    var values = collections.fill_i64(4, 2);
    values.set(1, 9);
    sort.sort_i64(inout values);
    print(f"{collections.list_sum(values)} {sort.binary_search_i64([1i64, 2, 3], 2)}");
    var names: List[Text] = List.new();
    names.push("a");
    names.push("b");
    let has_b = collections.list_contains_text(names, "b");
    let index_a = collections.list_index_of_text(names, "a") ?? 99;
    print(f"{has_b} {index_a}");
    print(encoding.hex_encode("hi".bytes()));
    print(encoding.base64_encode("hi".bytes()));
    let document = "{\\"ok\\":true,\\"count\\":3,\\"items\\":[1,2.5,null]}";
    match (json.parse(document)) {
        Ok(value) => print(json.stringify(value)),
        Err(error) => print(error.message),
    }
    testing.assert_eq_i64(2, 2);
}
'''


class StandardLibraryTests(unittest.TestCase):
    def test_stdlib_checks_and_native_runs(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "stdlib_tour.ceru"
            path.write_text(SOURCE)
            check = run_cli("check", str(path))
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)
            exe = Path(td) / "tour"
            build = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            proc = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout,
                "native stdlib 3.0 10\n"
                "-42 hello b.txt\n"
                "15 1\n"
                "true 0\n"
                "6869\n"
                "aGk=\n"
                '{"ok":true,"count":3,"items":[1,2.5,null]}\n',
            )

    def test_stdlib_tree_checks(self):
        proc = run_cli("check", str(ROOT / "stdlib"))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_http_request_model_and_net_module(self):
        source = (
            'module http_probe;\n'
            'import std.http;\n'
            'import std.net;\n'
            'fn main(_caps: Caps) {\n'
            '  let target = http.https_url("example.com", "/status");\n'
            '  let _request = http.get(target);\n'
            '  print(http.request_line("GET", target));\n'
            '  print(http.host_header(target));\n'
            '  print(http.status_line("HTTP/1.1 200 OK\\r\\nContent-Length: 0\\r\\n"));\n'
            '  print(http.header_value("HTTP/1.1 200 OK\\r\\nContent-Type: text/plain\\r\\n", "Content-Type") ?? "missing");\n'
            '  print(net.endpoint("127.0.0.1", 8080));\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "http_probe.ceru"
            path.write_text(source)
            check = run_cli("check", str(path))
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)
            exe = Path(td) / "probe"
            build = run_cli("build", str(path), "--out", str(exe))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            proc = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout,
                "GET /status HTTP/1.1\n"
                "example.com\n"
                "HTTP/1.1 200 OK\n"
                "text/plain\n"
                "127.0.0.1:8080\n",
            )

    def test_native_http_fetch_uses_net_capability(self):
        source = (
            'module http_probe;\n'
            'import std.args;\n'
            'import std.http;\n'
            'import std.text;\n'
            'fn main(caps: Caps) {\n'
            '  let port_text = args.get(caps.args, 0) ?? "18080";\n'
            '  let port_value = match (text.parse_u64(port_text)) {\n'
            '    Ok(value) => value,\n'
            '    Err(_) => 18080u64,\n'
            '  };\n'
            '  let port = match (port_value as? u16) {\n'
            '    Some(value) => value,\n'
            '    None => 18080u16,\n'
            '  };\n'
            '  let target = http.url("http", "127.0.0.1", port, "/hello.txt", "");\n'
            '  match (http.fetch(caps.net, target)) {\n'
            '    Ok(body) => print(text.trim(body)),\n'
            '    Err(error) => print(f"error: {error.message}"),\n'
            '  }\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as td:
            docs = Path(td) / "docs"
            docs.mkdir()
            (docs / "hello.txt").write_text("native http works\n", encoding="utf-8")
            handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(
                *a, directory=str(docs), **kw
            )
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                path = Path(td) / "http_probe.ceru"
                path.write_text(source)
                exe = Path(td) / "http_probe"
                build = run_cli("build", str(path), "--out", str(exe))
                self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
                run = subprocess.run(
                    [str(exe), str(server.server_address[1])],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("native http works", run.stdout)
                self.assertIn("200 OK", run.stdout)
            finally:
                server.shutdown()
                server.server_close()

    def test_stdlib_foreign_boundary_is_bindings_only(self):
        allowed = {
            "math.ceru": {"math"},
            "gui.ceru": {"gtk"},
            "media.ceru": {"vlc"},
        }
        modules = sorted((ROOT / "stdlib/src/std").glob("*.ceru"))
        self.assertGreaterEqual(len(modules), 21)
        for path in modules:
            text = path.read_text(encoding="utf-8")
            foreign = set(re.findall(r'foreign\s+"[^"]+"\s+([A-Za-z0-9_]+)', text))
            self.assertEqual(
                foreign,
                allowed.get(path.name, set()),
                f"unexpected foreign application code in {path.name}",
            )

    def test_std_gui_builds_when_gtk4_is_installed(self):
        if not shutil.which("pkg-config"):
            self.skipTest("pkg-config is required")
        if subprocess.run(["pkg-config", "--exists", "gtk4"]).returncode != 0:
            self.skipTest("GTK4 development files are required")
        source = Path(ROOT) / "stdlib/src/std/gui.ceru"
        proc = run_cli("check", str(source))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
