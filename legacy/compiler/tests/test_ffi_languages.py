from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, run_cli

FIXTURES = ROOT / "tests/fixtures/ffi"
TOOLS = Path.home() / ".local/ceru-tools"


def _find(*candidates: str) -> str | None:
    for candidate in candidates:
        if not candidate:
            continue
        expanded = Path(os.path.expandvars(os.path.expanduser(candidate)))
        if expanded.is_file() and os.access(expanded, os.X_OK):
            return str(expanded)
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _require(name: str, *candidates: str) -> str:
    found = _find(*candidates)
    if found is None:
        raise AssertionError(f"required {name} toolchain is unavailable")
    return found


def _run(args: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=str(cwd or ROOT),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


class LanguageInteropTests(unittest.TestCase):
    """Exercise the documented process interop path from checked-in Cerulean.

    Each wrapper is produced by a real language toolchain and called by
    ``examples/call_interop.ceru``.  A missing toolchain is a test failure, not a
    skipped success: the goal's acceptance criteria require all supported
    language paths to be observable.
    """

    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls.td.name)
        cls.exe = cls.tmp / "interop"
        built = run_cli("build", str(ROOT / "examples/call_interop.ceru"), "--out", str(cls.exe))
        if built.returncode != 0:
            raise AssertionError(built.stderr + built.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def invoke(self, target: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return _run([str(self.exe), str(target)], env=env)

    def write_wrapper(self, name: str, command: str, env_lines: list[str] | None = None) -> Path:
        path = self.tmp / f"{name}.sh"
        lines = ["#!/bin/sh"]
        lines.extend(env_lines or [])
        lines.append(command)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_c_binary(self):
        compiler = _require("C compiler", "gcc", "cc", "clang")
        out = self.tmp / "helper-c"
        proc = _run([compiler, str(FIXTURES / "helper.c"), "-o", str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = self.invoke(out)
        self.assertEqual(result.stdout, "c:42\n", result.stderr)

    def test_cpp_binary(self):
        compiler = _require("C++ compiler", "g++", "c++", "clang++")
        out = self.tmp / "helper-cpp"
        proc = _run([compiler, str(FIXTURES / "helper.cpp"), "-o", str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = self.invoke(out)
        self.assertEqual(result.stdout, "cpp:42\n", result.stderr)

    def test_rust_binary(self):
        rustc = _require(
            "rustc",
            str(TOOLS / "rustup/toolchains/stable-x86_64-unknown-linux-gnu/bin/rustc"),
            "rustc",
        )
        out = self.tmp / "helper-rust"
        proc = _run([rustc, "-O", str(FIXTURES / "helper.rs"), "-o", str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = self.invoke(out)
        self.assertEqual(result.stdout, "rust:42\n", result.stderr)

    def test_go_binary(self):
        go = _require("Go", "go")
        out = self.tmp / "helper-go"
        proc = _run([go, "build", "-o", str(out), "helper.go"], cwd=FIXTURES)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = self.invoke(out)
        self.assertEqual(result.stdout, "go:42\n", result.stderr)

    def test_python_script(self):
        python = _require("Python", "python3")
        wrapper = self.write_wrapper(
            "python", f'exec "{python}" "{FIXTURES / "helper.py"}"'
        )
        result = self.invoke(wrapper)
        self.assertEqual(result.stdout, "python:42\n", result.stderr)

    def test_java_source_launcher(self):
        java = _require("Java", "java")
        wrapper = self.write_wrapper(
            "java", f'exec "{java}" "{FIXTURES / "Helper.java"}"'
        )
        result = self.invoke(wrapper)
        self.assertEqual(result.stdout, "java:42\n", result.stderr)

    def test_javascript(self):
        node = _require("Node.js", "node")
        wrapper = self.write_wrapper(
            "javascript", f'exec "{node}" "{FIXTURES / "helper.js"}"'
        )
        result = self.invoke(wrapper)
        self.assertEqual(result.stdout, "javascript:42\n", result.stderr)

    def test_typescript(self):
        node = _require("Node.js", "node")
        wrapper = self.write_wrapper(
            "typescript", f'exec "{node}" "{FIXTURES / "helper.ts"}"'
        )
        result = self.invoke(wrapper)
        self.assertEqual(result.stdout, "typescript:42\n", result.stderr)

    def test_zig_binary(self):
        zig = _require("Zig", str(TOOLS / "zig/zig"), "zig")
        out = self.tmp / "helper-zig"
        proc = _run([zig, "build-exe", str(FIXTURES / "helper.zig"), "-femit-bin=" + str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = self.invoke(out)
        self.assertEqual(result.stdout, "zig:42\n", result.stderr)

    def test_swift_binary(self):
        swiftc = _require(
            "Swift",
            str(TOOLS / "swift/usr/bin/swiftc"),
            str(TOOLS / "swift/usr/bin/swift"),
            "swiftc",
            "swift",
        )
        out = self.tmp / "helper-swift"
        swift_root = TOOLS / "swift/usr"
        env = os.environ.copy()
        runtime_dirs = [
            str(swift_root / "lib/swift/linux"),
            str(swift_root / "lib/swift/host"),
        ]
        env["LD_LIBRARY_PATH"] = ":".join(runtime_dirs + [env.get("LD_LIBRARY_PATH", "")])
        if swiftc.endswith("swiftc"):
            proc = _run([swiftc, "-O", str(FIXTURES / "helper.swift"), "-o", str(out)], env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            target = out
        else:
            target = self.write_wrapper(
                "swift", f'exec "{swiftc}" "{FIXTURES / "helper.swift"}"'
            )
        result = self.invoke(target, env=env)
        self.assertEqual(result.stdout, "swift:42\n", result.stderr)

    def test_csharp_binary(self):
        dotnet = _require(
            ".NET", str(TOOLS / "dotnet/dotnet"), "dotnet"
        )
        project = self.tmp / "csproj"
        project.mkdir(exist_ok=True)
        (project / "Program.cs").write_text(
            (FIXTURES / "Helper.cs").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (project / "ffi.csproj").write_text(
            "<Project Sdk=\"Microsoft.NET.Sdk\">\n"
            "  <PropertyGroup>\n"
            "    <OutputType>Exe</OutputType>\n"
            "    <TargetFramework>net10.0</TargetFramework>\n"
            "    <ImplicitUsings>enable</ImplicitUsings>\n"
            "  </PropertyGroup>\n"
            "</Project>\n",
            encoding="utf-8",
        )
        out = self.tmp / "csout"
        env = os.environ.copy()
        env.setdefault("DOTNET_CLI_HOME", str(self.tmp))
        env.setdefault("DOTNET_ROOT", str(Path(dotnet).parent))
        proc = _run(
            [dotnet, "build", str(project / "ffi.csproj"), "-c", "Release", "-o", str(out)],
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        dll = out / "ffi.dll"
        wrapper = self.write_wrapper("csharp", f'exec "{dotnet}" "{dll}"')
        result = self.invoke(wrapper, env=env)
        self.assertEqual(result.stdout, "csharp:42\n", result.stderr)

    def test_c_and_cpp_foreign_blocks(self):
        c_exe = self.tmp / "direct-c"
        build = run_cli("build", str(ROOT / "examples/ffi-c.ceru"), "--out", str(c_exe))
        self.assertEqual(build.returncode, 0, build.stderr)
        result = _run([str(c_exe)])
        self.assertEqual(result.stdout, "3.0\n", result.stderr)

        cpp_src = self.tmp / "ffi_cpp.ceru"
        cpp_src.write_text(
            (ROOT / "examples/ffi-cpp.ceru").read_text(encoding="utf-8")
            + '\nfn main(_caps: Caps) { print(f"{area(2.0)}"); }\n',
            encoding="utf-8",
        )
        cpp_exe = self.tmp / "direct-cpp"
        build = run_cli("build", str(cpp_src), "--out", str(cpp_exe))
        self.assertEqual(build.returncode, 0, build.stderr)
        result = _run([str(cpp_exe)])
        self.assertEqual(result.stdout, "12.566370614359172\n", result.stderr)


if __name__ == "__main__":
    unittest.main()
