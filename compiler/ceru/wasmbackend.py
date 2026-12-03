"""Portable WebAssembly backend for the Cerulean core subset.

The backend emits a self-contained WASM binary.  Host I/O is supplied by the
small ``env.ceru_print*`` imports; memory and the program entry point are
exported for a JavaScript/WASI-style host.  Unsupported constructs fail with
``E0809`` instead of being silently dropped.
"""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import ast
from .diag import target_triple
from .model import FnInfo, ProgramInfo
from .types import Type, display_type


class WasmBackendError(Exception):
    def __init__(self, message: str, span=None, code: str = "E0809"):
        super().__init__(message)
        self.message = message
        self.span = span
        self.code = code


def _uleb(value: int) -> bytes:
    if value < 0:
        raise ValueError("uleb requires non-negative value")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _sleb(value: int) -> bytes:
    out = bytearray()
    more = True
    while more:
        byte = value & 0x7F
        value >>= 7
        sign = byte & 0x40
        if (value == 0 and not sign) or (value == -1 and sign):
            more = False
        else:
            byte |= 0x80
        out.append(byte)
    return bytes(out)


def _vec(items: list[bytes]) -> bytes:
    return _uleb(len(items)) + b"".join(items)


def _name(value: str) -> bytes:
    data = value.encode("utf-8")
    return _uleb(len(data)) + data


def _section(section_id: int, payload: bytes) -> bytes:
    return bytes([section_id]) + _uleb(len(payload)) + payload


I32 = 0x7F
I64 = 0x7E
F32 = 0x7D
F64 = 0x7C
EMPTY = 0x40


def wasm_type(ty: Type | None, span=None) -> int | None:
    if ty is None or ty.kind == "unit":
        return None
    if ty.kind == "caps":
        return I32
    if ty.kind != "prim":
        raise WasmBackendError(f"WASM backend does not support type `{display_type(ty)}`", span)
    name = ty.name
    if name in ("bool", "char", "i8", "i16", "i32", "u8", "u16", "u32"):
        return I32
    if name in ("i64", "u64", "isize", "usize"):
        return I64
    if name == "f32":
        return F32
    if name == "f64":
        return F64
    if name == "Text":
        return I32
    raise WasmBackendError(f"WASM backend does not support type `{display_type(ty)}`", span)


@dataclass
class WasmFunction:
    name: str
    export_name: str
    params: list[int]
    ret: int | None
    body: ast.Block
    fn: FnInfo
    type_index: int = 0
    index: int = 0
    locals: dict[str, int] = field(default_factory=dict)
    local_types: list[int] = field(default_factory=list)


@dataclass
class WasmProgram:
    binary: bytes
    text: str
    artifact_hash: str
    exports: list[str]
    imports: list[str]
    package_name: str = ""
    package_version: str = ""
    lockfile_hash: str = ""
    manifest_hash: str = ""


class Encoder:
    def __init__(self):
        self.types: list[tuple[list[int], list[int]]] = []
        self.type_map: dict[tuple[tuple[int, ...], tuple[int, ...]], int] = {}
        self.imports: list[tuple[str, str, int]] = []
        self.functions: list[WasmFunction] = []
        self.function_map: dict[str, WasmFunction] = {}
        self.data: bytearray = bytearray()
        self.data_base = 1024
        self.strings: dict[str, tuple[int, int]] = {}
        self.import_base = 0

    def intern_type(self, params: list[int], results: list[int]) -> int:
        key = (tuple(params), tuple(results))
        if key not in self.type_map:
            self.type_map[key] = len(self.types)
            self.types.append((params, results))
        return self.type_map[key]

    def add_import(self, module: str, name: str, params: list[int], results: list[int]) -> int:
        idx = self.intern_type(params, results)
        self.imports.append((module, name, idx))
        return len(self.imports) - 1

    def intern_string(self, value: str) -> tuple[int, int]:
        if value in self.strings:
            return self.strings[value]
        data = value.encode("utf-8")
        offset = self.data_base + len(self.data)
        self.data.extend(data)
        result = (offset, len(data))
        self.strings[value] = result
        return result

    @staticmethod
    def wrap_body(body: bytes) -> bytes:
        return _uleb(len(body)) + body

    def encode_function(self, fn: WasmFunction) -> bytes:
        # Local declarations: params are not included in the local section.
        groups: list[tuple[int, int]] = []
        for local_type in fn.local_types:
            if groups and groups[-1][1] == local_type:
                groups[-1] = (groups[-1][0] + 1, local_type)
            else:
                groups.append((1, local_type))
        locals_bytes = _vec([_uleb(count) + bytes([ty]) for count, ty in groups])
        code = CodeEmitter(self, fn)
        code.compile_block(fn.body, want_value=fn.ret is not None)
        if fn.ret is not None:
            code.emit(0x0F)  # return
        code.emit(0x0B)  # end
        return locals_bytes + bytes(code.code)


