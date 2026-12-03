from __future__ import annotations

import shutil
import subprocess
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
                "6869\n"
                "aGk=\n"
                '{"ok":true,"count":3,"items":[1,2.5,null]}\n',
            )

    def test_stdlib_tree_checks(self):
        proc = run_cli("check", str(ROOT / "stdlib"))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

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
