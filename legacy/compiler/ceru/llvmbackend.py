"""LLVM IR backend for the Cerulean reference compiler.

The front end already produces a checked AST whose runtime semantics are
represented by ``runtime/cruntime.c``. This backend lowers that AST to textual
LLVM IR, using ``runtime/crshim.c`` as a small handle ABI around the runtime.
The resulting IR is assembled by ``llc`` and linked by the host C compiler, so
the executable contains native Cerulean functions rather than a C translation
of the whole program.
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
from .diag import target_triple
from .interp import decode_escapes
from .pkgconfig import flags as pkg_config_flags
from .model import ConstInfo, FnInfo, ForeignInfo, ProgramInfo, TypeDef
from .source import Span
from .types import FLOAT_TYPES, INTEGER_TYPES, SIGNED, Type, display_type

_RUNTIME_DIR = Path(__file__).resolve().parents[3] / "runtime"


class BackendError(Exception):
    def __init__(self, message: str, span: Span | None = None, code: str = "E0809"):
        super().__init__(message)
        self.message = message
        self.span = span
        self.code = code


def _sanitize(text: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_]", "_", text)
    if not text or text[0].isdigit():
        text = "_" + text
    return text


def _llvm_quote(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._$-]", "_", name)
    if safe == name and safe and not safe[0].isdigit():
        return "@" + safe
    return '@"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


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


def _llvm_bytes(data: bytes) -> str:
    out = ['"']
    for b in data:
        if b == 34:
            out.append('\\22')
        elif b == 92:
            out.append('\\5C')
        elif 32 <= b < 127:
            out.append(chr(b))
        else:
            out.append('\\%02X' % b)
    out.append('"')
    return "".join(out)


def _llvm_float(value: float) -> str:
    if value != value:
        return "0x7FF8000000000000"
    if value == float("inf"):
        return "0x7FF0000000000000"
    if value == float("-inf"):
        return "0xFFF0000000000000"
    text = repr(value)
    if "e" not in text.lower() and "." not in text:
        text += ".0"
    return text


def _art_hash(prefix: str, chunks: list[str]) -> str:
    h = hashlib.sha256()
    h.update(prefix.encode())
    h.update(b"\0")
    for chunk in chunks:
        h.update(chunk.encode())
        h.update(b"\0")
    return "sha256:" + h.hexdigest()


@dataclass
class LLVMProgram:
    ir: str
    libs: list[str] = field(default_factory=list)
    c_sources: list[str] = field(default_factory=list)
    cxx_sources: list[str] = field(default_factory=list)
    ir_hash: str = ""
    runtime_hash: str = ""
    artifact_hash: str = ""


@dataclass
class LLVMBuildResult:
    executable: Path
    manifest: dict
    llvm_program: LLVMProgram


class _Decls:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}
        self.globals: list[str] = []

    def declare(self, ret: str, name: str, args: list[str]) -> None:
        if name in self.items:
            return
        self.items[name] = f"declare {ret} @{name}({', '.join(args)})"

    def declare_raw(self, text: str, key: str) -> None:
        if key not in self.items:
            self.items[key] = text

    def add_global(self, text: str) -> None:
        self.globals.append(text)


@dataclass
class Binding:
    kind: str  # value | cell | slot | raw_value | raw_slot
    loc: str
    rep: str | None = None
    ty: Type | None = None
    container: str | None = None
    items: str | None = None
    length: str | None = None


class IRFunction:
    def __init__(self, gen: "LLVMGenerator", name: str, param_count: int,
                 param_types: list[str] | None = None, ret: str = "ptr",
                 linkage: str = "internal", attrs: str = ""):
        self.gen = gen
        self.name = name
        self.lines: list[str] = []
        self.tmp = 0
        self.label_count = 0
        self.terminated = False
        if param_types is None:
            param_types = ["ptr"] * param_count
        params = ", ".join(f"{ty} %p{i}" for i, ty in enumerate(param_types))
        prefix = f"{linkage} " if linkage else ""
        attr_text = f" {attrs}" if attrs else ""
        self.lines.append(f"define {prefix}{ret} @{name}({params}){attr_text} {{")
        self.lines.append("entry:")

    def fresh(self, prefix: str = "v") -> str:
        self.tmp += 1
        return f"%cr_{prefix}_{self.tmp}"

    def fresh_label(self, prefix: str = "label") -> str:
        self.label_count += 1
        return f"cr_{prefix}_{self.label_count}"

    def emit(self, line: str) -> None:
        self.lines.append("  " + line)

    def start(self, label: str) -> None:
        self.lines.append(label + ":")
        self.terminated = False

    def ensure_block(self) -> None:
        if self.terminated:
            self.start(self.fresh_label("dead"))

    def branch(self, label: str) -> None:
        if not self.terminated:
            self.emit(f"br label %{label}")
            self.terminated = True

    def cond_branch(self, condition: str, yes: str, no: str) -> None:
        if not self.terminated:
            self.emit(f"br i1 {condition}, label %{yes}, label %{no}")
            self.terminated = True

    def alloca_ptr(self, prefix: str = "slot") -> str:
        slot = self.fresh(prefix)
        self.emit(f"{slot} = alloca ptr")
        return slot

    def entry_alloca_ptr(self, prefix: str = "slot") -> str:
        slot = self.fresh(prefix)
        self.lines.insert(2, f"  {slot} = alloca ptr")
        return slot

    def entry_alloca_type(self, rep: str, prefix: str = "slot") -> str:
        slot = self.fresh(prefix)
        self.lines.insert(2, f"  {slot} = alloca {rep}")
        return slot

    def alloca_type(self, rep: str, prefix: str = "slot") -> str:
        slot = self.fresh(prefix)
        self.emit(f"{slot} = alloca {rep}")
        return slot

    def store(self, value: str, slot: str) -> None:
        self.emit(f"store ptr {value}, ptr {slot}")

    def load(self, slot: str) -> str:
        out = self.fresh("load")
        self.emit(f"{out} = load ptr, ptr {slot}")
        return out

    def call(self, ret: str, name: str, args: list[str]) -> str:
        callargs = ", ".join(args)
        if ret == "void":
            self.emit(f"call void @{name}({callargs})")
            return ""
        out = self.fresh("call")
        self.emit(f"{out} = call {ret} @{name}({callargs})")
        return out

    def call_quoted(self, ret: str, name: str, args: list[str]) -> str:
        callargs = ", ".join(args)
        target = _llvm_quote(name)
        if ret == "void":
            self.emit(f"call void {target}({callargs})")
            return ""
        out = self.fresh("call")
        self.emit(f"{out} = call {ret} {target}({callargs})")
        return out

    def icmp_ne_i32(self, value: str, other: str = "0") -> str:
        out = self.fresh("bool")
        self.emit(f"{out} = icmp ne i32 {value}, {other}")
        return out

    def icmp_eq_i32(self, value: str, other: str = "0") -> str:
        out = self.fresh("bool")
        self.emit(f"{out} = icmp eq i32 {value}, {other}")
        return out

    def icmp_eq_i64(self, value: str, other: str) -> str:
        out = self.fresh("bool")
        self.emit(f"{out} = icmp eq i64 {value}, {other}")
        return out

    def extend(self, value: str, frm: str, to: str, signed: bool = True) -> str:
        out = self.fresh("ext")
        self.emit(f"{out} = {'sext' if signed else 'zext'} {frm} {value} to {to}")
        return out

    def trunc(self, value: str, frm: str, to: str) -> str:
        out = self.fresh("trunc")
        self.emit(f"{out} = trunc {frm} {value} to {to}")
        return out

    def finish(self, ret: str = "unit") -> str:
        if not self.terminated:
            self.emit(f"ret {ret}")
        self.lines.append("}")
        return "\n".join(self.lines)


class LLVMGenerator:
    WRAPPERS = {
        "crh_unit": ("ptr", []),
        "crh_bool": ("ptr", ["i32"]),
        "crh_int": ("ptr", ["i64"]),
        "crh_uint": ("ptr", ["i64"]),
        "crh_float": ("ptr", ["double"]),
        "crh_char": ("ptr", ["i32"]),
        "crh_text": ("ptr", ["ptr", "i64"]),
        "crh_text_cstr": ("ptr", ["ptr"]),
        "crh_bytes": ("ptr", ["ptr", "i64"]),
        "crh_none": ("ptr", []),
        "crh_some": ("ptr", ["ptr"]),
        "crh_ok": ("ptr", ["ptr"]),
        "crh_err": ("ptr", ["ptr"]),
        "crh_unknown": ("ptr", ["ptr", "ptr"]),
        "crh_null": ("ptr", []),
        "crh_caps": ("ptr", []),
        "crh_copy": ("ptr", ["ptr"]),
        "crh_cell_new": ("ptr", ["ptr"]),
        "crh_cell_get": ("ptr", ["ptr"]),
        "crh_cell_set": ("void", ["ptr", "ptr"]),
        "crh_assign": ("void", ["ptr", "ptr"]),
        "crh_seq_new": ("ptr", []),
        "crh_i64seq_grow": ("void", ["ptr"]),
        "crh_i64seq_new": ("ptr", []),
        "crh_i64seq_with_capacity": ("ptr", ["i64"]),
        "crh_i64seq_filled": ("ptr", ["i64", "i64"]),
        "crh_i64map_new": ("ptr", []),
        "crh_i64map_with_capacity": ("ptr", ["i64"]),
        "crh_i64map_get": ("i32", ["ptr", "i64", "ptr"]),
        "crh_i64map_insert": ("void", ["ptr", "i64", "i64"]),
        "crh_seq_from": ("ptr", ["i64", "ptr"]),
        "crh_tuple_from": ("ptr", ["i64", "ptr"]),
        "crh_range": ("ptr", ["ptr", "ptr", "i32"]),
        "crh_obj_new": ("ptr", ["ptr", "ptr", "i64", "ptr", "ptr"]),
        "crh_enum_new": ("ptr", ["ptr", "ptr", "i64", "ptr", "ptr"]),
        "crh_field": ("ptr", ["ptr", "ptr"]),
        "crh_optional_field": ("ptr", ["ptr", "ptr"]),
        "crh_field_ptr": ("ptr", ["ptr", "ptr"]),
        "crh_index": ("ptr", ["ptr", "ptr"]),
        "crh_index_ptr": ("ptr", ["ptr", "ptr"]),
        "crh_item": ("ptr", ["ptr", "i64"]),
        "crh_len": ("i64", ["ptr"]),
        "crh_iter_len": ("i64", ["ptr"]),
        "crh_iter_get": ("ptr", ["ptr", "i64"]),
        "crh_iter_ptr": ("ptr", ["ptr", "i64"]),
        "crh_unary": ("ptr", ["ptr", "ptr"]),
        "crh_binary": ("ptr", ["ptr", "ptr", "ptr"]),
        "crh_truth": ("i32", ["ptr"]),
        "crh_equal": ("i32", ["ptr", "ptr"]),
        "crh_compare": ("i32", ["ptr", "ptr"]),
        "crh_concat": ("ptr", ["ptr", "ptr"]),
        "crh_cast": ("ptr", ["ptr", "ptr"]),
        "crh_cast_checked": ("ptr", ["ptr", "ptr"]),
        "crh_cast_force": ("ptr", ["ptr", "ptr"]),
        "crh_is": ("i32", ["ptr", "ptr"]),
        "crh_is_variant": ("i32", ["ptr", "ptr"]),
        "crh_unknown_payload": ("ptr", ["ptr"]),
        "crh_option_some": ("i32", ["ptr"]),
        "crh_option_value": ("ptr", ["ptr"]),
        "crh_result_ok": ("i32", ["ptr"]),
        "crh_result_value": ("ptr", ["ptr"]),
        "crh_call_builtin": ("ptr", ["ptr", "ptr", "i64"]),
        "crh_call_method": ("ptr", ["ptr", "ptr", "ptr", "i64"]),
        "crh_optional_method": ("ptr", ["ptr", "ptr", "ptr", "i64"]),
        "crh_call_static": ("ptr", ["ptr", "ptr", "ptr", "i64"]),
        "crh_closure_new": ("ptr", ["ptr", "ptr"]),
        "crh_call_value": ("ptr", ["ptr", "ptr", "i64"]),
        "crh_arg": ("ptr", ["ptr", "i64", "i64"]),
        "crh_tag": ("i32", ["ptr"]),
        "crh_is_tag": ("i32", ["ptr", "i32"]),
        "crh_type_is": ("i32", ["ptr", "ptr"]),
        "crh_fail": ("void", ["ptr", "ptr"]),
        "crh_assume": ("void", ["ptr"]),
        "crh_assert": ("void", ["ptr", "ptr"]),
        "crh_print": ("void", ["ptr", "i32"]),
        "crh_set_args": ("void", ["i32", "ptr"]),
        "crh_main_status": ("i32", ["ptr"]),
        "crh_to_i64": ("i64", ["ptr"]),
        "crh_conn_fd": ("i64", ["ptr"]),
        "crh_to_u64": ("i64", ["ptr"]),
        "crh_to_f64": ("double", ["ptr"]),
        "crh_to_f32": ("float", ["ptr"]),
        "crh_to_bool": ("i32", ["ptr"]),
        "crh_to_cstr": ("ptr", ["ptr"]),
        "crh_to_ptr": ("ptr", ["ptr"]),
        "crh_from_i64": ("ptr", ["i64"]),
        "crh_from_u64": ("ptr", ["i64"]),
        "crh_from_f64": ("ptr", ["double"]),
        "crh_from_f32": ("ptr", ["float"]),
        "crh_from_bool": ("ptr", ["i32"]),
        "crh_from_cstr": ("ptr", ["ptr"]),
        "crh_from_ptr": ("ptr", ["ptr"]),
    }

    def __init__(self, program: ProgramInfo, release: bool = False):
        self.program = program
        self.release = release
        self.decls = _Decls()
        self.defs: list[str] = []
        self.string_globals: list[str] = []
        self.string_cache: dict[tuple[str, bool], str] = {}
        self.fn_names: dict[str, str] = {}
        self.static_names: dict[str, str] = {}
        self.closure_names: dict[int, str] = {}
        self.closure_exprs: list[ast.ClosureExpr] = []
        self.foreign_decls: dict[str, tuple[str, list[str]]] = {}
        self.main_fn: FnInfo | None = None
        self.f = None  # type: ignore
        self.scopes: list[dict[str, tuple[str, str]]] = []
        self.ret_slot = ""
        self.end_label = ""
        self.old_slots: dict[int, str] = {}
        self.loop_stack: list[tuple[str, str]] = []
        self.const_stack: set[str] = set()
        self.raw_excluded: set[str] = set()
        self.reassigned: set[str] = set()
        self.nonnegative_vars: set[str] = set()
        self.loop_nonnegative: set[str] = set()
        self.native_fn_names: dict[str, str] = {}
        self.native_ret_rep: str | None = None
        self.native_ret_ty: Type | None = None
        self.libs: set[str] = set()
        self.c_sources: list[str] = []
        self.cxx_sources: list[str] = []

    # -- setup --------------------------------------------------------
    def declare_wrappers(self) -> None:
        self.decls.declare_raw("@ceru_unit_value = external global [24 x i8]", "ceru_unit_value")
        for name, (ret, args) in sorted(self.WRAPPERS.items()):
            self.decls.declare(ret, name, args)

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
        for i, info in enumerate(sorted(self.program.statics.values(), key=lambda c: c.qualified)):
            self.static_names[info.qualified] = f"ceru_static_{i}_{_sanitize(info.qualified)}"

    def assign_closures(self) -> None:
        seen: set[int] = set()
        nodes: list[ast.ClosureExpr] = []

        def collect(node: ast.Node) -> None:
            for child in ast.walk(node):
                if isinstance(child, ast.ClosureExpr) and id(child) not in seen:
                    seen.add(id(child))
                    nodes.append(child)

        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is not None:
                collect(fn.decl.body)
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            collect(info.value)
        for info in sorted(self.program.consts.values(), key=lambda c: c.qualified):
            collect(info.value)
        self.closure_exprs = nodes
        for i, node in enumerate(nodes):
            self.closure_names[id(node)] = f"ceru_closure_{i}"

    def assign_native_functions(self) -> None:
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None or fn.is_foreign or fn.name == "main":
                continue
            old = self.fn_names.get(fn.qualified)
            if old is not None:
                self.native_fn_names[fn.qualified] = old + "_native"

    def find_main(self) -> FnInfo:
        candidates = [
            fn for fn in self.program.functions.values() if fn.name == "main" and fn.decl is not None and not fn.is_foreign
        ]
        if not candidates:
            raise BackendError("a native executable requires a `main` function", None, "E0806")
        candidates.sort(key=lambda f: f.qualified)
        if len(candidates) > 1 and self.program.entry_module:
            for fn in candidates:
                if fn.module == self.program.entry_module:
                    return fn
        return candidates[0]

    # -- module helpers ----------------------------------------------
    def string_ptr(self, text: str, *, nul: bool = False) -> str:
        key = (text, nul)
        name = self.string_cache.get(key)
        if name is None:
            data = text.encode("utf-8")
            if nul:
                data += b"\x00"
            arr = max(1, len(data))
            body = _llvm_bytes(data)
            if not data:
                body = '""'
            name = f"@ceru_str_{len(self.string_cache)}"
            self.string_cache[key] = name
            # LLVM constant initializers may not contain an empty c"..." with
            # zero length; use a one-byte initializer for the empty case.
            if len(data) == 0:
                self.string_globals.append(f"@ceru_str_{len(self.string_cache) - 1} = private unnamed_addr constant [1 x i8] zeroinitializer")
            else:
                self.string_globals.append(
                    f"@ceru_str_{len(self.string_cache) - 1} = private unnamed_addr constant [{len(data)} x i8] c{body}"
                )
        # Return a pointer to the first byte.
        idx = name.rsplit("_", 1)[-1]
        return f"getelementptr inbounds ([{max(1, len(text.encode('utf-8')) + (1 if nul else 0))} x i8], ptr {name}, i64 0, i64 0)"

    def string_value(self, text: str) -> str:
        return self.string_ptr(text, nul=False)

    def cstring_value(self, text: str) -> str:
        return self.string_ptr(text, nul=True)

    def const_i32(self, value: int) -> str:
        return str(int(value))

    def const_i64(self, value: int) -> str:
        if value > 0x7FFFFFFFFFFFFFFF:
            value -= 1 << 64
        return str(value)

    def fresh_ptr_array(self, values: list[str], prefix: str = "arr") -> str:
        if not values:
            return "null"
        arr = self.f.fresh(prefix)
        self.f.emit(f"{arr} = alloca [{len(values)} x ptr]")
        for i, value in enumerate(values):
            elem = self.f.fresh("elem")
            self.f.emit(f"{elem} = getelementptr [{len(values)} x ptr], ptr {arr}, i64 0, i64 {i}")
            self.f.emit(f"store ptr {value}, ptr {elem}")
        return arr

    def string_array(self, values: list[str], prefix: str = "names") -> str:
        ptrs = [self.cstring_value(v) for v in values]
        return self.fresh_ptr_array(ptrs, prefix)

    def truth(self, value: str) -> str:
        raw = self.f.call("i32", "crh_truth", [f"ptr {value}"])
        return self.f.icmp_ne_i32(raw)

    def bool_handle(self, condition: str) -> str:
        value = self.f.fresh("boolval")
        self.f.emit(f"{value} = zext i1 {condition} to i32")
        return self.f.call("ptr", "crh_bool", [f"i32 {value}"])

    def unit(self) -> str:
        return "@ceru_unit_value"

    def i32_truth(self, value: str) -> str:
        return self.f.icmp_ne_i32(value)

    def gen_scope_push(self) -> None:
        self.scopes.append({})

    def gen_scope_pop(self) -> None:
        self.scopes.pop()

    def bind_value(self, name: str, value: str, ty: Type | None = None) -> None:
        self.scopes[-1][name] = Binding("value", value, None, ty)

    def bind_cell(self, name: str, cell: str, ty: Type | None = None) -> None:
        self.scopes[-1][name] = Binding("cell", cell, None, ty)

    def bind_local(self, name: str, value: str, ty: Type | None = None) -> None:
        cell = self.f.call("ptr", "crh_cell_new", [f"ptr {value}"])
        slot = self.f.alloca_ptr("slot_" + _sanitize(name))
        self.f.store(cell, slot)
        self.scopes[-1][name] = Binding("slot", slot, None, ty)

    def bind_raw_value(self, name: str, value: str, rep: str, ty: Type) -> None:
        self.scopes[-1][name] = Binding("raw_value", value, rep, ty)

    def bind_raw_slot(self, name: str, slot: str, rep: str, ty: Type) -> None:
        self.scopes[-1][name] = Binding("raw_slot", slot, rep, ty)

    def cache_container(self, name: str, ty: Type | None = None) -> None:
        found = self.lookup(name)
        if found is None or found.container is not None:
            return
        if found.kind == "value":
            handle = found.loc
        elif found.kind == "cell":
            handle = found.loc
        elif found.kind == "slot":
            handle = self.f.load(found.loc)
        else:
            return
        union = self.f.fresh("cache_union")
        self.f.emit(f"{union} = getelementptr i8, ptr {handle}, i64 {self._CR_UNION_OFFSET}")
        value = self.f.fresh("cache_container")
        self.f.emit(f"{value} = load ptr, ptr {union}")
        found.container = value
        if self.is_i64_list(ty):
            slot = self.f.fresh("cache_items_slot")
            self.f.emit(f"{slot} = getelementptr i8, ptr {value}, i64 {self._CR_SEQ_I64_ITEMS_OFFSET}")
            items = self.f.fresh("cache_items")
            self.f.emit(f"{items} = load ptr, ptr {slot}")
            found.items = items
            length = self.f.fresh("cache_len")
            self.f.emit(f"{length} = load i64, ptr {value}")
            found.length = length

    def lookup(self, name: str) -> Binding | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def var_value(self, name: str) -> str:
        found = self.lookup(name)
        if found is None:
            raise BackendError(f"unbound local `{name}` in LLVM code generation")
        if found.kind == "value":
            return found.loc
        if found.kind == "cell":
            return self.f.call("ptr", "crh_cell_get", [f"ptr {found.loc}"])
        if found.kind == "slot":
            cell = self.f.load(found.loc)
            return self.f.call("ptr", "crh_cell_get", [f"ptr {cell}"])
        if found.kind == "raw_value":
            return self.box_native(found.loc, found.rep, found.ty)
        raw = self.raw_load(found)
        return self.box_native(raw, found.rep, found.ty)

    def var_cell(self, name: str) -> str:
        found = self.lookup(name)
        if found is None:
            raise BackendError(f"unbound local `{name}` in LLVM code generation")
        if found.kind == "cell":
            return found.loc
        if found.kind == "slot":
            return self.f.load(found.loc)
        raise BackendError(f"local `{name}` is not an assignable place")

    # -- native scalar representation ---------------------------------
    def native_type(self, ty: Type | None) -> str | None:
        if not isinstance(ty, Type) or ty.kind != "prim":
            return None
        if ty.name == "bool":
            return "i1"
        if ty.name == "char":
            return "i32"
        if ty.name in INTEGER_TYPES:
            return {
                "i8": "i8", "u8": "i8",
                "i16": "i16", "u16": "i16",
                "i32": "i32", "u32": "i32",
                "i64": "i64", "u64": "i64",
                "isize": "i64", "usize": "i64",
            }[ty.name]
        if ty.name == "f32":
            return "float"
        if ty.name == "f64":
            return "double"
        return None

    def native_unsigned(self, ty: Type | None) -> bool:
        return isinstance(ty, Type) and ty.kind == "prim" and ty.name in {"u8", "u16", "u32", "u64", "usize"}

    def raw_load(self, binding: Binding) -> str:
        out = self.f.fresh("raw")
        self.f.emit(f"{out} = load {binding.rep}, ptr {binding.loc}")
        return out

    def raw_store(self, binding: Binding, value: str) -> None:
        self.f.emit(f"store {binding.rep} {value}, ptr {binding.loc}")

    def coerce_native(self, value: str, frm: str, to: str, *, unsigned: bool = False) -> str:
        if frm == to:
            return value
        fbits = int(frm[1:]) if frm.startswith(("i", "u")) else 0
        tbits = int(to[1:]) if to.startswith(("i", "u")) else 0
        if fbits and tbits:
            if tbits > fbits:
                out = self.f.fresh("ext")
                self.f.emit(f"{out} = {'zext' if unsigned else 'sext'} {frm} {value} to {to}")
                return out
            if tbits < fbits:
                out = self.f.fresh("trunc")
                self.f.emit(f"{out} = trunc {frm} {value} to {to}")
                return out
            return value
        if frm.startswith("i") and to in ("float", "double"):
            out = self.f.fresh("uitofp" if unsigned else "sitofp")
            self.f.emit(f"{out} = {'uitofp' if unsigned else 'sitofp'} {frm} {value} to {to}")
            return out
        if frm in ("float", "double") and to.startswith("i"):
            out = self.f.fresh("fptosi")
            self.f.emit(f"{out} = fptosi {frm} {value} to {to}")
            return out
        raise BackendError(f"cannot coerce native `{frm}` to `{to}`")

    def unbox_native(self, value: str, ty: Type | None) -> tuple[str, str] | None:
        rep = self.native_type(ty)
        if rep is None:
            return None
        assert ty is not None
        name = ty.name
        if name == "bool":
            raw = self.f.call("i32", "crh_to_bool", [f"ptr {value}"])
            out = self.f.fresh("bool")
            self.f.emit(f"{out} = trunc i32 {raw} to i1")
            return out, rep
        if name == "char":
            raw = self.f.call("i64", "crh_to_i64", [f"ptr {value}"])
            return self.coerce_native(raw, "i64", rep), rep
        if name in INTEGER_TYPES:
            if self.native_unsigned(ty):
                raw = self.f.call("i64", "crh_to_u64", [f"ptr {value}"])
            else:
                raw = self.f.call("i64", "crh_to_i64", [f"ptr {value}"])
            return self.coerce_native(raw, "i64", rep, unsigned=self.native_unsigned(ty)), rep
        if name == "f32":
            raw = self.f.call("float", "crh_to_f32", [f"ptr {value}"])
            return raw, rep
        if name == "f64":
            raw = self.f.call("double", "crh_to_f64", [f"ptr {value}"])
            return raw, rep
        return None

    def box_native(self, value: str, rep: str | None, ty: Type | None) -> str:
        if rep is None or not isinstance(ty, Type):
            raise BackendError("internal error: missing native scalar type")
        name = ty.name
        if name == "bool":
            ext = self.f.fresh("boolext")
            self.f.emit(f"{ext} = zext i1 {value} to i32")
            return self.f.call("ptr", "crh_bool", [f"i32 {ext}"])
        if name == "char":
            ext = self.coerce_native(value, rep, "i32")
            return self.f.call("ptr", "crh_char", [f"i32 {ext}"])
        if name in INTEGER_TYPES:
            wide = self.coerce_native(value, rep, "i64", unsigned=self.native_unsigned(ty))
            fn = "crh_uint" if self.native_unsigned(ty) else "crh_int"
            return self.f.call("ptr", fn, [f"i64 {wide}"])
        if name == "f32":
            return self.f.call("ptr", "crh_float", [f"double {self.coerce_native(value, 'float', 'double')}"])
        if name == "f64":
            return self.f.call("ptr", "crh_float", [f"double {value}"])
        raise BackendError(f"internal error: cannot box native `{display_type(ty)}`")

    # CrValue/CrSeq/CrBytes layout used by the inline container fast paths.
    _CR_UNION_OFFSET = 8
    _CR_VALUE_SIZE = 24
    _CR_SEQ_ITEMS_OFFSET = 16
    _CR_SEQ_I64_ITEMS_OFFSET = 24
    _CR_BYTES_DATA_OFFSET = 8

    def is_i64_list(self, ty: Type | None) -> bool:
        return (
            isinstance(ty, Type)
            and ty.kind == "list"
            and len(ty.args) == 1
            and ty.args[0].kind == "prim"
            and ty.args[0].name == "i64"
        )

    def is_bytes_type(self, ty: Type | None) -> bool:
        return isinstance(ty, Type) and ty.kind == "prim" and ty.name == "Bytes"

    def is_container_type(self, ty: Type | None) -> bool:
        return isinstance(ty, Type) and (ty.kind in ("list", "map", "set") or self.is_bytes_type(ty))

    def is_i64_map(self, ty: Type | None) -> bool:
        return (
            isinstance(ty, Type)
            and ty.kind == "map"
            and len(ty.args) == 2
            and ty.args[0].kind == "prim" and ty.args[0].name == "i64"
            and ty.args[1].kind == "prim" and ty.args[1].name == "i64"
        )

    def map_ptr(self, base: ast.Expr) -> str:
        return self.container_ptr(base, "map")

    def map_get_call(self, expr: ast.Expr) -> ast.CallExpr | None:
        if not isinstance(expr, ast.CallExpr):
            return None
        receiver = self.call_receiver(expr)
        if receiver is None or not self.is_i64_map(getattr(receiver, "ty", None)):
            return None
        if self.call_name(expr) != "get" or len(expr.args) != 1:
            return None
        return expr

    def container_handle(self, expr: ast.Expr) -> str:
        target = expr
        while isinstance(target, ast.ParenExpr):
            target = target.expr
        if isinstance(target, ast.PathExpr) and len(target.path) == 1:
            found = self.lookup(target.path[0])
            if found is not None:
                if found.kind == "value":
                    return found.loc
                if found.kind == "cell":
                    return found.loc
                if found.kind == "slot":
                    return self.f.load(found.loc)
        return self.emit_expr(expr)

    def container_ptr(self, base: ast.Expr, prefix: str) -> str:
        target = base
        while isinstance(target, ast.ParenExpr):
            target = target.expr
        if isinstance(target, ast.PathExpr) and len(target.path) == 1:
            found = self.lookup(target.path[0])
            if found is not None and found.container is not None:
                return found.container
        handle = self.container_handle(base)
        union = self.f.fresh(prefix + "_union")
        self.f.emit(f"{union} = getelementptr i8, ptr {handle}, i64 {self._CR_UNION_OFFSET}")
        out = self.f.fresh(prefix)
        self.f.emit(f"{out} = load ptr, ptr {union}")
        return out

    def seq_ptr(self, base: ast.Expr) -> str:
        return self.container_ptr(base, "seq")

    def list_i64_items(self, base: ast.Expr) -> str:
        target = base
        while isinstance(target, ast.ParenExpr):
            target = target.expr
        if isinstance(target, ast.PathExpr) and len(target.path) == 1:
            found = self.lookup(target.path[0])
            if found is not None and found.items is not None:
                return found.items
        seq = self.seq_ptr(base)
        slot = self.f.fresh("list_items_slot")
        self.f.emit(f"{slot} = getelementptr i8, ptr {seq}, i64 {self._CR_SEQ_I64_ITEMS_OFFSET}")
        items = self.f.fresh("list_items")
        self.f.emit(f"{items} = load ptr, ptr {slot}, align 8")
        return items

    def bytes_struct_ptr(self, base: ast.Expr) -> str:
        return self.container_ptr(base, "bytes")

    def emit_bounds_check(self, index: str, length: str) -> None:
        too_high = self.f.fresh("oob")
        self.f.emit(f"{too_high} = icmp uge i64 {index}, {length}")
        ok = self.f.fresh_label("bounds_ok")
        fail = self.f.fresh_label("bounds_fail")
        self.f.cond_branch(too_high, fail, ok)
        self.f.start(fail)
        self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0004')}", f"ptr {self.cstring_value('index out of bounds')}"])
        self.f.emit("unreachable")
        self.f.terminated = True
        self.f.start(ok)

    def list_i64_len(self, base: ast.Expr) -> str:
        target = base
        while isinstance(target, ast.ParenExpr):
            target = target.expr
        if isinstance(target, ast.PathExpr) and len(target.path) == 1:
            found = self.lookup(target.path[0])
            if found is not None and found.length is not None:
                return found.length
        seq = self.seq_ptr(base)
        out = self.f.fresh("list_len")
        self.f.emit(f"{out} = load i64, ptr {seq}")
        return out

    def list_i64_index(self, base: ast.Expr, index: ast.Expr) -> tuple[str, str, Type] | None:
        native_index = self.native_expr(index)
        if native_index is None:
            return None
        idx, irep, _ = native_index
        if irep != "i64":
            idx = self.coerce_native(idx, irep, "i64", unsigned=self.native_unsigned(index.ty))
        length = self.list_i64_len(base)
        self.emit_bounds_check(idx, length)
        items = self.list_i64_items(base)
        elem = self.f.fresh("elem")
        self.f.emit(f"{elem} = getelementptr i64, ptr {items}, i64 {idx}")
        out = self.f.fresh("elem_i64")
        self.f.emit(f"{out} = load i64, ptr {elem}, align 8")
        elem_ty = base.ty.args[0] if isinstance(getattr(base, "ty", None), Type) and base.ty.args else None
        if elem_ty is None:
            return None
        return out, "i64", elem_ty
    def fast_index_native(self, expr: ast.IndexExpr) -> tuple[str, str, Type] | None:
        base_ty = getattr(expr.base, "ty", None)
        if self.is_i64_list(base_ty):
            return self.list_i64_index(expr.base, expr.index)
        if self.is_bytes_type(base_ty):
            native_index = self.native_expr(expr.index)
            if native_index is None:
                return None
            idx, irep, _ = native_index
            if irep != "i64":
                idx = self.coerce_native(idx, irep, "i64", unsigned=self.native_unsigned(expr.index.ty))
            data_struct = self.bytes_struct_ptr(expr.base)
            length = self.f.fresh("bytes_len")
            self.f.emit(f"{length} = load i64, ptr {data_struct}, align 8")
            self.emit_bounds_check(idx, length)
            data_slot = self.f.fresh("bytes_data_slot")
            self.f.emit(f"{data_slot} = getelementptr i8, ptr {data_struct}, i64 {self._CR_BYTES_DATA_OFFSET}")
            data = self.f.fresh("bytes_data")
            self.f.emit(f"{data} = load ptr, ptr {data_slot}, align 8")
            addr = self.f.fresh("byte_addr")
            self.f.emit(f"{addr} = getelementptr i8, ptr {data}, i64 {idx}")
            out = self.f.fresh("byte")
            self.f.emit(f"{out} = load i8, ptr {addr}")
            elem_ty = getattr(expr, "ty", None)
            if not isinstance(elem_ty, Type) or self.native_type(elem_ty) is None:
                return None
            return out, self.native_type(elem_ty) or "i8", elem_ty
        return None

    def call_receiver(self, call: ast.CallExpr) -> ast.Expr | None:
        return getattr(call, "receiver", None)

    def call_name(self, call: ast.CallExpr) -> str:
        return getattr(getattr(call, "method", None), "name", "")

    def fast_container_call_native(self, call: ast.CallExpr) -> tuple[str, str, Type] | None:
        receiver = self.call_receiver(call)
        if receiver is None:
            return None
        rty = getattr(receiver, "ty", None)
        name = self.call_name(call)
        if self.is_i64_list(rty) and name == "len":
            value = self.list_i64_len(receiver)
            return value, "i64", call.ty
        if self.is_bytes_type(rty) and name == "len":
            data_struct = self.bytes_struct_ptr(receiver)
            value = self.f.fresh("bytes_len")
            self.f.emit(f"{value} = load i64, ptr {data_struct}, align 8")
            return value, "i64", call.ty
        return None

    def fast_container_stmt_call(self, call: ast.CallExpr) -> bool:
        receiver = self.call_receiver(call)
        if receiver is None:
            return False
        rty = getattr(receiver, "ty", None)
        name = self.call_name(call)
        if self.is_i64_map(rty) and name == "insert":
            if len(call.args) != 2:
                return False
            nk = self.native_expr(call.args[0].expr)
            nv = self.native_expr(call.args[1].expr)
            if nk is None or nv is None:
                return False
            key, krep, _ = nk
            value, vrep, _ = nv
            if krep != "i64":
                key = self.coerce_native(key, krep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
            if vrep != "i64":
                value = self.coerce_native(value, vrep, "i64", unsigned=self.native_unsigned(call.args[1].expr.ty))
            map_value = self.map_ptr(receiver)
            self.f.call("void", "crh_i64map_insert", [f"ptr {map_value}", f"i64 {key}", f"i64 {value}"])
            return True
        if self.is_i64_list(rty) and name in ("set", "push"):
            seq = self.seq_ptr(receiver)
            if name == "set":
                if len(call.args) != 2:
                    return False
                ni = self.native_expr(call.args[0].expr)
                nv = self.native_expr(call.args[1].expr)
                if ni is None or nv is None:
                    return False
                idx, irep, _ = ni
                value, vrep, _ = nv
                if irep != "i64":
                    idx = self.coerce_native(idx, irep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
                if vrep != "i64":
                    value = self.coerce_native(value, vrep, "i64", unsigned=self.native_unsigned(call.args[1].expr.ty))
                length = self.list_i64_len(receiver)
                self.emit_bounds_check(idx, length)
                items = self.list_i64_items(receiver)
                elem = self.f.fresh("elem")
                self.f.emit(f"{elem} = getelementptr i64, ptr {items}, i64 {idx}")
                self.f.emit(f"store i64 {value}, ptr {elem}, align 8")
                return True
            if name == "push":
                if len(call.args) != 1:
                    return False
                nv = self.native_expr(call.args[0].expr)
                if nv is None:
                    return False
                value, vrep, _ = nv
                if vrep != "i64":
                    value = self.coerce_native(value, vrep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
                length = self.f.fresh("list_len")
                self.f.emit(f"{length} = load i64, ptr {seq}, align 8")
                cap_ptr = self.f.fresh("cap_ptr")
                self.f.emit(f"{cap_ptr} = getelementptr i8, ptr {seq}, i64 8")
                cap2 = self.f.fresh("list_cap2")
                self.f.emit(f"{cap2} = load i64, ptr {cap_ptr}, align 8")
                full = self.f.fresh("list_full")
                self.f.emit(f"{full} = icmp eq i64 {length}, {cap2}")
                grow_l = self.f.fresh_label("list_grow")
                cont_l = self.f.fresh_label("list_push")
                self.f.cond_branch(full, grow_l, cont_l)
                self.f.start(grow_l)
                self.f.call("void", "crh_i64seq_grow", [f"ptr {seq}"])
                self.f.branch(cont_l)
                self.f.start(cont_l)
                items_slot = self.f.fresh("items_slot")
                self.f.emit(f"{items_slot} = getelementptr i8, ptr {seq}, i64 {self._CR_SEQ_I64_ITEMS_OFFSET}")
                items = self.f.fresh("items")
                self.f.emit(f"{items} = load ptr, ptr {items_slot}, align 8")
                target = receiver
                while isinstance(target, ast.ParenExpr):
                    target = target.expr
                if isinstance(target, ast.PathExpr) and len(target.path) == 1:
                    found = self.lookup(target.path[0])
                    if found is not None:
                        found.items = items
                elem = self.f.fresh("elem")
                self.f.emit(f"{elem} = getelementptr i64, ptr {items}, i64 {length}")
                self.f.emit(f"store i64 {value}, ptr {elem}, align 8")
                next_len = self.f.fresh("next_len")
                self.f.emit(f"{next_len} = add i64 {length}, 1")
                self.f.emit(f"store i64 {next_len}, ptr {seq}, align 8")
                target = receiver
                while isinstance(target, ast.ParenExpr):
                    target = target.expr
                if isinstance(target, ast.PathExpr) and len(target.path) == 1:
                    found = self.lookup(target.path[0])
                    if found is not None:
                        found.length = next_len
                return True
        return False

    def native_expr(self, expr: ast.Expr) -> tuple[str, str, Type] | None:
        """Return an unboxed scalar value, its LLVM type, and Cerulean type."""
        if not isinstance(getattr(expr, "ty", None), Type):
            return None
        ty = expr.ty
        rep = self.native_type(ty)
        if rep is None:
            return None
        if not self.native_supported(expr):
            return None
        if isinstance(expr, ast.ParenExpr):
            return self.native_expr(expr.expr)
        if isinstance(expr, ast.IntLit):
            return self.const_i64(expr.value) if rep == "i64" else str(expr.value), rep, ty
        if isinstance(expr, ast.FloatLit):
            return _llvm_float(expr.value), rep, ty
        if isinstance(expr, ast.BoolLit):
            return ("1" if expr.value else "0"), rep, ty
        if isinstance(expr, ast.PathExpr):
            if expr.path and expr.path[0] == "result" and self.native_ret_rep is not None:
                raw = self.f.fresh("result")
                self.f.emit(f"{raw} = load {self.native_ret_rep}, ptr {self.ret_slot}")
                return raw, self.native_ret_rep, self.native_ret_ty or ty
            found = None
            if len(expr.path) == 1:
                found = self.lookup(expr.path[0])
                if found is not None:
                    if found.kind == "raw_value":
                        return found.loc, found.rep or rep, found.ty or ty
                    if found.kind == "raw_slot":
                        return self.raw_load(found), found.rep or rep, found.ty or ty
            if found is None:
                found = self.lookup(expr.path[0]) if expr.path else None
            if len(expr.path) == 1 and found is not None and found.kind in ("value", "cell", "slot"):
                boxed = self.var_value(expr.path[0])
                raw = self.unbox_native(boxed, ty)
                if raw is not None:
                    return raw[0], raw[1], ty
            if len(expr.path) > 1:
                boxed = self.emit_expr(expr)
                raw = self.unbox_native(boxed, ty)
                if raw is not None:
                    return raw[0], raw[1], ty
            kind = getattr(expr, "path_kind", "")
            if kind == "const":
                info = getattr(expr, "path_obj", None)
                if isinstance(info, ConstInfo):
                    inner = self.native_expr(info.value)
                    if inner is not None:
                        val, irep, ity = inner
                        return self.coerce_native(val, irep, rep, unsigned=self.native_unsigned(ty)), rep, ty
            if kind == "static":
                info = getattr(expr, "path_obj", None)
                if isinstance(info, ConstInfo) and info.qualified in self.static_names:
                    boxed = self.f.load("@" + self.static_names[info.qualified])
                    return self.unbox_native(boxed, ty)
            return None
        if isinstance(expr, ast.UnaryExpr):
            if expr.op == "-":
                inner = self.native_expr(expr.expr)
                if inner is None or rep not in ("i8", "i16", "i32", "i64", "float", "double"):
                    return None
                val, irep, _ = inner
                bits = int(rep[1:]) if rep.startswith("i") else 0
                if bits:
                    zero = "0"
                else:
                    zero = "0.000000e+00"
                out = self.f.fresh("neg")
                self.f.emit(f"{out} = fsub {rep} {zero}, {val}" if bits == 0 else f"{out} = sub {rep} {zero}, {val}")
                return out, rep, ty
            if expr.op == "!":
                cond = self.condition(expr.expr)
                out = self.f.fresh("not")
                self.f.emit(f"{out} = xor i1 {cond}, true")
                return out, "i1", ty
            return None
        if isinstance(expr, ast.BinaryExpr):
            if expr.op == "??":
                return self.native_coalesce(expr)
            return self.native_binary(expr)
        if isinstance(expr, ast.IndexExpr):
            fast = self.fast_index_native(expr)
            if fast is not None:
                return fast
        if isinstance(expr, ast.CallExpr):
            fast = self.fast_container_call_native(expr)
            if fast is not None:
                return fast
        if isinstance(expr, ast.CastExpr) and expr.kind in ("as", "as!"):
            target = getattr(expr, "cast_target", None)
            if not isinstance(target, Type):
                return None
            trep = self.native_type(target)
            if trep is None:
                return None
            inner = self.native_expr(expr.expr)
            if inner is None:
                return None
            val, irep, ity = inner
            if expr.kind == "as":
                safety = False
                if irep.startswith("i") and trep.startswith("i"):
                    if int(trep[1:]) >= int(irep[1:]):
                        safety = True
                    elif self.native_unsigned(ity) and not self.native_unsigned(target) and int(trep[1:]) > int(irep[1:]) - 1:
                        safety = True
                if irep.startswith("i") and trep in ("float", "double"):
                    bits = int(irep[1:])
                    if trep == "double" and bits <= 32:
                        safety = True
                    elif trep == "float" and bits <= 24:
                        safety = True
                if not safety:
                    return None
            try:
                coerced = self.coerce_native(val, irep, trep, unsigned=self.native_unsigned(ity))
            except BackendError:
                return None
            return coerced, trep, target
        if isinstance(expr, (ast.CallExpr, ast.IndexExpr, ast.FieldExpr)):
            boxed = self.emit_expr(expr)
            raw = self.unbox_native(boxed, ty)
            if raw is not None:
                return raw[0], raw[1], ty
            return None
        return None

    def native_coalesce(self, expr: ast.BinaryExpr) -> tuple[str, str, Type] | None:
        call = self.map_get_call(expr.left)
        if call is None:
            return None
        rep = self.native_type(expr.ty)
        if rep != "i64":
            return None
        key_native = self.native_expr(call.args[0].expr)
        if key_native is None:
            return None
        key, krep, _ = key_native
        if krep != "i64":
            key = self.coerce_native(key, krep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
        receiver = self.call_receiver(call)
        assert receiver is not None
        map_value = self.map_ptr(receiver)
        out_slot = self.f.entry_alloca_type("i64", "map_value")
        found = self.f.call("i32", "crh_i64map_get", [f"ptr {map_value}", f"i64 {key}", f"ptr {out_slot}"])
        found_l = self.f.fresh_label("map_found")
        missing_l = self.f.fresh_label("map_missing")
        done_l = self.f.fresh_label("map_done")
        self.f.cond_branch(self.f.icmp_ne_i32(found), found_l, missing_l)
        self.f.start(found_l)
        value = self.f.fresh("map_value_load")
        self.f.emit(f"{value} = load i64, ptr {out_slot}, align 8")
        self.f.emit(f"store i64 {value}, ptr {out_slot}, align 8")
        self.f.branch(done_l)
        self.f.start(missing_l)
        fallback = self.native_expr(expr.right)
        if fallback is None:
            boxed = self.emit_expr(expr.right)
            fallback = self.unbox_native(boxed, expr.ty)
        if fallback is None:
            self.unsupported("map fallback is not a native scalar", expr.span)
        fv, frep, _ = fallback
        if frep != "i64":
            fv = self.coerce_native(fv, frep, "i64", unsigned=self.native_unsigned(expr.right.ty))
        self.f.emit(f"store i64 {fv}, ptr {out_slot}, align 8")
        self.f.branch(done_l)
        self.f.start(done_l)
        out = self.f.fresh("map_coalesce")
        self.f.emit(f"{out} = load i64, ptr {out_slot}, align 8")
        return out, "i64", expr.ty

    def native_binary(self, expr: ast.BinaryExpr) -> tuple[str, str, Type] | None:
        if not self.native_supported(expr.left) or not self.native_supported(expr.right):
            return None
        ty = expr.ty
        rep = self.native_type(ty)
        if rep is None:
            return None
        op = expr.op
        if op in ("&&", "||"):
            left = self.condition(expr.left)
            out = self.f.alloca_ptr("raw_logic")
            default = "1" if op == "||" else "0"
            self.f.emit(f"store i1 {default}, ptr {out}")
            rhs_l = self.f.fresh_label("raw_logic_rhs")
            done_l = self.f.fresh_label("raw_logic_done")
            if op == "&&":
                self.f.cond_branch(left, rhs_l, done_l)
            else:
                self.f.cond_branch(left, done_l, rhs_l)
            self.f.start(rhs_l)
            right = self.condition(expr.right)
            self.f.emit(f"store i1 {right}, ptr {out}")
            self.f.branch(done_l)
            self.f.start(done_l)
            value = self.f.fresh("raw_logic_out")
            self.f.emit(f"{value} = load i1, ptr {out}")
            return value, "i1", ty
        left = self.native_expr(expr.left)
        right = self.native_expr(expr.right)
        if left is None or right is None:
            return None
        lv, lrep, lty = left
        rv, rrep, rty = right
        if op in ("==", "!=", "<", "<=", ">", ">="):
            if lrep != rrep:
                if lrep.startswith(("i", "u")) and rrep.startswith(("i", "u")):
                    target = "i64" if "i64" in (lrep, rrep) else lrep if int(lrep[1:]) >= int(rrep[1:]) else rrep
                    lv = self.coerce_native(lv, lrep, target, unsigned=self.native_unsigned(lty))
                    rv = self.coerce_native(rv, rrep, target, unsigned=self.native_unsigned(rty))
                    lrep = rrep = target
                else:
                    return None
            if lrep in ("float", "double"):
                pred = {"==": "oeq", "!=": "une", "<": "olt", "<=": "ole", ">": "ogt", ">=": "oge"}[op]
                out = self.f.fresh("fcmp")
                self.f.emit(f"{out} = fcmp {pred} {lrep} {lv}, {rv}")
                return out, "i1", ty
            pred = {"==": "eq", "!=": "ne", "<": "slt", "<=": "sle", ">": "sgt", ">=": "sge"}[op]
            if self.native_unsigned(lty):
                pred = {"==": "eq", "!=": "ne", "<": "ult", "<=": "ule", ">": "ugt", ">=": "uge"}[op]
            out = self.f.fresh("icmp")
            self.f.emit(f"{out} = icmp {pred} {lrep} {lv}, {rv}")
            return out, "i1", ty
        if lrep != rrep:
            if lrep.startswith(("i", "u")) and rrep.startswith(("i", "u")):
                target = "i64" if "i64" in (lrep, rrep) else lrep if int(lrep[1:]) >= int(rrep[1:]) else rrep
                lv = self.coerce_native(lv, lrep, target, unsigned=self.native_unsigned(lty))
                rv = self.coerce_native(rv, rrep, target, unsigned=self.native_unsigned(rty))
                lrep = rrep = target
            else:
                return None
        if rep != lrep:
            if rep.startswith(("i", "u")) and lrep.startswith(("i", "u")):
                lv = self.coerce_native(lv, lrep, rep, unsigned=self.native_unsigned(lty))
                rv = self.coerce_native(rv, lrep, rep, unsigned=self.native_unsigned(rty))
            else:
                return None
        unsigned = self.native_unsigned(ty)
        if rep in ("float", "double"):
            if op not in ("+", "-", "*", "/", "%"):
                return None
            opname = {"+": "fadd", "-": "fsub", "*": "fmul", "/": "fdiv", "%": "frem"}[op]
            out = self.f.fresh("fop")
            self.f.emit(f"{out} = {opname} {rep} {lv}, {rv}")
            return out, rep, ty
        if op in ("+", "-", "*"):
            out = self.f.fresh("arith")
            intrinsic = {"+": "add", "-": "sub", "*": "mul"}[op]
            if self.release:
                self.f.emit(f"{out} = {intrinsic} {rep} {lv}, {rv}")
                return out, rep, ty
            tup = self.f.fresh("ov")
            self.f.emit(f"{tup} = call {{ {rep}, i1 }} @llvm.{'u' if unsigned else 's'}{intrinsic}.with.overflow.{rep}({rep} {lv}, {rep} {rv})")
            self.decls.declare("{ " + rep + ", i1 }", f"llvm.{'u' if unsigned else 's'}{intrinsic}.with.overflow.{rep}", [rep, rep])
            self.f.emit(f"{out} = extractvalue {{ {rep}, i1 }} {tup}, 0")
            overflow = self.f.fresh("overflow")
            self.f.emit(f"{overflow} = extractvalue {{ {rep}, i1 }} {tup}, 1")
            ok = self.f.fresh_label("arith_ok")
            fail = self.f.fresh_label("arith_fail")
            self.f.cond_branch(overflow, fail, ok)
            self.f.start(fail)
            self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0003')}", f"ptr {self.cstring_value('integer overflow')}"])
            self.f.emit("unreachable")
            self.f.terminated = True
            self.f.start(ok)
            return out, rep, ty
        if op in ("/", "%"):
            zero = "0.0" if rep in ("float", "double") else "0"
            zero_cmp = self.f.fresh("zero")
            pred = "oeq" if rep in ("float", "double") else "eq"
            if rep in ("float", "double"):
                self.f.emit(f"{zero_cmp} = fcmp {pred} {rep} {rv}, 0.0")
            else:
                self.f.emit(f"{zero_cmp} = icmp eq {rep} {rv}, 0")
            ok = self.f.fresh_label("div_ok")
            fail = self.f.fresh_label("div_fail")
            self.f.cond_branch(zero_cmp, fail, ok)
            self.f.start(fail)
            self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0003')}", f"ptr {self.cstring_value('division by zero')}"])
            self.f.emit("unreachable")
            self.f.terminated = True
            self.f.start(ok)
            out = self.f.fresh("div")
            if rep in ("float", "double"):
                self.f.emit(f"{out} = {'frem' if op == '%' else 'fdiv'} {rep} {lv}, {rv}")
            else:
                nonneg = self.value_nonnegative(expr.left) and self.value_nonnegative(expr.right)
                if nonneg and not unsigned:
                    neg_left = self.f.fresh("div_neg_left")
                    self.f.emit(f"{neg_left} = icmp slt {rep} {lv}, 0")
                    neg_right = self.f.fresh("div_neg_right")
                    self.f.emit(f"{neg_right} = icmp slt {rep} {rv}, 0")
                    negative = self.f.fresh("div_negative")
                    self.f.emit(f"{negative} = or i1 {neg_left}, {neg_right}")
                    neg_l = self.f.fresh_label("div_neg")
                    pos_l = self.f.fresh_label("div_pos")
                    done_l = self.f.fresh_label("div_done")
                    self.f.cond_branch(negative, neg_l, pos_l)
                    self.f.start(neg_l)
                    signed = self.f.fresh("signed_div")
                    self.f.emit(f"{signed} = {'srem' if op == '%' else 'sdiv'} {rep} {lv}, {rv}")
                    self.f.branch(done_l)
                    self.f.start(pos_l)
                    unsigned_val = self.f.fresh("unsigned_div")
                    self.f.emit(f"{unsigned_val} = {'urem' if op == '%' else 'udiv'} {rep} {lv}, {rv}")
                    self.f.branch(done_l)
                    self.f.start(done_l)
                    result = self.f.fresh("div_result")
                    self.f.emit(f"{result} = phi {rep} [ {signed}, %{neg_l} ], [ {unsigned_val}, %{pos_l} ]")
                    return result, rep, ty
                opname = ("urem" if unsigned else "srem") if op == "%" else ("udiv" if unsigned else "sdiv")
                self.f.emit(f"{out} = {opname} {rep} {lv}, {rv}")
            return out, rep, ty
        if op in ("&", "|", "^"):
            if rep in ("float", "double"):
                return None
            out = self.f.fresh("bit")
            name = {"&": "and", "|": "or", "^": "xor"}[op]
            self.f.emit(f"{out} = {name} {rep} {lv}, {rv}")
            return out, rep, ty
        if op in ("<<", ">>"):
            if rep not in ("i8", "i16", "i32", "i64"):
                return None
            amount = self.coerce_native(rv, rrep, rep, unsigned=self.native_unsigned(rty))
            limit = str(int(rep[1:]))
            too_big = self.f.fresh("shift_big")
            self.f.emit(f"{too_big} = icmp uge {rep} {amount}, {limit}")
            ok = self.f.fresh_label("shift_ok")
            fail = self.f.fresh_label("shift_fail")
            self.f.cond_branch(too_big, fail, ok)
            self.f.start(fail)
            self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0003')}", f"ptr {self.cstring_value('invalid shift count')}"])
            self.f.emit("unreachable")
            self.f.terminated = True
            self.f.start(ok)
            out = self.f.fresh("shift")
            self.f.emit(f"{out} = {'shl' if op == '<<' else ('lshr' if unsigned else 'ashr')} {rep} {lv}, {amount}")
            return out, rep, ty
        return None

    def condition(self, expr: ast.Expr) -> str:
        native = self.native_expr(expr)
        if native is not None:
            value, rep, _ = native
            if rep == "i1":
                return value
            if rep.startswith("i"):
                out = self.f.fresh("cond")
                self.f.emit(f"{out} = icmp ne {rep} {value}, 0")
                return out
        return self.truth(self.emit_expr(expr))

    # -- program ------------------------------------------------------
    def generate(self) -> LLVMProgram:
        self.declare_wrappers()
        self.assign_names()
        self.assign_native_functions()
        self.assign_closures()
        self.main_fn = self.find_main()
        self.emit_foreign()
        # Closures are emitted before ordinary functions so their symbols are
        # available to constant/static initializers and direct function bodies.
        for node in self.closure_exprs:
            self.emit_closure_def(node)
        for fn in sorted(self.program.functions.values(), key=lambda f: f.qualified):
            if fn.decl is None or fn.is_foreign or fn.qualified not in self.fn_names:
                continue
            self.emit_function(fn)
        self.emit_static_globals()
        if self.program.statics:
            self.emit_init_globals()
        self.emit_main()
        header = [
            "; generated by the Cerulean LLVM backend; do not edit",
            'source_filename = "cerulean"',
            f'target triple = "{target_triple()}"',
            "",
        ]
        text = "\n".join(
            header
            + list(self.decls.items.values())
            + self.string_globals
            + [d for d in self.decls.globals]
            + self.defs
        ) + "\n"
        lp = LLVMProgram(text, sorted(self.libs), list(self.c_sources), list(self.cxx_sources))
        lp.ir_hash = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
        runtime_files = [
            (_RUNTIME_DIR / "cruntime.h").read_text(encoding="utf-8"),
            (_RUNTIME_DIR / "cruntime.c").read_text(encoding="utf-8"),
            (_RUNTIME_DIR / "crshim.c").read_text(encoding="utf-8"),
        ]
        lp.runtime_hash = _art_hash("cerulean.llvm-runtime.v1", runtime_files)
        lp.artifact_hash = _art_hash(
            "cerulean.llvm-backend.v1",
            [lp.ir_hash, lp.runtime_hash, "|".join(lp.libs), *lp.c_sources, *lp.cxx_sources],
        )
        return lp

    def unsupported(self, message: str, span: Span | None = None) -> None:
        raise BackendError(message, span, "E0809")

    # -- foreign -------------------------------------------------------
    def emit_foreign(self) -> None:
        for name, fi in sorted(self.program.foreigns.items()):
            abi = (fi.abi or "").lower()
            if abi == "intrinsic":
                for fn in sorted(fi.functions.values(), key=lambda f: f.name):
                    if not fn.name.startswith("platform_host_") or fn.name == "platform_host_conn_fd":
                        continue
                    self.foreign_decls[fn.name] = (
                        self.ffi_llvm_type(fn.ret),
                        [self.ffi_llvm_type(p.ty) for p in fn.params],
                    )
                    argtypes = ", ".join(self.ffi_llvm_type(p.ty) for p in fn.params)
                    key = "foreign:" + fn.name
                    self.decls.declare_raw(
                        f"declare {self.ffi_llvm_type(fn.ret)} @{fn.name}({argtypes})", key
                    )
                continue
            if abi not in ("c", "c++"):
                self.unsupported(
                    f"LLVM backend supports C foreign modules only; `{name}` uses `{fi.abi}`",
                    fi.decl.span if fi.decl is not None else None,
                )
            for link in fi.links:
                lib = link.strip()
                if lib:
                    self.libs.add(lib)
            for fn in sorted(fi.functions.values(), key=lambda f: f.name):
                self.foreign_decls[fn.name] = (self.ffi_llvm_type(fn.ret), [self.ffi_llvm_type(p.ty) for p in fn.params])
                argtypes = ", ".join(self.ffi_llvm_type(p.ty) for p in fn.params)
                key = "foreign:" + fn.name
                self.decls.declare_raw(f"declare {self.ffi_llvm_type(fn.ret)} @{fn.name}({argtypes})", key)
            if abi == "c":
                lines = ["/* generated Cerulean C foreign unit */", "#include <stdint.h>", "#include <stddef.h>"]
                for include in fi.includes:
                    inc = include.strip()
                    if inc.startswith("<") or inc.startswith('"'):
                        lines.append(f"#include {inc}")
                    else:
                        lines.append(f"#include <{inc}>")
                for block in fi.code:
                    if block.lang.lower() not in ("c",):
                        self.unsupported(f"LLVM backend cannot compile `{block.lang}` foreign code", block.span)
                    lines.append(block.body)
                for fn in sorted(fi.functions.values(), key=lambda f: f.name):
                    params = ", ".join(self.ffi_ctype(p.ty) for p in fn.params) or "void"
                    lines.append(f"extern {self.ffi_ctype(fn.ret)} {fn.name}({params});")
                self.c_sources.append("\n".join(lines) + "\n")
            else:
                lines = ["/* generated Cerulean C++ foreign unit */"]
                for include in fi.includes:
                    inc = include.strip()
                    if inc.startswith("<") or inc.startswith('"'):
                        lines.append(f"#include {inc}")
                    else:
                        lines.append(f"#include <{inc}>")
                for block in fi.code:
                    if block.lang.lower() not in ("c++", "cpp"):
                        self.unsupported(f"LLVM backend cannot compile `{block.lang}` foreign code", block.span)
                    lines.append(block.body)
                for fn in sorted(fi.functions.values(), key=lambda f: f.name):
                    params = ", ".join(self.ffi_ctype(p.ty) for p in fn.params) or "void"
                    lines.append(f"extern \"C\" {self.ffi_ctype(fn.ret)} {fn.name}({params});")
                self.cxx_sources.append("\n".join(lines) + "\n")

    def ffi_ctype(self, ty: Type) -> str:
        if ty.kind == "unit":
            return "void"
        if ty.kind == "prim":
            table = {
                "bool": "int", "char": "unsigned int", "i8": "int8_t", "i16": "int16_t",
                "i32": "int32_t", "i64": "int64_t", "u8": "uint8_t", "u16": "uint16_t",
                "u32": "uint32_t", "u64": "uint64_t", "isize": "intptr_t", "usize": "size_t",
                "f32": "float", "f64": "double", "Text": "const char *", "Bytes": "void *",
            }
            if ty.name in table:
                return table[ty.name]
        if ty.kind == "ptr":
            return "void *"
        self.unsupported(f"FFI type `{display_type(ty)}` is not supported by the LLVM backend")
        return "void *"

    def ffi_llvm_type(self, ty: Type) -> str:
        if ty.kind == "unit":
            return "void"
        if ty.kind == "ptr":
            return "ptr"
        if ty.kind == "prim":
            return {
                "bool": "i32", "char": "i32", "i8": "i8", "i16": "i16", "i32": "i32",
                "i64": "i64", "u8": "i8", "u16": "i16", "u32": "i32", "u64": "i64",
                "isize": "i64", "usize": "i64", "f32": "float", "f64": "double",
                "Text": "ptr", "Bytes": "ptr",
            }.get(ty.name, "ptr")
        self.unsupported(f"FFI type `{display_type(ty)}` is not supported by the LLVM backend")
        return "ptr"

    # -- statics -------------------------------------------------------
    def emit_static_globals(self) -> None:
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            self.decls.add_global(f"@{self.static_names[info.qualified]} = internal global ptr null")

    def emit_init_globals(self) -> None:
        f = IRFunction(self, "ceru_init_globals", 0)
        f.lines[0] = "define internal void @ceru_init_globals() {"
        self.enter_function(f, None)
        for info in sorted(self.program.statics.values(), key=lambda c: c.qualified):
            value = self.emit_expr(info.value)
            self.f.store(value, "@" + self.static_names[info.qualified])
        self.f.branch("cr_init_end")
        self.f.start("cr_init_end")
        self.f.emit("ret void")
        self.f.lines.append("}")
        self.defs.append("\n".join(f.lines))

    def static_nonnegative(self, expr: ast.Expr, names: set[str]) -> bool:
        ty = getattr(expr, "ty", None)
        if isinstance(expr, ast.ParenExpr):
            return self.static_nonnegative(expr.expr, names)
        if isinstance(expr, ast.IntLit):
            return expr.value >= 0
        if isinstance(expr, ast.PathExpr) and len(expr.path) == 1:
            return expr.path[0] in names
        if isinstance(expr, ast.IndexExpr):
            return isinstance(ty, Type) and ty.kind == "prim" and ty.name in ("u8", "u16", "u32", "u64", "usize")
        if isinstance(expr, ast.CastExpr):
            target = getattr(expr, "cast_target", None)
            if isinstance(target, Type) and target.kind == "prim" and target.name in ("u8", "u16", "u32", "u64", "usize", "i64", "i32", "isize"):
                return self.static_nonnegative(expr.expr, names)
            return False
        if isinstance(expr, ast.BinaryExpr):
            if expr.op in ("+", "*", "%"):
                return self.static_nonnegative(expr.left, names) and self.static_nonnegative(expr.right, names)
            if expr.op in ("/", ">>"):
                return self.static_nonnegative(expr.left, names)
        return False

    def collect_nonnegative_vars(self, fn: FnInfo | None) -> set[str]:
        if fn is None or fn.decl is None:
            return set()
        candidates: set[str] = set()
        for node in ast.walk(fn.decl.body):
            if isinstance(node, ast.VarStmt):
                init = node.init
                if init is not None and isinstance(getattr(init, "ty", None), Type) and self.native_type(init.ty) is not None:
                    if self.static_nonnegative(init, set()):
                        candidates.add(node.name)
            elif isinstance(node, ast.LetStmt):
                name = None
                target = node.pattern
                if isinstance(target, ast.BindingPattern):
                    name = target.name
                elif isinstance(target, ast.PathPattern) and len(target.path) == 1:
                    name = target.path[0]
                if name is not None and node.init is not None and self.static_nonnegative(node.init, set()):
                    candidates.add(name)
        changed = True
        while changed:
            changed = False
            for node in ast.walk(fn.decl.body):
                if not isinstance(node, ast.AssignStmt):
                    continue
                root = self.expr_root_name(node.target)
                if root is None or root not in candidates:
                    continue
                if node.op == "=":
                    ok = self.static_nonnegative(node.value, candidates)
                else:
                    left = ast.PathExpr(node.target.span, [root])
                    left.ty = node.target.ty if isinstance(getattr(node.target, "ty", None), Type) else getattr(node.value, "ty", None)
                    binary = ast.BinaryExpr(node.span, node.op[:-1], left, node.value)
                    binary.ty = left.ty
                    ok = self.static_nonnegative(binary, candidates)
                if not ok:
                    candidates.discard(root)
                    changed = True
        return candidates

    def value_nonnegative(self, expr: ast.Expr) -> bool:
        if isinstance(expr, ast.ParenExpr):
            return self.value_nonnegative(expr.expr)
        if isinstance(expr, ast.IntLit):
            return expr.value >= 0
        if isinstance(expr, ast.PathExpr) and len(expr.path) == 1:
            name = expr.path[0]
            found = self.lookup(name)
            return name in self.loop_nonnegative or (found is not None and name in self.nonnegative_vars)
        if isinstance(expr, ast.IndexExpr):
            ty = getattr(expr, "ty", None)
            return isinstance(ty, Type) and ty.kind == "prim" and ty.name in ("u8", "u16", "u32", "u64", "usize")
        if isinstance(expr, ast.CastExpr):
            return self.value_nonnegative(expr.expr)
        if isinstance(expr, ast.BinaryExpr):
            if expr.op == "+":
                return self.value_nonnegative(expr.left) and self.value_nonnegative(expr.right)
            if expr.op == "*":
                return self.value_nonnegative(expr.left) and self.value_nonnegative(expr.right)
            if expr.op == "%":
                return self.value_nonnegative(expr.left) and self.value_nonnegative(expr.right)
            if expr.op in ("/", ">>"):
                return self.value_nonnegative(expr.left)
        return False

    def simple_loop_variable(self, cond: ast.Expr) -> str | None:
        if not isinstance(cond, ast.BinaryExpr) or cond.op not in ("<", "<="):
            return None
        left, right = cond.left, cond.right
        if not isinstance(left, ast.PathExpr) or len(left.path) != 1:
            return None
        if not isinstance(right, (ast.IntLit, ast.PathExpr)):
            return None
        name = left.path[0]
        found = self.lookup(name)
        if found is None or found.kind != "raw_slot":
            return None
        if name not in self.nonnegative_vars:
            return None
        return name

    def expr_root_name(self, expr: ast.Expr) -> str | None:
        if isinstance(expr, ast.ParenExpr):
            return self.expr_root_name(expr.expr)
        if isinstance(expr, (ast.PathExpr, ast.SelfExpr)):
            if isinstance(expr, ast.SelfExpr):
                return "self"
            return expr.path[0] if expr.path else None
        if isinstance(expr, (ast.FieldExpr, ast.IndexExpr)):
            return self.expr_root_name(expr.base)
        return None

    def native_supported(self, expr: ast.Expr) -> bool:
        ty = getattr(expr, "ty", None)
        if not isinstance(ty, Type):
            return False
        rep = self.native_type(ty)
        if rep is None:
            return False
        if isinstance(expr, ast.ParenExpr):
            return self.native_supported(expr.expr)
        if isinstance(expr, (ast.IntLit, ast.FloatLit, ast.BoolLit, ast.PathExpr, ast.CallExpr, ast.IndexExpr, ast.FieldExpr)):
            return True
        if isinstance(expr, ast.UnaryExpr):
            if expr.op in ("-", "!"):
                return self.native_supported(expr.expr)
            return False
        if isinstance(expr, ast.CastExpr):
            if expr.kind not in ("as", "as!"):
                return False
            target = getattr(expr, "cast_target", None)
            return isinstance(target, Type) and self.native_type(target) is not None and self.native_supported(expr.expr)
        if isinstance(expr, ast.BinaryExpr):
            if expr.op == "??":
                return self.map_get_call(expr.left) is not None
            if expr.op == "implies":
                return False
            if expr.op in ("&&", "||"):
                return self.native_supported(expr.left) and self.native_supported(expr.right)
            return self.native_supported(expr.left) and self.native_supported(expr.right)
        return False

    def collect_unsupported_assignments(self, fn: FnInfo | None) -> set[str]:
        names: set[str] = set()
        if fn is None or fn.decl is None:
            return names
        scalar_scopes: dict[str, Type] = {}
        for p in fn.params:
            if self.native_type(p.ty) is not None:
                scalar_scopes[p.name] = p.ty
        for node in ast.walk(fn.decl.body):
            if isinstance(node, ast.VarStmt):
                init_ty = node.init.ty if node.init is not None and isinstance(getattr(node.init, "ty", None), Type) else None
                if init_ty is not None and self.native_type(init_ty) is not None:
                    scalar_scopes[node.name] = init_ty
            elif isinstance(node, ast.LetStmt):
                target = node.pattern
                name = None
                if isinstance(target, ast.BindingPattern):
                    name = target.name
                elif isinstance(target, ast.PathPattern) and len(target.path) == 1 and target.fields is None and target.positional is None:
                    name = target.path[0]
                init_ty = node.init.ty if node.init is not None and isinstance(getattr(node.init, "ty", None), Type) else None
                if name is not None and init_ty is not None and self.native_type(init_ty) is not None:
                    scalar_scopes[name] = init_ty
            elif isinstance(node, ast.AssignStmt):
                target = node.target
                while isinstance(target, ast.ParenExpr):
                    target = target.expr
                if not isinstance(target, ast.PathExpr) or len(target.path) != 1:
                    continue
                name = target.path[0]
                declared_ty = scalar_scopes.get(name)
                if declared_ty is None:
                    continue
                if node.op == "=":
                    rhs_ok = self.native_supported(node.value)
                else:
                    left = ast.PathExpr(target.span, list(target.path))
                    left.ty = declared_ty
                    binary = ast.BinaryExpr(node.span, node.op[:-1], left, node.value)
                    binary.ty = declared_ty
                    rhs_ok = self.native_supported(binary)
                if not rhs_ok:
                    names.add(name)
        return names

    def collect_reassigned(self, fn: FnInfo | None) -> set[str]:
        names: set[str] = set()
        if fn is None or fn.decl is None:
            return names
        for node in ast.walk(fn.decl.body):
            if isinstance(node, ast.AssignStmt):
                root = self.expr_root_name(node.target)
                if root:
                    names.add(root)
        return names

    def collect_raw_exclusions(self, fn: FnInfo | None) -> set[str]:
        names: set[str] = set()
        if fn is None or fn.decl is None:
            return names
        for node in ast.walk(fn.decl.body):
            if isinstance(node, ast.UnaryExpr) and node.op == "&":
                root = self.expr_root_name(node.expr)
                if root:
                    names.add(root)
            if not isinstance(node, ast.CallExpr):
                continue
            kind = getattr(node, "resolved_kind", "")
            fn_info = getattr(node, "fn", None)
            params = getattr(fn_info, "params", []) if isinstance(fn_info, FnInfo) else []
            if kind == "function":
                for i, arg in enumerate(node.args):
                    if i < len(params) and params[i].mode == "inout":
                        root = self.expr_root_name(arg.expr)
                        if root:
                            names.add(root)
            elif kind in ("method", "builtin_method", "optional_method"):
                method = getattr(node, "method", None)
                params = getattr(method, "params", []) if isinstance(method, FnInfo) else []
                receiver = getattr(node, "receiver", None)
                if receiver is not None and params and params[0].mode == "inout":
                    root = self.expr_root_name(receiver)
                    if root:
                        names.add(root)
                for i, arg in enumerate(node.args):
                    if i < len(params) and params[i].mode == "inout":
                        root = self.expr_root_name(arg.expr)
                        if root:
                            names.add(root)
        return names

    def enter_function(self, f: IRFunction, fn: FnInfo | None) -> None:
        self.f = f
        self.scopes = []
        self.gen_scope_push()
        self.old_slots = {}
        self.const_stack = set()
        self.loop_stack = []
        self.raw_excluded = self.collect_raw_exclusions(fn) | self.collect_unsupported_assignments(fn)
        self.nonnegative_vars = self.collect_nonnegative_vars(fn)
        self.reassigned = self.collect_reassigned(fn)
        self.native_ret_rep = self.native_type(fn.ret) if fn is not None and fn.qualified in self.native_fn_names else None
        self.native_ret_ty = fn.ret if self.native_ret_rep is not None and fn is not None else None
        if self.native_ret_rep is not None:
            self.ret_slot = f.alloca_type(self.native_ret_rep, "ret")
        else:
            self.ret_slot = f.alloca_ptr("ret")
            f.store(self.unit(), self.ret_slot)
        self.end_label = f.fresh_label("end")
        if fn is not None:
            native_abi = fn.qualified in self.native_fn_names
            for i, p in enumerate(fn.params):
                if p.mode == "inout":
                    self.bind_cell(p.name, f"%p{i}", p.ty)
                    if p.name not in self.reassigned and self.is_container_type(p.ty):
                        self.cache_container(p.name, p.ty)
                    continue
                rep = self.native_type(p.ty)
                if native_abi and rep is not None:
                    if p.name in self.raw_excluded:
                        slot = f.entry_alloca_ptr("slot_" + _sanitize(p.name))
                        boxed = self.box_native(f"%p{i}", rep, p.ty)
                        cell = f.call("ptr", "crh_cell_new", [f"ptr {boxed}"])
                        f.store(cell, slot)
                        self.scopes[-1][p.name] = Binding("slot", slot, None, p.ty)
                    else:
                        slot = f.entry_alloca_type(rep, "raw_" + _sanitize(p.name))
                        f.emit(f"store {rep} %p{i}, ptr {slot}")
                        self.bind_raw_slot(p.name, slot, rep, p.ty)
                    continue
                if rep is not None:
                    converted = self.unbox_native(f"%p{i}", p.ty)
                    if converted is not None and p.name not in self.raw_excluded:
                        value, nrep = converted
                        slot = f.entry_alloca_type(nrep, "raw_" + _sanitize(p.name))
                        f.emit(f"store {nrep} {value}, ptr {slot}")
                        self.bind_raw_slot(p.name, slot, nrep, p.ty)
                        continue
                self.bind_value(p.name, f"%p{i}", p.ty)
                if p.name not in self.reassigned and self.is_container_type(p.ty):
                    self.cache_container(p.name, p.ty)

    # -- functions ----------------------------------------------------
    def emit_function(self, fn: FnInfo) -> None:
        native = fn.qualified in self.native_fn_names
        name = self.native_fn_names[fn.qualified] if native else self.fn_names[fn.qualified]
        param_types: list[str] = []
        for p in fn.params:
            rep = self.native_type(p.ty) if native and p.mode != "inout" else None
            param_types.append(rep or "ptr")
        native_ret = self.native_type(fn.ret) if native else None
        attrs = ""
        if native and fn.decl is not None:
            body_nodes = sum(1 for _ in ast.walk(fn.decl.body))
            recursive = any(
                isinstance(node, ast.CallExpr)
                and getattr(node, "resolved_kind", "") == "function"
                and getattr(node, "fn", None) is fn
                for node in ast.walk(fn.decl.body)
            )
            if body_nodes <= 100 and not recursive:
                attrs = "alwaysinline"
        linkage = "internal"
        if fn is self.main_fn:
            linkage = ""
        f = IRFunction(self, name, len(fn.params), param_types=param_types, ret=native_ret or "ptr", linkage=linkage, attrs=attrs)
        self.enter_function(f, fn)
        unchecked = any(a.name == "unchecked" for a in fn.attrs)
        if not unchecked:
            # Evaluate old(...) at function entry, before requires.
            olds: list[ast.Expr] = []
            seen: set[int] = set()
            for contract in fn.contracts:
                if contract.kind != "ensures":
                    continue
                for node in ast.walk(contract.expr):
                    if isinstance(node, ast.CallExpr) and getattr(node, "resolved_kind", "") == "old" and node.args:
                        arg = node.args[0].expr
                        if id(arg) not in seen:
                            seen.add(id(arg))
                            olds.append(arg)
            for arg in olds:
                slot = f.alloca_ptr("old")
                f.store(f.call("ptr", "crh_copy", [f"ptr {self.emit_expr(arg)}"]), slot)
                self.old_slots[id(arg)] = slot
            for contract in fn.contracts:
                if contract.kind == "requires":
                    self.emit_contract(contract.expr, "R0001", f"contract violated: `requires` in `{fn.name}`")
        self.emit_block(fn.decl.body)
        if not f.terminated:
            f.branch(self.end_label)
        f.start(self.end_label)
        if not unchecked:
            for contract in fn.contracts:
                if contract.kind == "ensures":
                    self.emit_contract(contract.expr, "R0001", f"contract violated: `ensures` in `{fn.name}`")
        if native_ret is not None:
            result = f.fresh("retval")
            f.emit(f"{result} = load {native_ret}, ptr {self.ret_slot}")
            f.emit(f"ret {native_ret} {result}")
        else:
            result = f.load(self.ret_slot)
            f.emit(f"ret ptr {result}")
        f.lines.append("}")
        self.defs.append("\n".join(f.lines))
        self.f = None  # type: ignore
        if native:
            self.emit_native_wrapper(fn)

    def emit_native_wrapper(self, fn: FnInfo) -> None:
        old_name = self.fn_names[fn.qualified]
        native_name = self.native_fn_names[fn.qualified]
        f = IRFunction(self, old_name, len(fn.params))
        self.f = f
        args: list[str] = []
        for i, p in enumerate(fn.params):
            rep = self.native_type(p.ty) if p.mode != "inout" else None
            if rep is None:
                args.append(f"ptr %p{i}")
                continue
            unboxed = self.unbox_native(f"%p{i}", p.ty)
            if unboxed is None:
                args.append(f"ptr %p{i}")
                continue
            value, nrep = unboxed
            args.append(f"{nrep} {value}")
        native_ret = self.native_type(fn.ret)
        call = f.call(native_ret or "ptr", native_name, args)
        if native_ret is not None:
            boxed = self.box_native(call, native_ret, fn.ret)
            f.emit(f"ret ptr {boxed}")
        else:
            f.emit(f"ret ptr {call}")
        f.lines.append("}")
        self.defs.append("\n".join(f.lines))
        self.f = None  # type: ignore

    def emit_closure_def(self, node: ast.ClosureExpr) -> None:
        name = self.closure_names[id(node)]
        f = IRFunction(self, name, 0)
        # Closure functions have a custom signature: args array, argc, env.
        f.lines[0] = f"define internal ptr @{name}(ptr %args, i64 %argc, ptr %env) {{"
        self.enter_function(f, None)
        self.gen_scope_push()
        params = {p.name for p in node.params}
        for i, param in enumerate(node.params):
            raw = f.call("ptr", "crh_arg", [f"ptr %args", f"i64 %argc", f"i64 {i}"])
            self.bind_local(param.name, raw)
        for cap in self.closure_captures(node):
            if cap in params:
                continue
            raw = f.call("ptr", "crh_field", ["ptr %env", f"ptr {self.cstring_value(cap)}"])
            self.bind_local(cap, raw)
        value = self.emit_expr(node.body)
        if not f.terminated:
            f.store(value, self.ret_slot)
            f.branch(self.end_label)
        f.start(self.end_label)
        f.emit(f"ret ptr {f.load(self.ret_slot)}")
        f.lines.append("}")
        self.defs.append("\n".join(f.lines))
        self.f = None  # type: ignore

    # -- contracts -----------------------------------------------------
    def emit_contract(self, expr: ast.Expr, code: str, message: str) -> None:
        cond = self.condition(expr)
        ok = self.f.fresh_label("contract_ok")
        fail = self.f.fresh_label("contract_fail")
        self.f.cond_branch(cond, ok, fail)
        self.f.start(fail)
        self.f.call("void", "crh_fail", [f"ptr {self.cstring_value(code)}", f"ptr {self.cstring_value(message)}"])
        self.f.emit("unreachable")
        self.f.terminated = True
        self.f.start(ok)

    # -- blocks/statements --------------------------------------------
    def emit_block(self, block: ast.Block, *, scoped: bool = False) -> None:
        if scoped:
            self.gen_scope_push()
        for stmt in block.statements:
            if self.f.terminated:
                break
            self.emit_stmt(stmt)
        if not self.f.terminated and block.tail is not None:
            self.emit_expr(block.tail)
        if scoped:
            self.gen_scope_pop()

    def emit_stmt(self, stmt: ast.Stmt) -> None:
        if self.f.terminated:
            return
        if isinstance(stmt, ast.LetStmt):
            if stmt.init is not None:
                target = stmt.pattern
                name = None
                if isinstance(target, ast.BindingPattern):
                    name = target.name
                elif isinstance(target, ast.PathPattern) and len(target.path) == 1 and target.fields is None and target.positional is None:
                    name = target.path[0]
                if name is not None and name not in self.raw_excluded:
                    native = self.native_expr(stmt.init)
                    if native is not None:
                        value, rep, ty = native
                        self.bind_raw_value(name, value, rep, ty)
                        return
            value = self.emit_expr(stmt.init) if stmt.init is not None else self.unit()
            self.bind_pattern(stmt.pattern, value)
            return
        if isinstance(stmt, ast.VarStmt):
            if stmt.init is not None and stmt.name not in self.raw_excluded:
                native = self.native_expr(stmt.init)
                if native is not None:
                    value, rep, ty = native
                    slot = self.f.fresh("raw_" + _sanitize(stmt.name))
                    self.f.emit(f"{slot} = alloca {rep}")
                    self.f.emit(f"store {rep} {value}, ptr {slot}")
                    self.bind_raw_slot(stmt.name, slot, rep, ty)
                    if isinstance(stmt.init, ast.IntLit) and stmt.init.value >= 0:
                        self.nonnegative_vars.add(stmt.name)
                    return
            value = self.emit_expr(stmt.init) if stmt.init is not None else self.unit()
            init_ty = stmt.init.ty if stmt.init is not None else None
            self.bind_local(stmt.name, value, init_ty)
            if stmt.name not in self.reassigned and self.is_container_type(init_ty):
                self.cache_container(stmt.name, init_ty)
            return
        if isinstance(stmt, ast.AssignStmt):
            found = None
            target = stmt.target
            while isinstance(target, ast.ParenExpr):
                target = target.expr
            if isinstance(target, ast.PathExpr) and len(target.path) == 1:
                candidate = self.lookup(target.path[0])
                if candidate is not None and candidate.kind == "raw_slot":
                    found = candidate
            if found is not None:
                if stmt.op == "=":
                    native = self.native_expr(stmt.value)
                    if native is not None:
                        value, rep, _ = native
                        assert found.rep is not None
                        if rep != found.rep:
                            try:
                                value = self.coerce_native(value, rep, found.rep, unsigned=self.native_unsigned(found.ty))
                            except BackendError:
                                value = ""
                        if value:
                            self.raw_store(found, value)
                            return
                else:
                    left = ast.PathExpr(target.span, list(target.path))
                    left.ty = found.ty
                    binary = ast.BinaryExpr(stmt.span, stmt.op[:-1], left, stmt.value)
                    binary.ty = found.ty
                    native = self.native_binary(binary)
                    if native is not None:
                        value, rep, _ = native
                        assert found.rep is not None
                        if rep != found.rep:
                            try:
                                value = self.coerce_native(value, rep, found.rep, unsigned=self.native_unsigned(found.ty))
                            except BackendError:
                                value = ""
                        if value:
                            self.raw_store(found, value)
                            return
            cell = self.lvalue_cell(stmt.target)
            if cell is None:
                self.unsupported("assignment target is not a supported place", stmt.target.span)
            if stmt.op == "=":
                value = self.emit_expr(stmt.value)
                self.f.call("void", "crh_cell_set", [f"ptr {cell}", f"ptr {value}"])
            else:
                old = self.f.call("ptr", "crh_cell_get", [f"ptr {cell}"])
                value = self.emit_expr(stmt.value)
                new = self.emit_binary_value(stmt.op[:-1], old, value)
                self.f.call("void", "crh_cell_set", [f"ptr {cell}", f"ptr {new}"])
            return
        if isinstance(stmt, ast.ExprStmt):
            if isinstance(stmt.expr, ast.CallExpr) and self.fast_container_stmt_call(stmt.expr):
                return
            self.emit_expr(stmt.expr)
            return
        if isinstance(stmt, ast.WhileStmt):
            cond_l = self.f.fresh_label("while_cond")
            body_l = self.f.fresh_label("while_body")
            exit_l = self.f.fresh_label("while_end")
            self.f.branch(cond_l)
            self.f.start(cond_l)
            cond = self.condition(stmt.cond)
            self.f.cond_branch(cond, body_l, exit_l)
            self.f.start(body_l)
            self.gen_scope_push()
            loop_var = self.simple_loop_variable(stmt.cond)
            if loop_var is not None:
                self.loop_nonnegative.add(loop_var)
            self.loop_stack.append((cond_l, exit_l))
            self.emit_block(stmt.body)
            self.loop_stack.pop()
            if loop_var is not None:
                self.loop_nonnegative.discard(loop_var)
            self.gen_scope_pop()
            if not self.f.terminated:
                self.f.branch(cond_l)
            self.f.start(exit_l)
            return
        if isinstance(stmt, ast.ForStmt):
            self.emit_for(stmt)
            return
        if isinstance(stmt, ast.LoopStmt):
            body_l = self.f.fresh_label("loop_body")
            end_l = self.f.fresh_label("loop_end")
            self.f.branch(body_l)
            self.f.start(body_l)
            self.gen_scope_push()
            self.loop_stack.append((body_l, end_l))
            self.emit_block(stmt.body)
            self.loop_stack.pop()
            self.gen_scope_pop()
            if not self.f.terminated:
                self.f.branch(body_l)
            self.f.start(end_l)
            return
        if isinstance(stmt, ast.ReturnStmt):
            if self.native_ret_rep is not None and stmt.value is not None:
                native = self.native_expr(stmt.value)
                if native is None:
                    boxed = self.emit_expr(stmt.value)
                    converted = self.unbox_native(boxed, stmt.value.ty)
                    if converted is None:
                        self.unsupported("cannot lower native scalar return", stmt.value.span)
                    native = (converted[0], converted[1], stmt.value.ty)
                value, rep, _ = native
                if rep != self.native_ret_rep:
                    value = self.coerce_native(value, rep, self.native_ret_rep, unsigned=self.native_unsigned(stmt.value.ty))
                self.f.emit(f"store {self.native_ret_rep} {value}, ptr {self.ret_slot}")
                self.f.branch(self.end_label)
                return
            value = self.emit_expr(stmt.value) if stmt.value is not None else self.unit()
            self.f.store(value, self.ret_slot)
            self.f.branch(self.end_label)
            return
        if isinstance(stmt, ast.BreakStmt):
            if not self.loop_stack:
                self.unsupported("`break` outside a loop", stmt.span)
            self.f.branch(self.loop_stack[-1][1])
            return
        if isinstance(stmt, ast.ContinueStmt):
            if not self.loop_stack:
                self.unsupported("`continue` outside a loop", stmt.span)
            self.f.branch(self.loop_stack[-1][0])
            return
        if isinstance(stmt, ast.AssumeStmt):
            self.f.call("void", "crh_assume", [f"ptr {self.emit_expr(stmt.expr)}"])
            return
        self.unsupported(f"statement `{type(stmt).__name__}` is not supported by the LLVM backend", stmt.span)

    def emit_for(self, stmt: ast.ForStmt) -> None:
        if (
            isinstance(stmt.pattern, (ast.BindingPattern, ast.PathPattern))
            and self.is_i64_list(getattr(stmt.iter, "ty", None))
        ):
            items = self.list_i64_items(stmt.iter)
            n = self.list_i64_len(stmt.iter)
            idx_slot = self.f.alloca_type("i64", "for_index")
            self.f.emit(f"store i64 0, ptr {idx_slot}")
            cond_l = self.f.fresh_label("for_cond")
            body_l = self.f.fresh_label("for_body")
            cont_l = self.f.fresh_label("for_cont")
            end_l = self.f.fresh_label("for_end")
            self.f.branch(cond_l)
            self.f.start(cond_l)
            idx = self.f.fresh("idx")
            self.f.emit(f"{idx} = load i64, ptr {idx_slot}")
            cmpv = self.f.fresh("cmp")
            self.f.emit(f"{cmpv} = icmp slt i64 {idx}, {n}")
            self.f.cond_branch(cmpv, body_l, end_l)
            self.f.start(body_l)
            self.gen_scope_push()
            elem = self.f.fresh("for_elem")
            self.f.emit(f"{elem} = getelementptr i64, ptr {items}, i64 {idx}")
            if stmt.mode == "inout":
                value = None
            else:
                value = self.f.fresh("for_value")
                self.f.emit(f"{value} = load i64, ptr {elem}, align 8")
            if isinstance(stmt.pattern, ast.BindingPattern):
                bind_name = stmt.pattern.name
            elif len(stmt.pattern.path) == 1:
                bind_name = stmt.pattern.path[0]
            else:
                bind_name = None
            if bind_name is not None:
                if stmt.mode == "inout":
                    self.bind_raw_slot(bind_name, elem, "i64", stmt.iter.ty.args[0])
                else:
                    self.bind_raw_value(bind_name, value, "i64", stmt.iter.ty.args[0])
            self.loop_stack.append((cont_l, end_l))
            self.emit_block(stmt.body)
            self.loop_stack.pop()
            self.gen_scope_pop()
            if not self.f.terminated:
                self.f.branch(cont_l)
            self.f.start(cont_l)
            nextv = self.f.fresh("next")
            self.f.emit(f"{nextv} = add i64 {idx}, 1")
            self.f.emit(f"store i64 {nextv}, ptr {idx_slot}")
            self.f.branch(cond_l)
            self.f.start(end_l)
            return
        it = self.emit_expr(stmt.iter)
        n = self.f.call("i64", "crh_iter_len", [f"ptr {it}"])
        idx_slot = self.f.alloca_ptr("for_index")
        self.f.emit("store i64 0, ptr " + idx_slot)
        cond_l = self.f.fresh_label("for_cond")
        body_l = self.f.fresh_label("for_body")
        cont_l = self.f.fresh_label("for_cont")
        end_l = self.f.fresh_label("for_end")
        self.f.branch(cond_l)
        self.f.start(cond_l)
        idx = self.f.fresh("idx")
        self.f.emit(f"{idx} = load i64, ptr {idx_slot}")
        cmpv = self.f.fresh("cmp")
        self.f.emit(f"{cmpv} = icmp slt i64 {idx}, {n}")
        self.f.cond_branch(cmpv, body_l, end_l)
        self.f.start(body_l)
        self.gen_scope_push()
        if stmt.mode == "inout" and isinstance(stmt.pattern, (ast.BindingPattern, ast.PathPattern)):
            cell = self.f.call("ptr", "crh_iter_ptr", [f"ptr {it}", f"i64 {idx}"])
            name = stmt.pattern.name if isinstance(stmt.pattern, ast.BindingPattern) else stmt.pattern.path[0]
            self.bind_cell(name, cell)
        else:
            item = self.f.call("ptr", "crh_iter_get", [f"ptr {it}", f"i64 {idx}"])
            self.bind_pattern(stmt.pattern, item)
        self.loop_stack.append((cont_l, end_l))
        self.emit_block(stmt.body)
        self.loop_stack.pop()
        self.gen_scope_pop()
        if not self.f.terminated:
            self.f.branch(cont_l)
        self.f.start(cont_l)
        nextv = self.f.fresh("next")
        self.f.emit(f"{nextv} = add i64 {idx}, 1")
        self.f.emit(f"store i64 {nextv}, ptr {idx_slot}")
        self.f.branch(cond_l)
        self.f.start(end_l)

    def bind_pattern(self, pat: ast.Pattern, value: str, *, ty: Type | None = None) -> None:
        if isinstance(pat, ast.WildcardPattern):
            return
        if isinstance(pat, ast.BindingPattern):
            self.bind_local(pat.name, value)
            return
        if isinstance(pat, ast.PathPattern) and len(pat.path) == 1 and pat.fields is None and pat.positional is None:
            self.bind_local(pat.path[0], value)
            return
        if isinstance(pat, ast.TuplePattern):
            for i, item in enumerate(pat.elems):
                self.bind_pattern(item, self.f.call("ptr", "crh_item", [f"ptr {value}", f"i64 {i}"]))
            return
        if isinstance(pat, ast.PathPattern):
            if pat.fields is not None:
                for fp in pat.fields:
                    fval = self.f.call("ptr", "crh_field", [f"ptr {value}", f"ptr {self.cstring_value(fp.name)}"])
                    if fp.pattern is None:
                        self.bind_local(fp.name, fval)
                    else:
                        self.bind_pattern(fp.pattern, fval)
                return
            if pat.positional is not None:
                if len(pat.path) == 1 and pat.path[0] in {"Text", "Int", "Float", "Bool", "Bytes", "List", "Map"}:
                    payload = self.f.call("ptr", "crh_unknown_payload", [f"ptr {value}"])
                    if len(pat.positional) == 1:
                        self.bind_pattern(pat.positional[0], payload)
                    return
                for i, item in enumerate(pat.positional):
                    self.bind_pattern(item, self.f.call("ptr", "crh_item", [f"ptr {value}", f"i64 {i}"]))
                return
            # Unit variants and fieldless enum patterns bind nothing.
            return
        # Literal/range patterns bind nothing.
        if isinstance(pat, (ast.LiteralPattern, ast.RangePattern)):
            return
        self.unsupported(f"pattern `{type(pat).__name__}` is not supported by the LLVM backend", pat.span)

    def lvalue_cell(self, expr: ast.Expr) -> str | None:
        if isinstance(expr, ast.ParenExpr):
            return self.lvalue_cell(expr.expr)
        if isinstance(expr, ast.PathExpr) and expr.path:
            found = self.lookup(expr.path[0])
            if found is not None:
                if found.kind == "cell":
                    base = found.loc
                elif found.kind == "slot":
                    base = self.f.load(found.loc)
                elif found.kind in ("raw_slot", "raw_value"):
                    return None
                else:
                    base = found.loc
                for seg in expr.path[1:]:
                    base = self.f.call("ptr", "crh_field_ptr", [f"ptr {base}", f"ptr {self.cstring_value(seg)}"])
                return base
            if getattr(expr, "path_kind", "") == "static":
                info = getattr(expr, "path_obj", None)
                if isinstance(info, ConstInfo) and info.qualified in self.static_names:
                    return "@" + self.static_names[info.qualified]
            return None
        if isinstance(expr, ast.SelfExpr):
            return self.lvalue_cell(ast.PathExpr(expr.span, ["self"]))
        if isinstance(expr, ast.FieldExpr):
            base = self.lvalue_cell(expr.base)
            if base is None:
                return None
            return self.f.call("ptr", "crh_field_ptr", [f"ptr {base}", f"ptr {self.cstring_value(expr.name)}"])
        if isinstance(expr, ast.IndexExpr):
            base = self.lvalue_cell(expr.base)
            if base is None:
                return None
            index = self.emit_expr(expr.index)
            return self.f.call("ptr", "crh_index_ptr", [f"ptr {base}", f"ptr {index}"])
        return None

    # -- expressions ---------------------------------------------------
    def emit_expr(self, expr: ast.Expr) -> str:
        if expr is None:
            return self.unit()
        if self.f.terminated:
            return "null"
        if isinstance(expr, ast.ParenExpr):
            return self.emit_expr(expr.expr)
        if isinstance(expr, ast.IntLit):
            return self.f.call("ptr", "crh_int", [f"i64 {self.const_i64(expr.value)}"])
        if isinstance(expr, ast.FloatLit):
            return self.f.call("ptr", "crh_float", [f"double {_llvm_float(expr.value)}"])
        if isinstance(expr, ast.StringLit):
            if expr.kind == "char":
                return self.f.call("ptr", "crh_char", [f"i32 {ord(expr.value[0]) if expr.value else 0}"])
            if expr.kind == "bytestr":
                raw = expr.value.encode("latin-1")
                ptr = self.bytes_ptr(raw) if raw else "null"
                return self.f.call("ptr", "crh_bytes", [f"ptr {ptr}", f"i64 {len(raw)}"])
            data = expr.value.encode("utf-8")
            return self.f.call("ptr", "crh_text", [f"ptr {self.string_value(expr.value)}", f"i64 {len(data)}"])
        if isinstance(expr, ast.FStringLit):
            out = self.f.call("ptr", "crh_text_cstr", [f"ptr {self.cstring_value('')}"])
            for part in expr.parts:
                if isinstance(part, str):
                    text = decode_escapes(part)
                    piece = self.f.call("ptr", "crh_text", [f"ptr {self.string_value(text)}", f"i64 {len(text.encode('utf-8'))}"])
                else:
                    piece = self.emit_expr(part)
                out = self.f.call("ptr", "crh_concat", [f"ptr {out}", f"ptr {piece}"])
            return out
        if isinstance(expr, ast.BoolLit):
            return self.f.call("ptr", "crh_bool", [f"i32 {1 if expr.value else 0}"])
        if isinstance(expr, ast.UnitLit):
            return self.unit()
        if isinstance(expr, ast.TupleLit):
            values = [self.emit_expr(e) for e in expr.elems]
            if not values:
                return self.unit()
            arr = self.fresh_ptr_array(values, "tuple")
            return self.f.call("ptr", "crh_tuple_from", [f"i64 {len(values)}", f"ptr {arr}"])
        if isinstance(expr, ast.ArrayLit):
            values = [self.emit_expr(e) for e in expr.items]
            arr = self.fresh_ptr_array(values, "seq")
            return self.f.call("ptr", "crh_seq_from", [f"i64 {len(values)}", f"ptr {arr}"])
        if isinstance(expr, ast.PathExpr):
            return self.emit_path(expr)
        if isinstance(expr, ast.SelfExpr):
            return self.var_value("self")
        if isinstance(expr, ast.CallExpr):
            return self.emit_call(expr)
        if isinstance(expr, ast.IndexExpr):
            base = self.emit_expr(expr.base)
            index = self.emit_expr(expr.index)
            return self.f.call("ptr", "crh_index", [f"ptr {base}", f"ptr {index}"])
        if isinstance(expr, ast.FieldExpr):
            base = self.emit_expr(expr.base)
            fn = "crh_optional_field" if expr.optional else "crh_field"
            return self.f.call("ptr", fn, [f"ptr {base}", f"ptr {self.cstring_value(expr.name)}"])
        if isinstance(expr, ast.StructInitExpr):
            return self.emit_struct_init(expr)
        if isinstance(expr, ast.CastExpr):
            target = getattr(expr, "cast_target", None)
            target_name = display_type(target) if isinstance(target, Type) else "unknown"
            value = self.emit_expr(expr.expr)
            fn = "crh_cast" if expr.kind == "as" else ("crh_cast_checked" if expr.kind == "as?" else "crh_cast_force")
            return self.f.call("ptr", fn, [f"ptr {value}", f"ptr {self.cstring_value(target_name)}"])
        if isinstance(expr, ast.IsExpr):
            target = getattr(expr, "is_target", None)
            target_name = display_type(target) if isinstance(target, Type) else "unknown"
            raw = self.f.call("i32", "crh_is", [f"ptr {self.emit_expr(expr.expr)}", f"ptr {self.cstring_value(target_name)}"])
            cond = self.f.icmp_ne_i32(raw)
            return self.bool_handle(cond)
        if isinstance(expr, ast.UnaryExpr):
            if expr.op == "&":
                cell = self.lvalue_cell(expr.expr)
                if cell is None:
                    self.unsupported("`&` requires a place the LLVM backend can address", expr.span)
                return self.f.call("ptr", "crh_cell_get", [f"ptr {cell}"])
            if expr.op == "try":
                value = self.emit_expr(expr.expr)
                okraw = self.f.call("i32", "crh_result_ok", [f"ptr {value}"])
                ok = self.f.icmp_ne_i32(okraw)
                ok_l = self.f.fresh_label("try_ok")
                err_l = self.f.fresh_label("try_err")
                self.f.cond_branch(ok, ok_l, err_l)
                self.f.start(err_l)
                self.f.store(value, self.ret_slot)
                self.f.branch(self.end_label)
                self.f.start(ok_l)
                return self.f.call("ptr", "crh_result_value", [f"ptr {value}"])
            if expr.op in ("!", "-"):
                return self.f.call("ptr", "crh_unary", [f"ptr {self.cstring_value(expr.op)}", f"ptr {self.emit_expr(expr.expr)}"])
            if expr.op == "await":
                self.unsupported("`await` is not supported by the LLVM backend", expr.span)
            self.unsupported(f"unary operator `{expr.op}` is not supported by the LLVM backend", expr.span)
        if isinstance(expr, ast.BinaryExpr):
            return self.emit_binary(expr)
        if isinstance(expr, ast.RangeExpr):
            left = self.emit_expr(expr.left)
            right = self.emit_expr(expr.right)
            return self.f.call("ptr", "crh_range", [f"ptr {left}", f"ptr {right}", f"i32 {1 if expr.inclusive else 0}"])
        if isinstance(expr, ast.IfExpr):
            return self.emit_if(expr)
        if isinstance(expr, ast.MatchExpr):
            return self.emit_match(expr)
        if isinstance(expr, ast.BlockExpr):
            return self.emit_block_expr(expr.block)
        if isinstance(expr, ast.UnsafeExpr):
            return self.emit_block_expr(expr.block)
        if isinstance(expr, ast.AsmExpr):
            self.unsupported("inline assembly is not supported by the LLVM backend", expr.span)
        if isinstance(expr, ast.ClosureExpr):
            return self.emit_closure_expr(expr)
        self.unsupported(f"expression `{type(expr).__name__}` is not supported by the LLVM backend", expr.span)
        return self.unit()

    def bytes_ptr(self, raw: bytes) -> str:
        name = f"@ceru_bytes_{len(self.string_globals)}"
        self.string_globals.append(f"{name} = private unnamed_addr constant [{len(raw)} x i8] c{_llvm_bytes(raw)}")
        return f"getelementptr inbounds ([{len(raw)} x i8], ptr {name}, i64 0, i64 0)"

    def emit_path(self, expr: ast.PathExpr) -> str:
        kind = getattr(expr, "path_kind", "")
        if expr.path and expr.path[0] == "result" and kind != "local":
            if self.native_ret_rep is not None:
                raw = self.f.fresh("result")
                self.f.emit(f"{raw} = load {self.native_ret_rep}, ptr {self.ret_slot}")
                return self.box_native(raw, self.native_ret_rep, self.native_ret_ty)
            return self.f.load(self.ret_slot)
        if kind == "local":
            return self.path_value(expr)
        if kind == "builtin_const":
            if expr.path and expr.path[0] == "None":
                return self.f.call("ptr", "crh_none", [])
            return self.unit()
        if kind == "const":
            info = getattr(expr, "path_obj", None)
            if isinstance(info, ConstInfo):
                return self.emit_const(info)
        if kind == "static":
            info = getattr(expr, "path_obj", None)
            if isinstance(info, ConstInfo) and info.qualified in self.static_names:
                return self.f.load("@" + self.static_names[info.qualified])
        if kind == "variant":
            obj = getattr(expr, "path_obj", None)
            if isinstance(obj, tuple) and len(obj) == 2:
                td, variant = obj
                if isinstance(td, TypeDef):
                    return self.f.call(
                        "ptr", "crh_enum_new",
                        ["ptr " + self.cstring_value(td.short), "ptr " + self.cstring_value(variant.name), "i64 0", "ptr null", "ptr null"],
                    )
        found = self.lookup(expr.path[0]) if expr.path else None
        if found is not None:
            return self.path_value(expr)
        self.unsupported(f"path `{'.'.join(expr.path)}` has no LLVM value", expr.span)
        return self.unit()

    def path_value(self, expr: ast.PathExpr) -> str:
        value = self.var_value(expr.path[0])
        for seg in expr.path[1:]:
            value = self.f.call("ptr", "crh_field", [f"ptr {value}", f"ptr {self.cstring_value(seg)}"])
        return value

    def emit_const(self, info: ConstInfo) -> str:
        if info.qualified in self.const_stack:
            raise BackendError(f"constant cycle involving `{info.qualified}`", info.span)
        self.const_stack.add(info.qualified)
        try:
            return self.emit_expr(info.value)
        finally:
            self.const_stack.discard(info.qualified)

    def emit_binary_value(self, op: str, left: str, right: str) -> str:
        if op in ("&&", "||", "??", "implies"):
            raise BackendError(f"short-circuit operator `{op}` cannot be lowered as an eager binary", None)
        return self.f.call("ptr", "crh_binary", [f"ptr {self.cstring_value(op)}", f"ptr {left}", f"ptr {right}"])

    def emit_binary(self, expr: ast.BinaryExpr) -> str:
        op = expr.op
        if op in ("&&", "||", "implies"):
            left = self.condition(expr.left)
            result_slot = self.f.alloca_ptr("bool_result")
            default = "1" if op in ("||", "implies") else "0"
            self.f.store(self.f.call("ptr", "crh_bool", [f"i32 {default}"]), result_slot)
            rhs_l = self.f.fresh_label("logic_rhs")
            done_l = self.f.fresh_label("logic_done")
            if op == "&&":
                self.f.cond_branch(left, rhs_l, done_l)
            elif op == "||":
                self.f.cond_branch(left, done_l, rhs_l)
            else:  # implies
                self.f.cond_branch(left, rhs_l, done_l)
            self.f.start(rhs_l)
            right = self.condition(expr.right)
            self.f.store(self.bool_handle(right), result_slot)
            self.f.branch(done_l)
            self.f.start(done_l)
            return self.f.load(result_slot)
        if op == "??":
            left = self.emit_expr(expr.left)
            result_slot = self.f.alloca_ptr("coalesce")
            some_l = self.f.fresh_label("coalesce_some")
            none_l = self.f.fresh_label("coalesce_none")
            done_l = self.f.fresh_label("coalesce_done")
            raw = self.f.call("i32", "crh_option_some", [f"ptr {left}"])
            self.f.cond_branch(self.f.icmp_ne_i32(raw), some_l, none_l)
            self.f.start(none_l)
            self.f.store(self.emit_expr(expr.right), result_slot)
            self.f.branch(done_l)
            self.f.start(some_l)
            self.f.store(self.f.call("ptr", "crh_option_value", [f"ptr {left}"]), result_slot)
            self.f.branch(done_l)
            self.f.start(done_l)
            return self.f.load(result_slot)
        left = self.emit_expr(expr.left)
        right = self.emit_expr(expr.right)
        return self.emit_binary_value(op, left, right)

    def emit_block_expr(self, block: ast.Block) -> str:
        self.gen_scope_push()
        for stmt in block.statements:
            if self.f.terminated:
                break
            self.emit_stmt(stmt)
        if self.f.terminated:
            self.gen_scope_pop()
            return "null"
        value = self.emit_expr(block.tail) if block.tail is not None else self.unit()
        self.gen_scope_pop()
        return value

    def emit_if(self, expr: ast.IfExpr) -> str:
        cond = self.condition(expr.cond)
        then_l = self.f.fresh_label("if_then")
        else_l = self.f.fresh_label("if_else")
        done_l = self.f.fresh_label("if_done")
        result_slot = self.f.alloca_ptr("if_result")
        self.f.store(self.unit(), result_slot)
        self.f.cond_branch(cond, then_l, else_l)
        self.f.start(then_l)
        then_val = self.emit_block_expr(expr.then_block)
        if not self.f.terminated:
            self.f.store(then_val, result_slot)
            self.f.branch(done_l)
        self.f.start(else_l)
        if expr.else_expr is not None:
            else_val = self.emit_expr(expr.else_expr)
            if not self.f.terminated:
                self.f.store(else_val, result_slot)
                self.f.branch(done_l)
        else:
            self.f.store(self.unit(), result_slot)
            self.f.branch(done_l)
        self.f.start(done_l)
        return self.f.load(result_slot)

    def emit_match(self, expr: ast.MatchExpr) -> str:
        scrut = self.emit_expr(expr.scrutinee)
        result_slot = self.f.alloca_ptr("match_result")
        self.f.store(self.unit(), result_slot)
        done = self.f.fresh_label("match_done")
        ty = getattr(expr.scrutinee, "ty", None)
        if not isinstance(ty, Type):
            ty = None
        next_l = None
        for arm in expr.arms:
            arm_l = self.f.fresh_label("match_arm")
            next_l = self.f.fresh_label("match_next")
            cond = self.pattern_cond(arm.pattern, scrut, ty)
            self.f.cond_branch(cond, arm_l, next_l)
            self.f.start(arm_l)
            self.gen_scope_push()
            self.bind_pattern(arm.pattern, scrut, ty=ty)
            if arm.guard is not None:
                guard = self.condition(arm.guard)
                guard_l = self.f.fresh_label("match_guard")
                self.f.cond_branch(guard, guard_l, next_l)
                self.f.start(guard_l)
            body = self.emit_expr(arm.body)
            if not self.f.terminated:
                self.f.store(body, result_slot)
                self.f.branch(done)
            self.gen_scope_pop()
            self.f.start(next_l)
        self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0007')}", f"ptr {self.cstring_value('non-exhaustive match reached at runtime')}"])
        self.f.emit("unreachable")
        self.f.terminated = True
        self.f.start(done)
        return self.f.load(result_slot)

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
            return "true"
        if isinstance(pat, ast.LiteralPattern):
            raw = self.f.call("i32", "crh_equal", [f"ptr {val}", f"ptr {self.emit_expr(pat.value)}"])
            return self.f.icmp_ne_i32(raw)
        if isinstance(pat, ast.RangePattern):
            left = self.f.call("i32", "crh_compare", [f"ptr {val}", f"ptr {self.emit_expr(pat.start)}"])
            right = self.f.call("i32", "crh_compare", [f"ptr {val}", f"ptr {self.emit_expr(pat.end)}"])
            l_ok = self.f.fresh("range_l")
            self.f.emit(f"{l_ok} = icmp sge i32 {left}, 0")
            r_ok = self.f.fresh("range_r")
            self.f.emit(f"{r_ok} = icmp {'sle' if pat.inclusive else 'slt'} i32 {right}, 0")
            out = self.f.fresh("range")
            self.f.emit(f"{out} = and i1 {l_ok}, {r_ok}")
            return out
        if isinstance(pat, ast.TuplePattern):
            tagraw = self.f.call("i32", "crh_tag", [f"ptr {val}"])
            tagok = self.f.icmp_eq_i32(tagraw, "7")
            parts = [tagok]
            length = self.f.call("i64", "crh_len", [f"ptr {val}"])
            lenok = self.f.icmp_eq_i64(length, str(len(pat.elems)))
            parts.append(lenok)
            for i, item in enumerate(pat.elems):
                parts.append(self.pattern_cond(item, self.f.call("ptr", "crh_item", [f"ptr {val}", f"i64 {i}"]), None))
            out = parts[0]
            for part in parts[1:]:
                nxt = self.f.fresh("and")
                self.f.emit(f"{nxt} = and i1 {out}, {part}")
                out = nxt
            return out
        if isinstance(pat, ast.PathPattern):
            if len(pat.path) == 1 and pat.fields is None and pat.positional is None:
                return "true" if self.pattern_variant(pat, ty) is None else self.i32_truth(
                    self.f.call("i32", "crh_is_variant", [f"ptr {val}", f"ptr {self.cstring_value(pat.path[0])}"])
                )
            variant = self.pattern_variant(pat, ty)
            if variant is not None:
                return self.i32_truth(self.f.call("i32", "crh_is_variant", [f"ptr {val}", f"ptr {self.cstring_value(variant)}"]))
            tag = self.pattern_unknown_tag(pat, ty)
            if tag is not None:
                target = {"Int": "i64", "Float": "f64", "Bool": "bool"}.get(tag, tag)
                return self.i32_truth(self.f.call("i32", "crh_is", [f"ptr {val}", f"ptr {self.cstring_value(target)}"]))
            return "true"
        return "true"

    def emit_struct_init(self, expr: ast.StructInitExpr) -> str:
        td = getattr(expr, "struct_def", None)
        variant = getattr(expr, "variant", None)
        if not isinstance(td, TypeDef):
            self.unsupported("unresolved struct literal", expr.span)
        values = [self.emit_expr(f.expr) for f in expr.fields]
        names = [f.name for f in expr.fields]
        vals_arr = self.fresh_ptr_array(values, "struct_vals")
        names_arr = self.string_array(names, "struct_names") if names else "null"
        fn = "crh_enum_new" if variant is not None else "crh_obj_new"
        variant_name = variant.name if variant is not None else ""
        tmp = self.f.call(
            "ptr", fn,
            [
                f"ptr {self.cstring_value(td.short)}",
                f"ptr {self.cstring_value(variant_name)}",
                f"i64 {len(values)}",
                f"ptr {names_arr}",
                f"ptr {vals_arr}",
            ],
        )
        if td.invariant is None or variant is not None:
            return tmp
        self.gen_scope_push()
        for field in expr.fields:
            self.bind_local(field.name, self.f.call("ptr", "crh_field", [f"ptr {tmp}", f"ptr {self.cstring_value(field.name)}"]))
        inv = self.truth(self.emit_expr(td.invariant))
        fail_l = self.f.fresh_label("inv_fail")
        ok_l = self.f.fresh_label("inv_ok")
        self.f.cond_branch(inv, ok_l, fail_l)
        self.f.start(fail_l)
        self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0001')}", f"ptr {self.cstring_value(f'invariant of `{td.short}` violated')}"])
        self.f.emit("unreachable")
        self.f.terminated = True
        self.f.start(ok_l)
        self.gen_scope_pop()
        return tmp

    def emit_call(self, call: ast.CallExpr) -> str:
        kind = getattr(call, "resolved_kind", "")
        if kind == "old":
            arg = call.args[0].expr if call.args else None
            slot = self.old_slots.get(id(arg)) if arg is not None else None
            if slot is None:
                self.unsupported("could not resolve `old(...)` in the LLVM backend", call.span)
            return self.f.load(slot)
        if kind == "builtin":
            bf = getattr(call, "builtin", None)
            name = getattr(bf, "name", "")
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "builtin_args")
            return self.f.call("ptr", "crh_call_builtin", [f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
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
                if method.qualified not in self.fn_names and method.name in self.interface_dispatch_methods(method):
                    return self.emit_interface_dispatch(call, method, receiver)
                return self.emit_user_call(method, call.args, receiver)
            name = getattr(method, "name", "")
            recv = self.emit_expr(receiver)
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "method_args")
            return self.f.call("ptr", "crh_call_method", [f"ptr {recv}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
        if kind == "optional_method":
            method = getattr(call, "method", None)
            receiver = getattr(call, "receiver", None)
            name = getattr(method, "name", "")
            recv = self.emit_expr(receiver)
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "method_args")
            return self.f.call("ptr", "crh_optional_method", [f"ptr {recv}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
        if kind == "contract_method":
            method = getattr(call, "method", None)
            name = getattr(method, "name", "")
            recv = self.f.load(self.ret_slot)
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "method_args")
            return self.f.call("ptr", "crh_call_method", [f"ptr {recv}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
        if kind == "static":
            type_name = self.static_type_name(call)
            name = getattr(getattr(call, "method", None), "name", "")
            if type_name == "Map" and self.is_i64_map(getattr(call, "ty", None)):
                if name == "new":
                    return self.f.call("ptr", "crh_i64map_new", [])
                if name == "with_capacity" and len(call.args) == 1:
                    n = self.native_expr(call.args[0].expr)
                    if n is not None:
                        value, rep, _ = n
                        if rep != "i64":
                            value = self.coerce_native(value, rep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
                        return self.f.call("ptr", "crh_i64map_with_capacity", [f"i64 {value}"])
            if type_name == "List" and self.is_i64_list(getattr(call, "ty", None)):
                if name == "new":
                    return self.f.call("ptr", "crh_i64seq_new", [])
                if name == "with_capacity" and len(call.args) == 1:
                    n = self.native_expr(call.args[0].expr)
                    if n is not None:
                        value, rep, _ = n
                        if rep != "i64":
                            value = self.coerce_native(value, rep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
                        return self.f.call("ptr", "crh_i64seq_with_capacity", [f"i64 {value}"])
                if name == "filled" and len(call.args) == 2:
                    n = self.native_expr(call.args[0].expr)
                    v = self.native_expr(call.args[1].expr)
                    if n is not None and v is not None:
                        count, crep, _ = n
                        value, vrep, _ = v
                        if crep != "i64":
                            count = self.coerce_native(count, crep, "i64", unsigned=self.native_unsigned(call.args[0].expr.ty))
                        if vrep != "i64":
                            value = self.coerce_native(value, vrep, "i64", unsigned=self.native_unsigned(call.args[1].expr.ty))
                        return self.f.call("ptr", "crh_i64seq_filled", [f"i64 {count}", f"i64 {value}"])
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "static_args")
            return self.f.call("ptr", "crh_call_static", [f"ptr {self.cstring_value(type_name)}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
        if kind == "builtin_method":
            receiver = getattr(call, "receiver", None)
            name = getattr(getattr(call, "method", None), "name", "")
            if receiver is not None:
                recv = self.emit_expr(receiver)
                values = [self.emit_expr(a.expr) for a in call.args]
                arr = self.fresh_ptr_array(values, "method_args")
                return self.f.call("ptr", "crh_call_method", [f"ptr {recv}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
            type_name = self.static_type_name(call)
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "static_args")
            return self.f.call("ptr", "crh_call_static", [f"ptr {self.cstring_value(type_name)}", f"ptr {self.cstring_value(name)}", f"ptr {arr}", f"i64 {len(values)}"])
        if kind == "variant":
            obj = getattr(call, "variant", None)
            if not isinstance(obj, tuple) or len(obj) != 2:
                self.unsupported("unresolved enum variant constructor", call.span)
            td, variant = obj
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "variant_args")
            return self.f.call(
                "ptr", "crh_enum_new",
                [f"ptr {self.cstring_value(td.short)}", f"ptr {self.cstring_value(variant.name)}", f"i64 {len(values)}", "ptr null", f"ptr {arr}"],
            )
        if kind == "foreign":
            fn = getattr(call, "foreign", None)
            if not isinstance(fn, FnInfo):
                self.unsupported("unresolved foreign call", call.span)
            return self.emit_foreign_call(fn, call)
        if kind == "indirect":
            callee = self.emit_expr(call.callee)
            values = [self.emit_expr(a.expr) for a in call.args]
            arr = self.fresh_ptr_array(values, "call_args")
            return self.f.call("ptr", "crh_call_value", [f"ptr {callee}", f"ptr {arr}", f"i64 {len(values)}"])
        self.unsupported(f"call kind `{kind}` is not supported by the LLVM backend", call.span)
        return self.unit()

    def static_type_name(self, call: ast.CallExpr) -> str:
        callee = call.callee
        if isinstance(callee, ast.PathExpr) and callee.path:
            return callee.path[0]
        if isinstance(callee, ast.FieldExpr):
            base = callee.base
            if isinstance(base, ast.PathExpr) and base.path:
                return base.path[0]
        return ""

    def interface_dispatch_methods(self, method: FnInfo) -> set[str]:
        names: set[str] = set()
        owner = method.owner.name if method.owner is not None else ""
        for impl in self.program.impls:
            if impl.interface is None:
                continue
            if impl.interface.name != owner and impl.interface.name.split(".")[-1] != owner.split(".")[-1]:
                continue
            if method.name in impl.methods:
                names.add(method.name)
        return names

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
        recv = self.emit_expr(receiver)
        result_slot = self.f.alloca_ptr("dispatch_result")
        done = self.f.fresh_label("dispatch_done")
        fail = self.f.fresh_label("dispatch_fail")
        for short, fn in implementations:
            body = self.f.fresh_label("dispatch_" + _sanitize(short))
            next_l = self.f.fresh_label("dispatch_next")
            test = self.f.call("i32", "crh_type_is", [f"ptr {recv}", f"ptr {self.cstring_value(short)}"])
            self.f.cond_branch(self.f.icmp_ne_i32(test), body, next_l)
            self.f.start(body)
            values: list[str] = [recv]
            start = 1
            for i, arg in enumerate(call.args):
                if start + i >= len(fn.params):
                    self.unsupported(f"too many arguments in interface call to `{fn.name}`", arg.span)
                if fn.params[start + i].mode == "inout":
                    cell = self.lvalue_cell(arg.expr)
                    if cell is None:
                        self.unsupported("`inout` argument is not a supported place", arg.expr.span)
                    values.append(cell)
                else:
                    values.append(self.emit_expr(arg.expr))
            name = self.fn_names[fn.qualified]
            callargs = ", ".join(f"ptr {v}" for v in values)
            out = self.f.fresh("dispatch_call")
            self.f.emit(f"{out} = call ptr @{name}({callargs})")
            self.f.store(out, result_slot)
            self.f.branch(done)
            self.f.start(next_l)
        self.f.call("void", "crh_fail", [f"ptr {self.cstring_value('R0007')}", f"ptr {self.cstring_value('interface dispatch failed')}"])
        self.f.emit("unreachable")
        self.f.terminated = True
        self.f.start(done)
        return self.f.load(result_slot)

    def emit_user_call(self, fn: FnInfo, args: list[ast.CallArg], receiver: ast.Expr | None = None) -> str:
        native = fn.qualified in self.native_fn_names
        call_args: list[str] = []
        start = 0
        if receiver is not None:
            if not fn.params:
                self.unsupported(f"method `{fn.name}` has no receiver parameter", fn.span)
            call_args.append(self.emit_call_arg(receiver, fn.params[0], native))
            start = 1
        for i, arg in enumerate(args):
            idx = start + i
            if idx >= len(fn.params):
                self.unsupported(f"too many arguments in LLVM call to `{fn.name}`", arg.span)
            call_args.append(self.emit_call_arg(arg.expr, fn.params[idx], native))
        if native:
            name = self.native_fn_names[fn.qualified]
            ret_rep = self.native_type(fn.ret)
            out = self.f.fresh("call")
            self.f.emit(f"{out} = call {ret_rep or 'ptr'} @{name}({', '.join(call_args)})")
            if ret_rep is not None:
                return self.box_native(out, ret_rep, fn.ret)
            return out
        name = self.fn_names.get(fn.qualified)
        if name is None:
            self.unsupported(f"no LLVM name for function `{fn.qualified}`", fn.span)
        out = self.f.fresh("call")
        self.f.emit(f"{out} = call ptr @{name}({', '.join(call_args)})")
        return out

    def emit_call_arg(self, expr: ast.Expr, param, native: bool) -> str:
        if param.mode == "inout":
            cell = self.lvalue_cell(expr)
            if cell is None:
                self.unsupported("`inout` argument is not a supported place", expr.span)
            return f"ptr {cell}"
        rep = self.native_type(param.ty) if native else None
        if rep is not None:
            native_value = self.native_expr(expr)
            if native_value is None:
                boxed = self.emit_expr(expr)
                converted = self.unbox_native(boxed, param.ty)
                if converted is None:
                    self.unsupported("cannot lower native scalar argument", expr.span)
                value, arep = converted
            else:
                value, arep, _ = native_value
            if arep != rep:
                value = self.coerce_native(value, arep, rep, unsigned=self.native_unsigned(param.ty))
            return f"{rep} {value}"
        return f"ptr {self.emit_expr(expr)}"

    def emit_foreign_call(self, fn: FnInfo, call: ast.CallExpr) -> str:
        if len(call.args) != len(fn.params):
            self.unsupported(f"wrong argument count for foreign function `{fn.name}`", call.span)
        vals = [self.emit_expr(a.expr) for a in call.args]
        if fn.name == "platform_host_conn_fd":
            raw = self.f.call("i64", "crh_conn_fd", [f"ptr {vals[0]}"])
            return self.f.call("ptr", "crh_from_i64", [f"i64 {raw}"])
        llvm_args: list[str] = []
        for value, param in zip(vals, fn.params):
            llvm_args.append(self.ffi_arg(value, param.ty))
        retty = self.ffi_llvm_type(fn.ret)
        result = self.f.call_quoted(retty, fn.name, llvm_args)
        if fn.ret.kind == "unit":
            return self.unit()
        return self.ffi_result(result, fn.ret)

    def ffi_arg(self, value: str, ty: Type) -> str:
        if ty.kind == "prim":
            if ty.name == "bool":
                return "i32 " + self.f.call("i32", "crh_to_bool", [f"ptr {value}"])
            if ty.name == "Text":
                return "ptr " + self.f.call("ptr", "crh_to_cstr", [f"ptr {value}"])
            if ty.name == "char":
                raw = self.f.call("i64", "crh_to_i64", [f"ptr {value}"])
                return "i32 " + self.f.trunc(raw, "i64", "i32")
            if ty.name == "f64":
                return "double " + self.f.call("double", "crh_to_f64", [f"ptr {value}"])
            if ty.name == "f32":
                return "float " + self.f.call("float", "crh_to_f32", [f"ptr {value}"])
            if ty.name in ("u64", "usize"):
                return "i64 " + self.f.call("i64", "crh_to_u64", [f"ptr {value}"])
            raw = self.f.call("i64", "crh_to_i64", [f"ptr {value}"])
            if ty.name in ("i8", "u8"):
                return "i8 " + self.f.trunc(raw, "i64", "i8")
            if ty.name in ("i16", "u16"):
                return "i16 " + self.f.trunc(raw, "i64", "i16")
            if ty.name in ("i32", "u32"):
                return "i32 " + self.f.trunc(raw, "i64", "i32")
            return "i64 " + raw
        if ty.kind == "ptr":
            return "ptr " + self.f.call("ptr", "crh_to_ptr", [f"ptr {value}"])
        self.unsupported(f"FFI argument type `{display_type(ty)}` is not supported by the LLVM backend")
        return "i64 0"

    def ffi_result(self, value: str, ty: Type) -> str:
        if ty.kind == "prim":
            if ty.name == "bool":
                return self.f.call("ptr", "crh_from_bool", [f"i32 {value}"])
            if ty.name == "Text":
                return self.f.call("ptr", "crh_from_cstr", [f"ptr {value}"])
            if ty.name == "f64":
                return self.f.call("ptr", "crh_from_f64", [f"double {value}"])
            if ty.name == "f32":
                return self.f.call("ptr", "crh_from_f32", [f"float {value}"])
            if ty.name in ("u64", "usize"):
                return self.f.call("ptr", "crh_from_u64", [f"i64 {value}"])
            if ty.name in ("i8", "i16", "i32"):
                ext = self.f.extend(value, {"i8": "i8", "i16": "i16", "i32": "i32"}[ty.name], "i64", True)
                return self.f.call("ptr", "crh_from_i64", [f"i64 {ext}"])
            if ty.name in ("u8", "u16", "u32"):
                ext = self.f.extend(value, {"u8": "i8", "u16": "i16", "u32": "i32"}[ty.name], "i64", False)
                return self.f.call("ptr", "crh_from_i64", [f"i64 {ext}"])
            if ty.name == "char":
                ext = self.f.extend(value, "i32", "i64", False)
                return self.f.call("ptr", "crh_from_i64", [f"i64 {ext}"])
            return self.f.call("ptr", "crh_from_i64", [f"i64 {value}"])
        if ty.kind == "ptr":
            return self.f.call("ptr", "crh_from_ptr", [f"ptr {value}"])
        self.unsupported(f"FFI return type `{display_type(ty)}` is not supported by the LLVM backend")
        return self.unit()

    def emit_closure_expr(self, expr: ast.ClosureExpr) -> str:
        name = self.closure_names.get(id(expr))
        if name is None:
            self.unsupported("unregistered closure expression", expr.span)
        caps = [c for c in self.closure_captures(expr) if c not in {p.name for p in expr.params}]
        values: list[str] = []
        for cap in caps:
            found = self.lookup(cap)
            if found is None:
                self.unsupported(f"closure capture `{cap}` is not available in the LLVM backend", expr.span)
            values.append(self.var_value(cap))
        if caps:
            vals = self.fresh_ptr_array(values, "capture_vals")
            names = self.string_array(caps, "capture_names")
            env = self.f.call("ptr", "crh_obj_new", [f"ptr {self.cstring_value('__ClosureEnv')}", f"ptr {self.cstring_value('')}", f"i64 {len(caps)}", f"ptr {names}", f"ptr {vals}"])
        else:
            env = self.unit()
        return self.f.call("ptr", "crh_closure_new", [f"ptr @{name}", f"ptr {env}"])

    def closure_captures(self, node: ast.ClosureExpr) -> list[str]:
        caps = list(getattr(node, "captures", []))
        for child in ast.walk(node.body):
            use_self = isinstance(child, ast.SelfExpr) or (
                isinstance(child, ast.PathExpr) and child.path and child.path[0] == "self"
            )
            if use_self and "self" not in caps:
                caps.append("self")
        return caps

    # -- entry point ---------------------------------------------------
    def emit_main(self) -> None:
        main = self.main_fn
        assert main is not None
        lines = [
            "define i32 @main(i32 %argc, ptr %argv) {",
            "entry:",
            "  %cr_argc = sub i32 %argc, 1",
            "  %cr_argv = getelementptr ptr, ptr %argv, i64 1",
            "  call void @crh_set_args(i32 %cr_argc, ptr %cr_argv)",
        ]
        if self.program.statics:
            lines.append("  call void @ceru_init_globals()")
        args: list[str] = []
        for p in main.params:
            if p.mode == "inout":
                self.unsupported("`inout` is not valid on `main`", p.span)
            args.append("ptr " + ("%cr_main_caps" if p.ty.kind == "caps" else "%cr_main_unit"))
        if any(p.ty.kind == "caps" for p in main.params):
            lines.append("  %cr_main_caps = call ptr @crh_caps()")
        if any(p.ty.kind != "caps" for p in main.params):
            lines.append("  %cr_main_unit = call ptr @crh_unit()")
        name = self.fn_names[main.qualified]
        lines.append(f"  %cr_main_result = call ptr @{name}({', '.join(args)})")
        lines.append("  %cr_status = call i32 @crh_main_status(ptr %cr_main_result)")
        lines.append("  ret i32 %cr_status")
        lines.append("}")
        self.defs.append("\n".join(lines))


# ------------------------------------------------------------------ build


def generate_llvm(program: ProgramInfo, release: bool = False) -> LLVMProgram:
    return LLVMGenerator(program, release=release).generate()


def compile_llvm(lp: LLVMProgram, out_path: str | Path, *, cc: str | None = None, keep_ir: bool = False) -> tuple[Path, dict]:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_abs = out.resolve()
    compiler = cc or os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    llc = shutil.which("llc")
    if not compiler:
        raise BackendError("no C compiler found; install `cc`/`gcc` or pass `--cc`", None, "E0803")
    if not llc:
        raise BackendError("no LLVM `llc` found; install LLVM", None, "E0803")
    with tempfile.TemporaryDirectory(prefix="ceru-llvm-", dir=str(out.parent)) as td:
        tdp = Path(td)
        irpath = (tdp / "program.ll").resolve()
        irpath.write_text(lp.ir, encoding="utf-8")
        if keep_ir:
            Path(str(out) + ".ll").write_text(lp.ir, encoding="utf-8")
        obj = tdp / "program.o"
        optimizer = shutil.which("opt")
        optimized_path = irpath
        if optimizer:
            optimized_path = (tdp / "program.opt.ll").resolve()
            try:
                optproc = subprocess.run(
                    [optimizer, "-passes=default<O2>", "-S", "-o", str(optimized_path), str(irpath)],
                    capture_output=True, text=True, cwd=str(out.parent),
                )
            except OSError as exc:
                raise BackendError(f"cannot run LLVM `opt`: {exc}", None, "E0803") from exc
            if optproc.returncode != 0:
                raise BackendError(f"LLVM optimization failed:\n{(optproc.stderr or optproc.stdout).strip()}", None, "F0001")
        try:
            proc = subprocess.run(
                [llc, "-filetype=obj", "-O2", "-relocation-model=pic", "-o", str(obj), str(optimized_path)],
                capture_output=True, text=True, cwd=str(out.parent),
            )
        except OSError as exc:
            raise BackendError(f"cannot run `llc`: {exc}", None, "E0803") from exc
        if proc.returncode != 0:
            raise BackendError(f"LLVM IR assembly failed:\n{(proc.stderr or proc.stdout).strip()}", None, "F0001")
        objects = [str(obj)]
        pkg_cflags, pkg_libs = pkg_config_flags(lp.libs)
        runtime_c = (_RUNTIME_DIR / "cruntime.c").resolve()
        shim_c = (_RUNTIME_DIR / "crshim.c").resolve()
        for i, src in enumerate((runtime_c, shim_c)):
            cobj = tdp / f"runtime_{i}.o"
            cproc = subprocess.run(
                [compiler, "-std=gnu11", "-O2", "-fno-ident", "-ffunction-sections", "-fdata-sections", "-pthread", "-I", str(_RUNTIME_DIR), *pkg_cflags, "-c", str(src), "-o", str(cobj)],
                capture_output=True, text=True, cwd=str(out.parent),
            )
            if cproc.returncode != 0:
                raise BackendError(f"runtime compilation failed:\n{(cproc.stderr or cproc.stdout).strip()}", None, "F0001")
            objects.append(str(cobj))
        for i, src in enumerate(lp.c_sources):
            cpath = tdp / f"foreign_{i}.c"
            cobj = tdp / f"foreign_{i}.o"
            cpath.write_text(src, encoding="utf-8")
            cproc = subprocess.run(
                [compiler, "-std=gnu11", "-O2", "-fno-ident", "-ffunction-sections", "-fdata-sections", *pkg_cflags, "-c", str(cpath), "-o", str(cobj)],
                capture_output=True, text=True, cwd=str(out.parent),
            )
            if cproc.returncode != 0:
                raise BackendError(f"C foreign compilation failed:\n{(cproc.stderr or cproc.stdout).strip()}", None, "F0002")
            objects.append(str(cobj))
        cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
        if lp.cxx_sources and not cxx:
            raise BackendError("C++ foreign code requires a C++ compiler (`c++`/`g++`)", None, "E0803")
        for i, src in enumerate(lp.cxx_sources):
            cpath = tdp / f"foreign_{i}.cpp"
            cobj = tdp / f"foreign_{i}.o"
            cpath.write_text(src, encoding="utf-8")
            proc = subprocess.run(
                [cxx, "-std=c++17", "-O2", "-fno-ident", "-ffunction-sections", "-fdata-sections", "-c", str(cpath), "-o", str(cobj)],
                capture_output=True, text=True, cwd=str(out.parent),
            )
            if proc.returncode != 0:
                raise BackendError(f"C++ foreign compilation failed:\n{(proc.stderr or proc.stdout).strip()}", None, "F0002")
            objects.append(str(cobj))
        linker = cxx if lp.cxx_sources else compiler
        link = [linker, "-Wl,--gc-sections", "-s", "-no-pie", "-o", str(out_abs), *objects]
        for lib in lp.libs:
            link.append(lib if lib.startswith("-l") else f"-l{lib}")
        link.extend(pkg_libs)
        link.extend(["-lm", "-pthread"])
        proc = subprocess.run(link, capture_output=True, text=True, cwd=str(out.parent))
        if proc.returncode != 0:
            raise BackendError(f"LLVM backend link failed:\n{(proc.stderr or proc.stdout).strip()}", None, "F0001")
    data = out.read_bytes()
    manifest = {
        "schema": "cerulean.build.v1",
        "backend": "llvm",
        "toolchain": "cerulean 0.1.0",
        "target": target_triple(),
        "source_hash": None,
        "artifact_hash": lp.artifact_hash,
        "llvm_ir_hash": lp.ir_hash,
        "runtime_hash": lp.runtime_hash,
        "executable": str(out),
        "executable_hash": "sha256:" + hashlib.sha256(data).hexdigest(),
        "libs": lp.libs,
    }
    return out, manifest


def build_llvm_executable(program: ProgramInfo, out_path: str | Path, *, cc: str | None = None, keep_ir: bool = False, release: bool = False) -> LLVMBuildResult:
    lp = generate_llvm(program, release=release)
    out, manifest = compile_llvm(lp, out_path, cc=cc, keep_ir=keep_ir)
    manifest["source_hash"] = program_source_hash(program)
    manifest["package"] = ({"name": program.package_name, "version": program.package_version} if program.package_name else None)
    manifest["lockfile_hash"] = program.lockfile_hash or None
    manifest["manifest_hash"] = program.manifest_hash or None
    import json

    Path(str(out) + ".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return LLVMBuildResult(out, manifest, lp)


def program_source_hash(program: ProgramInfo) -> str:
    h = hashlib.sha256()
    for mod in sorted(program.modules.values(), key=lambda m: m.name):
        h.update(mod.name.encode())
        h.update(b"\0")
        h.update(mod.source.data)
        h.update(b"\0")
    return "sha256:" + h.hexdigest()