class CodeEmitter:
    def __init__(self, encoder: Encoder, fn: WasmFunction):
        self.encoder = encoder
        self.fn = fn
        self.code: bytearray = bytearray()
        self.break_labels: list[int] = []
        self.continue_labels: list[int] = []

    def emit(self, *values: int) -> None:
        self.code.extend(bytes(values))

    def emit_bytes(self, data: bytes) -> None:
        self.code.extend(data)

    def local_index(self, name: str) -> int:
        if name in self.fn.locals:
            return self.fn.locals[name]
        raise WasmBackendError(f"WASM backend cannot resolve local `{name}`", self.fn.fn.span)

    def type_of(self, expr: ast.Expr) -> Type | None:
        ty = getattr(expr, "ty", None)
        return ty if isinstance(ty, Type) else None

    def wasm_of(self, expr: ast.Expr) -> int | None:
        ty = self.type_of(expr)
        if ty is None:
            if isinstance(expr, ast.IntLit):
                return I64 if expr.suffix in ("i64", "u64", "usize", "isize") else I32
            if isinstance(expr, ast.FloatLit):
                return F64
            if isinstance(expr, ast.BoolLit):
                return I32
            if isinstance(expr, ast.StringLit):
                return I32
        return wasm_type(ty, getattr(expr, "span", None))

    def compile_block(self, block: ast.Block, *, want_value: bool = False) -> None:
        for stmt in block.statements:
            self.compile_stmt(stmt)
        if block.tail is not None:
            self.compile_expr(block.tail)
            if not want_value:
                self.emit(0x1A)
        elif want_value:
            # Checked functions normally return explicitly. Keep a valid stack.
            self.emit(0x00)  # unreachable

    def compile_stmt(self, stmt: ast.Stmt) -> None:
        if isinstance(stmt, ast.LetStmt):
            if not isinstance(stmt.pattern, ast.BindingPattern):
                raise WasmBackendError("WASM backend supports only simple `let` bindings", stmt.span)
            name = stmt.pattern.name
            index = self.fn.locals[name]
            if stmt.init is not None:
                self.compile_expr(stmt.init)
            else:
                ty = self.fn.local_types[index - len(self.fn.params)]
                if ty == I64:
                    self.emit(0x42, 0)
                elif ty == F32:
                    self.emit(0x43) + self.emit_bytes(struct.pack("<f", 0.0))
                elif ty == F64:
                    self.emit(0x44) + self.emit_bytes(struct.pack("<d", 0.0))
                else:
                    self.emit(0x41, 0)
            self.emit(0x21, *_uleb(index))  # local.set
            return
        if isinstance(stmt, ast.VarStmt):
            index = self.fn.locals[stmt.name]
            if stmt.init is not None:
                self.compile_expr(stmt.init)
            else:
                self.emit(0x41, 0)
            self.emit(0x21, *_uleb(index))
            return
        if isinstance(stmt, ast.AssignStmt):
            if not isinstance(stmt.target, ast.PathExpr) or len(stmt.target.path) != 1:
                raise WasmBackendError("WASM backend supports only local assignment", stmt.span)
            index = self.local_index(stmt.target.path[0])
            self.emit(0x20, *_uleb(index))  # local.get
            self.compile_expr(stmt.value)
            if stmt.op != "=":
                op = {"+=": "+", "-=": "-", "*=": "*", "/=": "/"}.get(stmt.op)
                if op is None:
                    raise WasmBackendError(f"WASM backend does not support `{stmt.op}`", stmt.span)
                self.binary_op(op, self.wasm_of(stmt.value) or I32)
            self.emit(0x21, *_uleb(index))
            return
        if isinstance(stmt, ast.ExprStmt):
            self.compile_expr(stmt.expr)
            if self.wasm_of(stmt.expr) is not None:
                self.emit(0x1A)  # drop
            return
        if isinstance(stmt, ast.ReturnStmt):
            if stmt.value is not None and not getattr(self.fn, "ignore_result_return", False):
                self.compile_expr(stmt.value)
            self.emit(0x0F)
            return
        if isinstance(stmt, ast.WhileStmt):
            self.emit(0x02, EMPTY)  # block
            self.emit(0x03, EMPTY)  # loop
            self.compile_expr(stmt.cond)
            self.emit(0x45)  # i32.eqz
            self.emit(0x0D, 1)  # br_if 1
            self.break_labels.append(1)
            self.continue_labels.append(0)
            self.compile_block(stmt.body)
            self.break_labels.pop()
            self.continue_labels.pop()
            self.emit(0x0C, 0)  # br loop
            self.emit(0x0B)
            self.emit(0x0B)
            return
        if isinstance(stmt, ast.BreakStmt):
            if not self.break_labels:
                raise WasmBackendError("`break` outside loop in WASM backend", stmt.span)
            self.emit(0x0C, *_uleb(self.break_labels[-1]))
            return
        if isinstance(stmt, ast.ContinueStmt):
            if not self.continue_labels:
                raise WasmBackendError("`continue` outside loop in WASM backend", stmt.span)
            self.emit(0x0C, *_uleb(self.continue_labels[-1]))
            return
        if isinstance(stmt, ast.AssumeStmt):
            return
        raise WasmBackendError(
            f"WASM backend does not support statement `{type(stmt).__name__}`", stmt.span
        )

    def compile_expr(self, expr: ast.Expr) -> None:
        if isinstance(expr, ast.ParenExpr):
            self.compile_expr(expr.expr)
            return
        if isinstance(expr, ast.IntLit):
            ty = self.wasm_of(expr) or I32
            if ty == I64:
                self.emit(0x42, *_sleb(expr.value))
            else:
                self.emit(0x41, *_sleb(expr.value))
            return
        if isinstance(expr, ast.FloatLit):
            ty = self.wasm_of(expr) or F64
            if ty == F32:
                self.emit(0x43)
                self.emit_bytes(struct.pack("<f", expr.value))
            else:
                self.emit(0x44)
                self.emit_bytes(struct.pack("<d", expr.value))
            return
        if isinstance(expr, ast.BoolLit):
            self.emit(0x41, 1 if expr.value else 0)
            return
        if isinstance(expr, ast.StringLit):
            ptr, length = self.encoder.intern_string(expr.value)
            self.emit(0x41, *_sleb(ptr))
            self.emit(0x41, *_sleb(length))
            return
        if isinstance(expr, ast.FStringLit):
            if any(isinstance(part, ast.Expr) for part in expr.parts):
                raise WasmBackendError("WASM backend currently supports static f-strings only", expr.span)
            value = "".join(part for part in expr.parts if isinstance(part, str))
            ptr, length = self.encoder.intern_string(value)
            self.emit(0x41, *_sleb(ptr))
            self.emit(0x41, *_sleb(length))
            return
        if isinstance(expr, ast.PathExpr):
            if len(expr.path) != 1:
                raise WasmBackendError(f"WASM backend cannot resolve path `{'.'.join(expr.path)}`", expr.span)
            self.emit(0x20, *_uleb(self.local_index(expr.path[0])))
            return
        if isinstance(expr, ast.UnaryExpr):
            self.compile_expr(expr.expr)
            ty = self.wasm_of(expr.expr) or I32
            if expr.op == "!":
                self.emit(0x45)
            elif expr.op == "-":
                if ty == I64:
                    self.emit(0x42, 0)
                    self.emit(0x7D)  # i64.sub
                elif ty == F32:
                    self.emit(0x8C)  # f32.neg
                elif ty == F64:
                    self.emit(0x9A)  # f64.neg
                else:
                    self.emit(0x41, 0)
                    self.emit(0x6B)  # i32.sub
            else:
                raise WasmBackendError(f"WASM backend does not support unary `{expr.op}`", expr.span)
            return
        if isinstance(expr, ast.BinaryExpr):
            self.compile_expr(expr.left)
            self.compile_expr(expr.right)
            ty = self.wasm_of(expr.left) or I32
            self.binary_op(expr.op, ty)
            return
        if isinstance(expr, ast.CallExpr):
            self.compile_call(expr)
            return
        if isinstance(expr, ast.IfExpr):
            self.compile_expr(expr.cond)
            ret = self.wasm_of(expr)
            self.emit(0x04, ret if ret is not None else EMPTY)
            self.compile_block(expr.then_block, want_value=ret is not None)
            if expr.else_expr is not None:
                self.emit(0x05)
                self.compile_expr(expr.else_expr)
            elif ret is not None:
                raise WasmBackendError("WASM backend requires an else branch for value `if`", expr.span)
            self.emit(0x0B)
            return
        if isinstance(expr, ast.BlockExpr):
            self.compile_block(expr.block, want_value=self.wasm_of(expr) is not None)
            return
        if isinstance(expr, ast.UnsafeExpr):
            self.compile_block(expr.block, want_value=self.wasm_of(expr) is not None)
            return
        raise WasmBackendError(
            f"WASM backend does not support expression `{type(expr).__name__}`", expr.span
        )

    def compile_call(self, expr: ast.CallExpr) -> None:
        if not isinstance(expr.callee, ast.PathExpr):
            raise WasmBackendError("WASM backend supports direct function calls only", expr.span)
        name = expr.callee.path[-1] if expr.callee.path else ""
        if name == "print":
            if len(expr.args) != 1:
                raise WasmBackendError("WASM backend print expects one argument", expr.span)
            arg = expr.args[0].expr
            if isinstance(arg, (ast.StringLit, ast.FStringLit)):
                self.compile_expr(arg)
                self.emit(0x10, *_uleb(0))  # call imported ceru_print
                return
            ty = self.wasm_of(arg)
            self.compile_expr(arg)
            if ty == F64:
                self.emit(0x10, *_uleb(2))
            elif ty == F32:
                self.emit(0x10, *_uleb(2))
            else:
                if ty == I32:
                    self.emit(0xAC)  # i32.wrap? print i64 expects i64; extend
                    self.emit(0x10, *_uleb(1))
                else:
                    self.emit(0x10, *_uleb(1))
            return
        target = self.encoder.function_map.get(name)
        if target is None:
            raise WasmBackendError(f"WASM backend cannot resolve function `{name}`", expr.span)
        for arg in expr.args:
            self.compile_expr(arg.expr)
        self.emit(0x10, *_uleb(target.index))

    def binary_op(self, op: str, ty: int) -> None:
        if op in ("&&", "and"):
            self.emit(0x71)
            return
        if op in ("||", "or"):
            self.emit(0x72)
            return
        if op == "implies":
            # a implies b == (!a) || b; operands are already on the stack.
            self.emit(0x45)
            self.emit(0x72)
            return
        if op in ("==", "!="):
            if ty == I64:
                self.emit(0x51 if op == "==" else 0x52)
            elif ty == F32:
                self.emit(0x5B if op == "==" else 0x5C)
            elif ty == F64:
                self.emit(0x61 if op == "==" else 0x62)
            else:
                self.emit(0x46 if op == "==" else 0x47)
            return
        if op in ("<", "<=", ">", ">="):
            if ty == I64:
                table = {"<": 0x53, ">": 0x55, "<=": 0x57, ">=": 0x59}
            elif ty == F32:
                table = {"<": 0x5D, ">": 0x5F, "<=": 0x63, ">=": 0x65}
            elif ty == F64:
                table = {"<": 0x63, ">": 0x65, "<=": 0x67, ">=": 0x69}
            else:
                table = {"<": 0x48, ">": 0x4A, "<=": 0x4C, ">=": 0x4E}
            self.emit(table[op])
            return
        if op == "+":
            self.emit(0xA0 if ty == F32 else 0xA4 if ty == F64 else 0x7C if ty == I64 else 0x6A)
        elif op == "-":
            self.emit(0xA1 if ty == F32 else 0xA5 if ty == F64 else 0x7D if ty == I64 else 0x6B)
        elif op == "*":
            self.emit(0xA2 if ty == F32 else 0xA6 if ty == F64 else 0x7E if ty == I64 else 0x6C)
        elif op == "/":
            self.emit(0xA3 if ty == F32 else 0xA7 if ty == F64 else 0x7F if ty == I64 else 0x6D)
        elif op == "%":
            self.emit(0x82 if ty == I64 else 0x70)
        else:
            raise WasmBackendError(f"WASM backend does not support operator `{op}`")


