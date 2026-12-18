"""Native C backend for the reference compiler.

The backend emits a self-contained C11 (GNU statement-expression) program and
compiles it with the host C compiler. It is deliberately a bring-up backend:
values use the dynamic runtime in ``runtime/cruntime.c`` so generics and
``unknown`` narrowing have one representation, while control flow, functions,
methods, structs, enums, contracts, and C FFI are compiled to actual native
functions and calls.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import ast
from .interp import decode_escapes
from .model import ConstInfo, FnInfo, ForeignInfo, ProgramInfo, TypeDef
from .diag import target_triple
from .pkgconfig import flags as pkg_config_flags
from .source import Span
from .types import (
    BOOL,
    INTEGER_TYPES,
    TEXT,
    Type,
    display_type,
)

_RUNTIME_DIR = Path(__file__).resolve().parents[3] / "runtime"


class BackendError(Exception):
    def __init__(self, message: str, span: Span | None = None, code: str = "E0809"):
        super().__init__(message)
        self.message = message
        self.span = span
        self.code = code


@dataclass
class CProgram:
    source: str
    libs: list[str] = field(default_factory=list)
    cxx_sources: list[str] = field(default_factory=list)
    source_hash: str = ""
    artifact_hash: str = ""

    @property
    def c_hash(self) -> str:
        return "sha256:" + hashlib.sha256(self.source.encode("utf-8")).hexdigest()


@dataclass
class BuildResult:
    executable: Path
    manifest: dict
    c_program: CProgram


def _sanitize(text: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_]", "_", text)
    if not text or text[0].isdigit():
        text = "_" + text
    return text


def _c_string(text: str) -> str:
    raw = text.encode("utf-8")
    out = ['"']
    for b in raw:
        if b == 34:
            out.append('\\"')
        elif b == 92:
            out.append("\\\\")
        elif 32 <= b < 127:
            out.append(chr(b))
        else:
            out.append("\\%03o" % b)
    out.append('"')
    return "".join(out)


def _c_float(value: float) -> str:
    text = repr(value)
    if text in ("inf", "-inf", "nan"):
        return {"inf": "INFINITY", "-inf": "-INFINITY", "nan": "NAN"}[text]
    if "e" not in text.lower() and "." not in text:
        text += ".0"
    return text


def _type_name(ty: Type) -> str:
    return display_type(ty)


def _short_type(td: TypeDef | None, fallback: str = "") -> str:
    return td.short if td is not None else fallback


class CGenerator:
    def __init__(self, program: ProgramInfo):
        self.program = program
        self.lines: list[str] = []
        self.tmp = 0
        self.label_counter = 0
        self.scopes: list[dict[str, tuple[str, bool]]] = []
        self.fn_names: dict[str, str] = {}
        self.static_names: dict[str, str] = {}
        self.static_inits: list[str] = []
        self.current_fn: FnInfo | None = None
        self.ret_var = "cr_ret"
        self.end_label = "cr_fn_end"
        self.old_vars: dict[int, str] = {}
        self.const_stack: set[str] = set()
        self.closure_names: dict[int, str] = {}
        self.closure_exprs: list[ast.ClosureExpr] = []
        self.main_fn: FnInfo | None = None
        self.libs: set[str] = set()
        self.cxx_sources: list[str] = []

    # -- naming -------------------------------------------------------
    def fresh(self, prefix: str = "tmp") -> str:
        self.tmp += 1
        return f"cr_{prefix}_{self.tmp}"

    def fresh_label(self, prefix: str = "label") -> str:
        self.label_counter += 1
        return f"cr_{prefix}_{self.label_counter}"

    def fn_name(self, fn: FnInfo) -> str:
        name = self.fn_names.get(fn.qualified)
        if name is None:
            raise BackendError(f"no native name for function `{fn.qualified}`", fn.span)
        return name

    def assign_names(self) -> None:
        seen: set[str] = set()
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None or fn.is_foreign:
                continue
            base = "ceru_fn_" + _sanitize(fn.qualified)
            name = base
            n = 2
            while name in seen:
                name = f"{base}_{n}"
                n += 1
            seen.add(name)
            self.fn_names[fn.qualified] = name
        for idx, info in enumerate(sorted(self.program.statics.values(), key=lambda c: c.qualified)):
            self.static_names[info.qualified] = f"cr_static_{idx}_{_sanitize(info.qualified)}"

    def assign_closures(self) -> None:
        seen: set[int] = set()
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None:
                continue
            for node in ast.walk(fn.decl.body):
                if isinstance(node, ast.ClosureExpr) and id(node) not in seen:
                    seen.add(id(node))
                    self.closure_exprs.append(node)
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            for node in ast.walk(info.value):
                if isinstance(node, ast.ClosureExpr) and id(node) not in seen:
                    seen.add(id(node))
                    self.closure_exprs.append(node)
        for info in sorted(self.program.consts.values(), key=lambda c: c.qualified):
            for node in ast.walk(info.value):
                if isinstance(node, ast.ClosureExpr) and id(node) not in seen:
                    seen.add(id(node))
                    self.closure_exprs.append(node)
        for i, node in enumerate(self.closure_exprs):
            self.closure_names[id(node)] = f"ceru_closure_{i}"

    def find_main(self) -> FnInfo:
        candidates = [
            fn
            for fn in self.program.functions.values()
            if fn.name == "main" and fn.decl is not None and not fn.is_foreign
        ]
        if not candidates:
            raise BackendError("a native executable requires a `main` function", None, "E0806")
        candidates.sort(key=lambda f: f.qualified)
        if len(candidates) > 1:
            # Prefer the declared entry module when there is one, otherwise the
            # first deterministic qualified name.
            for fn in candidates:
                if fn.module == self.program.entry_module:
                    return fn
        return candidates[0]

    # -- scopes -------------------------------------------------------
    def push_scope(self) -> None:
        self.scopes.append({})

    def pop_scope(self) -> None:
        self.scopes.pop()

    def declare(self, name: str, cname: str, ref: bool = False) -> None:
        self.scopes[-1][name] = (cname, ref)

    def lookup(self, name: str) -> tuple[str, bool] | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def var_expr(self, name: str) -> str:
        found = self.lookup(name)
        if found is None:
            raise BackendError(f"unbound local `{name}` in native code generation")
        cname, ref = found
        return f"(*{cname})" if ref else cname

    # -- errors -------------------------------------------------------
    def unsupported(self, message: str, span: Span | None = None) -> None:
        raise BackendError(message, span, "E0809")

    # -- top-level emission ------------------------------------------
    def generate(self) -> CProgram:
        self.assign_names()
        self.assign_closures()
        self.main_fn = self.find_main()
        header = (_RUNTIME_DIR / "cruntime.h").read_text(encoding="utf-8")
        impl = (_RUNTIME_DIR / "cruntime.c").read_text(encoding="utf-8")
        impl = impl.replace('#include "cruntime.h"\n', "")
        out: list[str] = [
            "/* generated by the Cerulean C backend; do not edit */",
            header,
            impl,
            "#include <string.h>",
            "#include <stdio.h>",
            "",
        ]
        out.extend(self.emit_foreign())
        out.extend(self.emit_static_globals())
        out.extend(self.emit_forward_decls())
        out.extend(self.emit_closure_forward_decls())
        out.extend(self.emit_closure_defs())
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None or fn.is_foreign or fn.qualified not in self.fn_names:
                continue
            out.extend(self.emit_function(fn))
        out.extend(self.emit_static_init())
        out.extend(self.emit_c_main())
        source = "\n".join(out) + "\n"
        cprog = CProgram(source, sorted(self.libs), list(self.cxx_sources))
        cprog.source_hash = "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()
        cprog.artifact_hash = self.artifact_hash(cprog.source_hash)
        return cprog

    def artifact_hash(self, c_hash: str) -> str:
        h = hashlib.sha256()
        h.update(b"cerulean.c-backend.v1\0")
        h.update(c_hash.encode())
        h.update(b"\0")
        h.update("|".join(sorted(self.libs)).encode())
        h.update(b"\0")
        for cxx in self.cxx_sources:
            h.update(hashlib.sha256(cxx.encode()).hexdigest().encode())
            h.update(b"\0")
        for runtime in ("cruntime.h", "cruntime.c"):
            h.update(hashlib.sha256((_RUNTIME_DIR / runtime).read_bytes()).hexdigest().encode())
            h.update(b"\0")
        return "sha256:" + h.hexdigest()

    def emit_foreign(self) -> list[str]:
        out: list[str] = []
        for name, fi in sorted(self.program.foreigns.items()):
            abi = (fi.abi or "").lower()
            if abi == "intrinsic":
                continue
            if abi not in ("c", "c++"):
                self.unsupported(
                    f"native backend supports C foreign modules only; `{name}` uses `{fi.abi}`",
                    fi.decl.span if fi.decl is not None else None,
                )
            if abi == "c":
                out.append("#include <stdint.h>")
                out.append("#include <stddef.h>")
                for include in fi.includes:
                    inc = include.strip()
                    if inc.startswith("<") or inc.startswith('"'):
                        out.append(f"#include {inc}")
                    else:
                        out.append(f"#include <{inc}>")
            for link in fi.links:
                lib = link.strip()
                if lib:
                    self.libs.add(lib)
            if abi == "c++":
                cxx = ["/* generated C++ foreign module */"]
                for include in fi.includes:
                    inc = include.strip()
                    if inc.startswith("<") or inc.startswith('"'):
                        cxx.append(f"#include {inc}")
                    else:
                        cxx.append(f"#include <{inc}>")
                for block in fi.code:
                    if block.lang.lower() not in ("c++", "cpp"):
                        self.unsupported(
                            f"C++ foreign module `{name}` contains `{block.lang}` code",
                            block.span,
                        )
                    cxx.append(block.body)
                    cxx.append("")
                self.cxx_sources.append("\n".join(cxx))
            else:
                for block in fi.code:
                    if block.lang.lower() not in ("c",):
                        self.unsupported(
                            f"native backend cannot compile `{block.lang}` foreign code",
                            block.span,
                        )
                    out.append(block.body)
                    out.append("")
            for fn in sorted(fi.functions.values(), key=lambda f: f.name):
                out.append(self.foreign_prototype(fn))
            out.append("")
        return out

    def foreign_prototype(self, fn: FnInfo) -> str:
        params = []
        for p in fn.params:
            params.append(self.ffi_ctype(p.ty))
        return f"extern {self.ffi_ctype(fn.ret)} {fn.name}({', '.join(params) if params else 'void'});"

    def ffi_ctype(self, ty: Type) -> str:
        if ty.kind == "unit":
            return "void"
        if ty.kind == "prim":
            table = {
                "bool": "int",
                "char": "unsigned int",
                "i8": "int8_t",
                "i16": "int16_t",
                "i32": "int32_t",
                "i64": "int64_t",
                "u8": "uint8_t",
                "u16": "uint16_t",
                "u32": "uint32_t",
                "u64": "uint64_t",
                "isize": "intptr_t",
                "usize": "size_t",
                "f32": "float",
                "f64": "double",
                "Text": "const char *",
                "Bytes": "void *",
            }
            if ty.name in table:
                return table[ty.name]
        if ty.kind == "ptr":
            return "void *"
        self.unsupported(f"FFI type `{display_type(ty)}` is not supported by the native backend")
        return "void *"

    def emit_static_globals(self) -> list[str]:
        out: list[str] = []
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            cname = self.static_names.get(info.qualified)
            if cname:
                out.append(f"static CrValue {cname};")
        if out:
            out.append("")
        return out

    def emit_static_init(self) -> list[str]:
        out: list[str] = ["static void cr_init_globals(void) {"]
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            cname = self.static_names.get(info.qualified)
            if cname:
                self.push_scope()
                out.append(f"  {cname} = {self.emit_expr(info.value)};")
                self.pop_scope()
        out.append("}")
        return out

    def closure_captures(self, node: ast.ClosureExpr) -> list[str]:
        caps = list(getattr(node, "captures", []))
        for child in ast.walk(node.body):
            use_self = isinstance(child, ast.SelfExpr) or (
                isinstance(child, ast.PathExpr) and child.path and child.path[0] == "self"
            )
            if use_self and self.lookup("self") is not None and "self" not in caps:
                caps.append("self")
        return caps

    def emit_closure_forward_decls(self) -> list[str]:
        out: list[str] = []
        for node in self.closure_exprs:
            name = self.closure_names[id(node)]
            out.append(f"static CrValue {name}(CrValue *args, size_t argc, CrValue env);")
        if out:
            out.append("")
        return out

    def emit_closure_defs(self) -> list[str]:
        out: list[str] = []
        for node in self.closure_exprs:
            name = self.closure_names[id(node)]
            saved = (self.ret_var, self.end_label, self.scopes, self.old_vars, self.current_fn)
            self.ret_var = "cr_ret"
            self.end_label = self.fresh_label("closure_end")
            self.old_vars = {}
            self.current_fn = None
            self.scopes = [{}]
            out.append(f"static CrValue {name}(CrValue *args, size_t argc, CrValue env) {{")
            out.append("  (void)args; (void)argc; (void)env;")
            out.append("  CrValue cr_ret = cr_unit();")
            params = {p.name for p in node.params}
            for i, param in enumerate(node.params):
                cname = self.fresh("param_" + _sanitize(param.name))
                out.append(f"  CrValue {cname} = argc > {i} ? args[{i}] : cr_unit();")
                self.declare(param.name, cname)
            for cap in self.closure_captures(node):
                if cap in params:
                    continue
                cname = self.fresh("cap_" + _sanitize(cap))
                out.append(f"  CrValue {cname} = cr_field(env, {_c_string(cap)});")
                self.declare(cap, cname)
            self.push_scope()
            body = self.emit_expr(node.body)
            self.pop_scope()
            out.append(f"  cr_ret = {body};")
            out.append(f"  if (0) goto {self.end_label};")
            out.append(f"  {self.end_label}: ;")
            out.append("  return cr_ret;")
            out.append("}")
            out.append("")
            self.ret_var, self.end_label, self.scopes, self.old_vars, self.current_fn = saved
        return out

    def emit_forward_decls(self) -> list[str]:
        out: list[str] = []
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None or fn.is_foreign or fn.qualified not in self.fn_names:
                continue
            params = [self.param_decl(p, i) for i, p in enumerate(fn.params)]
            out.append(f"static CrValue {self.fn_name(fn)}({', '.join(params) if params else 'void'});")
        out.append("")
        return out

    def param_decl(self, param, index: int) -> str:
        name = f"p_{index}_{_sanitize(param.name)}"
        return f"CrValue *{name}" if param.mode == "inout" else f"CrValue {name}"

    def emit_c_main(self) -> list[str]:
        main = self.main_fn
        assert main is not None
        params = []
        for p in main.params:
            if p.mode == "inout":
                self.unsupported("`inout` is not valid on `main`", p.span)
            params.append("cr_caps()" if p.ty.kind == "caps" else "cr_unit()")
        args = ", ".join(params) if params else ""
        call = f"{self.fn_name(main)}({args})"
        return [
            "int main(int argc, char **argv) {",
            "    cr_set_args(argc > 0 ? argc - 1 : 0, argc > 0 ? argv + 1 : argv);",
            "    cr_init_globals();",
            f"    CrValue cr_main_result = {call};",
            "    if (cr_main_result.tag == CR_OBJ && strcmp(cr_main_result.u.obj->type, \"Result\") == 0) {",
            "        if (strcmp(cr_main_result.u.obj->variant, \"Ok\") == 0) return 0;",
            "        CrStr *cr_main_error = cr_render(cr_main_result.u.obj->len ? cr_main_result.u.obj->fields[0] : cr_unit());",
            "        fprintf(stderr, \"\\nerror: %s\\n\", cr_main_error->data);",
            "        return 1;",
            "    }",
            "    return 0;",
            "}",
        ]

    # -- functions ----------------------------------------------------
    def emit_function(self, fn: FnInfo) -> list[str]:
        out: list[str] = [f"static CrValue {self.fn_name(fn)}({self.function_params(fn)}) {{"]
        self.current_fn = fn
        self.ret_var = "cr_ret"
        self.end_label = self.fresh_label("fn_end")
        self.old_vars = {}
        self.scopes = [{}]
        for i, p in enumerate(fn.params):
            self.declare(p.name, f"p_{i}_{_sanitize(p.name)}", p.mode == "inout")
        unchecked = any(a.name == "unchecked" for a in fn.attrs)
        out.append(f"  CrValue {self.ret_var} = cr_unit();")
        for i, p in enumerate(fn.params):
            out.append(f"  (void)p_{i}_{_sanitize(p.name)};")
        # old(...) is evaluated at function entry, before requires and body.
        old_lines: list[str] = []
        if not unchecked:
            for contract in fn.contracts:
                if contract.kind != "ensures":
                    continue
                for node in ast.walk(contract.expr):
                    if isinstance(node, ast.CallExpr) and getattr(node, "resolved_kind", "") == "old" and node.args:
                        arg = node.args[0].expr
                        if id(arg) in self.old_vars:
                            continue
                        cname = self.fresh("old")
                        self.old_vars[id(arg)] = cname
                        old_lines.append(f"  CrValue {cname} = {self.emit_expr(arg)};")
        out.extend(old_lines)
        if not unchecked:
            for contract in fn.contracts:
                if contract.kind == "requires":
                    out.append(f"  if (!cr_truth({self.emit_expr(contract.expr)})) cr_fail(\"R0001\", \"contract violated: `requires` in `{fn.name}`\");")
        self.push_scope()
        for stmt in fn.decl.body.statements:
            out.extend(self.emit_stmt(stmt))
        if fn.decl.body.tail is not None:
            out.append(f"  {self.ret_var} = {self.emit_expr(fn.decl.body.tail)};")
        self.pop_scope()
        out.append(f"  if (0) goto {self.end_label};")
        out.append(f"  {self.end_label}: ;")
        if not unchecked:
            for contract in fn.contracts:
                if contract.kind == "ensures":
                    out.append(f"  if (!cr_truth({self.emit_expr(contract.expr)})) cr_fail(\"R0001\", \"contract violated: `ensures` in `{fn.name}`\");")
        out.append(f"  return {self.ret_var};")
        out.append("}")
        out.append("")
        self.current_fn = None
        return out

    def function_params(self, fn: FnInfo) -> str:
        if not fn.params:
            return "void"
        return ", ".join(self.param_decl(p, i) for i, p in enumerate(fn.params))

    # -- statements ---------------------------------------------------
    def emit_block_stmts(self, block: ast.Block, *, new_scope: bool = True) -> list[str]:
        out: list[str] = []
        if new_scope:
            self.push_scope()
        for stmt in block.statements:
            out.extend(self.emit_stmt(stmt))
        if block.tail is not None:
            out.append(f"{self.emit_expr(block.tail)};")
        if new_scope:
            self.pop_scope()
        return out

    def emit_stmt(self, stmt: ast.Stmt) -> list[str]:
        if isinstance(stmt, ast.LetStmt):
            value = self.emit_expr(stmt.init) if stmt.init is not None else "cr_unit()"
            return self.bind_pattern(stmt.pattern, value)
        if isinstance(stmt, ast.VarStmt):
            value = self.emit_expr(stmt.init) if stmt.init is not None else "cr_unit()"
            return self.bind_name(stmt.name, value)
        if isinstance(stmt, ast.AssignStmt):
            ptr = self.lvalue_ptr(stmt.target)
            if ptr is None:
                self.unsupported("assignment target is not a supported place", stmt.target.span)
            rhs = self.emit_expr(stmt.value)
            if stmt.op == "=":
                loc = self.fresh("place")
                val = self.fresh("value")
                return [f"CrValue *{loc} = {ptr};", f"CrValue {val} = {rhs};", f"*{loc} = {val};"]
            op = stmt.op[:-1]
            loc = self.fresh("place")
            val = self.fresh("value")
            return [
                f"CrValue *{loc} = {ptr};",
                f"CrValue {val} = {rhs};",
                f"*{loc} = {self.emit_binary(op, f'*{loc}', val)};",
            ]
        if isinstance(stmt, ast.ExprStmt):
            return [f"{self.emit_expr(stmt.expr)};"]
        if isinstance(stmt, ast.WhileStmt):
            cond = self.emit_expr(stmt.cond)
            self.push_scope()
            body = self.emit_block_stmts(stmt.body, new_scope=False)
            self.pop_scope()
            return [f"while (cr_truth({cond})) {{", *["  " + line for line in body], "}"]
        if isinstance(stmt, ast.ForStmt):
            return self.emit_for(stmt)
        if isinstance(stmt, ast.LoopStmt):
            self.push_scope()
            body = self.emit_block_stmts(stmt.body, new_scope=False)
            self.pop_scope()
            return ["for (;;) {", *["  " + line for line in body], "}"]
        if isinstance(stmt, ast.ReturnStmt):
            value = self.emit_expr(stmt.value) if stmt.value is not None else "cr_unit()"
            return [f"{self.ret_var} = {value};", f"goto {self.end_label};"]
        if isinstance(stmt, ast.BreakStmt):
            return ["break;"]
        if isinstance(stmt, ast.ContinueStmt):
            return ["continue;"]
        if isinstance(stmt, ast.AssumeStmt):
            return [f"cr_assume({self.emit_expr(stmt.expr)});"]
        self.unsupported(f"statement `{type(stmt).__name__}` is not supported", stmt.span)
        return []

    def bind_name(self, name: str, value: str) -> list[str]:
        cname = self.fresh("v_" + _sanitize(name))
        self.declare(name, cname)
        return [f"CrValue {cname} = {value};"]

    def bind_pattern(self, pat: ast.Pattern, value: str, *, ref: bool = False) -> list[str]:
        if isinstance(pat, ast.WildcardPattern):
            return [f"(void)({value});"]
        if isinstance(pat, ast.BindingPattern):
            return self.bind_name(pat.name, value)
        if isinstance(pat, ast.PathPattern) and len(pat.path) == 1 and pat.fields is None and pat.positional is None:
            return self.bind_name(pat.path[0], value)
        if isinstance(pat, ast.TuplePattern):
            tmp = self.fresh("tuple")
            out = [f"CrValue {tmp} = {value};"]
            for i, item in enumerate(pat.elems):
                out.extend(self.bind_pattern(item, f"cr_item({tmp}, {i})"))
            return out
        if isinstance(pat, ast.PathPattern):
            tmp = self.fresh("pat")
            out = [f"CrValue {tmp} = {value};"]
            if pat.fields is not None:
                for fp in pat.fields:
                    fval = f"cr_field({tmp}, {_c_string(fp.name)})"
                    if fp.pattern is None:
                        out.extend(self.bind_name(fp.name, fval))
                    else:
                        out.extend(self.bind_pattern(fp.pattern, fval))
                return out
            if pat.positional is not None:
                # An unknown type pattern binds its payload; an enum
                # positional pattern binds positional fields.
                if len(pat.path) == 1 and pat.path[0] in {"Text", "Int", "Float", "Bool", "Bytes", "List", "Map"}:
                    payload = self.fresh("payload")
                    out.append(f"CrValue {payload} = cr_unknown_payload({tmp});")
                    if len(pat.positional) == 1:
                        out.extend(self.bind_pattern(pat.positional[0], payload))
                    return out
                for i, item in enumerate(pat.positional):
                    out.extend(self.bind_pattern(item, f"cr_item({tmp}, {i})"))
                return out
        if isinstance(pat, ast.LiteralPattern):
            return []
        self.unsupported(f"pattern `{type(pat).__name__}` is not supported", pat.span)
        return []

    def emit_for(self, stmt: ast.ForStmt) -> list[str]:
        it = self.fresh("iter")
        n = self.fresh("n")
        i = self.fresh("i")
        out = [f"CrValue {it} = {self.emit_expr(stmt.iter)};", f"size_t {n} = cr_iter_len({it});", f"for (size_t {i} = 0; {i} < {n}; {i}++) {{"]
        self.push_scope()
        if stmt.mode == "inout" and isinstance(stmt.pattern, (ast.BindingPattern, ast.PathPattern)):
            ptr = self.fresh("item")
            out.append(f"  CrValue *{ptr} = cr_iter_ptr({it}, {i});")
            name = stmt.pattern.name if isinstance(stmt.pattern, ast.BindingPattern) else stmt.pattern.path[0]
            cname = self.fresh("v_" + _sanitize(name))
            self.declare(name, cname, True)
            out.append(f"  CrValue *{cname} = {ptr};")
        else:
            item = self.fresh("item")
            out.append(f"  CrValue {item} = cr_iter_get({it}, {i});")
            out.extend("  " + line for line in self.bind_pattern(stmt.pattern, item))
        body = self.emit_block_stmts(stmt.body, new_scope=False)
        out.extend("  " + line for line in body)
        self.pop_scope()
        out.append("}")
        return out

    # -- places -------------------------------------------------------
    def lvalue_ptr(self, expr: ast.Expr) -> str | None:
        if isinstance(expr, ast.ParenExpr):
            return self.lvalue_ptr(expr.expr)
        if isinstance(expr, ast.PathExpr):
            found = self.lookup(expr.path[0])
            if found is None:
                if getattr(expr, "path_kind", "") == "static":
                    info = getattr(expr, "path_obj", None)
                    if isinstance(info, ConstInfo):
                        cname = self.static_names.get(info.qualified)
                        if cname:
                            return f"&{cname}"
                return None
            cname, ref = found
            ptr = cname if ref else f"&{cname}"
            for seg in expr.path[1:]:
                ptr = f"cr_field_ptr({ptr}, {_c_string(seg)})"
            return ptr
        if isinstance(expr, ast.SelfExpr):
            return self.lvalue_ptr(ast.PathExpr(expr.span, ["self"]))
        if isinstance(expr, ast.FieldExpr):
            base = self.lvalue_ptr(expr.base)
            if base is None:
                return None
            return f"cr_field_ptr({base}, {_c_string(expr.name)})"
        if isinstance(expr, ast.IndexExpr):
            base = self.lvalue_ptr(expr.base)
            if base is None:
                return None
            return f"cr_index_ptr({base}, {self.emit_expr(expr.index)})"
        return None

    # -- expressions --------------------------------------------------
    def emit_expr(self, expr: ast.Expr) -> str:
        if expr is None:
            return "cr_unit()"
        if isinstance(expr, ast.ParenExpr):
            return self.emit_expr(expr.expr)
        if isinstance(expr, ast.IntLit):
            return f"cr_int({expr.value}LL)"
        if isinstance(expr, ast.FloatLit):
            return f"cr_float({_c_float(expr.value)})"
        if isinstance(expr, ast.StringLit):
            if expr.kind == "char":
                return f"cr_char({ord(expr.value[0]) if expr.value else 0}U)"
            if expr.kind == "bytestr":
                raw = expr.value.encode("latin-1")
                if not raw:
                    return "cr_bytes(NULL, 0)"
                elems = ", ".join(str(b) for b in raw)
                return f"cr_bytes((const unsigned char[]){{{elems}}}, {len(raw)})"
            return f"cr_text_len({_c_string(expr.value)}, {len(expr.value.encode('utf-8'))})"
        if isinstance(expr, ast.FStringLit):
            out = self.fresh("fstr")
            pieces: list[str] = []
            for part in expr.parts:
                if isinstance(part, str):
                    text = decode_escapes(part)
                    pieces.append(f"cr_text_len({_c_string(text)}, {len(text.encode('utf-8'))})")
                else:
                    pieces.append(self.emit_expr(part))
            lines = ["({"]
            if not pieces:
                lines.append(f"CrValue {out} = cr_text_len(\"\", 0);")
            else:
                joined = ", ".join(pieces)
                lines.append(f"CrValue {out}_parts[{len(pieces)}] = {{{joined}}};")
                lines.append(f"CrValue {out} = cr_concat_parts({len(pieces)}, {out}_parts);")
            lines.append(f"{out};")
            lines.append("})")
            return "\n".join(lines)
        if isinstance(expr, ast.BoolLit):
            return "cr_bool(1)" if expr.value else "cr_bool(0)"
        if isinstance(expr, ast.UnitLit):
            return "cr_unit()"
        if isinstance(expr, ast.TupleLit):
            return self.sequence(
                [("CrValue", self.emit_expr(e)) for e in expr.elems],
                lambda names: self.make_tuple(names),
            )
        if isinstance(expr, ast.ArrayLit):
            return self.sequence(
                [("CrValue", self.emit_expr(e)) for e in expr.items],
                lambda names: self.make_seq(names),
            )
        if isinstance(expr, ast.PathExpr):
            return self.emit_path(expr)
        if isinstance(expr, ast.SelfExpr):
            return self.var_expr("self")
        if isinstance(expr, ast.CallExpr):
            return self.emit_call(expr)
        if isinstance(expr, ast.IndexExpr):
            return self.sequence(
                [("CrValue", self.emit_expr(expr.base)), ("CrValue", self.emit_expr(expr.index))],
                lambda names: f"cr_index({names[0]}, {names[1]})",
            )
        if isinstance(expr, ast.FieldExpr):
            base = self.emit_expr(expr.base)
            if expr.optional:
                return f"cr_optional_field({base}, {_c_string(expr.name)})"
            return f"cr_field({base}, {_c_string(expr.name)})"
        if isinstance(expr, ast.StructInitExpr):
            return self.emit_struct_init(expr)
        if isinstance(expr, ast.CastExpr):
            target = getattr(expr, "cast_target", None)
            target_name = _type_name(target) if isinstance(target, Type) else "unknown"
            value = self.emit_expr(expr.expr)
            if expr.kind == "as?":
                return f"cr_cast_checked({value}, {_c_string(target_name)})"
            if expr.kind == "as!":
                return f"cr_cast_force({value}, {_c_string(target_name)})"
            return f"cr_cast({value}, {_c_string(target_name)})"
        if isinstance(expr, ast.IsExpr):
            target = getattr(expr, "is_target", None)
            target_name = _type_name(target) if isinstance(target, Type) else "unknown"
            return f"cr_is({self.emit_expr(expr.expr)}, {_c_string(target_name)})"
        if isinstance(expr, ast.UnaryExpr):
            return self.emit_unary(expr)
        if isinstance(expr, ast.BinaryExpr):
            if expr.op == "??":
                return self.emit_coalesce(expr.left, expr.right)
            return self.emit_binary(expr.op, self.emit_expr(expr.left), self.emit_expr(expr.right))
        if isinstance(expr, ast.RangeExpr):
            return self.sequence(
                [("CrValue", self.emit_expr(expr.left)), ("CrValue", self.emit_expr(expr.right))],
                lambda names: f"cr_range({names[0]}, {names[1]}, {1 if expr.inclusive else 0})",
            )
        if isinstance(expr, ast.IfExpr):
            return self.emit_if(expr)
        if isinstance(expr, ast.MatchExpr):
            return self.emit_match(expr)
        if isinstance(expr, ast.BlockExpr):
            return self.emit_block_expr(expr.block)
        if isinstance(expr, ast.UnsafeExpr):
            return self.emit_block_expr(expr.block)
        if isinstance(expr, ast.AsmExpr):
            self.unsupported("inline assembly is not supported by the native C backend", expr.span)
        if isinstance(expr, ast.ClosureExpr):
            name = self.closure_names.get(id(expr))
            if name is None:
                self.unsupported("unregistered closure expression", expr.span)
            params = {p.name for p in expr.params}
            caps = [c for c in self.closure_captures(expr) if c not in params]
            values: list[str] = []
            for cap in caps:
                found = self.lookup(cap)
                if found is None:
                    self.unsupported(f"closure capture `{cap}` is not available in the native backend", expr.span)
                values.append(self.var_expr(cap))
            if caps:
                names = f"(static const char*[]){{{', '.join(_c_string(c) for c in caps)}}}"
                vals = f"(CrValue[]){{{', '.join(values)}}}"
                env = f"cr_obj_new_static(\"__ClosureEnv\", \"\", {len(caps)}, {names}, {vals})"
            else:
                env = "cr_unit()"
            return f"cr_closure_new({name}, {env})"
        self.unsupported(f"expression `{type(expr).__name__}` is not supported", expr.span)
        return "cr_unit()"

    def make_seq(self, items: list[str]) -> str:
        if not items:
            return "cr_seq_from(0, NULL)"
        return f"cr_seq_from({len(items)}, (CrValue[]){{{', '.join(items)}}})"

    def make_tuple(self, items: list[str]) -> str:
        if not items:
            return "cr_unit()"
        return f"cr_tuple_new({len(items)}, (CrValue[]){{{', '.join(items)}}})"

    def sequence(self, items: list[tuple[str, str]], build) -> str:
        """Evaluate typed C expressions left-to-right before `build` uses them."""
        if len(items) <= 1:
            return build([expr for _, expr in items])
        names: list[str] = []
        lines = ["({"]
        for ctype, expr in items:
            name = self.fresh("seq")
            names.append(name)
            lines.append(f"{ctype} {name} = {expr};")
        lines.append(build(names) + ";")
        lines.append("})")
        return "\n".join(lines)

    def emit_path(self, expr: ast.PathExpr) -> str:
        kind = getattr(expr, "path_kind", "")
        if expr.path and expr.path[0] == "result" and kind != "local":
            return self.ret_var
        if kind == "local":
            value = self.var_expr(expr.path[0])
            for seg in expr.path[1:]:
                value = f"cr_field({value}, {_c_string(seg)})"
            return value
        if kind == "builtin_const":
            if expr.path and expr.path[0] == "None":
                return "cr_none()"
            return "cr_unit()"
        if kind == "const":
            info = getattr(expr, "path_obj", None)
            if isinstance(info, ConstInfo):
                return self.emit_const(info)
        if kind == "static":
            info = getattr(expr, "path_obj", None)
            if isinstance(info, ConstInfo):
                cname = self.static_names.get(info.qualified)
                if cname:
                    return cname
        if kind == "variant":
            obj = getattr(expr, "path_obj", None)
            if isinstance(obj, tuple) and len(obj) == 2:
                td, variant = obj
                if isinstance(td, TypeDef):
                    return f"cr_enum_new_static({_c_string(td.short)}, {_c_string(variant.name)}, 0, NULL, NULL)"
        # A bare local path is also a legal fallback for the checker's local
        # resolution on imported names.
        found = self.lookup(expr.path[0]) if expr.path else None
        if found is not None:
            value = self.var_expr(expr.path[0])
            for seg in expr.path[1:]:
                value = f"cr_field({value}, {_c_string(seg)})"
            return value
        self.unsupported(f"path `{'.'.join(expr.path)}` has no native value", expr.span)
        return "cr_unit()"

    def emit_const(self, info: ConstInfo) -> str:
        if info.qualified in self.const_stack:
            raise BackendError(f"constant cycle involving `{info.qualified}`", info.span)
        self.const_stack.add(info.qualified)
        try:
            return self.emit_expr(info.value)
        finally:
            self.const_stack.discard(info.qualified)

    def emit_coalesce(self, left_ex: ast.Expr, right_ex: ast.Expr) -> str:
        if isinstance(left_ex, ast.CallExpr):
            kind = getattr(left_ex, "resolved_kind", "")
            method = getattr(left_ex, "method", None)
            receiver = getattr(left_ex, "receiver", None)
            if (
                kind == "method"
                and not isinstance(method, FnInfo)
                and getattr(method, "name", "") == "get"
                and len(left_ex.args) == 1
                and receiver is not None
            ):
                recv = self.emit_expr(receiver)
                idx = self.emit_expr(left_ex.args[0].expr)
                fallback = self.emit_expr(right_ex)
                rv = self.fresh("coal_r")
                iv = self.fresh("coal_i")
                ov = self.fresh("coal_v")
                return (
                    f"({{ CrValue {rv} = {recv}; CrValue {iv} = {idx}; "
                    f"CrValue {ov} = cr_unit(); "
                    f"cr_get_try({rv}, {iv}, &{ov}) ? {ov} : ({fallback}); }})"
                )
        return self.emit_binary("??", self.emit_expr(left_ex), self.emit_expr(right_ex))

    def emit_binary(self, op: str, left: str, right: str) -> str:
        if op == "&&":
            tmp = self.fresh("and")
            return f"({{ int {tmp} = cr_truth({left}); cr_bool({tmp} && cr_truth({right})); }})"
        if op == "||":
            tmp = self.fresh("or")
            return f"({{ int {tmp} = cr_truth({left}); cr_bool({tmp} || cr_truth({right})); }})"
        if op == "??":
            tmp = self.fresh("coalesce")
            return (
                f"({{ CrValue {tmp} = {left}; ({tmp}.tag == CR_OBJ && "
                f"strcmp({tmp}.u.obj->type, \"Option\") == 0 && "
                f"strcmp({tmp}.u.obj->variant, \"Some\") == 0 && {tmp}.u.obj->len) "
                f"? {tmp}.u.obj->fields[0] : ({right}); }})"
            )
        if op == "implies":
            tmp = self.fresh("impl")
            return f"({{ int {tmp} = cr_truth({left}); cr_bool(!{tmp} || cr_truth({right})); }})"
        return self.sequence(
            [("CrValue", left), ("CrValue", right)],
            lambda names: f"cr_binary({_c_string(op)}, {names[0]}, {names[1]})",
        )

    def emit_unary(self, expr: ast.UnaryExpr) -> str:
        if expr.op == "&":
            ptr = self.lvalue_ptr(expr.expr)
            if ptr is None:
                self.unsupported("`&` requires a place the native backend can address", expr.span)
            return f"*({ptr})"
        if expr.op == "!":
            return f"cr_not({self.emit_expr(expr.expr)})"
        if expr.op == "-":
            return f"cr_neg({self.emit_expr(expr.expr)})"
        if expr.op == "try":
            value = self.fresh("try")
            return (
                f"({{ CrValue {value} = {self.emit_expr(expr.expr)}; "
                f"if ({value}.tag == CR_OBJ && strcmp({value}.u.obj->type, \"Result\") == 0 && "
                f"strcmp({value}.u.obj->variant, \"Err\") == 0) "
                f"{{ {self.ret_var} = {value}; goto {self.end_label}; }} "
                f"{value}.u.obj->fields[0]; }})"
            )
        if expr.op == "await":
            self.unsupported("`await` is not supported by the native C backend", expr.span)
        self.unsupported(f"unary operator `{expr.op}` is not supported", expr.span)
        return "cr_unit()"

    def emit_if(self, expr: ast.IfExpr) -> str:
        tmp = self.fresh("if")
        then = self.emit_block_expr(expr.then_block)
        other = self.emit_expr(expr.else_expr) if expr.else_expr is not None else "cr_unit()"
        return f"({{ CrValue {tmp} = cr_unit(); if (cr_truth({self.emit_expr(expr.cond)})) {{ {tmp} = {then}; }} else {{ {tmp} = {other}; }} {tmp}; }})"

    def emit_block_expr(self, block: ast.Block) -> str:
        out = ["({"]
        self.push_scope()
        for stmt in block.statements:
            out.extend(self.emit_stmt(stmt))
        tail = self.emit_expr(block.tail) if block.tail is not None else "cr_unit()"
        self.pop_scope()
        out.append(tail + ";")
        out.append("})")
        return "\n".join(out)

    # -- calls --------------------------------------------------------
    def args_expr(self, args: list[ast.CallArg]) -> tuple[str, int]:
        values = [self.emit_expr(a.expr) for a in args]
        return self.array_args(values)

    def array_args(self, values: list[str]) -> tuple[str, int]:
        if not values:
            return "NULL", 0
        return f"(CrValue[]){{{', '.join(values)}}}", len(values)

    def emit_call(self, call: ast.CallExpr) -> str:
        kind = getattr(call, "resolved_kind", "")
        if kind == "old":
            arg = call.args[0].expr if call.args else None
            cname = self.old_vars.get(id(arg)) if arg is not None else None
            if cname is None:
                self.unsupported("could not resolve `old(...)` in the native backend", call.span)
            return cname
        if kind == "builtin":
            bf = getattr(call, "builtin", None)
            name = getattr(bf, "name", "")
            return self.sequence(
                [("CrValue", self.emit_expr(a.expr)) for a in call.args],
                lambda names: (
                    lambda arr: f"cr_call_builtin({_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names)),
            )
        if kind == "function":
            fn = getattr(call, "fn", None)
            if not isinstance(fn, FnInfo):
                self.unsupported("unresolved function call", call.span)
            return self.emit_user_call(fn, call.args)
        if kind == "method":
            method = getattr(call, "method", None)
            receiver = getattr(call, "receiver", None)
            if receiver is None:
                self.unsupported("method call without a receiver", call.span)
            if isinstance(method, FnInfo):
                if method.qualified not in self.fn_names:
                    return self.emit_interface_dispatch(call, method, receiver)
                return self.emit_user_call(method, call.args, receiver)
            name = getattr(method, "name", "")
            items = [("CrValue", self.emit_expr(receiver))] + [
                ("CrValue", self.emit_expr(a.expr)) for a in call.args
            ]
            return self.sequence(
                items,
                lambda names: (
                    lambda arr: f"cr_call_method({names[0]}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names[1:])),
            )
        if kind == "optional_method":
            method = getattr(call, "method", None)
            receiver = getattr(call, "receiver", None)
            name = getattr(method, "name", "")
            items = [("CrValue", self.emit_expr(receiver))] + [
                ("CrValue", self.emit_expr(a.expr)) for a in call.args
            ]
            return self.sequence(
                items,
                lambda names: (
                    lambda arr: f"cr_optional_method({names[0]}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names[1:])),
            )
        if kind == "contract_method":
            method = getattr(call, "method", None)
            name = getattr(method, "name", "")
            return self.sequence(
                [("CrValue", self.emit_expr(a.expr)) for a in call.args],
                lambda names: (
                    lambda arr: f"cr_call_method({self.ret_var}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names)),
            )
        if kind == "static":
            type_name = self.static_type_name(call)
            name = getattr(getattr(call, "method", None), "name", "")
            return self.sequence(
                [("CrValue", self.emit_expr(a.expr)) for a in call.args],
                lambda names: (
                    lambda arr: f"cr_call_static({_c_string(type_name)}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names)),
            )
        if kind == "builtin_method":
            receiver = getattr(call, "receiver", None)
            name = getattr(getattr(call, "method", None), "name", "")
            items = ([("CrValue", self.emit_expr(receiver))] if receiver is not None else []) + [
                ("CrValue", self.emit_expr(a.expr)) for a in call.args
            ]
            if receiver is not None:
                return self.sequence(
                    items,
                    lambda names: (
                        lambda arr: f"cr_call_method({names[0]}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                    )(self.array_args(names[1:])),
                )
            type_name = self.static_type_name(call)
            return self.sequence(
                items,
                lambda names: (
                    lambda arr: f"cr_call_static({_c_string(type_name)}, {_c_string(name)}, {arr[0]}, {arr[1]})"
                )(self.array_args(names)),
            )
        if kind == "variant":
            obj = getattr(call, "variant", None)
            if not isinstance(obj, tuple) or len(obj) != 2:
                self.unsupported("unresolved enum variant constructor", call.span)
            td, variant = obj
            return self.sequence(
                [("CrValue", self.emit_expr(a.expr)) for a in call.args],
                lambda names: (
                    f"cr_enum_new_static({_c_string(td.short)}, {_c_string(variant.name)}, {len(names)}, NULL, "
                    + ("NULL" if not names else f"(CrValue[]){{{', '.join(names)}}}")
                    + ")"
                ),
            )
        if kind == "foreign":
            fn = getattr(call, "foreign", None)
            module = getattr(call, "foreign_module", None)
            if not isinstance(fn, FnInfo) or not isinstance(module, ForeignInfo):
                self.unsupported("unresolved foreign call", call.span)
            return self.emit_foreign_call(fn, call)
        if kind == "indirect":
            items = [("CrValue", self.emit_expr(call.callee))] + [
                ("CrValue", self.emit_expr(a.expr)) for a in call.args
            ]
            return self.sequence(
                items,
                lambda names: (
                    lambda arr: f"cr_call_value({names[0]}, {arr[0]}, {arr[1]})"
                )(self.array_args(names[1:])),
            )
        self.unsupported(f"call kind `{kind}` is not supported by the native C backend", call.span)
        return "cr_unit()"

    def static_type_name(self, call: ast.CallExpr) -> str:
        callee = call.callee
        if isinstance(callee, ast.PathExpr) and callee.path:
            return callee.path[0]
        if isinstance(callee, ast.FieldExpr):
            base = callee.base
            if isinstance(base, ast.PathExpr) and base.path:
                return base.path[0]
        return ""

    def emit_interface_dispatch(self, call: ast.CallExpr, method: FnInfo, receiver: ast.Expr) -> str:
        owner = method.owner.name if method.owner is not None else ""
        implementations = []
        for impl in self.program.impls:
            if impl.interface is None:
                continue
            if impl.interface.name != owner and impl.interface.name.split(".")[-1] != owner.split(".")[-1]:
                continue
            fn = impl.methods.get(method.name)
            if fn is not None and fn.qualified in self.fn_names:
                td = self.program.types.get(impl.target.name)
                short = td.short if td is not None else impl.target.name.split(".")[-1]
                implementations.append((short, fn))
        if not implementations:
            self.unsupported(f"no concrete implementation for interface method `{method.name}`", call.span)
        items: list[tuple[str, str]] = [("CrValue", self.emit_expr(receiver))]
        for arg in call.args:
            items.append(("CrValue", self.emit_expr(arg.expr)))
        def build(names: list[str]) -> str:
            out = self.fresh("dispatch")
            lines = ["({", f"CrValue {out} = cr_unit();"]
            for i, (short, fn) in enumerate(implementations):
                values = ", ".join(names)
                keyword = "if" if i == 0 else "else if"
                lines.append(
                    f"{keyword} ({names[0]}.tag == CR_OBJ && strcmp({names[0]}.u.obj->type, {_c_string(short)}) == 0) "
                    f"{{ {out} = {self.fn_name(fn)}({values}); }}"
                )
            lines.append(f"else {{ cr_fail(\"R0007\", \"interface dispatch failed\"); }}")
            lines.append(f"{out};")
            lines.append("})")
            return "\n".join(lines)
        return self.sequence(items, build)

    def emit_user_call(self, fn: FnInfo, args: list[ast.CallArg], receiver: ast.Expr | None = None) -> str:
        items: list[tuple[str, str]] = []
        start = 0
        if receiver is not None:
            if not fn.params:
                self.unsupported(f"method `{fn.name}` has no receiver parameter", fn.span)
            self_param = fn.params[0]
            if self_param.mode == "inout":
                ptr = self.lvalue_ptr(receiver)
                if ptr is None:
                    self.unsupported("`inout` method receiver is not a supported place", receiver.span)
                items.append(("CrValue *", ptr))
            else:
                items.append(("CrValue", self.emit_expr(receiver)))
            start = 1
        for i, arg in enumerate(args):
            idx = start + i
            if idx >= len(fn.params):
                self.unsupported(f"too many arguments in native call to `{fn.name}`", arg.span)
            param = fn.params[idx]
            if param.mode == "inout":
                ptr = self.lvalue_ptr(arg.expr)
                if ptr is None:
                    self.unsupported("`inout` argument is not a supported place", arg.expr.span)
                items.append(("CrValue *", ptr))
            else:
                items.append(("CrValue", self.emit_expr(arg.expr)))
        return self.sequence(
            items,
            lambda names: f"{self.fn_name(fn)}({', '.join(names) if names else ''})",
        )

    def struct_expr(self, td: TypeDef, variant, expr: ast.StructInitExpr, values: list[str]) -> str:
        names = [f.name for f in expr.fields]
        if values:
            value_array = f"(CrValue[]){{{', '.join(values)}}}"
            name_array = f"(static const char*[]){{{', '.join(_c_string(n) for n in names)}}}"
        else:
            value_array = "NULL"
            name_array = "NULL" if variant is not None else "(static const char*[]){NULL}"
        if variant is not None:
            return f"cr_enum_new_static({_c_string(td.short)}, {_c_string(variant.name)}, {len(values)}, {name_array}, {value_array})"
        constructed = f"cr_obj_new_static({_c_string(td.short)}, \"\", {len(values)}, {name_array}, {value_array})"
        if td.invariant is None:
            return constructed
        tmp = self.fresh("struct")
        out = ["({", f"CrValue {tmp} = {constructed};"]
        self.push_scope()
        for f in expr.fields:
            out.extend("  " + line for line in self.bind_name(f.name, f"cr_field({tmp}, {_c_string(f.name)})"))
        inv = self.emit_expr(td.invariant)
        self.pop_scope()
        out.append(f"  if (!cr_truth({inv})) cr_fail(\"R0001\", \"invariant of `{td.short}` violated\");")
        out.append(f"  {tmp};")
        out.append("})")
        return "\n".join(out)

    def emit_struct_init(self, expr: ast.StructInitExpr) -> str:
        td = getattr(expr, "struct_def", None)
        variant = getattr(expr, "variant", None)
        if not isinstance(td, TypeDef):
            self.unsupported("unresolved struct literal", expr.span)
        return self.sequence(
            [("CrValue", self.emit_expr(f.expr)) for f in expr.fields],
            lambda names: self.struct_expr(td, variant, expr, names),
        )

    def emit_foreign_call(self, fn: FnInfo, call: ast.CallExpr) -> str:
        if len(call.args) != len(fn.params):
            self.unsupported(f"wrong argument count for foreign function `{fn.name}`", call.span)
        if fn.name == "platform_host_conn_fd":
            return self.sequence(
                [("CrValue", self.emit_expr(call.args[0].expr))],
                lambda names: f"cr_from_i64((int64_t)cr_to_i64(cr_field({names[0]}, \"fd\")))",
            )
        def build(names: list[str]) -> str:
            args = [self.ffi_value_code(name, p.ty) for name, p in zip(names, fn.params)]
            call_text = f"{fn.name}({', '.join(args)})"
            ret = fn.ret
            if ret.kind == "unit":
                return f"({{ {call_text}; cr_unit(); }})"
            ctype = self.ffi_ctype(ret)
            if ret.kind == "prim":
                if ret.name == "bool":
                    wrap = "cr_from_bool"
                elif ret.name in ("f32", "f64"):
                    wrap = f"cr_from_{ret.name}"
                elif ret.name == "Text":
                    wrap = "cr_from_cstr"
                elif ret.name in ("u64", "usize"):
                    wrap = "cr_from_u64"
                elif ret.name in INTEGER_TYPES:
                    wrap = "cr_from_i64"
                else:
                    self.unsupported(f"foreign return type `{display_type(ret)}` is not supported", call.span)
            else:
                self.unsupported(f"foreign return type `{display_type(ret)}` is not supported", call.span)
                wrap = "cr_from_i64"
            tmp = self.fresh("ffi")
            return f"({{ {ctype} {tmp} = {call_text}; {wrap}({tmp}); }})"
        return self.sequence(
            [("CrValue", self.emit_expr(arg.expr)) for arg in call.args],
            build,
        )

    def ffi_value_code(self, value: str, ty: Type) -> str:
        if ty.kind == "prim":
            if ty.name == "bool":
                return f"cr_to_bool({value})"
            if ty.name == "f32":
                return f"cr_to_f32({value})"
            if ty.name == "f64":
                return f"cr_to_f64({value})"
            if ty.name == "Text":
                return f"cr_to_cstr({value})"
            if ty.name in ("u64", "usize"):
                return f"cr_to_u64({value})"
            if ty.name in INTEGER_TYPES:
                return f"cr_to_i64({value})"
        if ty.kind == "ptr":
            return f"(void*){value}.u.i"
        self.unsupported(f"FFI argument type `{display_type(ty)}` is not supported")
        return "0"

    def ffi_value(self, expr: ast.Expr, ty: Type) -> str:
        return self.ffi_value_code(self.emit_expr(expr), ty)

    # -- matches ------------------------------------------------------
    def pattern_variant(self, pat: ast.PathPattern, ty: Type | None) -> str | None:
        if ty is None:
            return None
        name = pat.path[-1] if pat.path else ""
        if ty.kind == "option":
            return name if name in ("None", "Some") else None
        if ty.kind == "result":
            return name if name in ("Ok", "Err") else None
        if ty.kind == "enum":
            td = self.program.types.get(ty.name)
            if td is not None and name in td.variants:
                return name
        return None

    def pattern_unknown_tag(self, pat: ast.PathPattern, ty: Type | None) -> str | None:
        if not pat.path or len(pat.path) != 1:
            return None
        name = pat.path[0]
        if ty is not None and ty.kind == "unknown" and name in {"Text", "Int", "Float", "Bool", "Bytes", "List", "Map", "Set"}:
            return name
        if name in {"Text", "Int", "Float", "Bool", "Bytes", "List", "Map", "Set"} and pat.positional is not None:
            return name
        return None

    def pattern_cond(self, pat: ast.Pattern, val: str, ty: Type | None) -> str:
        if isinstance(pat, (ast.WildcardPattern, ast.BindingPattern)):
            return "1"
        if isinstance(pat, ast.LiteralPattern):
            return f"cr_equal({val}, {self.emit_expr(pat.value)})"
        if isinstance(pat, ast.RangePattern):
            lhs = f"cr_compare({val}, {self.emit_expr(pat.start)}) >= 0"
            rhs = f"cr_compare({val}, {self.emit_expr(pat.end)}) {'<=' if pat.inclusive else '<'} 0"
            return f"({lhs} && {rhs})"
        if isinstance(pat, ast.TuplePattern):
            parts = [f"({val}).tag == CR_TUPLE", f"cr_len({val}) == {len(pat.elems)}"]
            for i, item in enumerate(pat.elems):
                parts.append(self.pattern_cond(item, f"cr_item({val}, {i})", None))
            return "(" + " && ".join(parts) + ")"
        if isinstance(pat, ast.PathPattern):
            if len(pat.path) == 1 and pat.fields is None and pat.positional is None:
                if self.pattern_variant(pat, ty):
                    return f"cr_is_variant({val}, {_c_string(pat.path[0])})"
                return "1"
            variant = self.pattern_variant(pat, ty)
            if variant is not None:
                return f"cr_is_variant({val}, {_c_string(variant)})"
            tag = self.pattern_unknown_tag(pat, ty)
            if tag is not None:
                target = {"Int": "i64", "Float": "f64", "Bool": "bool"}.get(tag, tag)
                return f"cr_truth(cr_is({val}, {_c_string(target)}))"
            return "1"
        return "1"

    def pattern_bind(self, pat: ast.Pattern, val: str, ty: Type | None) -> list[str]:
        if isinstance(pat, (ast.WildcardPattern, ast.LiteralPattern, ast.RangePattern)):
            return []
        if isinstance(pat, ast.BindingPattern):
            return self.bind_name(pat.name, val)
        if isinstance(pat, ast.TuplePattern):
            out: list[str] = []
            for i, item in enumerate(pat.elems):
                out.extend(self.pattern_bind(item, f"cr_item({val}, {i})", None))
            return out
        if isinstance(pat, ast.PathPattern):
            variant = self.pattern_variant(pat, ty)
            tag = self.pattern_unknown_tag(pat, ty)
            if tag is not None:
                payload = f"cr_unknown_payload({val})"
                out = []
                if pat.positional:
                    for i, item in enumerate(pat.positional):
                        out.extend(self.pattern_bind(item, f"cr_item({payload}, {i})" if len(pat.positional) > 1 else payload, None))
                return out
            if len(pat.path) == 1 and pat.fields is None and pat.positional is None and variant is None:
                return self.bind_name(pat.path[0], val)
            out = []
            if pat.fields is not None:
                for fp in pat.fields:
                    fval = f"cr_field({val}, {_c_string(fp.name)})"
                    if fp.pattern is None:
                        out.extend(self.bind_name(fp.name, fval))
                    else:
                        out.extend(self.pattern_bind(fp.pattern, fval, None))
            if pat.positional is not None:
                for i, item in enumerate(pat.positional):
                    out.extend(self.pattern_bind(item, f"cr_item({val}, {i})", None))
            return out
        return []

    def emit_match(self, expr: ast.MatchExpr) -> str:
        scrut = self.fresh("scrut")
        out = self.fresh("match")
        done = self.fresh_label("match_done")
        ty = getattr(expr.scrutinee, "ty", None)
        if not isinstance(ty, Type):
            ty = None
        lines = ["({", f"CrValue {scrut} = {self.emit_expr(expr.scrutinee)};", f"CrValue {out} = cr_unit();", "{"]
        for arm in expr.arms:
            lines.append("{")
            cond = self.pattern_cond(arm.pattern, scrut, ty)
            lines.append(f"if ({cond}) {{")
            self.push_scope()
            binds = self.pattern_bind(arm.pattern, scrut, ty)
            lines.extend("  " + line for line in binds)
            guard = f"cr_truth({self.emit_expr(arm.guard)})" if arm.guard is not None else "1"
            lines.append(f"  if ({guard}) {{")
            body = self.emit_expr(arm.body)
            lines.append(f"    {out} = {body};")
            lines.append(f"    goto {done};")
            lines.append("  }")
            self.pop_scope()
            lines.append("}")
            lines.append("}")
        lines.append(f"cr_fail(\"R0007\", \"non-exhaustive match reached at runtime\");")
        lines.append(f"{done}: ;")
        lines.append("}")
        lines.append(f"{out};")
        lines.append("})")
        return "\n".join(lines)

# --------------------------------------------------------------- build API


def generate_c(program: ProgramInfo) -> CProgram:
    return CGenerator(program).generate()


def compile_c(cprog: CProgram, out_path: str | Path, *, cc: str | None = None, keep_c: bool = False) -> tuple[Path, dict]:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_abs = out.resolve()
    compiler = cc or os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        raise BackendError("no C compiler found; install `cc`/`gcc` or pass `--cc`", None, "E0803")
    with tempfile.TemporaryDirectory(prefix="ceru-build-", dir=str(out.parent)) as td:
        cpath = (Path(td) / "program.c").resolve()
        cpath.write_text(cprog.source, encoding="utf-8")
        if keep_c:
            Path(str(out) + ".c").write_text(cprog.source, encoding="utf-8")
        pkg_cflags, pkg_libs = pkg_config_flags(cprog.libs)
        try:
            if not cprog.cxx_sources:
                cmd = [compiler, "-std=gnu11", "-O2", "-fno-ident", "-pthread", *pkg_cflags, "-o", str(out_abs), str(cpath)]
                for lib in cprog.libs:
                    cmd.append(lib if lib.startswith("-l") else f"-l{lib}")
                cmd.extend(pkg_libs)
                cmd.extend(["-lm", "-pthread"])
                proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out.parent))
            else:
                cobj = Path(td) / "program.o"
                ccmd = [compiler, "-std=gnu11", "-O2", "-fno-ident", "-pthread", *pkg_cflags, "-c", str(cpath), "-o", str(cobj)]
                cproc = subprocess.run(ccmd, capture_output=True, text=True, cwd=str(out.parent))
                if cproc.returncode != 0:
                    raise BackendError(f"C backend compilation failed:\n{(cproc.stderr or cproc.stdout).strip()}", None, "F0001")
                cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
                if not cxx:
                    raise BackendError("C++ foreign code requires a C++ compiler (`c++`/`g++`)", None, "E0803")
                objects = [str(cobj)]
                for i, source in enumerate(cprog.cxx_sources):
                    cxxpath = (Path(td) / f"foreign_{i}.cpp").resolve()
                    obj = (Path(td) / f"foreign_{i}.o").resolve()
                    cxxpath.write_text(source, encoding="utf-8")
                    cmd = [cxx, "-std=c++17", "-O2", "-fno-ident", "-c", str(cxxpath), "-o", str(obj)]
                    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out.parent))
                    if proc.returncode != 0:
                        raise BackendError(f"C++ foreign compilation failed:\n{(proc.stderr or proc.stdout).strip()}", None, "F0002")
                    objects.append(str(obj))
                link = [cxx, "-o", str(out_abs), *objects]
                for lib in cprog.libs:
                    link.append(lib if lib.startswith("-l") else f"-l{lib}")
                link.extend(pkg_libs)
                link.extend(["-lm", "-pthread"])
                proc = subprocess.run(link, capture_output=True, text=True, cwd=str(out.parent))
        except OSError as exc:
            raise BackendError(f"cannot run C compiler `{compiler}`: {exc}", None, "E0803") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise BackendError(f"C backend compilation failed:\n{detail}", None, "F0001")
    data = out.read_bytes()
    exe_hash = "sha256:" + hashlib.sha256(data).hexdigest()
    manifest = {
        "schema": "cerulean.build.v1",
        "backend": "c",
        "toolchain": "cerulean 0.1.0",
        "target": target_triple(),
        "source_hash": None,
        "artifact_hash": cprog.artifact_hash,
        "c_hash": cprog.c_hash,
        "runtime_hash": "sha256:" + hashlib.sha256(
            (_RUNTIME_DIR / "cruntime.h").read_bytes() + (_RUNTIME_DIR / "cruntime.c").read_bytes()
        ).hexdigest(),
        "executable": str(out),
        "executable_hash": exe_hash,
        "libs": cprog.libs,
    }
    return out, manifest


def build_executable(program: ProgramInfo, out_path: str | Path, *, cc: str | None = None, keep_c: bool = False) -> BuildResult:
    cprog = generate_c(program)
    out, manifest = compile_c(cprog, out_path, cc=cc, keep_c=keep_c)
    manifest["source_hash"] = program_source_hash(program)
    manifest["package"] = ({"name": program.package_name, "version": program.package_version} if program.package_name else None)
    manifest["lockfile_hash"] = program.lockfile_hash or None
    manifest["manifest_hash"] = program.manifest_hash or None
    manifest_path = Path(str(out) + ".manifest.json")
    import json

    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return BuildResult(out, manifest, cprog)


def program_source_hash(program: ProgramInfo) -> str:
    h = hashlib.sha256()
    for mod in sorted(program.modules.values(), key=lambda m: m.name):
        h.update(mod.name.encode())
        h.update(b"\0")
        h.update(mod.source.data)
        h.update(b"\0")
    return "sha256:" + h.hexdigest()
