#!/usr/bin/env python3
"""Regression coverage for the self-hosting hardening fixes."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = ROOT / "build" / "selfhost" / "ceru-self"


def run(cmd: list[str], *, cwd: Path | None = None, input_text: str | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        input=input_text,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )


@unittest.skipUnless(SELF.is_file(), "self-hosted compiler is not built; run bootstrap/bootstrap.sh")
class HardeningTests(unittest.TestCase):
    def check_source(self, name: str, source: str, expect: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{name}.ceru"
            path.write_text(source, encoding="utf-8")
            proc = run([str(SELF), "check", str(path)])
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(expect, proc.stdout + proc.stderr)

    def build_run(self, source: str, *args: str, input_text: str | None = None, cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "prog.ceru"
            binary = Path(tmp) / "prog"
            source_path.write_text(source, encoding="utf-8")
            built = run([str(SELF), "build", str(source_path), "--out", str(binary)])
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            return run([str(binary), *args], cwd=cwd, input_text=input_text, env=env)

    def test_checker_regressions(self) -> None:
        cases = [
            ("cap_forge", "module cap_forge;\nfn f() { let fs = Fs { __root: \"\" }; }\n", "E0507"),
            ("cap_alias", "module cap_alias;\ntype MyFs = Fs;\n", "E0507"),
            ("short_type", "module short_type;\nstruct Port { n: i64 }\nfn f() -> i64 { let p: Port = 42; return 0; }\n", "E0201"),
            ("generic_const", "module generic_const;\nfn bad[T](x: T) -> T { return 42; }\n", "E0201"),
            ("unknown_box", "module unknown_box;\nfn f(v: unknown) { if (v is List) { let xs: List[Text] = v; } }\n", "E0201"),
            ("shared_move", "module shared_move;\nfn inner(take xs: List[i64]) { let _n = xs.len(); }\nfn outer(xs: List[i64]) { inner(take xs); }\n", "E0303"),
            ("loop_move", "module loop_move;\nfn consume(take s: Text) { let _n = s.len(); }\nfn f(c: bool) { let x: Text = \"a\"; while (c) { consume(take x); } }\n", "E0301"),
            ("never_val", "module never_val;\nfn f() -> i64 { return Never; }\n", "E0215"),
            ("match_borrow", "module match_borrow;\nenum E { A(Text), B }\nfn consume(take s: Text) { let _n = s.len(); }\nfn f(e: E) { match (e) { E.A(t) => consume(take t), E.B => {} } }\n", "E0309"),
            ("nested_exh", "module nested_exh;\nenum Outer { Pair { a: Option[i64], b: i64 }, Other }\nfn f(o: Outer) -> i64 { match (o) { Outer.Pair { a: Some(x), b: _ } => x, Outer.Other => 0, } }\n", "E0204"),
            ("neg_unsigned", "module neg_unsigned;\nfn f() { let x: u8 = -1; }\n", "E0217"),
            ("contract_method", "module contract_method;\nfn f(fs: Fs) -> bool ensures fs.read_text(\"x\").is_ok() { return true; }\n", "E0403"),
            ("no_panic_method", "module no_panic_method;\nstruct S { x: i64 }\nimpl S { @no_panic fn f(self) -> i64 { return 1 / 0; } }\n", "E0407"),
            ("indirect_panic", "module indirect_panic;\nfn bad() -> i64 { return 1 / 0; }\n@no_panic\nfn f() -> i64 { let g = bad; return g(); }\n", "E0407"),
            ("closure_try", "module closure_try;\nfn f() -> i32 { let g = || { let r: Result[i32, Text] = Ok(1); return try r; }; return g(); }\n", "E0201"),
            ("unit_tail", "module unit_tail;\nfn f() { 42 }\n", "E0201"),
            ("lossy_cast", "module lossy_cast;\nfn f(x: i64) { let y = x as? f64; }\n", "E0206"),
            ("raw_safe", "module raw_safe;\nimport std.raw;\nfn f() -> i64 { return raw.load_u8(0usize); }\n", "E0601"),
            ("platform_safe", "module platform_safe;\nimport std.platform;\nfn f() -> i64 { return platform.load_host_u8(0i64); }\n", "E0601"),
            ("unsafe_method", "module unsafe_method;\nstruct S { x: i64 }\nimpl S { unsafe fn danger(self) {} }\nfn f(s: S) { s.danger(); }\n", "E0601"),
            ("drop_orphan", "module drop_orphan;\nimpl Drop for i32 { fn drop(inout self) {} }\n", "E0109"),
            ("enum_field", "module enum_field;\nenum Shape { Circle { r: i64 }, Rect { w: i64 } }\nfn f(s: Shape) -> i64 { return s.r; }\n", "E0203"),
            ("empty_match", "module empty_match;\nfn f(x: i64) -> i64 { return match (x) {}; }\n", "E0204"),
            ("pattern_fit", "module pattern_fit;\nfn f(x: u8) -> i64 { return match (x) { 300 => 1, _ => 0 }; }\n", "E0217"),
            ("duplicate_method", "module duplicate_method;\nstruct S { x: i64 }\nimpl S { fn f(self) -> i64 { return self.x; } fn f(self) -> i64 { return 1; } }\n", "E0110"),
            ("cfg_test", "module cfg_test;\n@cfg(test = \"true\")\nfn only_test() {}\nfn f() { only_test(); }\n", "E0102"),
        ]
        for name, source, expected in cases:
            with self.subTest(name=name):
                self.check_source(name, source, expected)

    def test_env_scope_attenuation(self) -> None:
        source = """module prog;