def _collect_locals(block: ast.Block) -> list[tuple[str, Type | None]]:
    found: dict[str, Type | None] = {}
    for node in ast.walk(block):
        if isinstance(node, ast.LetStmt) and isinstance(node.pattern, ast.BindingPattern):
            init_ty = getattr(node.init, "ty", None) if node.init is not None else None
            found.setdefault(node.pattern.name, init_ty)
        elif isinstance(node, ast.VarStmt):
            init_ty = getattr(node.init, "ty", None) if node.init is not None else None
            found.setdefault(node.name, init_ty)
    return list(found.items())


def _assign_indices(encoder: Encoder, functions: list[WasmFunction]) -> None:
    encoder.import_base = len(encoder.imports)
    for index, fn in enumerate(functions):
        fn.type_index = encoder.intern_type(fn.params, [] if fn.ret is None else [fn.ret])
        fn.index = encoder.import_base + index
        encoder.function_map[fn.name] = fn


def _make_wrapper(main_function: WasmFunction, functions: list[WasmFunction]) -> WasmFunction:
    wrapper = WasmFunction("main", "main", [], None, ast.Block(main_function.fn.span, [], None), main_function.fn)
    functions.append(wrapper)
    return wrapper


def _encode_wrapper(wrapper: WasmFunction, main_function: WasmFunction) -> bytes:
    body = bytearray()
    if main_function.params:
        body.extend([0x41, 0])
    body.extend([0x10, *_uleb(main_function.index)])
    body.extend([0x0B])
    return _uleb(0) + bytes(body)


