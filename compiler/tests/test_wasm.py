from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli

NODE = shutil.which("node")
ARITH = '''module wasm_arith;

fn add(a: i64, b: i64) -> i64 {
    return a + b;
}

fn main(_caps: Caps) {
    var total: i64 = 0;
    var i: i64 = 0;
    while (i < 5) {
        total += add(i, 2);
        i += 1;
    }
    print(total);
}
'''


def harness(wasm: Path, *, call: str = "instance.exports.main();") -> str:
    return f'''const fs = require('fs');
const bytes = fs.readFileSync({json.dumps(str(wasm))});
let instance;
const imports = {{ env: {{
  ceru_print: (p, l) => {{ const m = new Uint8Array(instance.exports.memory.buffer); process.stdout.write(Buffer.from(m.slice(p, p + l)).toString() + '\\n'); }},
  ceru_print_i64: (v) => {{ process.stdout.write(String(v) + '\\n'); }},
  ceru_print_f64: (v) => {{ process.stdout.write(String(v) + '\\n'); }},
}} }};
instance = new WebAssembly.Instance(new WebAssembly.Module(bytes), imports);
{call};
'''


@unittest.skipUnless(NODE, "Node.js is required for WASM runtime tests")
class WasmBackendTests(unittest.TestCase):
    def test_hello_build_run_and_repro(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "hello.wasm"
            build = run_cli("build", str(ROOT / "examples/hello.ceru"), "--backend", "wasm", "--out", str(out))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            self.assertEqual(out.read_bytes()[:4], b"\x00asm")
            manifest = json.loads(Path(str(out) + ".manifest.json").read_text())
            self.assertEqual(manifest["backend"], "wasm")
            self.assertIn("main", manifest["exports"])
            run = subprocess.run([NODE, "-e", harness(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "hello, cerulean\n")
            repro = run_cli("build", str(ROOT / "examples/hello.ceru"), "--emit", "wasm", "--out", str(out), "--repro")
            self.assertEqual(repro.returncode, 0, repro.stderr + repro.stdout)
            self.assertIn("reproducible", repro.stdout)

    def test_exports_and_control_flow(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "wasm_arith.ceru"
            source.write_text(ARITH)
            out = Path(td) / "arith.wasm"
            build = run_cli("build", str(source), "--backend", "wasm", "--out", str(out))
            self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
            manifest = json.loads(Path(str(out) + ".manifest.json").read_text())
            self.assertEqual(manifest["exports"], ["add", "main"])
            run = subprocess.run(
                [NODE, "-e", harness(out, call="console.log('add=' + instance.exports.add(2n, 3n)); instance.exports.main();")],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "add=5\n20\n")

    def test_run_command_executes_wasm(self):
        proc = run_cli("run", str(ROOT / "examples/hello.ceru"), "--backend", "wasm")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "hello, cerulean\n")


if __name__ == "__main__":
    unittest.main()