import std.env;
fn main(caps: Caps) {
    let outer = env.scoped(caps.env, ["APP_"]);
    let inner = env.scoped(outer, ["APP_SAFE"]);
    print(env.get(inner, "APP_SAFE") ?? "missing");
    print(env.get(inner, "APP_OTHER") ?? "denied");
    let crossed = env.scoped(outer, ["APP_OTHER"]);
    print(env.get(crossed, "APP_SAFE") ?? "denied");
}
"""
        env = dict(os.environ)
        env["APP_SAFE"] = "yes"
        env["APP_OTHER"] = "no"
        proc = self.build_run(source, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "yes\ndenied\ndenied\n")

    def test_filesystem_symlink_and_traversal_confinement(self) -> None:
        source = """module prog;
fn main(caps: Caps) {
    match (caps.fs.scope("../outside")) {
        Ok(_) => print("scope-leak"),
        Err(_) => print("scope-denied"),
    }
    match (caps.fs.scope("root")) {
        Ok(area) => match (area.read_text("link.txt")) {
            Ok(_) => print("link-leak"),
            Err(_) => print("link-denied"),
        },
        Err(_) => print("root-error"),
    }
     match (caps.fs.read_text("invalid.bin")) {
        Ok(_) => print("utf8-leak"),
        Err(_) => print("utf8-denied"),
    }
    match (caps.fs.read_bytes("invalid.bin")) {
        Ok(data) => print(f"bytes:{data.len()}"),
        Err(_) => print("bytes-denied"),
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "root").mkdir()
            (root / "outside.txt").write_text("secret", encoding="utf-8")
            (root / "root" / "link.txt").symlink_to("../outside.txt")
            (root / "invalid.bin").write_bytes(b"\xff\xfe\x00bad")
            proc = self.build_run(source, cwd=root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "scope-denied\nlink-denied\nutf8-denied\nbytes:6\n")

    def test_stdin_long_line_is_bounded(self) -> None:
        source = """module prog;
import std.io;
fn main(caps: Caps) {
    match (io.read_line(caps.stdin)) {
        Ok(line) => print(f"len:{line.len()}"),
        Err(_) => print("denied"),
    }
}
"""
        proc = self.build_run(source, input_text=("a" * 70000) + "\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "denied\n")

    def test_json_surrogate_and_control_roundtrip(self) -> None:
        source = r'''module prog;
import std.json;
fn main(_caps: Caps) {
    match (json.parse("\"\\uD83D\\uDE00\"")) {
        Ok(v) => print(json.stringify(v)),
        Err(_) => print("parse-error"),
    }
    match (json.parse("\"a\\b\"")) {
        Ok(v) => print(json.stringify(v)),
        Err(_) => print("parse-error"),
    }
    match (json.parse("1e400")) {
        Ok(_) => print("range-leak"),
        Err(_) => print("range-denied"),
    }
}
'''
        proc = self.build_run(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, '"😀"\n"a\\u0008"\nrange-denied\n')

    def test_manifest_hardening_and_atomic_add(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            victim = root / "victim"
            victim.write_text("keep", encoding="utf-8")
            evil = root / "evil"
            (evil / "src").mkdir(parents=True)
            (evil / "src" / "main.ceru").write_text("module main;\nfn main() {}\n", encoding="utf-8")
            (evil / "cerulean.toml").write_text(
                f'[package]\nname = "evil"\nversion = "0.1.0"\n\n[dependencies]\n"{victim}" = {{ path = ".", version = "0.1.0", hash = "sha256:abc" }}\n',
                encoding="utf-8",
            )
            proc = run([str(SELF), "vendor", str(evil)])
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep")
            self.assertFalse((evil / "vendor").exists())

            bad = root / "bad"
            (bad / "src").mkdir(parents=True)
            (bad / "src" / "main.ceru").write_text("module main;\nfn main() {}\n", encoding="utf-8")
            (bad / "cerulean.toml").write_text(
                '[package]\nname = "bad"\nversion = "0.1.0"\n[policy]\ndeny = "net"\n',
                encoding="utf-8",
            )
            proc = run([str(SELF), "lock", str(bad)])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("invalid manifest", proc.stdout + proc.stderr)

            proj = root / "proj"
            (proj / "src").mkdir(parents=True)
            (proj / "src" / "main.ceru").write_text("module main;\nfn main() {}\n", encoding="utf-8")
            manifest = '[package]\nname = "proj"\nversion = "0.1.0"\n'
            (proj / "cerulean.toml").write_text(manifest, encoding="utf-8")
            proc = run([str(SELF), "add", "missing", str(proj), "--dependency-path", "../missing", "--version", "0.1.0", "--hash", "sha256:" + "0" * 64])
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual((proj / "cerulean.toml").read_text(encoding="utf-8"), manifest)

            valid = root / "valid"
            (valid / "src").mkdir(parents=True)
            (valid / "src" / "main.ceru").write_text("module main;\nfn main() {}\n", encoding="utf-8")
            (valid / "cerulean.toml").write_text('[package]\nname = "valid"\nversion = "0.1.0"\n', encoding="utf-8")
            (valid / "cerulean.lock").write_text("version = 1\n\n[[package]]\nname = \"valid\"\n", encoding="utf-8")
            proc = run([str(SELF), "build", str(valid / "src" / "main.ceru"), "--out", str(valid / "main")])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("invalid lockfile", proc.stdout + proc.stderr)

    def test_stdlib_regressions(self) -> None:
        source = r'''module prog;
import std.math;
import std.text;
import std.path;
import std.time;
import std.encoding;
fn main() {
    match (text.parse_i64("-9223372036854775808")) {
        Ok(v) => { if (v != -9223372036854775807 - 1) { print("FAIL min"); } },
        Err(_) => print("FAIL min parse"),
    }
    match (text.parse_i64("9223372036854775808")) {
        Ok(_) => print("FAIL i64 overflow"),
        Err(_) => {},
    }
    match (text.parse_u64("18446744073709551616")) {
        Ok(_) => print("FAIL u64 overflow"),
        Err(_) => {},
    }
    match (text.parse_u64("18446744073709551615")) {
        Ok(v) => { if (v != 18446744073709551615u64) { print("FAIL u64 max"); } },
        Err(_) => print("FAIL u64 max parse"),
    }
    if (text.pad_left("x", 5, "ab") != "ababx") { print("FAIL pad_left"); }
    if (text.pad_right("x", 5, "ab") != "xabab") { print("FAIL pad_right"); }
    if (text.suffix_from("héllo", 1) != "éllo") { print("FAIL suffix"); }
    if (text.join_list(text.words("  a\tb\n c "), "|") != "a|b|c") { print("FAIL words"); }
    if (path.basename("/a/b/") != "b") { print("FAIL basename"); }
    if (path.extension(".profile") != "" || path.stem(".profile") != ".profile") { print("FAIL dotfile"); }
    if (path.extension("a.tar.gz") != "gz" || path.stem("a.tar.gz") != "a.tar") { print("FAIL ext"); }
    let sat = time.seconds(1844674407371000000u64);
    if (sat.nanos != 18446744073709551615u64) { print("FAIL time"); }
    match (encoding.base64_decode("aGVsbG8=")) {
        Ok(decoded) => {
            if (decoded.len() != 5 || (decoded.get(0) ?? 0) != 104u8) { print("FAIL b64"); }
        },
        Err(_) => print("FAIL b64 decode"),
    }
    if (math.abs_i64(-9223372036854775807 - 1) != 9223372036854775807) { print("FAIL abs"); }
    if (math.hypot(0.0 / 0.0, 1.0 / 0.0) < 1.0e308) { print("FAIL hypot"); }
    if (math.atan2(0.0, -0.0) < 3.14) { print("FAIL atan2 +"); }
    if (math.atan2(-0.0, -0.0) > -3.14) { print("FAIL atan2 -"); }
    let q = math.atan2(1.0 / 0.0, 1.0 / 0.0);
    if (q < 0.78 || q > 0.79) { print("FAIL atan2 inf"); }
    let small = math.sinh(1.0e-10);
    if (small <= 0.0 || small > 1.1e-10) { print("FAIL sinh"); }
    let th = math.tanh(1.0e-10);
    if (th <= 0.0 || th > 1.1e-10) { print("FAIL tanh"); }
    print("stdlib ok");
}
'''
        proc = self.build_run(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "stdlib ok\n")

    def test_build_manifest_hash_and_c_backend(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "hello"
            proc = run([str(SELF), "build", str(ROOT / "examples" / "hello.ceru"), "--out", str(out)])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            manifest = json.loads((Path(str(out) + ".manifest.json")).read_text(encoding="utf-8"))
            digest = "sha256:" + hashlib.sha256(out.read_bytes()).hexdigest()
            self.assertEqual(manifest["artifact_hash"], digest)
            self.assertNotIn(tmp, json.dumps(manifest))
            c_out = Path(tmp) / "hello_c"
            proc = run([str(SELF), "build", str(ROOT / "examples" / "hello.ceru"), "--backend", "c", "--out", str(c_out)])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            manifest_c = json.loads((Path(str(c_out) + ".manifest.json")).read_text(encoding="utf-8"))
            digest_c = "sha256:" + hashlib.sha256(c_out.read_bytes()).hexdigest()
            self.assertEqual(manifest_c["artifact_hash"], digest_c)
            run_c = run([str(c_out)])
            self.assertEqual(run_c.returncode, 0, run_c.stderr)

    def test_agent_json_failure_documents_parse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.ceru"
            bad.write_text("module bad;\nfn main() {\n", encoding="utf-8")
            identity = run([str(SELF), "identity", "--json", str(bad)])
            self.assertEqual(identity.returncode, 1)
            identity_doc = json.loads(identity.stdout)
            self.assertFalse(identity_doc["ok"])
            self.assertEqual(identity_doc["schema"], "cerulean.identity.v1")
            self.assertTrue(identity_doc["diagnostics"])
            attest = run([str(SELF), "attest", "--json", str(bad)])
            self.assertEqual(attest.returncode, 1)
            attest_doc = json.loads(attest.stdout)
            self.assertFalse(attest_doc["ok"])
            self.assertEqual(attest_doc["schema"], "cerulean.attest.v1")
            self.assertTrue(attest_doc["diagnostics"])


if __name__ == "__main__":
    unittest.main()