def _module_bytes(encoder: Encoder, functions: list[WasmFunction], exports: dict[str, str], wrapper: WasmFunction, main_function: WasmFunction) -> bytes:
    sections: list[bytes] = []
    type_entries = []
    for params, results in encoder.types:
        type_entries.append(b"\x60" + _vec([bytes([p]) for p in params]) + _vec([bytes([r]) for r in results]))
    sections.append(_section(1, _vec(type_entries)))
    import_entries = []
    for module, name, type_index in encoder.imports:
        import_entries.append(_name(module) + _name(name) + b"\x00" + _uleb(type_index))
    sections.append(_section(2, _vec(import_entries)))
    sections.append(_section(3, _vec([_uleb(fn.type_index) for fn in functions])))
    sections.append(_section(5, _vec([b"\x00" + _uleb(1)])))
    export_entries = []
    for export_name in sorted(exports):
        target = encoder.function_map.get(exports[export_name])
        if target is not None:
            export_entries.append(_name(export_name) + b"\x00" + _uleb(target.index))
    export_entries.append(_name("memory") + b"\x02" + _uleb(0))
    sections.append(_section(7, _vec(export_entries)))
    bodies = []
    for fn in functions:
        if fn is wrapper:
            bodies.append(encoder.wrap_body(_encode_wrapper(wrapper, main_function)))
        else:
            bodies.append(encoder.wrap_body(encoder.encode_function(fn)))
    sections.append(_section(10, _vec(bodies)))
    if encoder.data:
        offset_expr = b"\x41" + _sleb(encoder.data_base) + b"\x0b"
        segment = b"\x00" + offset_expr + _uleb(len(encoder.data)) + bytes(encoder.data)
        sections.append(_section(11, _vec([segment])))
    return b"\x00asm\x01\x00\x00\x00" + b"".join(sections)


