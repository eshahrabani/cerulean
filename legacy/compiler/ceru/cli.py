"""`ceru` command-line interface."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import ast
from .check import Checker
from .diag import TOOLCHAIN, DiagnosticSink, target_triple
from .driver import (
    CheckOptions,
    analyze,
    collect_sources,
    fn_signature_text,
    format_files,
    program_artifact_hash,
    program_source_hash,
    verify_report,
    write_ir,
)
from .cbackend import BackendError, build_executable, generate_c, program_source_hash
from .llvmbackend import (
    BackendError as LLVMBackendError,
    build_llvm_executable,
    generate_llvm,
    program_source_hash as llvm_program_source_hash,
)
from .wasmbackend import WasmBackendError, build_wasm, generate_wasm
from .prover import prove_program
from .attest import (
    build_attestation,
    verify_attestation,
    with_verification,
)
from .slice import SliceError, build_slice, write_slice_tree
from .patch import (
    PatchError,
    apply_patch,
    check_patch,
    finalize as finalize_patch,
    load_patch,
    parse_patch,
    public_doc as patch_public_doc,
)
from .trust import (
    SymbolError,
    build_identity,
    contract_text,
    display_path,
    program_source_hash as trust_program_source_hash,
    relative_diagnostics,
    source_root,
    symbol_hash,
    test_hash,
    test_symbol,
)
from .interp import CeruRuntimeError, Interpreter
from .source import Source, Span

CHECKPOINT_DIR = ".ceru/checkpoints"


def _paths(args) -> list[str]:
    return args.paths or ["."]


def _parse_features(values: list[str] | None) -> set[str]:
    out: set[str] = set()
    for value in values or []:
        for part in value.split(","):
            if part.strip():
                out.add(part.strip())
    return out


def _options(args, *, fmt: bool, test: bool = False, promote: bool = False) -> CheckOptions:
    deny = set()
    for value in getattr(args, "deny", None) or []:
        for part in value.split(","):
            if part.strip():
                deny.add(part.strip())
    return CheckOptions(
        target=getattr(args, "target", None),
        features=_parse_features(getattr(args, "feature", None)),
        debug=getattr(args, "debug", False),
        test=test,
        policy_deny=deny,
        policy_least_authority=getattr(args, "least_authority", False),
        check_format=fmt,
        max_errors=getattr(args, "max_errors", None),
        promote_warnings=promote,
        manifest_path=getattr(args, "manifest", None),
    )


def _print_diags(outcome, color: bool = False) -> None:
    if outcome.sink.diagnostics:
        print(outcome.sink.render(outcome.sources, color=color), file=sys.stderr)
    errors = len(outcome.sink.errors)
    warnings = len(outcome.sink.warnings)
    if errors or warnings:
        print(f"{errors} error(s), {warnings} warning(s)", file=sys.stderr)


def _fail(outcome, json_mode: bool) -> int:
    if json_mode:
        print(json.dumps(outcome.diagnostics_json(), indent=2, sort_keys=True))
    else:
        _print_diags(outcome)
    return 1


def cmd_check(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if args.json:
        print(json.dumps(outcome.diagnostics_json(), indent=2, sort_keys=True))
    elif outcome.sink.diagnostics:
        _print_diags(outcome)
    else:
        print("ok")
    return 0 if outcome.sink.ok else 1


def cmd_fmt(args) -> int:
    paths = _paths(args)
    if args.check:
        diffs, sink, sources = format_files(paths, write=False)
        if sink.errors:
            print(sink.render(sources), file=sys.stderr)
            return 2
        if args.json:
            print(
                json.dumps(
                    {
                        "schema": "cerulean.fmt.v1",
                        "ok": not diffs,
                        "files": sorted(diffs),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            for path in sorted(diffs):
                print(f"would reformat {path}", file=sys.stderr)
        return 1 if diffs else 0
    diffs, sink, sources = format_files(paths, write=True)
    if sink.errors:
        print(sink.render(sources), file=sys.stderr)
        return 2
    if args.json:
        print(
            json.dumps(
                {
                    "schema": "cerulean.fmt.v1",
                    "ok": True,
                    "formatted": sorted(diffs),
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        for path in sorted(diffs):
            print(f"formatted {path}")
    return 0


def _run_tests(outcome, args) -> list[dict]:
    interp = Interpreter(outcome.program, test_mode=True)
    return interp.run_tests(
        seed=getattr(args, "seed", 0) or 0,
        name_filter=getattr(args, "filter", None),
    )


def _run_wasm(outcome, args) -> int:
    import shutil as _shutil

    node = _shutil.which("node")
    if not node:
        print("WASM execution requires Node.js (`node`)", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="ceru-wasm-run-") as td:
        out = Path(td) / "program.wasm"
        try:
            out, manifest, _ = build_wasm(outcome.program, out)
        except WasmBackendError as exc:
            return _backend_fail(outcome, exc, bool(args.json))
        harness = Path(td) / "run.cjs"
        harness.write_text(
            "const fs = require('fs');\n"
            "const bytes = fs.readFileSync(process.argv[2]);\n"
            "let instance;\n"
            "const text = (p, l) => Buffer.from(new Uint8Array(instance.exports.memory.buffer, p, l)).toString();\n"
            "const imports = { env: {\n"
            "  ceru_print: (p, l) => { process.stdout.write(text(p, l) + '\\n'); },\n"
            "  ceru_print_i64: (v) => { process.stdout.write(String(v) + '\\n'); },\n"
            "  ceru_print_f64: (v) => { process.stdout.write(String(v) + '\\n'); },\n"
            "} };\n"
            "const wasmModule = new WebAssembly.Module(bytes);\n"
            "instance = new WebAssembly.Instance(wasmModule, imports);\n"
            "if (!instance.exports.main) throw new Error('missing main export');\n"
            "instance.exports.main();\n",
            encoding="utf-8",
        )
        run = subprocess.run([node, str(harness), str(out), *(args.program_args or [])], capture_output=True, text=True)
    if args.json:
        report = verify_report(
            outcome,
            [{"name": "main", "status": "passed" if run.returncode == 0 else "failed", "duration_ms": 0.0, "message": run.stdout}],
        )
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        sys.stdout.write(run.stdout)
        sys.stderr.write(run.stderr)
    return 0 if run.returncode == 0 else 1


def cmd_run(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if not outcome.sink.ok:
        if args.json:
            report = verify_report(outcome)
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            _print_diags(outcome)
        return 1
    if getattr(args, "backend", "llvm") == "wasm":
        return _run_wasm(outcome, args)
    if getattr(args, "native", False):
        try:
            with tempfile.TemporaryDirectory(prefix="ceru-run-") as td:
                result = _build_native(outcome.program, Path(td) / "program", args)
                run = subprocess.run([str(result.executable), *(args.program_args or [])], capture_output=True, text=True)
        except (BackendError, LLVMBackendError) as exc:
            return _backend_fail(outcome, exc, bool(args.json))
        output = run.stdout
        if args.json:
            report = verify_report(
                outcome,
                [{"name": "main", "status": "passed" if run.returncode == 0 else "failed", "duration_ms": 0.0, "message": output}],
            )
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            sys.stdout.write(output)
            sys.stderr.write(run.stderr)
        return 0 if run.returncode == 0 else 1
    interp = Interpreter(outcome.program)
    try:
        ok, output = interp.run_main(args.program_args or [])
    except CeruRuntimeError as exc:
        if args.json:
            report = verify_report(
                outcome,
                [{"name": "main", "status": "failed", "duration_ms": 0.0, "message": f"{exc.code}: {exc.message}"}],
            )
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            print(f"runtime error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1
    if args.json:
        report = verify_report(
            outcome,
            [{"name": "main", "status": "passed" if ok else "failed", "duration_ms": 0.0, "message": output}],
        )
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        sys.stdout.write(output)
    return 0 if ok else 1


def cmd_test(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False, test=True, promote=True))
    if not outcome.sink.ok:
        if args.json:
            report = verify_report(outcome)
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            _print_diags(outcome)
        return 1
    results = _run_tests(outcome, args)
    if args.json:
        report = verify_report(outcome, results)
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for result in results:
            status = result["status"]
            extra = ""
            if result.get("seed") is not None:
                extra += f" seed={result['seed']}"
            if result.get("minimized"):
                extra += f" minimized: {result['minimized']}"
            if result.get("message"):
                extra += f" {result['message']}"
            print(f"{status}: {result['name']}{extra}")
        failed = sum(1 for r in results if r["status"] == "failed")
        print(f"{len(results) - failed} passed, {failed} failed")
    return 0 if all(r["status"] != "failed" for r in results) else 1


def _verify_outcome(args):
    outcome = analyze(_paths(args), _options(args, fmt=True, test=True, promote=True))
    results: list[dict] = []
    if outcome.sink.ok:
        results = _run_tests(outcome, args)
    return outcome, results


def cmd_verify(args) -> int:
    outcome, results = _verify_outcome(args)
    report = verify_report(outcome, results, certificate=bool(args.certificate))
    if args.certificate:
        try:
            Path(args.certificate).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"cannot write certificate: {exc}", file=sys.stderr)
            return 1
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_diags(outcome)
        for name, check in report["checks"].items():
            print(f"{name:<12} {'ok' if check['ok'] else 'FAIL'}")
        for result in results:
            print(f"test {result['name']}: {result['status']}")
    return 0 if report["ok"] else 1


def cmd_prove(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if not outcome.sink.ok:
        if args.json:
            print(json.dumps(outcome.diagnostics_json(), indent=2, sort_keys=True))
        else:
            _print_diags(outcome)
        return 1
    results = prove_program(outcome.program)
    payload = {
        "schema": "cerulean.prove.v1",
        "ok": all(r.status == "proved" for r in results),
        "results": [
            {
                "function": r.function,
                "clause": r.clause,
                "status": r.status,
                **({"counterexample": r.counterexample} if r.counterexample is not None else {}),
                **({"reason": r.reason} if r.reason else {}),
            }
            for r in results
        ],
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for result in results:
            extra = f" {result.counterexample}" if result.counterexample is not None else ""
            if result.reason:
                extra += f" ({result.reason})"
            print(f"{result.status}: {result.function} [{result.clause}]{extra}")
        proved = sum(1 for r in results if r.status == "proved")
        print(f"{proved}/{len(results)} contract clauses proved")
    if any(r.status == "counterexample" for r in results):
        return 1
    if any(r.status == "unknown" for r in results):
        return 2
    return 0


def cmd_add(args) -> int:
    from .manifest import ManifestError, add_dependency, find_manifest, load_manifest, resolve, write_lock

    target = Path(args.path) if getattr(args, "path", None) else Path(".")
    manifest_path = Path(args.manifest) if getattr(args, "manifest", None) else find_manifest(target)
    if manifest_path is None:
        print("manifest not found", file=sys.stderr)
        return 1
    if not args.dependency_path:
        print("`ceru add` requires --path for a local content-addressed dependency", file=sys.stderr)
        return 1
    try:
        manifest = add_dependency(manifest_path, args.name, args.dependency_path, args.version or "", args.hash or "")
        resolution = resolve(manifest, validate_lock=False)
        out = write_lock(resolution)
    except ManifestError as exc:
        print(f"manifest error: {exc.message}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"schema": "cerulean.manifest.v1", "ok": True, "manifest": str(manifest_path), "lockfile": str(out)}, indent=2, sort_keys=True))
    else:
        print(f"added {args.name} to {manifest_path}")
    return 0


def cmd_remove(args) -> int:
    from .manifest import ManifestError, find_manifest, remove_dependency, resolve, write_lock

    target = Path(args.path) if getattr(args, "path", None) else Path(".")
    manifest_path = Path(args.manifest) if getattr(args, "manifest", None) else find_manifest(target)
    if manifest_path is None:
        print("manifest not found", file=sys.stderr)
        return 1
    try:
        manifest = remove_dependency(manifest_path, args.name)
        resolution = resolve(manifest, validate_lock=False)
        out = write_lock(resolution)
    except ManifestError as exc:
        print(f"manifest error: {exc.message}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"schema": "cerulean.manifest.v1", "ok": True, "manifest": str(manifest_path), "lockfile": str(out)}, indent=2, sort_keys=True))
    else:
        print(f"removed {args.name} from {manifest_path}")
    return 0


def cmd_update(args) -> int:
    return cmd_lock(args)


def cmd_lock(args) -> int:
    from .manifest import ManifestError, find_manifest, load_manifest, resolve, write_lock

    target = Path(args.path) if getattr(args, "path", None) else Path(".")
    manifest_path = Path(args.manifest) if getattr(args, "manifest", None) else find_manifest(target)
    if manifest_path is None:
        print("manifest not found", file=sys.stderr)
        return 1
    try:
        resolution = resolve(load_manifest(manifest_path), validate_lock=False)
        out = write_lock(resolution)
    except ManifestError as exc:
        print(f"manifest error: {exc.message}", file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        print(json.dumps({
            "schema": "cerulean.lock.v1",
            "ok": True,
            "lockfile": str(out),
            "lockfile_hash": resolution.lock_hash,
            "packages": [
                {"name": p.name, "version": p.version, "hash": p.hash, "source": p.source}
                for p in resolution.packages
            ],
        }, indent=2, sort_keys=True))
    else:
        print(f"wrote {out} ({resolution.lock_hash})")
    return 0


def cmd_vendor(args) -> int:
    from .manifest import ManifestError, find_manifest, load_manifest, vendor

    target = Path(args.path) if getattr(args, "path", None) else Path(".")
    manifest_path = Path(args.manifest) if getattr(args, "manifest", None) else find_manifest(target)
    if manifest_path is None:
        print("manifest not found", file=sys.stderr)
        return 1
    try:
        roots = vendor(load_manifest(manifest_path))
    except (ManifestError, OSError) as exc:
        print(f"vendor error: {exc}", file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        print(json.dumps({"schema": "cerulean.vendor.v1", "ok": True, "roots": [str(r) for r in roots]}, indent=2, sort_keys=True))
    else:
        for root in roots:
            print(f"vendored {root}")
    return 0


def _native_backend(args) -> str:
    return getattr(args, "backend", None) or "llvm"


def _build_native(program, out, args):
    """Build with the selected native backend, defaulting to LLVM."""
    backend = _native_backend(args)
    if backend == "c":
        if getattr(args, "release", False):
            raise BackendError("--release is only implemented by the LLVM backend")
        return build_executable(program, out, cc=getattr(args, "cc", None), keep_c=getattr(args, "keep_c", False))
    try:
        return build_llvm_executable(
            program,
            out,
            cc=getattr(args, "cc", None),
            keep_ir=getattr(args, "keep_ir", False),
            release=getattr(args, "release", False),
        )
    except LLVMBackendError as exc:
        # Keep the C backend as a portability escape hatch when explicitly
        # requested. The default path is LLVM and does not silently change
        # backends for a whole-program build.
        raise exc


def _build_emit(args) -> str:
    if args.emit:
        return "exe" if args.emit == "native" else args.emit
    if args.out and str(args.out).endswith(".ir.json"):
        return "ir"
    if args.out and str(args.out).endswith(".c"):
        return "c"
    if args.out and str(args.out).endswith(".ll"):
        return "llvm"
    if args.out and str(args.out).endswith(".wasm"):
        return "wasm"
    return "exe"


def _backend_fail(outcome, exc: BackendError, json_mode: bool = False) -> int:
    span = exc.span or Span(
        outcome.program.modules[next(iter(outcome.program.modules))].path
        if outcome.program.modules else ".",
        0,
        0,
    )
    outcome.sink.error(exc.code, exc.message, span)
    if json_mode:
        print(json.dumps(outcome.diagnostics_json(), indent=2, sort_keys=True))
    else:
        _print_diags(outcome)
    return 1


def cmd_build(args) -> int:
    json_mode = bool(getattr(args, "json", False))
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if not outcome.sink.ok:
        if json_mode:
            print(json.dumps(outcome.diagnostics_json(), indent=2, sort_keys=True))
        else:
            _print_diags(outcome)
        return 1
    emit = _build_emit(args)
    if emit == "wasm":
        out = Path(args.out or "build/program.wasm")
        try:
            out, manifest, wasm = build_wasm(outcome.program, out)
        except WasmBackendError as exc:
            return _backend_fail(outcome, exc, json_mode)
        if args.repro:
            try:
                second = analyze(_paths(args), _options(args, fmt=False)).program
                second_path, second_manifest, _ = build_wasm(second, Path(str(out) + ".repro"))
                payload_ok = second_manifest["artifact_hash"] == manifest["artifact_hash"]
                Path(str(out) + ".repro").unlink(missing_ok=True)
                Path(str(out) + ".repro.manifest.json").unlink(missing_ok=True)
            except WasmBackendError as exc:
                return _backend_fail(outcome, exc, json_mode)
            manifest["reproducible"] = payload_ok
            if not payload_ok:
                if json_mode:
                    print(json.dumps({**manifest, "ok": False}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
            Path(str(out) + ".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if json_mode:
            print(json.dumps(manifest, indent=2, sort_keys=True))
        else:
            print(f"wrote {out} ({manifest['artifact_hash']})")
            if args.repro:
                print("reproducible")
        return 0
    if emit == "ir":
        out = args.out or "build/program.ir.json"
        payload = write_ir(outcome, out)
        if args.repro:
            second = analyze(_paths(args), _options(args, fmt=False))
            hash2 = program_artifact_hash(second)
            if hash2 != payload["artifact_hash"]:
                if json_mode:
                    print(json.dumps({"schema": "cerulean.build.v1", "emit": "ir", "ok": False, "out": str(out), "artifact_hash": payload["artifact_hash"]}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
            payload["reproducible"] = True
        if json_mode:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(f"wrote {out} ({payload['artifact_hash']})")
            if args.repro:
                print("reproducible")
        return 0
    if emit == "c":
        try:
            cprog = generate_c(outcome.program)
        except BackendError as exc:
            return _backend_fail(outcome, exc, json_mode)
        out = Path(args.out or "build/program.c")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(cprog.source, encoding="utf-8")
        payload = {
            "schema": "cerulean.build.v1",
            "backend": "c",
            "emit": "c",
            "ok": True,
            "out": str(out),
            "artifact_hash": cprog.artifact_hash,
            "c_hash": cprog.c_hash,
        }
        if args.repro:
            second = analyze(_paths(args), _options(args, fmt=False))
            cprog2 = generate_c(second.program)
            payload["reproducible"] = cprog2.source == cprog.source
            if not payload["reproducible"]:
                if json_mode:
                    print(json.dumps({**payload, "ok": False}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
        if json_mode:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(f"wrote {out} ({cprog.artifact_hash})")
            if args.repro:
                print("reproducible")
        return 0
    if emit == "llvm":
        try:
            lp = generate_llvm(outcome.program, release=getattr(args, "release", False))
        except LLVMBackendError as exc:
            return _backend_fail(outcome, exc, json_mode)
        out = Path(args.out or "build/program.ll")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(lp.ir, encoding="utf-8")
        payload = {
            "schema": "cerulean.build.v1",
            "backend": "llvm",
            "emit": "llvm",
            "ok": True,
            "out": str(out),
            "artifact_hash": lp.artifact_hash,
            "llvm_ir_hash": lp.ir_hash,
        }
        if args.repro:
            second = analyze(_paths(args), _options(args, fmt=False))
            lp2 = generate_llvm(second.program, release=getattr(args, "release", False))
            payload["reproducible"] = lp2.ir == lp.ir
            if not payload["reproducible"]:
                if json_mode:
                    print(json.dumps({**payload, "ok": False}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
        if json_mode:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(f"wrote {out} ({lp.artifact_hash})")
            if args.repro:
                print("reproducible")
        return 0
    if _native_backend(args) == "wasm":
        out = Path(args.out or "build/program.wasm")
        try:
            out, manifest, _ = build_wasm(outcome.program, out)
        except WasmBackendError as exc:
            return _backend_fail(outcome, exc, json_mode)
        if args.repro:
            try:
                second = analyze(_paths(args), _options(args, fmt=False)).program
                second_out = Path(str(out) + ".repro")
                second_out, second_manifest, _ = build_wasm(second, second_out)
                ok = second_manifest["artifact_hash"] == manifest["artifact_hash"]
                Path(str(second_out)).unlink(missing_ok=True)
                Path(str(second_out) + ".manifest.json").unlink(missing_ok=True)
            except WasmBackendError as exc:
                return _backend_fail(outcome, exc, json_mode)
            manifest["reproducible"] = ok
            if not ok:
                if json_mode:
                    print(json.dumps({**manifest, "ok": False}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
            Path(str(out) + ".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if json_mode:
            print(json.dumps(manifest, indent=2, sort_keys=True))
        else:
            print(f"wrote {out} ({manifest['artifact_hash']})")
            if args.repro:
                print("reproducible")
        return 0
    out = Path(args.out or "build/program")
    try:
        result = _build_native(outcome.program, out, args)
    except (BackendError, LLVMBackendError) as exc:
        return _backend_fail(outcome, exc, json_mode)
    manifest = result.manifest
    if args.repro:
        with tempfile.TemporaryDirectory(prefix="ceru-repro-", dir=str(out.parent)) as td:
            try:
                second = _build_native(
                    analyze(_paths(args), _options(args, fmt=False)).program,
                    Path(td) / "program",
                    args,
                )
            except (BackendError, LLVMBackendError) as exc:
                return _backend_fail(outcome, exc, json_mode)
            manifest["reproducible"] = manifest["executable_hash"] == second.manifest["executable_hash"]
            if not manifest["reproducible"]:
                if json_mode:
                    print(json.dumps({**manifest, "ok": False}, indent=2, sort_keys=True))
                else:
                    print("build is not reproducible", file=sys.stderr)
                return 1
            Path(str(out) + ".manifest.json").write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
    if json_mode:
        print(json.dumps(manifest, indent=2, sort_keys=True))
    else:
        print(f"wrote {out} ({manifest['artifact_hash']})")
        if args.repro:
            print("reproducible")
    return 0


def _collect_fixes(outcome):
    fixes = []
    for diag in outcome.sink.diagnostics:
        for fix in diag.fixes:
            fixes.append((diag, fix))
    return fixes


def _apply_edits(edits: list) -> None:
    by_file: dict[str, list] = {}
    for edit in edits:
        by_file.setdefault(edit.file, []).append(edit)
    for path, items in by_file.items():
        items.sort(key=lambda e: (e.start, e.end), reverse=True)
        with open(path, "rb") as f:
            data = f.read()
        last_start = None
        for edit in items:
            if last_start is not None and edit.end > last_start:
                continue
            data = data[: edit.start] + edit.replacement.encode() + data[edit.end :]
            last_start = edit.start
        Path(path).write_bytes(data)


def cmd_fix(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    fixes = _collect_fixes(outcome)
    selected = []
    for diag, fix in fixes:
        if args.all:
            selected.append((diag, fix))
        elif fix.confidence >= 0.9 and fix.semantics_preserving:
            selected.append((diag, fix))
    edits = [e for _, fix in selected for e in fix.edits]
    if args.dry_run or not selected:
        payload = {
            "schema": "cerulean.fix.v1",
            "applied": False,
            "fixes": [
                {
                    "code": diag.code,
                    "title": fix.title,
                    "confidence": fix.confidence,
                    "semantics_preserving": fix.semantics_preserving,
                    "edits": [e.__dict__ for e in fix.edits],
                }
                for diag, fix in selected
            ],
        }
        if args.json or args.dry_run:
            print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    _apply_edits(edits)
    payload = {
        "schema": "cerulean.fix.v1",
        "applied": True,
        "fixes": [
            {"code": diag.code, "title": fix.title} for diag, fix in selected
        ],
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def _catalog() -> dict[str, dict]:
    root = Path(__file__).resolve().parents[3]
    path = root / "spec" / "diagnostics" / "catalog.md"
    out: dict[str, dict] = {}
    if not path.is_file():
        return out
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        match = re.match(r"\|\s*`([A-Z]\d{4})`\s*\|\s*(.*?)\s*\|\s*([^|]*?)\s*\|", line)
        if not match:
            match = re.match(r"\|\s*`([A-Z]\d{4})`\s*\|\s*(.*?)\s*\|", line)
            if not match:
                continue
            code, meaning = match.group(1), match.group(2)
            fixable = ""
        else:
            code, meaning, fixable = match.groups()
        from .diag import code_category

        category, rule = code_category(code)
        out[code] = {
            "code": code,
            "meaning": meaning.strip(),
            "fixable": fixable.strip().lower().startswith("yes"),
            "category": category,
            "rule": rule,
            "docs": f"ceru://diagnostics/{code}",
        }
    return out


def cmd_explain(args) -> int:
    catalog = _catalog()
    code = args.code.upper() if args.code else None
    if code is not None:
        entry = catalog.get(code)
        if entry is None:
            print(f"unknown diagnostic code `{code}`", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(entry, indent=2, sort_keys=True))
        else:
            print(f"{code}: {entry['meaning']}")
            print(f"rule: {entry['rule']}")
            print(f"fixable: {'yes' if entry['fixable'] else 'no'}")
            print(f"docs: {entry['docs']}")
        return 0
    if args.json:
        print(json.dumps(catalog, indent=2, sort_keys=True))
    else:
        for key in sorted(catalog):
            print(f"{key}  {catalog[key]['meaning']}")
    return 0


def _caps_payload(outcome):
    rows = []
    broad = getattr(outcome.program, "broad_authority", {})
    for fn in sorted(outcome.program.functions.values(), key=lambda f: f.qualified):
        if fn.module not in outcome.program.modules:
            continue
        if not (fn.pub or fn.name == "main" or fn.qualified.endswith(".main")):
            continue
        rows.append(
            {
                "symbol": fn.qualified,
                "capabilities": sorted(outcome.program.capabilities.get(fn.qualified, set())),
                "broad_authority": bool(broad.get(fn.qualified, any(p.ty.kind == "caps" for p in fn.params))),
            }
        )
    return rows


def cmd_caps(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if not outcome.sink.ok:
        return _fail(outcome, args.json)
    rows = _caps_payload(outcome)
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    else:
        for row in rows:
            caps = ", ".join(row["capabilities"]) or "-"
            broad = " broad" if row["broad_authority"] else ""
            print(f"{row['symbol']}: {caps}{broad}")
    return 0


def cmd_identity(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    selector = getattr(args, "symbol", None) or None
    doc = build_identity(
        outcome,
        root=source_root(_paths(args)),
        selector=selector,
        include_all=bool(getattr(args, "all", False)),
    )
    if args.json:
        print(json.dumps(doc, indent=2, sort_keys=True))
    elif doc["ok"]:
        print(f"program_hash {doc['program_hash']}")
        print(f"artifact_hash {doc['artifact_hash']}")
        for name in sorted(doc["symbols"]):
            print(f"{name} {doc['symbols'][name]}")
    else:
        _print_diags(outcome)
    return 0 if doc["ok"] else 1


def _empty_slice(target: str, budget: int | None, diagnostics: list) -> dict:
    return {
        "schema": "cerulean.slice.v1",
        "ok": False,
        "complete": False,
        "target": target,
        "program_hash": None,
        "interface_hash": None,
        "slice_hash": None,
        "over_budget": False,
        "budget": budget,
        "files": [],
        "target_interface": {
            "signature": "",
            "requires": [],
            "ensures": [],
            "capabilities": [],
            "tests": [],
            "test_hashes": {},
        },
        "omitted": [],
        "certificate": {
            "method": "standalone-recompile",
            "standalone_ok": False,
            "target_interface_hash": None,
            "diagnostics": [],
        },
        "diagnostics": diagnostics,
    }


def cmd_slice(args) -> int:
    paths = _paths(args)
    root = source_root(paths)
    outcome = analyze(paths, _options(args, fmt=False))
    diagnostics: list = []
    if outcome.sink.ok:
        try:
            payload = build_slice(
                outcome,
                args.symbol,
                root=root,
                budget=args.budget,
                include_tests=bool(args.tests),
            )
        except (SymbolError, SliceError) as exc:
            outcome.sink.error("E0102" if isinstance(exc, SymbolError) else "E0905", str(exc), _first_span(outcome))
            payload = _empty_slice(args.symbol, args.budget, relative_diagnostics(outcome, root))
    else:
        payload = _empty_slice(args.symbol, args.budget, relative_diagnostics(outcome, root))
    exit_code = 0 if payload["ok"] else 1
    if payload["ok"] and args.out:
        try:
            write_slice_tree(payload, Path(args.out))
        except (SliceError, OSError) as exc:
            outcome.sink.error("E0905", str(exc), _first_span(outcome))
            payload["ok"] = False
            payload["diagnostics"] = relative_diagnostics(outcome, root)
            exit_code = 1
    if payload["ok"] and args.require_complete and not payload["complete"]:
        outcome.sink.error(
            "E0905",
            f"slice for `{payload['target']}` is not complete: the emitted files do not recompile "
            "standalone with the target interface preserved",
            _first_span(outcome),
        )
        payload["ok"] = False
        payload["diagnostics"] = relative_diagnostics(outcome, root)
        exit_code = 1
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        size = sum(len(item["text"].encode("utf-8")) for item in payload["files"])
        print(
            f"slice {payload['target']}: complete={str(payload['complete']).lower()} "
            f"files={len(payload['files'])} bytes={size}"
        )
        if not payload["ok"]:
            _print_diags(outcome)
    return exit_code


def _patch_failure(args, outcome, root: Path, message: str, exit_code: int) -> int:
    from .patch import PatchError, empty_doc

    outcome.sink.error("E0904", message, _first_span(outcome))
    doc = empty_doc(None, target_triple(), relative_diagnostics(outcome, root))
    if args.json:
        print(json.dumps(patch_public_doc(doc), indent=2, sort_keys=True))
    else:
        _print_diags(outcome)
    return exit_code


def cmd_patch(args) -> int:
    paths = _paths(args)
    root = source_root(paths)
    options = _options(args, fmt=bool(args.apply), test=bool(args.apply), promote=bool(args.apply))
    outcome = analyze(paths, options)
    if args.certificate and not args.apply:
        return _patch_failure(args, outcome, root, "`--certificate` requires `--apply`", 2)
    try:
        data = load_patch(Path(args.patch))
    except PatchError as exc:
        return _patch_failure(args, outcome, root, exc.message, exc.exit_code)
    try:
        parsed = parse_patch(data)
    except PatchError as exc:
        return _patch_failure(args, outcome, root, exc.message, exc.exit_code)

    doc = check_patch(
        outcome,
        parsed,
        root=root,
        options=options,
        run_tests=bool(args.apply),
        seed=args.seed,
        paths=paths,
    )
    exit_code = doc.get("_exit", 1 if not doc["ok"] else 0)
    applied = False
    if doc.get("ok") and args.apply:
        try:
            apply_patch(parsed, doc, root=root)
            applied = True
            exit_code = 0
        except PatchError as exc:
            outcome.sink.error(exc.code, exc.message, _first_span(outcome))
            doc["ok"] = False
            doc["diagnostics"] = relative_diagnostics(outcome, root)
            exit_code = exc.exit_code
    finalize_patch(doc, applied)
    certificate = None
    if args.certificate:
        certificate = Path(args.certificate)
        try:
            certificate.parent.mkdir(parents=True, exist_ok=True)
            handle, tmp = tempfile.mkstemp(prefix=certificate.name + ".", dir=str(certificate.parent or Path(".")))
            with os.fdopen(handle, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(patch_public_doc(doc), indent=2, sort_keys=True) + "\n")
            os.replace(tmp, certificate)
        except OSError as exc:
            print(f"wrote the patched tree but cannot write certificate {certificate}: {exc}", file=sys.stderr)
            exit_code = 2
    public = patch_public_doc(doc)
    if args.json:
        print(json.dumps(public, indent=2, sort_keys=True))
    else:
        state = "applied" if public["applied"] else ("would apply" if public["ok"] else "rejected")
        print(f"patch {state}: ok={str(public['ok']).lower()} edits={len(public['edits'])}")
        if public["change_hash"]:
            print(f"change_hash {public['change_hash']}")
        if how_many := len(public["authority"]["added"]):
            print(f"authority added for {how_many} function(s)")
        if public["trust"]["added"]:
            print(f"trust added: {', '.join(public['trust']['added'])}")
        if public["obligations"]["changed"]:
            print(f"obligations changed: {', '.join(public['obligations']['changed'])}")
        if certificate is not None:
            print(f"certificate {certificate}")
        if not public["ok"]:
            _print_diags(outcome)
    return exit_code


ATTEST_REQUIRED = (
    "schema",
    "ok",
    "toolchain",
    "target",
    "seed",
    "source_hash",
    "artifact_hash",
    "lockfile_hash",
    "symbols",
    "capabilities",
    "policy",
    "unsafe",
    "foreign",
    "contracts",
    "tests",
    "checks",
    "attestation_hash",
    "diagnostics",
)


def _attest_outcome(paths: list[str], args, seed: int):
    outcome = analyze(paths, _options(args, fmt=True, test=True, promote=True))
    results: list[dict] = []
    if outcome.sink.ok:
        results = _run_tests(outcome, argparse.Namespace(seed=seed, filter=getattr(args, "filter", None)))
    return outcome, results


def _attest_diagnostic(outcome, root: Path, message: str) -> dict:
    sink = DiagnosticSink(max_errors=None)
    sink.error("E0906", message, _first_span(outcome))
    diag = sink.to_json(outcome.sources)["diagnostics"][0]
    diag["primary"] = {**diag["primary"], "file": display_path(diag["primary"]["file"], root)}
    diag.pop("line", None)
    diag.pop("column", None)
    return diag


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent or Path(".")))
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def cmd_attest(args) -> int:
    paths = _paths(args)
    root = source_root(paths)
    if args.out and args.verify:
        print("`--out` and `--verify` are mutually exclusive", file=sys.stderr)
        return 2

    record = None
    seed = args.seed
    if args.verify:
        try:
            record = json.loads(Path(args.verify).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"cannot read attestation {args.verify}: {exc}", file=sys.stderr)
            return 2
        missing = [key for key in ATTEST_REQUIRED if not isinstance(record, dict) or key not in record]
        if missing or record.get("schema") != "cerulean.attest.v1":
            print(
                f"malformed attestation {args.verify}: missing or invalid {', '.join(missing) or 'schema'}",
                file=sys.stderr,
            )
            return 2
        if isinstance(record.get("seed"), int):
            seed = record["seed"]

    outcome, results = _attest_outcome(paths, args, seed)
    proofs = prove_program(outcome.program) if outcome.sink.ok else []
    current = build_attestation(outcome, results, proofs, seed=seed, root=root)
    doc = current
    exit_code = 0 if current["ok"] else 1
    verification = None
    if args.verify:
        verification = verify_attestation(record, current)
        diagnostic = None
        if not verification["ok"]:
            names = ", ".join(mismatch["field"] for mismatch in verification["mismatches"])
            diagnostic = _attest_diagnostic(
                outcome,
                root,
                f"attestation does not match the current tree: {len(verification['mismatches'])} field(s) differ ({names})",
            )
        doc = with_verification(current, verification, diagnostic)
        exit_code = 0 if verification["ok"] else 1
    elif current["ok"] and args.out:
        try:
            _write_atomic(
                Path(args.out),
                json.dumps(current, indent=2, sort_keys=True) + "\n",
            )
        except OSError as exc:
            print(f"cannot write attestation {args.out}: {exc}", file=sys.stderr)
            return 2

    if args.json or (args.out and not args.verify):
        print(json.dumps(doc, indent=2, sort_keys=True))
    elif verification is not None:
        if verification["ok"]:
            print(f"attestation {doc['attestation_hash']} ok")
        else:
            print(f"verification failed: {len(verification['mismatches'])} mismatch(es)")
            for mismatch in verification["mismatches"]:
                print(f"  {mismatch['field']}")
    elif doc["ok"]:
        print(f"attestation {doc['attestation_hash']} ok")
    else:
        print("attestation refused: the tree is not green", file=sys.stderr)
        _print_diags(outcome)
    return exit_code


def _context_packet(outcome, symbol: str, budget: int | None):
    target = None
    for fn in outcome.program.functions.values():
        if fn.qualified == symbol or fn.name == symbol:
            target = fn
            break
    if target is None:
        raise KeyError(symbol)
    module = outcome.program.modules.get(target.module)
    source_text = module.source.text if module else ""
    contracts = {
        "requires": [contract_text(c.expr, source_text) for c in target.contracts if c.kind == "requires"],
        "ensures": [contract_text(c.expr, source_text) for c in target.contracts if c.kind == "ensures"],
    }
    selected_tests = [
        test for test in outcome.program.tests if test.module == target.module and target.name in test.name
    ]
    if not selected_tests:
        for test in outcome.program.tests:
            if test.module == target.module:
                for node in ast.walk(test.body):
                    if isinstance(node, ast.PathExpr) and node.path and node.path[0] == target.name:
                        selected_tests.append(test)
                        break
    test_names = [test.name for test in selected_tests]
    target_symbol_hash = None
    try:
        target_symbol_hash = symbol_hash(outcome, target.qualified)
    except KeyError:
        target_symbol_hash = None
    packet = {
        "symbol": target.qualified,
        "signature": fn_signature_text(target),
        "requires": contracts["requires"],
        "ensures": contracts["ensures"],
        "capabilities": sorted(outcome.program.capabilities.get(target.qualified, set())),
        "callers": sorted(outcome.program.callers.get(target.qualified, set())),
        "callees": sorted(outcome.program.call_graph.get(target.qualified, set())),
        "tests": sorted(set(test_names)),
        "source_hash": "sha256:" + hashlib.sha256(module.source.data).hexdigest() if module else "",
        "program_hash": trust_program_source_hash(outcome),
        "symbol_hash": target_symbol_hash,
        "test_hashes": {
            test_symbol(test): test_hash(outcome, test) for test in selected_tests
        },
        "open_diagnostics": [
            d.code
            for d in outcome.sink.diagnostics
            if target.span is not None and d.primary.file == target.span.file and not outcome.sink.ok
        ],
    }
    if budget:
        while len(json.dumps(packet)) // 4 > budget:
            if packet.get("test_hashes"):
                packet["test_hashes"].popitem()
                continue
            changed = False
            for key in ("tests", "callers", "callees", "ensures", "requires"):
                if packet.get(key):
                    packet[key] = packet[key][:-1]
                    changed = True
                    break
            if not changed:
                break
    return packet


def cmd_context(args) -> int:
    try:
        outcome = analyze(_paths(args), _options(args, fmt=False))
        if not outcome.sink.ok:
            return _fail(outcome, False)
        packet = _context_packet(outcome, args.symbol, args.budget)
    except KeyError:
        print(f"unknown symbol `{args.symbol}`", file=sys.stderr)
        return 1
    if args.format == "markdown":
        print(f"# {packet['symbol']}\n")
        print("```cerulean")
        print(packet["signature"])
        for req in packet["requires"]:
            print(f"  requires {req}")
        for ens in packet["ensures"]:
            print(f"  ensures {ens}")
        print("```\n")
        print(f"- capabilities: {', '.join(packet['capabilities']) or '-'}")
        print(f"- callers: {', '.join(packet['callers']) or '-'}")
        print(f"- callees: {', '.join(packet['callees']) or '-'}")
        print(f"- tests: {', '.join(packet['tests']) or '-'}")
    else:
        print(json.dumps(packet, indent=2, sort_keys=True))
    return 0


def cmd_impact(args) -> int:
    try:
        proc = subprocess.run(
            ["git", "diff", "--name-only", args.since],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        print(f"git is unavailable: {exc}", file=sys.stderr)
        return 1
    if proc.returncode != 0:
        print(proc.stderr.strip() or "git diff failed", file=sys.stderr)
        return 1
    changed_files = [line for line in proc.stdout.splitlines() if line.endswith(".ceru")]
    outcome = analyze(_paths(args), _options(args, fmt=False))
    changed_modules = set()
    for path in changed_files:
        for mod in outcome.program.modules.values():
            if os.path.abspath(mod.path) == os.path.abspath(path):
                changed_modules.add(mod.name)
    changed_symbols = set()
    for mod_name in changed_modules:
        mod = outcome.program.modules.get(mod_name)
        if mod:
            changed_symbols.update(sym.qualified for sym in mod.symbols.values() if hasattr(sym, "qualified"))
    affected_callers = set()
    affected_tests = set()
    for symbol in changed_symbols:
        affected_callers.update(outcome.program.callers.get(symbol, set()))
    for test in outcome.program.tests:
        if test.module in changed_modules:
            affected_tests.add(test.name)
        else:
            for node in ast.walk(test.body):
                if isinstance(node, ast.PathExpr) and node.path and any(
                    s.endswith("." + node.path[0]) for s in changed_symbols
                ):
                    affected_tests.add(test.name)
                    break
    payload = {
        "schema": "cerulean.impact.v1",
        "since": args.since,
        "changed_files": sorted(changed_files),
        "changed_modules": sorted(changed_modules),
        "changed_symbols": sorted(changed_symbols),
        "callers": sorted(affected_callers),
        "affected_tests": sorted(affected_tests),
        "capability_changes": {
            fn: sorted(outcome.program.capabilities.get(fn, set()))
            for fn in sorted(changed_symbols)
            if fn in outcome.program.capabilities
        },
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_audit(args) -> int:
    outcome = analyze(_paths(args), _options(args, fmt=False))
    if not outcome.sink.ok:
        return _fail(outcome, args.json)
    foreign = []
    asm = []
    for name, fi in sorted(outcome.program.foreigns.items()):
        foreign.append(
            {
                "symbol": name,
                "abi": fi.abi,
                "functions": sorted(fi.functions),
                "trust": "native" if fi.abi.lower() != "wasm" else "sandbox",
            }
        )
        for block in fi.code:
            if block.lang == "Asm":
                asm.append({"foreign": name, "span": _span_dict(block.span)})
    payload = {
        "schema": "cerulean.audit.v1",
        "unsafe": [
            {"function": fn, "reason": reason, "span": _span_dict(span)}
            for fn, reason, span in outcome.program.unsafe_sites
        ],
        "foreign": foreign,
        "asm": asm,
        "capabilities": {
            fn: sorted(caps) for fn, caps in sorted(outcome.program.capabilities.items())
        },
        "policy": {
            "deny": sorted(outcome.program.policy_deny),
            "require_least_authority": outcome.program.policy_least_authority,
        },
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for item in payload["unsafe"]:
            print(f"unsafe {item['function']}: {item['reason']} ({item['span']['file']}:{item['span']['start']})")
        for item in payload["foreign"]:
            print(f"foreign {item['symbol']} ({item['abi']}, {item['trust']}): {', '.join(item['functions'])}")
        for item in payload["asm"]:
            print(f"asm in {item['foreign']}")
    return 0


def _span_dict(span: Span) -> dict:
    return {"file": span.file, "start": span.start, "end": span.end}


def _first_span(outcome) -> Span:
    for mod in sorted(outcome.program.modules.values(), key=lambda m: m.name):
        return Span(mod.path, 0, 0)
    for path in outcome.sources.sources:
        return Span(path, 0, 0)
    return Span(".", 0, 0)


def _checkpoint_files(outcome) -> dict[str, str]:
    files = {}
    for mod in outcome.program.modules.values():
        files[mod.path] = mod.source.text
    return files


def cmd_checkpoint(args) -> int:
    outcome, results = _verify_outcome(args)
    report = verify_report(outcome, results)
    if not report["ok"]:
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            print("checkpoint refused: verification is not green", file=sys.stderr)
            _print_diags(outcome)
        return 1
    digest = hashlib.sha256()
    files = _checkpoint_files(outcome)
    for path in sorted(files):
        digest.update(path.encode())
        digest.update(b"\0")
        digest.update(files[path].encode())
        digest.update(b"\0")
    cp_id = digest.hexdigest()[:16]
    record = {
        "schema": "cerulean.checkpoint.v1",
        "id": cp_id,
        "reason": args.reason or "",
        "source_hash": "sha256:" + digest.hexdigest(),
        "artifact_hash": program_artifact_hash(outcome),
        "files": files,
        "report": report,
    }
    out_dir = Path(CHECKPOINT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{cp_id}.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({"schema": "cerulean.checkpoint.v1", "id": cp_id, "path": str(path)}, indent=2, sort_keys=True))
    else:
        print(f"checkpoint {cp_id} at {path}")
    return 0


def cmd_restore(args) -> int:
    path = Path(CHECKPOINT_DIR) / f"{args.id}.json"
    if not path.is_file():
        print(f"unknown checkpoint `{args.id}`", file=sys.stderr)
        return 1
    record = json.loads(path.read_text(encoding="utf-8"))
    dirty = []
    for filename, content in record.get("files", {}).items():
        p = Path(filename)
        if p.is_file():
            try:
                if p.read_text(encoding="utf-8") != content:
                    dirty.append(filename)
            except OSError:
                dirty.append(filename)
        else:
            dirty.append(filename)
    if dirty and not args.force:
        print("refusing to overwrite a dirty worktree: " + ", ".join(sorted(dirty)), file=sys.stderr)
        return 1
    for filename, content in record.get("files", {}).items():
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        Path(filename).write_text(content, encoding="utf-8")
    print(f"restored checkpoint {args.id}")
    return 0


def cmd_doctor(args) -> int:
    tools = {
        "python": sys.version.split()[0],
        "target": target_triple(),
        "gcc": shutil.which("gcc") or "missing",
        "g++": shutil.which("g++") or "missing",
        "llc": shutil.which("llc") or "missing",
        "opt": shutil.which("opt") or "missing",
        "rustc": shutil.which("rustc") or "missing",
    }
    payload = {
        "schema": "cerulean.doctor.v1",
        "toolchain": TOOLCHAIN,
        "tools": tools,
        "supported": {
            "levels": [
                "Level 0 (lexer/parser/formatter) — implemented",
                "Level 1 (names/types) — implemented subset",
                "Level 2 (ownership) — implemented subset",
                "Level 3 (contracts/capabilities) — implemented subset",
                "Level 4 (C/C++ FFI) — C and C++ implemented; Rust/asm execution partial",
                "Level 5 (build) — LLVM IR executable generation, C backend, typed IR and hashes",
                "Level 6 (agent protocol) — subset",
            ],
            "native_backend": True,
            "interpreter": True,
        },
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for key, value in tools.items():
            print(f"{key}: {value}")
        for level in payload["supported"]["levels"]:
            print(f"  {level}")
    return 0


def _type_at(program, file: str, position: int):
    best = None
    best_size = None
    for mod in program.modules.values():
        if os.path.abspath(mod.path) != os.path.abspath(file):
            continue
        for node in ast.walk(mod.ast):
            if isinstance(node, ast.Expr) and hasattr(node, "ty"):
                if node.span.start <= position <= node.span.end:
                    size = node.span.end - node.span.start
                    if best is None or size < best_size:
                        best = node
                        best_size = size
    if best is None:
        return None
    from .types import display_type

    return display_type(best.ty)


def cmd_agent(args) -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}))
            sys.stdout.flush()
            continue
        req_id = request.get("id")
        method = request.get("method", "")
        params = request.get("params") or {}
        try:
            result = _agent_method(method, params)
            print(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}, sort_keys=True))
        except Exception as exc:
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": str(exc)},
                    },
                    sort_keys=True,
                )
            )
        sys.stdout.flush()
    return 0


def _agent_method(method: str, params: dict):
    paths = params.get("paths") or ["."]
    if method == "check":
        outcome = analyze(paths, _options_from_params(params, fmt=False))
        return outcome.diagnostics_json()
    if method == "verify":
        outcome = analyze(paths, _options_from_params(params, fmt=True, test=True))
        tests = _run_tests(outcome, argparse.Namespace(seed=params.get("seed", 0), filter=None)) if outcome.sink.ok else []
        return verify_report(outcome, tests, certificate=bool(params.get("certificate")))
    if method == "context":
        outcome = analyze(paths, _options_from_params(params, fmt=False))
        return _context_packet(outcome, params.get("symbol", ""), params.get("budget"))
    if method == "capabilities":
        outcome = analyze(paths, _options_from_params(params, fmt=False))
        return _caps_payload(outcome)
    if method == "type_at":
        outcome = analyze(paths, _options_from_params(params, fmt=False))
        return {"type": _type_at(outcome.program, params.get("file", ""), int(params.get("position", 0)))}
    if method == "borrow_state":
        return {"borrows": {}, "note": "flow-sensitive borrow state is available through diagnostics; position queries are not yet exposed"}
    if method == "valid_next":
        return _valid_next(params)
    if method == "explain":
        catalog = _catalog()
        return catalog.get(str(params.get("code", "")).upper())
    if method == "fix":
        outcome = analyze(paths, _options_from_params(params, fmt=False))
        fixes = _collect_fixes(outcome)
        return {
            "fixes": [
                {"code": d.code, "title": f.title, "confidence": f.confidence, "semantics_preserving": f.semantics_preserving}
                for d, f in fixes
            ]
        }
    if method == "impact":
        # Reuse the CLI logic in a simplified form.
        proc = subprocess.run(["git", "diff", "--name-only", params.get("since", "HEAD")], capture_output=True, text=True)
        return {"changed_files": [l for l in proc.stdout.splitlines() if l.endswith(".ceru")]}
    raise ValueError(f"unknown method `{method}`")


def _options_from_params(params: dict, *, fmt: bool, test: bool = False):
    return CheckOptions(
        target=params.get("target"),
        features=set(params.get("features") or []),
        test=test,
        check_format=fmt,
        policy_deny=set(params.get("deny") or []),
        max_errors=params.get("max_errors"),
        promote_warnings=fmt,
    )


def _valid_next(params: dict) -> dict:
    file = params.get("file")
    position = int(params.get("position", 0))
    if not file or not Path(file).is_file():
        raise ValueError("valid_next requires an existing `file` and `position`")
    from .lexer import tokenize
    from .parser import parse_source
    from .source import Source

    source = Source(file, Path(file).read_bytes())
    sink = DiagnosticSink(max_errors=None)
    tokens, _ = tokenize(source, sink)
    before = [t for t in tokens if t.end <= position]
    last = before[-1] if before else None
    state = "expr.start"
    categories = ["identifier", "literal", "(", "[", "if", "match", "unsafe"]
    if last is not None:
        if last.value in ("=", "+", "-", "*", "/", "%", "==", "!=", "&&", "||", "??"):
            state = "expr.after_operator"
        elif last.value in ("let", "var", "return"):
            state = "expr.start"
        elif last.value == "(":
            state = "expr.start"
        elif last.value == ".":
            state = "postfix.field"
            categories = ["identifier"]
        elif last.value == "->":
            state = "type.start"
            categories = ["type"]
        elif last.value == "{":
            state = "stmt.start"
            categories = ["let", "var", "if", "while", "for", "return", "identifier"]
        elif last.value == ";":
            state = "stmt.start"
    symbols = []
    outcome = None
    try:
        outcome = analyze([file], CheckOptions(check_format=False, max_errors=None))
        if outcome.sink.ok:
            for mod in outcome.program.modules.values():
                if os.path.abspath(mod.path) == os.path.abspath(file):
                    symbols = sorted(mod.symbols)
                    break
    except Exception:
        pass
    expected = None
    if outcome is not None:
        expected = _type_at(outcome.program, file, position)
    return {
        "file": file,
        "position": position,
        "grammar_state": state,
        "valid_categories": categories,
        "expected_types": [expected] if expected else [],
        "borrow_state": {},
        "symbols": symbols,
    }


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ceru", description="Cerulean reference compiler")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, fmt_default=False):
        p.add_argument("paths", nargs="*", help="files or directories")
        p.add_argument("--json", action="store_true")
        p.add_argument("--target")
        p.add_argument("--feature", action="append")
        p.add_argument("--debug", action="store_true")
        p.add_argument("--max-errors", type=int, default=None)
        p.add_argument("--deny", action="append")
        p.add_argument("--least-authority", action="store_true")
        p.add_argument("--manifest", help="explicit cerulean.toml package manifest")

    p = sub.add_parser("check", help="parse and check")
    common(p)

    p = sub.add_parser("fmt", help="format source canonically")
    p.add_argument("paths", nargs="*")
    p.add_argument("--check", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("run", help="check and run main")
    common(p)
    p.add_argument("--native", action="store_true", help="build and run the native executable")
    p.add_argument("--release", action="store_true", help="use wrapping arithmetic in optimized native builds")
    p.add_argument("--backend", choices=["llvm", "c", "wasm"], default="llvm")
    p.add_argument("program_args", nargs="*")

    p = sub.add_parser("test", help="check and run tests")
    common(p)
    p.add_argument("--filter")
    p.add_argument("--seed", type=int, default=0)

    p = sub.add_parser("verify", help="the single verification gate")
    common(p)
    p.add_argument("--certificate")
    p.add_argument("--filter")
    p.add_argument("--seed", type=int, default=0)

    p = sub.add_parser("build", help="check and build a native executable")
    common(p)
    p.add_argument("--out")
    p.add_argument("--emit", choices=["exe", "native", "c", "llvm", "wasm", "ir"])
    p.add_argument("--backend", choices=["llvm", "c", "wasm"], default="llvm")
    p.add_argument("--cc")
    p.add_argument("--keep-c", action="store_true")
    p.add_argument("--keep-ir", action="store_true")
    p.add_argument("--repro", action="store_true")
    p.add_argument("--release", action="store_true", help="use wrapping arithmetic in optimized native builds")

    p = sub.add_parser("prove", help="prove contract clauses over linear arithmetic")
    common(p)

    p = sub.add_parser("add", help="add a local dependency to the manifest")
    p.add_argument("name")
    p.add_argument("path", nargs="?")
    p.add_argument("--dependency-path", dest="dependency_path")
    p.add_argument("--version", default="")
    p.add_argument("--hash", default="")
    p.add_argument("--manifest")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("remove", help="remove a dependency from the manifest")
    p.add_argument("name")
    p.add_argument("path", nargs="?")
    p.add_argument("--manifest")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("update", help="refresh the lockfile from the manifest")
    p.add_argument("path", nargs="?")
    p.add_argument("--manifest")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("lock", help="resolve and write a deterministic lockfile")
    p.add_argument("path", nargs="?")
    p.add_argument("--manifest")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("vendor", help="copy local dependencies into vendor/")
    p.add_argument("path", nargs="?")
    p.add_argument("--manifest")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("fix", help="apply structured fixes")
    common(p)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--safe", action="store_true")
    p.add_argument("--all", action="store_true")

    p = sub.add_parser("explain", help="explain a diagnostic code")
    p.add_argument("code", nargs="?")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("caps", help="capability graph")
    common(p)

    p = sub.add_parser("context", help="emit a context packet")
    p.add_argument("paths", nargs="*")
    p.add_argument("--for", dest="symbol", default="")
    p.add_argument("--budget", type=int)
    p.add_argument("--format", choices=["json", "markdown"], default="json")

    p = sub.add_parser("identity", help="content-addressed semantic identity")
    common(p)
    p.add_argument("--for", dest="symbol", default=None)
    p.add_argument("--all", action="store_true", help="include private items and foreign declarations")

    p = sub.add_parser("slice", help="emit a proven-complete semantic slice")
    common(p)
    p.add_argument("--for", dest="symbol", required=True)
    p.add_argument("--budget", type=int)
    p.add_argument("--tests", action="store_true", help="include associated test declarations")
    p.add_argument("--out")
    p.add_argument("--require-complete", action="store_true")

    p = sub.add_parser("patch", help="check or apply a semantic patch")
    common(p)
    p.add_argument("--patch", required=True, help="patch document (JSON)")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--certificate")
    p.add_argument("--seed", type=int, default=0)

    p = sub.add_parser("attest", help="deterministic whole-program attestation")
    common(p)
    p.add_argument("--out")
    p.add_argument("--verify")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--filter")

    p = sub.add_parser("impact", help="semantic impact set")
    p.add_argument("paths", nargs="*")
    p.add_argument("--since", default="HEAD")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("audit", help="unsafe/foreign/capability inventory")
    common(p)

    p = sub.add_parser("checkpoint", help="create a verified snapshot")
    p.add_argument("paths", nargs="*")
    p.add_argument("--reason", default="")
    p.add_argument("--json", action="store_true")
    p.add_argument("--seed", type=int, default=0)

    p = sub.add_parser("restore", help="restore a checkpoint")
    p.add_argument("id")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("doctor", help="toolchain status")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("agent", help="JSON-RPC server over stdio")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command
    handlers = {
        "check": cmd_check,
        "fmt": cmd_fmt,
        "run": cmd_run,
        "test": cmd_test,
        "verify": cmd_verify,
        "build": cmd_build,
        "prove": cmd_prove,
        "lock": cmd_lock,
        "vendor": cmd_vendor,
        "add": cmd_add,
        "remove": cmd_remove,
        "update": cmd_update,
        "fix": cmd_fix,
        "explain": cmd_explain,
        "caps": cmd_caps,
        "identity": cmd_identity,
        "slice": cmd_slice,
        "patch": cmd_patch,
        "attest": cmd_attest,
        "context": cmd_context,
        "impact": cmd_impact,
        "audit": cmd_audit,
        "checkpoint": cmd_checkpoint,
        "restore": cmd_restore,
        "doctor": cmd_doctor,
        "agent": cmd_agent,
    }
    return handlers[command](args)