def generate_wasm(program: ProgramInfo) -> WasmProgram:
    encoder = Encoder()
    encoder.add_import("env", "ceru_print", [I32, I32], [])
    encoder.add_import("env", "ceru_print_i64", [I64], [])
    encoder.add_import("env", "ceru_print_f64", [F64], [])
    functions: list[WasmFunction] = []
    main_fn: FnInfo | None = None
    for fn in sorted(program.functions.values(), key=lambda f: f.qualified):
        if fn.is_foreign or fn.decl is None or fn.owner is not None:
            continue
        if fn.name == "main":
            main_fn = fn
            continue
        try:
            params = [wasm_type(p.ty, fn.span) for p in fn.params]
            ret = wasm_type(fn.ret, fn.span)
        except WasmBackendError as exc:
            raise WasmBackendError(
                f"WASM backend cannot lower function `{fn.name}`: {exc.message}", fn.span
            ) from exc
        if any(p is None for p in params):
            raise WasmBackendError(f"WASM backend cannot lower parameter type in `{fn.name}`", fn.span)
        if fn.type_params:
            raise WasmBackendError(f"WASM backend does not support generic function `{fn.name}`", fn.span)
        function = WasmFunction(fn.name, fn.name, [p for p in params if p is not None], ret, fn.decl.body, fn)
        for index, param in enumerate(fn.params):
            function.locals[param.name] = index
        for name, ty in _collect_locals(fn.decl.body):
            local_type = wasm_type(ty, fn.span) if ty is not None else I32
            if local_type is None:
                local_type = I32
            function.locals[name] = len(function.params) + len(function.local_types)
            function.local_types.append(local_type)
        functions.append(function)
    if main_fn is None:
        raise WasmBackendError("WASM backend requires a `main` function", None, "E0808")
    if main_fn.ret.kind not in ("unit", "result"):
        raise WasmBackendError("WASM backend main must return `()` or `Result`", main_fn.span, "E0808")
    main_params = [wasm_type(p.ty, main_fn.span) for p in main_fn.params]
    if any(p is None for p in main_params) or len(main_params) > 1:
        raise WasmBackendError("WASM backend main accepts at most one Caps parameter", main_fn.span, "E0808")
    main_function = WasmFunction("ceru_main", "ceru_main", [p for p in main_params if p is not None], None, main_fn.decl.body, main_fn)
    main_function.ignore_result_return = main_fn.ret.kind == "result"
    for index, param in enumerate(main_fn.params):
        main_function.locals[param.name] = index
    for name, ty in _collect_locals(main_fn.decl.body):
        local_type = wasm_type(ty, main_fn.span) if ty is not None else I32
        if local_type is None:
            local_type = I32
        main_function.locals[name] = len(main_function.params) + len(main_function.local_types)
        main_function.local_types.append(local_type)
    functions.append(main_function)
    wrapper = _make_wrapper(main_function, functions)
    _assign_indices(encoder, functions)
    exports: dict[str, str] = {"main": "main"}
    for function in functions:
        if function.export_name not in ("main", "ceru_main"):
            exports[function.export_name] = function.export_name
    binary = _module_bytes(encoder, functions, exports, wrapper, main_function)
    digest = hashlib.sha256(binary).hexdigest()
    return WasmProgram(
        binary=binary,
        text=f"wasm32 module ({len(binary)} bytes, {len(functions)} functions)",
        artifact_hash="sha256:" + digest,
        exports=sorted(exports),
        imports=[f"{m}.{n}" for m, n, _ in encoder.imports],
        package_name=program.package_name,
        package_version=program.package_version,
        lockfile_hash=program.lockfile_hash,
        manifest_hash=program.manifest_hash,
    )


def build_wasm(program: ProgramInfo, out_path: str | Path) -> tuple[Path, dict, WasmProgram]:
    from .cbackend import program_source_hash
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wasm = generate_wasm(program)
    out.write_bytes(wasm.binary)
    manifest = {
        "schema": "cerulean.build.v1",
        "backend": "wasm",
        "toolchain": "cerulean 0.1.0",
        "target": "wasm32-unknown-unknown",
        "source_hash": program_source_hash(program),
        "artifact_hash": wasm.artifact_hash,
        "wasm_hash": wasm.artifact_hash,
        "wasm_bytes": len(wasm.binary),
        "exports": wasm.exports,
        "imports": wasm.imports,
        "package": ({"name": program.package_name, "version": program.package_version} if program.package_name else None),
        "lockfile_hash": program.lockfile_hash or None,
        "manifest_hash": program.manifest_hash or None,
    }
    Path(str(out) + ".manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return out, manifest, wasm
