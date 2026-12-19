"""Reference interpreter for checked Cerulean programs.

The interpreter executes the same typed AST the checker verified. It is the
bring-up execution engine; it deliberately does not claim native code
generation. Foreign C and C++ blocks are compiled with the host compiler and
called through the C ABI.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import random
import re
import shutil
import socket
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import ast
from .builtins import (
    BUILTIN_FUNCTIONS,
    CAPABILITY_NAMES,
    STATIC_METHODS,
    TYPE_METHODS,
    BuiltinFn,
    BuiltinMethod,
)
from .diag import target_triple
from .model import ConstInfo, FnInfo, ForeignInfo, ModuleInfo, ProgramInfo, TypeDef, VariantInfo
from .source import Span
from .types import (
    BITS,
    BOOL,
    F64,
    I32,
    I64,
    INTEGER_TYPES,
    NEVER,
    SIGNED,
    TEXT,
    Type,
    UNIT,
    UNKNOWN,
    UNSIGNED,
    USIZE,
    display_type,
    option_type,
    result_type,
)

# ---------------------------------------------------------------- values


class CeruRuntimeError(Exception):
    def __init__(self, code: str, message: str, span: Span | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.span = span


class ReturnSignal(Exception):
    def __init__(self, value: "Value"):
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class TrySignal(Exception):
    def __init__(self, value: "Value"):
        self.value = value


class AssumeFailed(Exception):
    pass


@dataclass
class Cell:
    ty: Type
    value: "Value"


class Value:
    pass


@dataclass
class UnitV(Value):
    pass


UNIT_V = UnitV()


@dataclass
class BoolV(Value):
    value: bool


@dataclass
class IntV(Value):
    value: int
    ty: str = "i32"


@dataclass
class FloatV(Value):
    value: float
    ty: str = "f64"


@dataclass
class CharV(Value):
    value: str


@dataclass
class TextV(Value):
    value: str


@dataclass
class BytesV(Value):
    value: bytearray


@dataclass
class TupleV(Value):
    items: list[Cell]


@dataclass
class ArrayV(Value):
    cells: list[Cell]
    elem: Type
    fixed: bool = True


@dataclass
class SliceV(Value):
    cells: list[Cell]
    start: int
    end: int

    def elem_type(self) -> Type:
        if self.cells:
            return type_of_value(self.cells[0].value)
        return UNKNOWN


@dataclass
class ListV(Value):
    cells: list[Cell]


@dataclass
class MapV(Value):
    entries: list[tuple[Cell, Cell]] = field(default_factory=list)


@dataclass
class SetV(Value):
    entries: list[Cell] = field(default_factory=list)


@dataclass
class StructV(Value):
    td: TypeDef
    fields: dict[str, Cell]


@dataclass
class EnumV(Value):
    td: TypeDef | None
    type_name: str
    variant: str
    fields: dict[str, Cell] | None = None
    positional: list[Cell] | None = None


@dataclass
class ViewV(Value):
    cell: Cell


@dataclass
class UnknownV(Value):
    tag: str
    payload: Value | None = None


@dataclass
class RangeV(Value):
    start: IntV | CharV
    end: IntV | CharV
    inclusive: bool


@dataclass
class FnVal(Value):
    fn: FnInfo


@dataclass
class ForeignFnVal(Value):
    fn: FnInfo
    module: ForeignInfo


@dataclass
class VariantCtorV(Value):
    td: TypeDef
    variant: VariantInfo


@dataclass
class ClosureV(Value):
    params: list[ast.ClosureParam]
    body: ast.Expr
    env: "Env"
    is_move: bool
    captures: list[str] = field(default_factory=list)


@dataclass
class CapV(Value):
    kind: str
    impl: Any


@dataclass
class TaskV(Value):
    result: Value


@dataclass
class ScopeV(Value):
    interp: "Interpreter"


@dataclass
class FutureV(Value):
    result: Value


@dataclass
class UninitV(Value):
    pass


UNINIT = UninitV()


def cell_of(value: Value, ty: Type) -> Cell:
    return Cell(ty, value)


def read_value(value: Value) -> Value:
    while isinstance(value, ViewV):
        value = value.cell.value
    return value


def type_of_value(value: Value) -> Type:
    value = read_value(value)
    if isinstance(value, UnitV):
        return UNIT
    if isinstance(value, BoolV):
        return BOOL
    if isinstance(value, IntV):
        return Type("prim", value.ty)
    if isinstance(value, FloatV):
        return Type("prim", value.ty)
    if isinstance(value, CharV):
        return Type("prim", "char")
    if isinstance(value, TextV):
        return TEXT
    if isinstance(value, BytesV):
        return Type("prim", "Bytes")
    if isinstance(value, TupleV):
        from .types import tuple_type

        return tuple_type([type_of_value(c.value) for c in value.items])
    if isinstance(value, ArrayV):
        from .types import array_type

        return array_type(value.elem, len(value.cells))
    if isinstance(value, SliceV):
        from .types import slice_type

        return slice_type(value.elem_type())
    if isinstance(value, ListV):
        from .types import list_type

        elem = type_of_value(value.cells[0].value) if value.cells else UNKNOWN
        return list_type(elem)
    if isinstance(value, StructV):
        return Type("struct", value.td.name)
    if isinstance(value, EnumV):
        if value.type_name in ("Option", "Result"):
            return Type(value.type_name.lower())
        return Type("enum", value.td.name if value.td else value.type_name)
    if isinstance(value, UnknownV):
        return UNKNOWN
    if isinstance(value, RangeV):
        return type_of_value(value.start)
    if isinstance(value, CapV):
        from .types import interface_type

        return interface_type(value.kind)
    if isinstance(value, TaskV):
        return Type("task")
    return UNKNOWN


# ------------------------------------------------------------- capabilities


class FsCap:
    def __init__(self, root: str, real: bool = True, files: dict[str, str] | None = None):
        self.root = os.path.abspath(root)
        self.real = real
        self.files = dict(files or {})

    def _key(self, path: str) -> str:
        p = os.path.normpath(os.path.join(self.root, path))
        if not (p == self.root or p.startswith(self.root + os.sep)):
            raise CeruRuntimeError("R0007", f"path `{path}` escapes the filesystem capability scope")
        return p

    def read_text(self, path: str) -> tuple[bool, Any]:
        try:
            key = self._key(path)
            if self.real:
                return True, TextV(Path(key).read_text(encoding="utf-8"))
            if key in self.files:
                return True, TextV(self.files[key])
            return False, f"no such file: {path}"
        except FileNotFoundError:
            return False, f"no such file: {path}"
        except UnicodeDecodeError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, str(exc)

    def write_text(self, path: str, data: str) -> tuple[bool, Any]:
        try:
            key = self._key(path)
            if self.real:
                Path(key).write_text(data, encoding="utf-8")
            else:
                self.files[key] = data
            return True, UNIT_V
        except OSError as exc:
            return False, str(exc)

    def scope(self, root: str) -> tuple[bool, Any]:
        new_root = os.path.normpath(os.path.join(self.root, root))
        if not (new_root == self.root or new_root.startswith(self.root + os.sep)):
            return False, "scope escapes parent capability"
        return True, FsCap(new_root, self.real, self.files)


class ClockCap:
    def __init__(self):
        self.now_ns = 0
        self.fixed = False

    def now(self) -> int:
        import time

        return self.now_ns if self.fixed else time.time_ns()

    def sleep(self, nanos: int) -> None:
        if not self.fixed:
            import time

            time.sleep(max(0, nanos) / 1e9)


class RngCap:
    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def next_u64(self) -> int:
        return self.rng.getrandbits(64)


class EnvCap:
    def __init__(self, values: dict[str, str] | None = None, real: bool = True):
        self.values = values or {}
        self.real = real

    def get(self, key: str) -> str | None:
        if self.real:
            return os.environ.get(key)
        return self.values.get(key)


class ArgsCap:
    def __init__(self, values: list[str] | None = None):
        self.values = values or []


class StdinCap:
    def __init__(self, data: str = ""):
        self.data = data
        self.pos = 0

    def read_line(self) -> tuple[bool, Any]:
        if self.pos >= len(self.data):
            return False, "end of input"
        end = self.data.find("\n", self.pos)
        if end == -1:
            out = self.data[self.pos :]
            self.pos = len(self.data)
        else:
            out = self.data[self.pos : end]
            self.pos = end + 1
        return True, out

    def read_all(self) -> tuple[bool, Any]:
        out = self.data[self.pos :]
        self.pos = len(self.data)
        return True, out


class SpawnCap:
    def limited(self, n: int) -> "SpawnCap":
        return self


# --------------------------------------------------------------- environment


class Env:
    def __init__(self, parent: "Env | None" = None):
        self.values: dict[str, Cell] = {}
        self.parent = parent

    def define(self, name: str, cell: Cell) -> None:
        self.values[name] = cell

    def get(self, name: str) -> Cell | None:
        env: Env | None = self
        while env is not None:
            if name in env.values:
                return env.values[name]
            env = env.parent
        return None

    def set(self, name: str, value: Value, ty: Type) -> Cell:
        cell = self.get(name)
        if cell is None:
            cell = Cell(ty, value)
            self.define(name, cell)
        else:
            cell.value = value
            cell.ty = ty
        return cell


# ---------------------------------------------------------------- rendering


def render(value: Value) -> str:
    value = read_value(value)
    if isinstance(value, UnitV):
        return "()"
    if isinstance(value, BoolV):
        return "true" if value.value else "false"
    if isinstance(value, IntV):
        return str(value.value)
    if isinstance(value, FloatV):
        text = repr(value.value)
        return text
    if isinstance(value, CharV):
        return value.value
    if isinstance(value, TextV):
        return value.value
    if isinstance(value, BytesV):
        return value.value.decode("latin-1")
    if isinstance(value, TupleV):
        if len(value.items) == 1:
            return "(" + render(value.items[0].value) + ",)"
        return "(" + ", ".join(render(c.value) for c in value.items) + ")"
    if isinstance(value, ArrayV):
        return "[" + ", ".join(render(c.value) for c in value.cells) + "]"
    if isinstance(value, SliceV):
        return "[" + ", ".join(render(c.value) for c in value.cells[value.start : value.end]) + "]"
    if isinstance(value, ListV):
        return "[" + ", ".join(render(c.value) for c in value.cells) + "]"
    if isinstance(value, MapV):
        return "{" + ", ".join(f"{render(k.value)}: {render(v.value)}" for k, v in value.entries) + "}"
    if isinstance(value, SetV):
        return "{" + ", ".join(render(c.value) for c in value.entries) + "}"
    if isinstance(value, StructV):
        inner = ", ".join(f"{name}: {render(cell.value)}" for name, cell in value.fields.items())
        return f"{value.td.short} {{ {inner} }}"
    if isinstance(value, EnumV):
        if value.type_name == "Option":
            return "None" if value.variant == "None" else f"Some({render(value.positional[0].value)})"
        if value.type_name == "Result":
            return f"{value.variant}({render(value.positional[0].value)})" if value.positional else value.variant
        if value.fields is not None:
            inner = ", ".join(f"{n}: {render(c.value)}" for n, c in value.fields.items())
            return f"{value.variant} {{ {inner} }}"
        if value.positional is not None:
            return f"{value.variant}(" + ", ".join(render(c.value) for c in value.positional) + ")"
        return value.variant
    if isinstance(value, UnknownV):
        if value.tag == "Null":
            return "null"
        if value.tag == "List":
            return render(value.payload) if value.payload else "[]"
        if value.tag == "Map":
            return render(value.payload) if value.payload else "{}"
        return render(value.payload) if value.payload is not None else value.tag
    if isinstance(value, CapV):
        return f"<{value.kind}>"
    if isinstance(value, TaskV):
        return f"<Task {render(value.result)}>"
    if isinstance(value, RangeV):
        return f"{render(value.start)}..{render(value.end)}"
    if isinstance(value, UninitV):
        return "<uninitialized>"
    return str(value)


def values_equal(a: Value, b: Value) -> bool:
    a = read_value(a)
    b = read_value(b)
    if isinstance(a, IntV) and isinstance(b, IntV):
        return a.value == b.value
    if isinstance(a, FloatV) and isinstance(b, FloatV):
        return a.value == b.value
    if isinstance(a, BoolV) and isinstance(b, BoolV):
        return a.value == b.value
    if isinstance(a, CharV) and isinstance(b, CharV):
        return a.value == b.value
    if isinstance(a, TextV) and isinstance(b, TextV):
        return a.value == b.value
    if isinstance(a, BytesV) and isinstance(b, BytesV):
        return a.value == b.value
    if isinstance(a, UnitV) and isinstance(b, UnitV):
        return True
    if isinstance(a, TupleV) and isinstance(b, TupleV):
        return len(a.items) == len(b.items) and all(values_equal(x.value, y.value) for x, y in zip(a.items, b.items))
    if isinstance(a, (ListV, ArrayV)) and isinstance(b, (ListV, ArrayV)):
        ac = a.cells
        bc = b.cells
        return len(ac) == len(bc) and all(values_equal(x.value, y.value) for x, y in zip(ac, bc))
    if isinstance(a, SliceV) and isinstance(b, SliceV):
        ac = a.cells[a.start : a.end]
        bc = b.cells[b.start : b.end]
        return len(ac) == len(bc) and all(values_equal(x.value, y.value) for x, y in zip(ac, bc))
    if isinstance(a, StructV) and isinstance(b, StructV):
        return a.td.name == b.td.name and a.fields.keys() == b.fields.keys() and all(
            values_equal(a.fields[k].value, b.fields[k].value) for k in a.fields
        )
    if isinstance(a, EnumV) and isinstance(b, EnumV):
        if a.variant != b.variant:
            return False
        if a.positional is not None and b.positional is not None:
            return len(a.positional) == len(b.positional) and all(
                values_equal(x.value, y.value) for x, y in zip(a.positional, b.positional)
            )
        if a.fields is not None and b.fields is not None:
            return a.fields.keys() == b.fields.keys() and all(
                values_equal(a.fields[k].value, b.fields[k].value) for k in a.fields
            )
        return True
    if isinstance(a, UnknownV) and isinstance(b, UnknownV):
        return a.tag == b.tag and (
            a.payload is None and b.payload is None or a.payload is not None and b.payload is not None and values_equal(a.payload, b.payload)
        )
    return a is b


# ------------------------------------------------------------------ interpreter


class Interpreter:
    def __init__(self, program: ProgramInfo, *, cwd: str | None = None, test_mode: bool = False):
        self.program = program
        self.cwd = os.path.abspath(cwd or os.getcwd())
        self.test_mode = test_mode
        self.output: list[str] = []
        self.const_cache: dict[str, Value] = {}
        self.old_stack: list[dict[int, Value]] = []
        self.result_stack: list[Value] = []
        self.call_stack: list[str] = []
        self.ffi_cache: dict[str, Any] = {}
        self.static_cache: dict[int, Value] = {}
        self.caps: CapV | None = None
        self.net_sockets: dict[int, Any] = {}
        self.net_next_fd: int = 1

    # -- public -------------------------------------------------------
    def make_caps(self, real: bool = True, args: list[str] | None = None) -> CapV:
        def cell(ty: Type, val: Value) -> Cell:
            return Cell(ty, val)

        if not real:
            fs = FsCap(self.cwd, real=False, files={})
        else:
            fs = FsCap(self.cwd, real=True)
        caps = {
            "fs": CapV("Fs", fs),
            "net": CapV("Net", None),
            "clock": CapV("Clock", ClockCap()),
            "rng": CapV("Rng", RngCap()),
            "env": CapV("Env", EnvCap(real=real)),
            "proc": CapV("Proc", None),
            "spawn": CapV("Spawn", SpawnCap()),
            "args": CapV("Args", ArgsCap(args or [])),
            "stdin": CapV("Stdin", StdinCap()),
        }
        fields = {
            name: cell(self._cap_type(name), val) for name, val in caps.items()
        }
        caps_ty = self.program.types.get("Caps")
        struct_td = caps_ty if caps_ty is not None else TypeDef("Caps", "Caps", "caps", "")
        cap = CapV("Caps", caps)
        cap.impl = {"fields": fields, "td": struct_td}
        return cap

    def _cap_type(self, field: str) -> Type:
        from .types import interface_type

        return interface_type({"fs": "Fs", "net": "Net", "clock": "Clock", "rng": "Rng", "env": "Env", "proc": "Proc", "spawn": "Spawn", "args": "Args", "stdin": "Stdin"}[field])

    def run_main(self, args: list[str] | None = None) -> tuple[bool, str]:
        main = self._find_main()
        if main is None:
            raise CeruRuntimeError("R0007", "no `main` function in the program")
        if len(main.params) != 1 or main.params[0].ty.kind != "caps":
            raise CeruRuntimeError("R0007", "`main` must take exactly one `Caps` parameter")
        if not (main.ret.kind == "unit" or (main.ret.kind == "result" and main.ret.args[0].kind == "unit")):
            raise CeruRuntimeError("R0007", "`main` must return `()` or `Result[(), dyn Error]`")
        self.caps = self.make_caps(real=True, args=args or [])
        # main(caps) or no-arg main in a library-like executable
        if main.params:
            result = self.invoke_fn(main, [Cell(main.params[0].ty, self.caps)])
        else:
            result = self.invoke_fn(main, [])
        result = read_value(result)
        if isinstance(result, EnumV) and result.type_name == "Result":
            if result.variant == "Ok":
                return True, self._drain_output()
            return False, self._drain_output() + "\nerror: " + render(result.positional[0].value)
        if isinstance(result, UnitV):
            return True, self._drain_output()
        return True, self._drain_output()

    def _drain_output(self) -> str:
        text = "".join(self.output)
        self.output = []
        return text

    def _find_main(self) -> FnInfo | None:
        for fn in self.program.functions.values():
            if fn.name == "main" and fn.decl is not None:
                return fn
        return None

    # -- statement execution -----------------------------------------
    def eval_program_block(self, block: ast.Block) -> Value:
        env = Env()
        return self.eval_block(block, env, new_scope=False)

    def eval_block(self, block: ast.Block, env: Env, *, new_scope: bool = True) -> Value:
        local = Env(env) if new_scope else env
        for stmt in block.statements:
            self.eval_stmt(stmt, local)
        if block.tail is not None:
            return self.eval_expr(block.tail, local)
        return UNIT_V

    def eval_stmt(self, stmt: ast.Stmt, env: Env) -> None:
        if isinstance(stmt, ast.LetStmt):
            value = UNINIT
            if stmt.init is not None:
                value = self.eval_expr(stmt.init, env)
            self.bind_pattern(stmt.pattern, value, env, stmt.ty, mutable=False)
            return
        if isinstance(stmt, ast.VarStmt):
            value = self.eval_expr(stmt.init, env) if stmt.init is not None else UNINIT
            ty = stmt.ty and self._ast_type(stmt.ty) or (stmt.init.ty if stmt.init is not None else UNKNOWN)
            env.define(stmt.name, Cell(ty, value))
            return
        if isinstance(stmt, ast.AssignStmt):
            cell = self.lvalue(stmt.target, env)
            rhs = self.eval_expr(stmt.value, env)
            if stmt.op == "=":
                cell.value = rhs
            else:
                op = stmt.op[:-1]
                cell.value = self.binary(op, cell.value, rhs, stmt.span)
            return
        if isinstance(stmt, ast.ExprStmt):
            self.eval_expr(stmt.expr, env)
            return
        if isinstance(stmt, ast.WhileStmt):
            while self.truth(self.eval_expr(stmt.cond, env)):
                try:
                    self.eval_block(stmt.body, env)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
            return
        if isinstance(stmt, ast.ForStmt):
            iterable = read_value(self.eval_expr(stmt.iter, env))
            if isinstance(iterable, (ListV, ArrayV)):
                cells = iterable.cells
            elif isinstance(iterable, SliceV):
                cells = iterable.cells[iterable.start : iterable.end]
            else:
                raise CeruRuntimeError("R0007", f"cannot iterate {render(iterable)}", stmt.span)
            for cell in list(cells):
                loop_env = Env(env)
                if stmt.mode == "inout":
                    self.bind_pattern_cell(stmt.pattern, cell, loop_env, mutable=True)
                else:
                    self.bind_pattern(stmt.pattern, read_value(cell.value), loop_env, None, mutable=False)
                try:
                    self.eval_block(stmt.body, loop_env)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
            return
        if isinstance(stmt, ast.LoopStmt):
            while True:
                try:
                    self.eval_block(stmt.body, env)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
            return
        if isinstance(stmt, ast.ReturnStmt):
            raise ReturnSignal(self.eval_expr(stmt.value, env) if stmt.value is not None else UNIT_V)
        if isinstance(stmt, ast.BreakStmt):
            raise BreakSignal()
        if isinstance(stmt, ast.ContinueStmt):
            raise ContinueSignal()
        if isinstance(stmt, ast.AssumeStmt):
            if not self.truth(self.eval_expr(stmt.expr, env)):
                raise AssumeFailed()
            return

    # -- patterns -----------------------------------------------------
    def bind_pattern(self, pat: ast.Pattern, value: Value, env: Env, ty_ast, *, mutable: bool) -> None:
        if isinstance(pat, ast.WildcardPattern):
            return
        if isinstance(pat, ast.BindingPattern):
            env.define(pat.name, Cell(value_type(value, ty_ast, self), value))
            return
        if isinstance(pat, ast.PathPattern) and len(pat.path) == 1 and pat.fields is None and pat.positional is None:
            env.define(pat.path[0], Cell(value_type(value, ty_ast, self), value))
            return
        if isinstance(pat, ast.TuplePattern):
            val = read_value(value)
            items = val.items if isinstance(val, TupleV) else []
            for p, cell in zip(pat.elems, items):
                self.bind_pattern(p, cell.value, env, None, mutable=mutable)
            return
        if isinstance(pat, ast.PathPattern) and pat.positional is not None:
            val = read_value(value)
            if isinstance(val, EnumV) and val.positional is not None:
                for p, cell in zip(pat.positional, val.positional):
                    self.bind_pattern(p, cell.value, env, None, mutable=mutable)
            return

    def bind_pattern_cell(self, pat: ast.Pattern, cell: Cell, env: Env, *, mutable: bool) -> None:
        if isinstance(pat, ast.WildcardPattern):
            return
        if isinstance(pat, (ast.BindingPattern, ast.PathPattern)):
            if isinstance(pat, ast.BindingPattern):
                name = pat.name
            elif len(pat.path) == 1 and pat.fields is None and pat.positional is None:
                name = pat.path[0]
            else:
                return
            env.define(name, cell)
            return
        self.bind_pattern(pat, cell.value, env, None, mutable=mutable)

    # -- expression evaluation ---------------------------------------
    def eval_expr(self, expr: ast.Expr, env: Env) -> Value:
        if expr is None:
            return UNIT_V
        if isinstance(expr, ast.ParenExpr):
            return self.eval_expr(expr.expr, env)
        if isinstance(expr, ast.IntLit):
            name = expr.suffix or (expr.ty.name if getattr(expr, "ty", None) and expr.ty.kind == "prim" else "i32")
            return IntV(expr.value, name)
        if isinstance(expr, ast.FloatLit):
            name = expr.suffix or (expr.ty.name if getattr(expr, "ty", None) and expr.ty.kind == "prim" else "f64")
            return FloatV(expr.value, name)
        if isinstance(expr, ast.StringLit):
            if expr.kind == "char":
                return CharV(expr.value)
            if expr.kind == "bytestr":
                return BytesV(bytearray(expr.value.encode("latin-1")))
            return TextV(expr.value)
        if isinstance(expr, ast.FStringLit):
            out: list[str] = []
            for part in expr.parts:
                if isinstance(part, str):
                    out.append(decode_escapes(part))
                else:
                    out.append(render(self.eval_expr(part, env)))
            return TextV("".join(out))
        if isinstance(expr, ast.BoolLit):
            return BoolV(expr.value)
        if isinstance(expr, ast.UnitLit):
            return UNIT_V
        if isinstance(expr, ast.TupleLit):
            return TupleV([Cell(self._ast_type_expr(e), self.eval_expr(e, env)) for e in expr.elems])
        if isinstance(expr, ast.ArrayLit):
            elem_ty = getattr(expr, "ty", None)
            elem = elem_ty.args[0] if elem_ty is not None and elem_ty.args else UNKNOWN
            return ArrayV([Cell(elem, self.eval_expr(e, env)) for e in expr.items], elem)
        if isinstance(expr, ast.PathExpr):
            return self.eval_path(expr, env)
        if isinstance(expr, ast.SelfExpr):
            cell = env.get("self")
            if cell is None:
                raise CeruRuntimeError("R0007", "`self` is not bound")
            return read_value(cell.value)
        if isinstance(expr, ast.CallExpr):
            return self.eval_call(expr, env)
        if isinstance(expr, ast.IndexExpr):
            cell = self.index_cell(self.eval_place_value(expr.base, env), expr.index, env)
            return read_value(cell.value)
        if isinstance(expr, ast.FieldExpr):
            base = self.eval_expr(expr.base, env)
            if expr.optional:
                base = read_value(base)
                if isinstance(base, EnumV) and base.type_name == "Option":
                    if base.variant == "None":
                        return make_none()
                    base = base.positional[0].value
                cell = self.field_cell(base, expr.name)
                return make_some(read_value(cell.value))
            cell = self.field_cell(read_value(base), expr.name)
            return read_value(cell.value)
        if isinstance(expr, ast.StructInitExpr):
            return self.eval_struct_init(expr, env)
        if isinstance(expr, ast.CastExpr):
            return self.eval_cast(expr, env)
        if isinstance(expr, ast.IsExpr):
            return self.eval_is(expr, env)
        if isinstance(expr, ast.UnaryExpr):
            return self.eval_unary(expr, env)
        if isinstance(expr, ast.BinaryExpr):
            return self.eval_binary(expr, env)
        if isinstance(expr, ast.RangeExpr):
            return RangeV(self.eval_expr(expr.left, env), self.eval_expr(expr.right, env), expr.inclusive)  # type: ignore[arg-type]
        if isinstance(expr, ast.IfExpr):
            if self.truth(self.eval_expr(expr.cond, env)):
                return self.eval_block(expr.then_block, env)
            if expr.else_expr is not None:
                return self.eval_expr(expr.else_expr, env)
            return UNIT_V
        if isinstance(expr, ast.MatchExpr):
            return self.eval_match(expr, env)
        if isinstance(expr, ast.BlockExpr):
            return self.eval_block(expr.block, env)
        if isinstance(expr, ast.UnsafeExpr):
            return self.eval_block(expr.block, env)
        if isinstance(expr, ast.AsmExpr):
            raise CeruRuntimeError("R0007", "inline assembly is not executable in the reference interpreter", expr.span)
        if isinstance(expr, ast.ClosureExpr):
            return self.eval_closure(expr, env)
        raise CeruRuntimeError("R0007", f"cannot evaluate {type(expr).__name__}", expr.span)

    def eval_path(self, expr: ast.PathExpr, env: Env) -> Value:
        kind = getattr(expr, "path_kind", "")
        if kind == "local":
            cell = env.get(expr.path[0])
            if cell is None:
                raise CeruRuntimeError("R0007", f"unbound local `{expr.path[0]}`", expr.span)
            value = cell.value
            for seg in expr.path[1:]:
                value = read_value(value)
                value = read_value(self.field_cell(value, seg).value)
            return read_value(value)
        if kind == "builtin_const":
            name = getattr(expr, "path_obj", None)
            if name == "None":
                return make_none()
            return UNIT_V
        if kind == "function":
            fn = getattr(expr, "path_obj", None)
            if isinstance(fn, FnInfo):
                return FnVal(fn)
        if kind == "builtin_fn":
            bf = getattr(expr, "path_obj", None)
            if isinstance(bf, BuiltinFn):
                return FnVal(FnInfo(bf.name, bf.name, "", [], bf.ret))
        if kind == "const":
            info = getattr(expr, "path_obj", None)
            if isinstance(info, ConstInfo):
                return self.eval_const(info)
        if kind == "variant":
            td, variant = getattr(expr, "path_obj", (None, None))
            if td is not None:
                return EnumV(td, td.short, variant.name, None, None if variant.positional is not None else None)
        if kind == "foreign_fn":
            fn = getattr(expr, "path_obj", None)
            return FnVal(fn) if isinstance(fn, FnInfo) else UNIT_V
        if kind == "result":
            return self.result_stack[-1] if self.result_stack else UNIT_V
        # Fallback: local by name.
        cell = env.get(expr.path[0])
        if cell is not None:
            value = cell.value
            for seg in expr.path[1:]:
                value = read_value(self.field_cell(read_value(value), seg).value)
            return read_value(value)
        raise CeruRuntimeError("R0007", f"cannot resolve `{'.'.join(expr.path)}`", expr.span)

    # -- places -------------------------------------------------------
    def eval_place_value(self, expr: ast.Expr, env: Env):
        if isinstance(expr, ast.PathExpr) and getattr(expr, "path_kind", "") == "local":
            return env.get(expr.path[0])
        if isinstance(expr, ast.SelfExpr):
            return env.get("self")
        if isinstance(expr, ast.FieldExpr):
            return self.field_cell(self.eval_place_value(expr.base, env).value, expr.name)
        if isinstance(expr, ast.IndexExpr):
            return self.index_cell(self.eval_place_value(expr.base, env).value, expr.index, env)
        if isinstance(expr, ast.PathExpr):
            return self.lvalue(expr, env)
        raise CeruRuntimeError("R0007", "not a place", expr.span)

    def lvalue(self, expr: ast.Expr, env: Env) -> Cell:
        if isinstance(expr, ast.ParenExpr):
            return self.lvalue(expr.expr, env)
        if isinstance(expr, ast.PathExpr):
            cell = env.get(expr.path[0])
            if cell is None:
                raise CeruRuntimeError("R0007", f"unbound place `{expr.path[0]}`", expr.span)
            for seg in expr.path[1:]:
                cell = self.field_cell(read_value(cell.value), seg)
            return cell
        if isinstance(expr, ast.SelfExpr):
            cell = env.get("self")
            if cell is None:
                raise CeruRuntimeError("R0007", "`self` is not bound")
            return cell
        if isinstance(expr, ast.FieldExpr):
            base = self.lvalue(expr.base, env)
            return self.field_cell(read_value(base.value), expr.name)
        if isinstance(expr, ast.IndexExpr):
            base = self.lvalue(expr.base, env)
            return self.index_cell(read_value(base.value), expr.index, env)
        raise CeruRuntimeError("R0007", "not assignable", expr.span)

    def field_cell(self, value: Value, name: str) -> Cell:
        value = read_value(value)
        if isinstance(value, StructV):
            if name in value.fields:
                return value.fields[name]
            raise CeruRuntimeError("R0007", f"`{value.td.short}` has no field `{name}`")
        if isinstance(value, CapV):
            if value.kind == "Caps" and isinstance(value.impl, dict):
                return value.impl["fields"][name]
            raise CeruRuntimeError("R0007", f"capability `{value.kind}` has no field `{name}`")
        if isinstance(value, EnumV) and value.type_name == "Result":
            if name == "error" and value.positional:
                return value.positional[0]
            if name == "value" and value.positional:
                return value.positional[0]
        raise CeruRuntimeError("R0007", f"cannot access field `{name}` on {render(value)}")

    def index_cell(self, value: Value, index_expr: ast.Expr, env: Env) -> Cell:
        value = read_value(value)
        idx = read_value(self.eval_expr(index_expr, env))
        pos = idx.value if isinstance(idx, IntV) else None
        if pos is None:
            raise CeruRuntimeError("R0004", "index is not an integer", index_expr.span)
        if isinstance(value, ArrayV):
            cells = value.cells
        elif isinstance(value, ListV):
            cells = value.cells
        elif isinstance(value, SliceV):
            cells = value.cells[value.start : value.end]
        elif isinstance(value, BytesV):
            if not 0 <= pos < len(value.value):
                raise CeruRuntimeError("R0004", "index out of bounds", index_expr.span)
            return Cell(Type("prim", "u8"), IntV(value.value[pos], "u8"))
        else:
            raise CeruRuntimeError("R0004", "value is not indexable", index_expr.span)
        if not 0 <= pos < len(cells):
            raise CeruRuntimeError("R0004", "index out of bounds", index_expr.span)
        return cells[pos]

    # -- construction -------------------------------------------------
    def eval_struct_init(self, expr: ast.StructInitExpr, env: Env) -> Value:
        td = getattr(expr, "struct_def", None)
        variant = getattr(expr, "variant", None)
        fields = {
            f.name: Cell(self._ast_type_expr(f.expr), self.eval_expr(f.expr, env))
            for f in expr.fields
        }
        if variant is not None:
            return EnumV(td, td.short if td else "", variant.name, fields, None)
        if td is None:
            raise CeruRuntimeError("R0007", "unresolved struct literal", expr.span)
        struct = StructV(td, fields)
        self.check_invariant(td, fields, expr.span)
        return struct

    def check_invariant(self, td: TypeDef, fields: dict[str, Cell] | None, span: Span) -> None:
        if td.invariant is None:
            return
        env = Env()
        for name, cell in (fields or {}).items():
            env.define(name, cell)
        try:
            result = self.eval_expr(td.invariant, env)
        except CeruRuntimeError:
            raise
        if not self.truth(result):
            raise CeruRuntimeError("R0001", f"invariant of `{td.short}` violated", span)

    # -- calls --------------------------------------------------------
    def eval_call(self, call: ast.CallExpr, env: Env) -> Value:
        kind = getattr(call, "resolved_kind", "")
        if kind == "old":
            arg = call.args[0].expr
            if self.old_stack and id(arg) in self.old_stack[-1]:
                return self.old_stack[-1][id(arg)]
            return self.eval_expr(arg, env)
        if kind == "builtin":
            bf = getattr(call, "builtin", None)
            if isinstance(bf, BuiltinFn):
                return self.call_builtin_fn(bf, call, env)
        if kind == "function":
            fn = getattr(call, "fn", None)
            if isinstance(fn, FnInfo):
                return self.invoke_fn(fn, self.eval_args_for(fn.params, call.args, env))
        if kind == "method":
            method = getattr(call, "method", None)
            receiver_expr = getattr(call, "receiver", None)
            if isinstance(method, BuiltinMethod):
                return self.call_builtin_method_expr(method, receiver_expr, call.args, env)
            if isinstance(method, FnInfo):
                return self.call_user_method(method, receiver_expr, call.args, env)
        if kind in ("static", "builtin_method"):
            method = getattr(call, "method", None)
            if isinstance(method, BuiltinMethod):
                args = [self.eval_expr(a.expr, env) for a in call.args]
                return self.call_builtin_method(method, None, args, env, receiver_cell=None, static=True)
        if kind == "foreign":
            fn = getattr(call, "foreign", None)
            module = getattr(call, "foreign_module", None)
            if isinstance(fn, FnInfo) and isinstance(module, ForeignInfo):
                args = [self.eval_expr(a.expr, env) for a in call.args]
                return self.call_foreign(module, fn, args)
        if kind == "variant":
            td, variant = getattr(call, "variant", (None, None))
            if td is not None and variant is not None:
                cells = [Cell(getattr(a.expr, "ty", UNKNOWN), self.eval_expr(a.expr, env)) for a in call.args]
                return EnumV(td, td.short, variant.name, None, cells)
        if kind == "indirect":
            fty = getattr(call.callee, "ty", None)
            fnval = read_value(self.eval_expr(call.callee, env))
            args = [self.eval_expr(a.expr, env) for a in call.args]
            if isinstance(fnval, ClosureV):
                return self.call_closure(fnval, args)
            if isinstance(fnval, FnVal):
                return self.invoke_fn(fnval.fn, [Cell(getattr(a.expr, "ty", UNKNOWN), v) for a, v in zip(call.args, args)])
        if kind == "contract_method":
            method = getattr(call, "method", None)
            if isinstance(method, BuiltinMethod):
                receiver = self.result_stack[-1] if self.result_stack else UNIT_V
                args = [self.eval_expr(a.expr, env) for a in call.args]
                return self.call_builtin_method(method, receiver, args, env, receiver_cell=None, static=False)
        if kind == "optional_method":
            method = getattr(call, "method", None)
            recv_expr = getattr(call, "receiver", None)
            recv = read_value(self.eval_expr(recv_expr, env)) if recv_expr is not None else make_none()
            if isinstance(recv, EnumV) and recv.type_name == "Option":
                if recv.variant == "None":
                    return make_none()
                recv = recv.positional[0].value
            if isinstance(method, BuiltinMethod):
                args = [self.eval_expr(a.expr, env) for a in call.args]
                return make_some(self.call_builtin_method(method, recv, args, env, receiver_cell=None, static=False))
        # Fallback: evaluate callee as a function value.
        callee = self.eval_expr(call.callee, env)
        args = [self.eval_expr(a.expr, env) for a in call.args]
        if isinstance(callee, ClosureV):
            return self.call_closure(callee, args)
        if isinstance(callee, FnVal):
            return self.invoke_fn(callee.fn, [Cell(getattr(a.expr, "ty", UNKNOWN), v) for a, v in zip(call.args, args)])
        raise CeruRuntimeError("R0007", "value is not callable", call.span)

    def eval_args_for(self, params, args, env: Env) -> list[Cell]:
        cells: list[Cell] = []
        for arg, p in zip(args, params):
            if p.mode == "inout":
                cells.append(self.lvalue(arg.expr, env))
            elif p.mode == "take":
                cell = self.lvalue(arg.expr, env) if isinstance(arg.expr, (ast.PathExpr, ast.FieldExpr, ast.IndexExpr)) else None
                value = read_value(cell.value) if cell is not None else self.eval_expr(arg.expr, env)
                cells.append(Cell(p.ty, value))
            else:
                cells.append(Cell(p.ty, self.eval_expr(arg.expr, env)))
        return cells

    def call_user_method(self, method: FnInfo, receiver_expr: ast.Expr | None, args, env: Env) -> Value:
        if receiver_expr is None:
            raise CeruRuntimeError("R0007", "method call without receiver", method.span)
        try:
            receiver_cell = self.lvalue(receiver_expr, env)
        except CeruRuntimeError:
            receiver_value = self.eval_expr(receiver_expr, env)
            receiver_cell = Cell(type_of_value(receiver_value), receiver_value)
        receiver_ty = receiver_cell.ty
        # Interface dispatch: find the concrete implementation.
        if method.decl is None and method.owner is not None and method.owner.kind == "interface":
            concrete = self.concrete_key(receiver_cell.value)
            impl = self.program.impl_map.get((method.owner.name, concrete))
            if impl is not None and method.name in impl.methods:
                method = impl.methods[method.name]
            else:
                raise CeruRuntimeError("R0007", f"no implementation of `{method.name}` for `{concrete}`", method.span)
        if method.decl is None:
            raise CeruRuntimeError("R0007", f"method `{method.name}` has no body", method.span)
        self_mode = method.params[0].mode if method.params and method.params[0].name == "self" else "shared"
        if self_mode == "take":
            self_cell = Cell(receiver_ty, read_value(receiver_cell.value))
        else:
            self_cell = receiver_cell
        cells = [self_cell] + self.eval_args_for(method.params[1:], args, env)
        result = self.invoke_fn(method, cells)
        if self_mode == "inout":
            owner = getattr(method, "owner", None)
            from .types import short_name

            td = self.program.types.get(owner.name) if owner is not None and owner.kind in ("struct", "enum") else None
            if td is not None and td.invariant is not None and isinstance(read_value(receiver_cell.value), StructV):
                self.check_invariant(td, read_value(receiver_cell.value).fields, method.span or Span("", 0, 0))
        return result

    def invoke_fn(self, fn: FnInfo, arg_cells: list[Cell]) -> Value:
        if fn.decl is None:
            raise CeruRuntimeError("R0007", f"function `{fn.name}` has no body", fn.span)
        env = Env()
        for p, cell in zip(fn.params, arg_cells):
            env.define(p.name, cell)
        unchecked = any(a.name == "unchecked" for a in fn.attrs)
        old_values: dict[int, Value] = {}
        if not unchecked and fn.contracts:
            for c in fn.contracts:
                if c.kind != "ensures":
                    continue
                for node in ast.walk(c.expr):
                    if isinstance(node, ast.CallExpr) and getattr(node, "resolved_kind", "") == "old" and node.args:
                        arg = node.args[0].expr
                        try:
                            old_values[id(arg)] = self.eval_expr(arg, env)
                        except CeruRuntimeError:
                            old_values[id(arg)] = UNIT_V
            for c in fn.contracts:
                if c.kind == "requires":
                    if not self.truth(self.eval_expr(c.expr, env)):
                        raise CeruRuntimeError("R0001", f"contract violated: `requires` in `{fn.name}`", c.span)
        self.old_stack.append(old_values)
        result: Value = UNIT_V
        self.call_stack.append(fn.qualified)
        try:
            try:
                result = self.eval_block(fn.decl.body, env)
            except ReturnSignal as ret:
                result = ret.value
            except TrySignal as err:
                result = make_err(err.value)
            finally:
                self.call_stack.pop()
            if not unchecked and fn.contracts:
                self.result_stack.append(result)
                env.define("result", Cell(fn.ret, result))
                try:
                    for c in fn.contracts:
                        if c.kind == "ensures":
                            if not self.truth(self.eval_expr(c.expr, env)):
                                raise CeruRuntimeError("R0001", f"contract violated: `ensures` in `{fn.name}`", c.span)
                finally:
                    self.result_stack.pop()
            return result
        finally:
            self.old_stack.pop()

    def eval_closure(self, expr: ast.ClosureExpr, env: Env) -> ClosureV:
        captured = Env()
        for name in getattr(expr, "captures", []):
            cell = env.get(name)
            if cell is None:
                continue
            if expr.is_move:
                from copy import copy

                captured.define(name, Cell(cell.ty, copy(cell.value)))
            else:
                captured.define(name, cell)
        return ClosureV(expr.params, expr.body, captured, expr.is_move, list(getattr(expr, "captures", [])))

    def call_closure(self, closure: ClosureV, args: list[Value]) -> Value:
        env = Env(closure.env)
        for p, value in zip(closure.params, args):
            ty = self._ast_type(p.ty) if p.ty is not None else type_of_value(value)
            env.define(p.name, Cell(ty, value))
        try:
            if isinstance(closure.body, ast.BlockExpr):
                return self.eval_block(closure.body.block, env)
            return self.eval_expr(closure.body, env)
        except ReturnSignal as ret:
            return ret.value

    def call_foreign(self, module: ForeignInfo, fn: FnInfo, args: list[Value]) -> Value:
        try:
            runtime = self._foreign_runtime(module)
            if runtime is None:
                raise CeruRuntimeError("R0007", f"foreign module `{module.name}` is not executable", fn.span)
            return runtime.call(fn, args)
        except CeruRuntimeError:
            raise
        except Exception as exc:
            raise CeruRuntimeError("R0007", str(exc), fn.span) from exc

    def _foreign_runtime(self, module: ForeignInfo):
        key = f"{module.module}.{module.name}"
        if key in self.ffi_cache:
            return self.ffi_cache[key]
        from .ffi import ForeignRuntime

        runtime = ForeignRuntime.build(module)
        self.ffi_cache[key] = runtime
        return runtime

    # -- builtin calls ------------------------------------------------
    def call_builtin_fn(self, bf: BuiltinFn, call: ast.CallExpr, env: Env) -> Value:
        name = bf.name
        args = [self.eval_expr(a.expr, env) for a in call.args]
        if name in ("print", "eprint"):
            text = "".join(render(a) for a in args[:1])
            self.output.append(text + "\n")
            return UNIT_V
        if name == "assert":
            if not (isinstance(read_value(args[0]), BoolV) and read_value(args[0]).value):
                msg = render(args[1]) if len(args) > 1 else "assertion failed"
                raise CeruRuntimeError("R0008", msg, call.span)
            return UNIT_V
        if name == "panic":
            raise CeruRuntimeError("R0002", render(args[0]) if args else "panic", call.span)
        if name == "assume":
            if not self.truth(args[0]):
                raise AssumeFailed()
            return UNIT_V
        if name == "Some":
            return make_some(read_value(args[0]))
        if name == "Ok":
            return make_ok(read_value(args[0]))
        if name == "Err":
            return make_err(read_value(args[0]))
        if name == "Bool":
            return UnknownV("Bool", read_value(args[0]))
        if name == "Int":
            val = read_value(args[0])
            if isinstance(val, IntV):
                return UnknownV("Int", IntV(val.value, "i64"))
            return UnknownV("Int", IntV(int(val.value), "i64"))
        if name == "Float":
            val = read_value(args[0])
            return UnknownV("Float", FloatV(float(val.value), "f64"))
        if name == "Text":
            return UnknownV("Text", read_value(args[0]))
        if name == "Bytes":
            return UnknownV("Bytes", read_value(args[0]))
        if name == "List":
            return UnknownV("List", read_value(args[0]))
        if name == "Map":
            return UnknownV("Map", read_value(args[0]))
        if name == "Null":
            return UnknownV("Null", None)
        raise CeruRuntimeError("R0007", f"unknown builtin `{name}`", call.span)

    def call_builtin_method_expr(
        self, method: BuiltinMethod, receiver_expr: ast.Expr, args, env: Env
    ) -> Value:
        if method.receiver_mode == "inout":
            receiver_cell = self.lvalue(receiver_expr, env)
            receiver = receiver_cell.value
        else:
            receiver_cell = None
            receiver = self.eval_expr(receiver_expr, env)
        values = [self.eval_expr(a.expr, env) for a in args]
        return self.call_builtin_method(method, receiver, values, env, receiver_cell=receiver_cell)

    def call_builtin_method(
        self,
        method: BuiltinMethod,
        receiver: Value | None,
        args: list[Value],
        env: Env,
        *,
        receiver_cell: Cell | None = None,
        static: bool = False,
    ) -> Value:
        name = method.name
        recv = read_value(receiver) if receiver is not None else None
        if static:
            if isinstance(recv, StructV):
                pass
            return self.call_static(name, args, method)
        if isinstance(recv, TextV):
            return self.text_method(name, recv, args)
        if isinstance(recv, BytesV):
            return self.bytes_method(name, recv, args, receiver_cell)
        if isinstance(recv, IntV) or isinstance(recv, FloatV) or isinstance(recv, CharV):
            return self.scalar_method(name, recv, args)
        if isinstance(recv, EnumV) and recv.type_name == "Option":
            return self.option_method(name, recv, args)
        if isinstance(recv, EnumV) and recv.type_name == "Result":
            return self.result_method(name, recv, args)
        if isinstance(recv, ListV):
            return self.list_method(name, recv, args, receiver_cell)
        if isinstance(recv, ArrayV):
            return self.sequence_method(name, recv.cells, args)
        if isinstance(recv, SliceV):
            return self.sequence_method(name, recv.cells[recv.start : recv.end], args, slice_value=recv)
        if isinstance(recv, MapV):
            return self.map_method(name, recv, args)
        if isinstance(recv, SetV):
            return self.set_method(name, recv, args)
        if isinstance(recv, CapV):
            return self.capability_method(name, recv, args)
        if isinstance(recv, TaskV):
            return self.task_method(name, recv, args)
        if isinstance(recv, ScopeV):
            return self.scope_method(name, recv, args, env)
        if isinstance(recv, StructV):
            return self.fake_method(name, recv, args)
        raise CeruRuntimeError("R0007", f"method `{name}` is not implemented for {render(recv) if recv is not None else 'static call'}")

    def call_static(self, name: str, args: list[Value], method: BuiltinMethod) -> Value:
        # Static builtins are identified by their declared return type.
        ret = method.ret
        if ret.kind == "list":
            return ListV([])
        if ret.kind == "map":
            return MapV([])
        if ret.kind == "set":
            return SetV([])
        if ret.kind == "prim" and ret.name == "Bytes":
            if name == "from_utf8":
                text = render(read_value(args[0]))
                return BytesV(bytearray(text.encode("utf-8")))
            return BytesV(bytearray())
        if ret.kind == "result" and ret.args[0].kind == "prim" and ret.args[0].name == "Text":
            raw = read_value(args[0])
            if name == "from_bytes_range":
                start = read_value(args[1]) if len(args) > 1 else IntV(0, "i64")
                count = read_value(args[2]) if len(args) > 2 else IntV(0, "i64")
                if not isinstance(raw, BytesV) or not isinstance(start, IntV) or not isinstance(count, IntV):
                    return make_err(self.io_error("invalid range"))
                begin = int(start.value)
                length = int(count.value)
                if begin < 0 or length < 0 or begin > len(raw.value) or length > len(raw.value) - begin:
                    return make_err(self.io_error("invalid range"))
                try:
                    return make_ok(TextV(bytes(raw.value[begin:begin + length]).decode("utf-8")))
                except UnicodeDecodeError:
                    return make_err(self.io_error("invalid UTF-8"))
            if isinstance(raw, BytesV):
                try:
                    return make_ok(TextV(bytes(raw.value).decode("utf-8")))
                except UnicodeDecodeError:
                    return make_err(self.io_error("invalid UTF-8"))
            return make_ok(TextV(render(raw)))
        if ret.kind == "struct":
            td = self.program.types.get(ret.name)
            if td is not None and td.short.startswith("Fake"):
                impl = self.make_fake(td.short)
                if name == "with_file":
                    impl.files[str(read_value(args[0]).value)] = str(read_value(args[1]).value)
                return CapV(td.short, impl)
        return UNIT_V

    def make_fake(self, kind: str):
        if kind == "FakeFs":
            return FsCap(self.cwd, real=False, files={})
        if kind == "FakeClock":
            return ClockCap()
        if kind == "FakeRng":
            return RngCap(0)
        if kind == "FakeEnv":
            return EnvCap({}, real=False)
        if kind == "FakeArgs":
            return ArgsCap([])
        if kind == "FakeStdin":
            return StdinCap("")
        return None

    def text_method(self, name: str, recv: TextV, args: list[Value]) -> Value:
        if name in ("byte_len", "len"):
            return IntV(len(recv.value.encode("utf-8")) if name == "byte_len" else len(recv.value), "usize")
        if name == "is_empty":
            return BoolV(not recv.value)
        if name == "clone":
            return TextV(recv.value)
        if name == "contains":
            return BoolV(render(read_value(args[0])) in recv.value)
        if name == "starts_with":
            return BoolV(recv.value.startswith(render(read_value(args[0]))))
        if name == "ends_with":
            return BoolV(recv.value.endswith(render(read_value(args[0]))))
        if name == "to_upper":
            return TextV(recv.value.upper())
        if name == "to_lower":
            return TextV(recv.value.lower())
        if name in ("bytes", "as_bytes"):
            return BytesV(bytearray(recv.value.encode("utf-8")))
        if name == "chars":
            return ListV([Cell(TEXT, TextV(ch)) for ch in recv.value])
        if name == "split":
            sep = render(read_value(args[0]))
            return ListV([Cell(TEXT, TextV(p)) for p in recv.value.split(sep)])
        raise CeruRuntimeError("R0007", f"Text.{name} is not implemented")

    def bytes_method(self, name: str, recv: BytesV, args: list[Value], cell: Cell | None) -> Value:
        if name == "len":
            return IntV(len(recv.value), "usize")
        if name == "is_empty":
            return BoolV(not recv.value)
        if name == "push":
            recv.value.append(int(read_value(args[0]).value) & 0xFF)
            return UNIT_V
        if name == "get":
            idx = int(read_value(args[0]).value)
            if 0 <= idx < len(recv.value):
                return make_some(IntV(recv.value[idx], "u8"))
            return make_none()
        if name == "clone":
            return BytesV(bytearray(recv.value))
        if name == "to_text":
            try:
                return make_ok(TextV(bytes(recv.value).decode("utf-8")))
            except UnicodeDecodeError:
                return make_err(self.io_error("invalid UTF-8"))
        raise CeruRuntimeError("R0007", f"Bytes.{name} is not implemented")

    def scalar_method(self, name: str, recv: Value, args: list[Value]) -> Value:
        if name in ("checked_add", "wrapping_add", "saturating_add"):
            b = read_value(args[0])
            a = recv.value
            bv = b.value
            ty = getattr(recv, "ty", "i32")
            if name == "checked_add":
                try:
                    return make_some(IntV(self.check_int_range(a + bv, ty), ty))
                except CeruRuntimeError:
                    return make_none()
            if name == "wrapping_add":
                return IntV(self.wrap_int(a + bv, ty), ty)
            return IntV(self.saturate_int(a + bv, ty), ty)
        raise CeruRuntimeError("R0007", f"{type(recv).__name__}.{name} is not implemented")

    def option_method(self, name: str, recv: EnumV, args: list[Value]) -> Value:
        some = recv.variant == "Some"
        if name == "is_some":
            return BoolV(some)
        if name == "is_none":
            return BoolV(not some)
        if name == "unwrap":
            if some:
                return read_value(recv.positional[0].value)
            raise CeruRuntimeError("R0002", "unwrap on None")
        if name == "expect":
            if some:
                return read_value(recv.positional[0].value)
            raise CeruRuntimeError("R0002", render(args[0]) if args else "expect on None")
        if name == "unwrap_or":
            return read_value(recv.positional[0].value) if some else read_value(args[0])
        if name == "map":
            if not some:
                return make_none()
            fn = read_value(args[0])
            if isinstance(fn, (ClosureV, FnVal)):
                return make_some(self.call_value(fn, [read_value(recv.positional[0].value)]))
            return make_none()
        raise CeruRuntimeError("R0007", f"Option.{name} is not implemented")

    def result_method(self, name: str, recv: EnumV, args: list[Value]) -> Value:
        ok = recv.variant == "Ok"
        if name == "is_ok":
            return BoolV(ok)
        if name == "is_err":
            return BoolV(not ok)
        if name == "unwrap":
            if ok:
                return read_value(recv.positional[0].value)
            raise CeruRuntimeError("R0002", "unwrap on Err")
        if name == "expect":
            if ok:
                return read_value(recv.positional[0].value)
            raise CeruRuntimeError("R0002", render(args[0]) if args else "expect on Err")
        if name == "unwrap_err":
            if not ok:
                return read_value(recv.positional[0].value)
            raise CeruRuntimeError("R0002", "unwrap_err on Ok")
        if name == "map":
            if not ok:
                return recv
            fn = read_value(args[0])
            return make_ok(self.call_value(fn, [read_value(recv.positional[0].value)])) if isinstance(fn, (ClosureV, FnVal)) else recv
        if name == "map_err":
            if ok:
                return recv
            fn = read_value(args[0])
            return make_err(self.call_value(fn, [read_value(recv.positional[0].value)])) if isinstance(fn, (ClosureV, FnVal)) else recv
        if name == "ok":
            return make_some(read_value(recv.positional[0].value)) if ok else make_none()
        if name == "err":
            return make_some(read_value(recv.positional[0].value)) if not ok else make_none()
        raise CeruRuntimeError("R0007", f"Result.{name} is not implemented")

    def list_method(self, name: str, recv: ListV, args: list[Value], cell: Cell | None) -> Value:
        if name == "push":
            recv.cells.append(Cell(getattr(args[0], "ty", UNKNOWN) if False else UNKNOWN, read_value(args[0])))
            return UNIT_V
        if name == "pop":
            if recv.cells:
                return make_some(read_value(recv.cells.pop().value))
            return make_none()
        if name == "len":
            return IntV(len(recv.cells), "usize")
        if name == "is_empty":
            return BoolV(not recv.cells)
        if name == "get":
            idx = int(read_value(args[0]).value)
            if 0 <= idx < len(recv.cells):
                return make_some(read_value(recv.cells[idx].value))
            return make_none()
        if name == "set":
            idx = int(read_value(args[0]).value)
            if 0 <= idx < len(recv.cells):
                recv.cells[idx].value = read_value(args[1])
            return UNIT_V
        if name == "insert":
            idx = int(read_value(args[0]).value)
            recv.cells.insert(max(0, min(idx, len(recv.cells))), Cell(UNKNOWN, read_value(args[1])))
            return UNIT_V
        if name == "remove":
            idx = int(read_value(args[0]).value)
            if not 0 <= idx < len(recv.cells):
                raise CeruRuntimeError("R0004", "index out of bounds")
            return read_value(recv.cells.pop(idx).value)
        if name == "clear":
            recv.cells.clear()
            return UNIT_V
        if name == "clone":
            return ListV([Cell(c.ty, read_value(c.value)) for c in recv.cells])
        if name == "contains":
            return BoolV(any(values_equal(c.value, args[0]) for c in recv.cells))
        raise CeruRuntimeError("R0007", f"List.{name} is not implemented")

    def sequence_method(self, name: str, cells: list[Cell], args: list[Value], slice_value: SliceV | None = None) -> Value:
        if name == "len":
            return IntV(len(cells), "usize")
        if name == "is_empty":
            return BoolV(not cells)
        if name == "get":
            idx = int(read_value(args[0]).value)
            if 0 <= idx < len(cells):
                return make_some(read_value(cells[idx].value))
            return make_none()
        if name == "split_at":
            idx = int(read_value(args[0]).value)
            if not 0 <= idx <= len(cells):
                raise CeruRuntimeError("R0004", "split_at index out of bounds")
            left = SliceV(cells, 0, idx)
            right = SliceV(cells, idx, len(cells))
            return TupleV([Cell(UNKNOWN, left), Cell(UNKNOWN, right)])
        raise CeruRuntimeError("R0007", f"sequence.{name} is not implemented")

    def map_method(self, name: str, recv: MapV, args: list[Value]) -> Value:
        key = read_value(args[0]) if args else UNIT_V
        if name == "insert":
            for i, (k, v) in enumerate(recv.entries):
                if values_equal(k.value, key):
                    old = read_value(v.value)
                    v.value = read_value(args[1])
                    return make_some(old)
            recv.entries.append((Cell(UNKNOWN, key), Cell(UNKNOWN, read_value(args[1]))))
            return make_none()
        if name == "get":
            for k, v in recv.entries:
                if values_equal(k.value, key):
                    return make_some(read_value(v.value))
            return make_none()
        if name == "remove":
            for i, (k, v) in enumerate(recv.entries):
                if values_equal(k.value, key):
                    recv.entries.pop(i)
                    return make_some(read_value(v.value))
            return make_none()
        if name == "contains_key":
            return BoolV(any(values_equal(k.value, key) for k, _ in recv.entries))
        if name == "len":
            return IntV(len(recv.entries), "usize")
        if name == "keys":
            return ListV([Cell(UNKNOWN, read_value(k.value)) for k, _ in recv.entries])
        if name == "values":
            return ListV([Cell(UNKNOWN, read_value(v.value)) for _, v in recv.entries])
        if name == "clone":
            return MapV([(Cell(UNKNOWN, read_value(k.value)), Cell(UNKNOWN, read_value(v.value))) for k, v in recv.entries])
        raise CeruRuntimeError("R0007", f"Map.{name} is not implemented")

    def set_method(self, name: str, recv: SetV, args: list[Value]) -> Value:
        key = read_value(args[0]) if args else UNIT_V
        if name == "insert":
            if any(values_equal(c.value, key) for c in recv.entries):
                return BoolV(False)
            recv.entries.append(Cell(UNKNOWN, key))
            return BoolV(True)
        if name == "remove":
            for i, c in enumerate(recv.entries):
                if values_equal(c.value, key):
                    recv.entries.pop(i)
                    return BoolV(True)
            return BoolV(False)
        if name == "contains":
            return BoolV(any(values_equal(c.value, key) for c in recv.entries))
        if name == "len":
            return IntV(len(recv.entries), "usize")
        if name == "clone":
            return SetV([Cell(UNKNOWN, read_value(c.value)) for c in recv.entries])
        raise CeruRuntimeError("R0007", f"Set.{name} is not implemented")

    def capability_method(self, name: str, recv: CapV, args: list[Value]) -> Value:
        impl = recv.impl
        if recv.kind == "Fs" or recv.kind == "FakeFs":
            fs = impl
            if name == "read_text":
                ok, value = fs.read_text(render(read_value(args[0])))
                return make_ok(TextV(value)) if ok else make_err(self.io_error(str(value)))
            if name == "write_text":
                ok, value = fs.write_text(render(read_value(args[0])), render(read_value(args[1])))
                return make_ok(UNIT_V) if ok else make_err(self.io_error(str(value)))
            if name == "scope":
                ok, value = fs.scope(render(read_value(args[0])))
                return make_ok(CapV(recv.kind, value)) if ok else make_err(self.io_error(str(value)))
        if recv.kind == "Clock" or recv.kind == "FakeClock":
            if name == "now":
                return StructV(self.program.types["Instant"], {"nanos": Cell(Type("prim", "u64"), IntV(impl.now(), "u64"))})
            if name == "sleep":
                duration = read_value(args[0])
                ns = duration.fields["nanos"].value.value if isinstance(duration, StructV) else 0
                impl.sleep(ns)
                return UNIT_V
            if name == "advance":
                duration = read_value(args[0])
                ns = duration.fields["nanos"].value.value if isinstance(duration, StructV) else 0
                impl.now_ns += ns
                impl.fixed = True
                return UNIT_V
        if recv.kind == "Rng" or recv.kind == "FakeRng":
            if name == "next_u64":
                return IntV(impl.next_u64(), "u64")
            if name == "fill":
                target = read_value(args[0])
                if isinstance(target, (ListV, ArrayV)):
                    for cell in target.cells:
                        cell.value = IntV(impl.rng.getrandbits(8), "u8")
                elif isinstance(target, SliceV):
                    for cell in target.cells[target.start : target.end]:
                        cell.value = IntV(impl.rng.getrandbits(8), "u8")
                return UNIT_V
        if recv.kind == "Env" or recv.kind == "FakeEnv":
            if name == "get":
                val = impl.get(render(read_value(args[0])))
                return make_some(TextV(val)) if val is not None else make_none()
            if name == "scope":
                return recv
        if recv.kind == "Args" or recv.kind == "FakeArgs":
            if name == "values":
                return SliceV([Cell(TEXT, TextV(v)) for v in impl.values], 0, len(impl.values))
        if recv.kind == "Stdin" or recv.kind == "FakeStdin":
            if name == "read_line":
                ok, value = impl.read_line()
                return make_ok(TextV(value)) if ok else make_err(self.io_error(str(value)))
            if name == "read_all":
                ok, value = impl.read_all()
                return make_ok(BytesV(bytearray(str(value).encode()))) if ok else make_err(self.io_error(str(value)))
        if recv.kind == "Spawn":
            if name == "limited":
                return CapV("Spawn", SpawnCap())
            if name == "task":
                fn = read_value(args[0])
                return TaskV(self.call_value(fn, []))
            if name == "scope":
                fn = read_value(args[0])
                scope = ScopeV(self)
                return self.call_value(fn, [scope])
        if recv.kind == "Net":
            if name == "scope":
                return recv
            if name == "connect":
                address = render(read_value(args[0]))
                host, separator, port_text = address.rpartition(":")
                if not separator:
                    return make_err(self.net_error("endpoint must be host:port"))
                try:
                    sock = socket.create_connection((host, int(port_text)), timeout=5.0)
                except (OSError, ValueError) as error:
                    return make_err(self.net_error(str(error)))
                return make_ok(self.net_conn_value(sock))
            if name == "listen":
                address = render(read_value(args[0]))
                host, separator, port_text = address.rpartition(":")
                if not separator:
                    return make_err(self.net_error("endpoint must be host:port"))
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind((host, int(port_text)))
                    sock.listen(16)
                except (OSError, ValueError) as error:
                    return make_err(self.net_error(str(error)))
                return make_ok(self.net_listener_value(sock))
            return make_err(self.net_error("network method is not implemented"))
        if recv.kind == "Proc":
            return make_err(self.io_error("process capability is not available in the reference interpreter"))
        raise CeruRuntimeError("R0007", f"capability method `{recv.kind}.{name}` is not implemented")

    def task_method(self, name: str, recv: TaskV, args: list[Value]) -> Value:
        if name == "join":
            return make_ok(recv.result)
        if name == "cancel":
            return UNIT_V
        raise CeruRuntimeError("R0007", f"Task.{name} is not implemented")

    def scope_method(self, name: str, recv: ScopeV, args: list[Value], env: Env) -> Value:
        if name == "task":
            fn = read_value(args[0])
            return TaskV(self.call_value(fn, []))
        raise CeruRuntimeError("R0007", f"Scope.{name} is not implemented")

    def net_error(self, message: str) -> Value:
        td = self.program.types.get("NetError")
        if td is None:
            td = TypeDef("NetError", "NetError", "struct", "")
        return StructV(td, {"message": Cell(TEXT, TextV(message))})

    def net_conn_value(self, sock: Any) -> StructV:
        fd = self.net_next_fd
        self.net_next_fd += 1
        self.net_sockets[fd] = sock
        td = self.program.types.get("Conn")
        if td is None:
            td = TypeDef("Conn", "Conn", "struct", "")
        return StructV(td, {"fd": Cell(I32, IntV(fd, "i32"))})

    def net_listener_value(self, sock: Any) -> StructV:
        fd = self.net_next_fd
        self.net_next_fd += 1
        self.net_sockets[fd] = sock
        td = self.program.types.get("Listener")
        if td is None:
            td = TypeDef("Listener", "Listener", "struct", "")
        return StructV(td, {"fd": Cell(I32, IntV(fd, "i32"))})

    def net_native_method(self, name: str, recv: StructV, args: list[Value]) -> Value:
        fd_value = recv.fields.get("fd")
        fd = int(fd_value.value.value) if fd_value is not None and isinstance(fd_value.value, IntV) else -1
        sock = self.net_sockets.get(fd)
        if sock is None:
            return make_err(self.net_error("connection is closed"))
        if recv.td.short == "Listener":
            if name == "accept":
                try:
                    conn, _ = sock.accept()
                except OSError as error:
                    return make_err(self.net_error(str(error)))
                return make_ok(self.net_conn_value(conn))
            if name == "close":
                sock.close()
                self.net_sockets.pop(fd, None)
                return UNIT_V
            return make_err(self.net_error("listener method is not implemented"))
        if name == "close":
            sock.close()
            self.net_sockets.pop(fd, None)
            return UNIT_V
        if name in ("write", "write_text"):
            value = read_value(args[0])
            if isinstance(value, BytesV):
                data = bytes(value.value)
            elif isinstance(value, TextV):
                data = value.value.encode("utf-8")
            else:
                return make_err(self.net_error("expected Text or Bytes"))
            try:
                sock.sendall(data)
            except OSError as error:
                return make_err(self.net_error(str(error)))
            return make_ok(IntV(len(data), "usize"))
        if name == "read":
            limit = int(read_value(args[0]).value) if args else 4096
            try:
                data = sock.recv(limit)
            except OSError as error:
                return make_err(self.net_error(str(error)))
            return make_ok(BytesV(bytearray(data)))
        if name == "read_text":
            chunks: list[bytes] = []
            try:
                while True:
                    data = sock.recv(4096)
                    if not data:
                        break
                    chunks.append(data)
            except OSError as error:
                return make_err(self.net_error(str(error)))
            try:
                return make_ok(TextV(b"".join(chunks).decode("utf-8")))
            except UnicodeDecodeError:
                return make_err(self.net_error("response is not UTF-8"))
        return make_err(self.net_error("connection method is not implemented"))

    def fake_method(self, name: str, recv: StructV, args: list[Value]) -> Value:
        if recv.td.short in ("Conn", "Listener"):
            return self.net_native_method(name, recv, args)
        raise CeruRuntimeError("R0007", f"method `{recv.td.short}.{name}` is not implemented")

    def call_value(self, fn: Value, args: list[Value]) -> Value:
        fn = read_value(fn)
        if isinstance(fn, ClosureV):
            return self.call_closure(fn, args)
        if isinstance(fn, FnVal):
            return self.invoke_fn(fn.fn, [Cell(type_of_value(a), a) for a in args])
        raise CeruRuntimeError("R0007", "value is not callable")

    # -- expressions continued ---------------------------------------
    def eval_struct_or_variant(self, expr, env):  # pragma: no cover - compatibility
        return self.eval_struct_init(expr, env)

    def eval_cast(self, expr: ast.CastExpr, env: Env) -> Value:
        value = read_value(self.eval_expr(expr.expr, env))
        target = getattr(expr, "cast_target", None)
        if target is None:
            target = getattr(expr, "target", UNKNOWN)
            if target is UNKNOWN and expr.kind == "as?" and getattr(expr, "ty", None) is not None and getattr(expr.ty, "kind", "") == "option":
                target = expr.ty.args[0]
        if expr.kind == "as?":
            if isinstance(value, UnknownV):
                converted = self.unknown_as(value, target)
                return make_some(converted) if converted is not None else make_none()
            converted = self.numeric_cast(value, target, checked=True)
            return make_some(converted) if converted is not None else make_none()
        if expr.kind == "as!":
            if isinstance(value, UnknownV):
                converted = self.unknown_as(value, target)
                return converted if converted is not None else UnknownV("Null", None)
            return self.numeric_cast(value, target, checked=False) or value
        if isinstance(value, UnknownV):
            converted = self.unknown_as(value, target)
            return converted if converted is not None else value
        return self.numeric_cast(value, target, checked=False) or value

    def unknown_as(self, value: UnknownV, target: Type) -> Value | None:
        if target.kind == "prim":
            if target.name == "Text" and value.tag == "Text":
                return read_value(value.payload) if value.payload is not None else TextV("")
            if target.name == "Bool" and value.tag == "Bool":
                return read_value(value.payload) if value.payload is not None else BoolV(False)
            if target.name in INTEGER_TYPES and value.tag == "Int":
                payload = read_value(value.payload) if value.payload is not None else IntV(0, "i64")
                if isinstance(payload, IntV):
                    return self.numeric_cast(payload, target, checked=True)
            if target.name in ("f32", "f64") and value.tag == "Float":
                payload = read_value(value.payload) if value.payload is not None else FloatV(0.0, "f64")
                return payload if isinstance(payload, FloatV) else None
            if target.name == "Bytes" and value.tag == "Bytes":
                return read_value(value.payload) if value.payload is not None else BytesV(bytearray())
        if target.kind == "list" and value.tag == "List":
            return read_value(value.payload) if value.payload is not None else ListV([])
        if target.kind == "map" and value.tag == "Map":
            return read_value(value.payload) if value.payload is not None else MapV([])
        return None

    def eval_is(self, expr: ast.IsExpr, env: Env) -> Value:
        value = read_value(self.eval_expr(expr.expr, env))
        ty = getattr(expr, "is_target", None)
        if ty is None:
            return BoolV(False)
        if not isinstance(value, UnknownV):
            return BoolV(False)
        if ty.kind == "prim":
            if ty.name in INTEGER_TYPES:
                return BoolV(value.tag == "Int")
            if ty.name in ("f32", "f64"):
                return BoolV(value.tag == "Float")
            if ty.name == "bool":
                return BoolV(value.tag == "Bool")
            if ty.name in ("Text", "Bytes"):
                return BoolV(value.tag == ty.name)
            return BoolV(False)
        if ty.kind == "list":
            return BoolV(value.tag == "List")
        if ty.kind == "map":
            return BoolV(value.tag == "Map")
        return BoolV(False)

    def eval_unary(self, expr: ast.UnaryExpr, env: Env) -> Value:
        op = expr.op
        if op == "&":
            return ViewV(self.lvalue(expr.expr, env))
        value = read_value(self.eval_expr(expr.expr, env))
        if op == "!":
            return BoolV(not self.truth(value))
        if op == "-":
            if isinstance(value, IntV):
                return IntV(self.check_int_range(-value.value, value.ty), value.ty)
            if isinstance(value, FloatV):
                return FloatV(-value.value, value.ty)
        if op == "try":
            if isinstance(value, EnumV) and value.type_name == "Result":
                if value.variant == "Err":
                    raise TrySignal(read_value(value.positional[0].value))
                return read_value(value.positional[0].value)
            raise CeruRuntimeError("R0007", "try on a non-Result", expr.span)
        if op == "await":
            if isinstance(value, FutureV):
                return value.result
            return value
        raise CeruRuntimeError("R0007", f"unary `{op}` is not implemented", expr.span)

    def eval_binary(self, expr: ast.BinaryExpr, env: Env) -> Value:
        op = expr.op
        if op == "&&":
            left = self.truth(self.eval_expr(expr.left, env))
            return BoolV(left and self.truth(self.eval_expr(expr.right, env)))
        if op == "||":
            left = self.truth(self.eval_expr(expr.left, env))
            return BoolV(left or self.truth(self.eval_expr(expr.right, env)))
        if op == "??":
            left = read_value(self.eval_expr(expr.left, env))
            if isinstance(left, EnumV) and left.type_name == "Option":
                if left.variant == "Some":
                    return read_value(left.positional[0].value)
                return self.eval_expr(expr.right, env)
            return left
        if op == "implies":
            left = self.truth(self.eval_expr(expr.left, env))
            return BoolV((not left) or self.truth(self.eval_expr(expr.right, env)))
        left = self.eval_expr(expr.left, env)
        right = self.eval_expr(expr.right, env)
        return self.binary(op, left, right, expr.span)

    def binary(self, op: str, left: Value, right: Value, span: Span | None = None) -> Value:
        left = read_value(left)
        right = read_value(right)
        if op in ("==", "!="):
            eq = values_equal(left, right)
            return BoolV(eq if op == "==" else not eq)
        if op in ("<", "<=", ">", ">="):
            a, b = self.order_values(left, right)
            return BoolV({"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op])
        if isinstance(left, IntV) and isinstance(right, IntV):
            ty = left.ty
            a, b = left.value, right.value
            if op == "+":
                return IntV(self.check_int_range(a + b, ty), ty)
            if op == "-":
                return IntV(self.check_int_range(a - b, ty), ty)
            if op == "*":
                return IntV(self.check_int_range(a * b, ty), ty)
            if op in ("/", "%"):
                if b == 0:
                    raise CeruRuntimeError("R0003", "division by zero", span)
                if ty in SIGNED and a == -(1 << (BITS[ty] - 1)) and b == -1:
                    raise CeruRuntimeError("R0003", "integer overflow", span)
                value = a // b if op == "/" else a % b
                return IntV(self.check_int_range(value, ty), ty)
            if op in ("&", "|", "^"):
                value = {"&": a & b, "|": a | b, "^": a ^ b}[op]
                return IntV(self.check_int_range(value, ty), ty)
            if op in ("<<", ">>"):
                if b < 0 or b >= BITS[ty]:
                    raise CeruRuntimeError("R0003", "invalid shift count", span)
                value = a << b if op == "<<" else a >> b
                return IntV(self.check_int_range(value, ty), ty)
        if isinstance(left, FloatV) and isinstance(right, FloatV):
            a, b = left.value, right.value
            ty = left.ty
            if op == "+":
                return FloatV(a + b, ty)
            if op == "-":
                return FloatV(a - b, ty)
            if op == "*":
                return FloatV(a * b, ty)
            if op == "/":
                return FloatV(a / b, ty)
            if op == "%":
                return FloatV(a % b, ty)
        if isinstance(left, TextV) and isinstance(right, TextV) and op in ("<", "<=", ">", ">="):
            return BoolV({"<": left.value < right.value, "<=": left.value <= right.value, ">": left.value > right.value, ">=": left.value >= right.value}[op])
        raise CeruRuntimeError("R0003", f"operator `{op}` is not defined for these values", span)

    def order_values(self, left: Value, right: Value):
        if isinstance(left, IntV) and isinstance(right, IntV):
            return left.value, right.value
        if isinstance(left, FloatV) and isinstance(right, FloatV):
            return left.value, right.value
        if isinstance(left, CharV) and isinstance(right, CharV):
            return left.value, right.value
        if isinstance(left, TextV) and isinstance(right, TextV):
            return left.value, right.value
        if isinstance(left, BoolV) and isinstance(right, BoolV):
            return int(left.value), int(right.value)
        raise CeruRuntimeError("R0003", "values are not ordered")

    def eval_match(self, expr: ast.MatchExpr, env: Env) -> Value:
        scrutinee = self.eval_expr(expr.scrutinee, env)
        for arm in expr.arms:
            arm_env = Env(env)
            if self.match_pattern(arm.pattern, scrutinee, arm_env):
                if arm.guard is not None and not self.truth(self.eval_expr(arm.guard, arm_env)):
                    continue
                return self.eval_expr(arm.body, arm_env)
        raise CeruRuntimeError("R0007", "non-exhaustive match reached at runtime", expr.span)

    def match_pattern(self, pat: ast.Pattern, value: Value, env: Env) -> bool:
        value = read_value(value)
        if isinstance(pat, ast.WildcardPattern):
            return True
        if isinstance(pat, ast.BindingPattern):
            env.define(pat.name, Cell(type_of_value(value), value))
            return True
        if isinstance(pat, ast.LiteralPattern):
            expected = self.eval_expr(pat.value, env)
            return values_equal(value, expected)
        if isinstance(pat, ast.RangePattern):
            start = read_value(self.eval_expr(pat.start, env))
            end = read_value(self.eval_expr(pat.end, env))
            if isinstance(value, IntV) and isinstance(start, IntV) and isinstance(end, IntV):
                return start.value <= value.value <= end.value if pat.inclusive else start.value <= value.value < end.value
            if isinstance(value, CharV) and isinstance(start, CharV) and isinstance(end, CharV):
                return start.value <= value.value <= end.value if pat.inclusive else start.value <= value.value < end.value
            return False
        if isinstance(pat, ast.TuplePattern):
            if not isinstance(value, TupleV) or len(value.items) != len(pat.elems):
                return False
            return all(self.match_pattern(p, c.value, env) for p, c in zip(pat.elems, value.items))
        if isinstance(pat, ast.PathPattern):
            return self.match_path_pattern(pat, value, env)
        return False

    def match_path_pattern(self, pat: ast.PathPattern, value: Value, env: Env) -> bool:
        name = pat.path[-1]
        # Type pattern for unknown.
        if len(pat.path) == 1 and pat.positional is not None and len(pat.positional) == 1:
            if isinstance(value, UnknownV):
                tag = type_tag(value)
                if tag == name or (name == "List" and tag == "List") or (name == "Map" and tag == "Map"):
                    payload = self.unknown_payload(value, name)
                    return self.match_pattern(pat.positional[0], payload, env)
                return False
        if isinstance(value, EnumV):
            if value.variant != name:
                return False
            if pat.fields is not None and value.fields is not None:
                for fp in pat.fields:
                    if fp.name not in value.fields:
                        return False
                    target = value.fields[fp.name].value
                    if fp.pattern is None:
                        env.define(fp.name, Cell(type_of_value(target), target))
                    elif not self.match_pattern(fp.pattern, target, env):
                        return False
                return True
            if pat.positional is not None and value.positional is not None:
                if len(pat.positional) != len(value.positional):
                    return False
                return all(self.match_pattern(p, c.value, env) for p, c in zip(pat.positional, value.positional))
            return True
        # Plain binding or unit variant.
        if len(pat.path) == 1 and pat.fields is None and pat.positional is None:
            env.define(pat.path[0], Cell(type_of_value(value), value))
            return True
        return False

    def unknown_payload(self, value: UnknownV, name: str) -> Value:
        payload = value.payload
        if name == "Int":
            if isinstance(payload, IntV):
                return IntV(payload.value, "i64")
            return IntV(0, "i64")
        if name == "Float":
            return payload if isinstance(payload, FloatV) else FloatV(0.0, "f64")
        if name == "Bool":
            return payload if isinstance(payload, BoolV) else BoolV(False)
        if name == "Text":
            return payload if isinstance(payload, TextV) else TextV("")
        if name == "Bytes":
            return payload if isinstance(payload, BytesV) else BytesV(bytearray())
        if name == "Null":
            return UNIT_V
        return payload if payload is not None else UNIT_V

    # -- helpers ------------------------------------------------------
    def truth(self, value: Value) -> bool:
        value = read_value(value)
        if isinstance(value, BoolV):
            return value.value
        raise CeruRuntimeError("R0007", f"condition is not a bool: {render(value)}")

    def eval_const(self, info: ConstInfo) -> Value:
        if info.qualified in self.const_cache:
            return self.const_cache[info.qualified]
        value = self.eval_expr(info.value, Env())
        self.const_cache[info.qualified] = value
        return value

    def _ast_type(self, node: ast.TypeNode | None) -> Type:
        if node is None:
            return UNKNOWN
        from .check import Checker

        if not hasattr(self, "_type_resolver"):
            from .diag import DiagnosticSink

            self._type_resolver = Checker(self.program, DiagnosticSink(max_errors=None))
        resolver = self._type_resolver
        resolver.module = next(iter(self.program.modules.values()), None)
        return resolver.resolve_type(node, resolver.module, {}) if resolver.module is not None else UNKNOWN

    def _ast_type_expr(self, expr: ast.Expr) -> Type:
        return getattr(expr, "ty", UNKNOWN)

    def concrete_key(self, value: Value) -> str:
        value = read_value(value)
        if isinstance(value, StructV):
            return value.td.name
        if isinstance(value, EnumV):
            if value.td is not None:
                return value.td.name
            return value.type_name
        if isinstance(value, CapV):
            return value.kind
        if isinstance(value, IntV):
            return value.ty
        if isinstance(value, FloatV):
            return value.ty
        return display_type(type_of_value(value))

    def io_error(self, message: str) -> Value:
        td = self.program.types.get("IoError")
        if td is None:
            td = TypeDef("IoError", "IoError", "struct", "")
        return StructV(td, {"message": Cell(TEXT, TextV(message))})

    def check_int_range(self, value: int, ty: str) -> int:
        if ty not in BITS:
            return value
        bits = BITS[ty]
        if ty in SIGNED:
            lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
        else:
            lo, hi = 0, (1 << bits) - 1
        if not lo <= value <= hi:
            raise CeruRuntimeError("R0003", f"integer overflow for `{ty}`")
        return value

    def wrap_int(self, value: int, ty: str) -> int:
        if ty not in BITS:
            return value
        bits = BITS[ty]
        mask = (1 << bits) - 1
        value &= mask
        if ty in SIGNED and value >= (1 << (bits - 1)):
            value -= 1 << bits
        return value

    def saturate_int(self, value: int, ty: str) -> int:
        bits = BITS.get(ty, 32)
        if ty in SIGNED:
            return max(-(1 << (bits - 1)), min((1 << (bits - 1)) - 1, value))
        return max(0, min((1 << bits) - 1, value))

    def numeric_cast(self, value: Value, target: Type, checked: bool) -> Value | None:
        target_name = target.name if target.kind == "prim" else None
        if isinstance(value, IntV) and target_name:
            if target_name in INTEGER_TYPES:
                if checked:
                    bits = BITS[target_name]
                    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if target_name in SIGNED else (0, (1 << bits) - 1)
                    if not lo <= value.value <= hi:
                        return None
                    return IntV(value.value, target_name)
                return IntV(self.wrap_int(value.value, target_name), target_name)
            if target_name in ("f32", "f64"):
                return FloatV(float(value.value), target_name)
        if isinstance(value, FloatV) and target_name:
            if target_name in ("f32", "f64"):
                return FloatV(float(value.value), target_name)
            if target_name in INTEGER_TYPES:
                v = int(value.value)
                if checked:
                    bits = BITS[target_name]
                    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if target_name in SIGNED else (0, (1 << bits) - 1)
                    if not lo <= v <= hi:
                        return None
                    return IntV(v, target_name)
                return IntV(self.wrap_int(v, target_name), target_name)
        return value

    # -- tests --------------------------------------------------------
    def run_tests(self, seed: int = 0, name_filter: str | None = None) -> list[dict]:
        results: list[dict] = []
        for test in self.program.tests:
            if name_filter and name_filter not in test.name:
                continue
            if test.kind == "test":
                results.append(self.run_test(test))
            else:
                results.append(self.run_property(test, seed))
        return results

    def run_test(self, test) -> dict:
        env = Env()
        self.result_stack = []
        self.old_stack = []
        try:
            try:
                self.eval_block(test.body, env)
            except ReturnSignal:
                pass
            return {"name": test.name, "status": "passed", "duration_ms": 0.0}
        except CeruRuntimeError as exc:
            return {
                "name": test.name,
                "status": "failed",
                "duration_ms": 0.0,
                "message": f"{exc.code}: {exc.message}",
            }
        except Exception as exc:  # defensive: an interpreter bug should not crash the runner
            return {
                "name": test.name,
                "status": "failed",
                "duration_ms": 0.0,
                "message": f"R0007: {exc}",
            }

    def run_property(self, test, seed: int) -> dict:
        import hashlib

        prop_seed = int(hashlib.sha256(f"{seed}:{test.name}".encode()).hexdigest()[:16], 16)
        rng = random.Random(prop_seed)
        failures = 0
        last_values: list[Value] | None = None
        for i in range(80):
            values = [self.generate(p.ty, rng, 0) for p in test.params]
            ok, skipped, message = self._run_property_case(test, values)
            if skipped:
                continue
            if not ok:
                failures += 1
                last_values = values
                break
        if failures == 0:
            return {"name": test.name, "status": "passed", "duration_ms": 0.0, "seed": prop_seed}
        minimized: str | None = None
        if last_values is not None:
            minimized = ", ".join(f"{p.name} = {render(v)}" for p, v in zip(test.params, last_values))
            # Shrink primitive integers.
            for idx, (p, value) in enumerate(zip(test.params, last_values)):
                candidates = self.shrink(value)
                for cand in candidates:
                    trial = list(last_values)
                    trial[idx] = cand
                    ok, skipped, _ = self._run_property_case(test, trial)
                    if not skipped and not ok:
                        last_values = trial
                        minimized = ", ".join(f"{q.name} = {render(v)}" for q, v in zip(test.params, trial))
                        break
        return {
            "name": test.name,
            "status": "failed",
            "duration_ms": 0.0,
            "seed": prop_seed,
            "message": message if last_values is not None else "property failed",
            "minimized": minimized,
        }

    def _run_property_case(self, test, values: list[Value]) -> tuple[bool, bool, str]:
        env = Env()
        for p, value in zip(test.params, values):
            env.define(p.name, Cell(p.ty, value))
        try:
            self.eval_block(test.body, env)
            return True, False, ""
        except AssumeFailed:
            return True, True, ""
        except CeruRuntimeError as exc:
            return False, False, f"{exc.code}: {exc.message}"
        except Exception as exc:
            return False, False, f"R0007: {exc}"

    def shrink(self, value: Value) -> list[Value]:
        value = read_value(value)
        if isinstance(value, IntV) and value.ty in INTEGER_TYPES:
            out = []
            for candidate in (0, 1, value.value // 2, value.value - 1):
                if candidate != value.value:
                    try:
                        out.append(IntV(self.check_int_range(candidate, value.ty), value.ty))
                    except CeruRuntimeError:
                        pass
            return out
        if isinstance(value, ListV):
            return [ListV(value.cells[: max(0, len(value.cells) // 2)])] if value.cells else []
        return []

    def generate(self, ty: Type, rng: random.Random, depth: int = 0) -> Value:
        if depth > 4:
            return IntV(0, "i32")
        if ty.kind == "prim":
            name = ty.name
            if name == "bool":
                return BoolV(rng.choice([True, False]))
            if name == "char":
                return CharV(chr(rng.randrange(32, 127)))
            if name in ("f32", "f64"):
                return FloatV(rng.uniform(-100.0, 100.0), name)
            if name in SIGNED:
                bits = BITS[name]
                return IntV(rng.randrange(-(1 << (bits - 1)), 1 << (bits - 1)), name)
            if name in UNSIGNED:
                bits = BITS[name]
                return IntV(rng.randrange(0, 1 << bits), name)
            if name == "Text":
                length = rng.randrange(0, 8)
                return TextV("".join(chr(rng.randrange(97, 123)) for _ in range(length)))
            if name == "Bytes":
                return BytesV(bytearray(rng.randrange(0, 256) for _ in range(rng.randrange(0, 6))))
        if ty.kind == "unit":
            return UNIT_V
        if ty.kind == "never":
            return UNIT_V
        if ty.kind == "option":
            if rng.random() < 0.3:
                return make_none()
            return make_some(self.generate(ty.args[0], rng, depth + 1))
        if ty.kind == "result":
            if rng.random() < 0.7:
                return make_ok(self.generate(ty.args[0], rng, depth + 1))
            return make_err(self.generate(ty.args[1], rng, depth + 1))
        if ty.kind == "tuple":
            return TupleV([Cell(t, self.generate(t, rng, depth + 1)) for t in ty.args])
        if ty.kind in ("list", "slice", "array"):
            elem = ty.args[0]
            n = rng.randrange(0, 4) if ty.kind != "array" else (ty.size or 0)
            cells = [Cell(elem, self.generate(elem, rng, depth + 1)) for _ in range(n)]
            if ty.kind == "array":
                return ArrayV(cells, elem)
            return ListV(cells) if ty.kind == "list" else SliceV(cells, 0, len(cells))
        if ty.kind in ("struct", "enum"):
            td = self.program.types.get(ty.name)
            if td is not None:
                if ty.kind == "struct":
                    subst = {n: a for n, a in zip(td.type_params, ty.args)}
                    from .types import substitute

                    fields = {
                        name: Cell(info.ty, self.generate(substitute(info.ty, subst), rng, depth + 1))
                        for name, info in td.fields.items()
                    }
                    return StructV(td, fields)
                variants = list(td.variants.values())
                if variants:
                    var = rng.choice(variants)
                    if var.positional:
                        subst = {n: a for n, a in zip(td.type_params, ty.args)}
                        from .types import substitute

                        cells = [Cell(t, self.generate(substitute(t, subst), rng, depth + 1)) for t in var.positional]
                        return EnumV(td, td.short, var.name, None, cells)
                    fields = {}
                    if var.fields:
                        subst = {n: a for n, a in zip(td.type_params, ty.args)}
                        from .types import substitute

                        fields = {
                            name: Cell(info.ty, self.generate(substitute(info.ty, subst), rng, depth + 1))
                            for name, info in var.fields.items()
                        }
                    return EnumV(td, td.short, var.name, fields if var.fields is not None else None, None)
        return IntV(0, "i32")


def value_type(value: Value, ty_ast, interp: Interpreter) -> Type:
    if ty_ast is not None:
        return interp._ast_type(ty_ast)
    return type_of_value(value)


def type_tag(value: UnknownV) -> str:
    return value.tag


def make_none() -> EnumV:
    return EnumV(None, "Option", "None", None, None)


def make_some(value: Value) -> EnumV:
    value = read_value(value)
    return EnumV(None, "Option", "Some", None, [Cell(type_of_value(value), value)])


def make_ok(value: Value) -> EnumV:
    value = read_value(value)
    return EnumV(None, "Result", "Ok", None, [Cell(type_of_value(value), value)])


def make_err(value: Value) -> EnumV:
    value = read_value(value)
    return EnumV(None, "Result", "Err", None, [Cell(type_of_value(value), value)])


def decode_escapes(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        if i + 1 >= len(text):
            out.append("\\")
            break
        esc = text[i + 1]
        simple = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}
        if esc in simple:
            out.append(simple[esc])
            i += 2
            continue
        if esc == "u" and i + 2 < len(text) and text[i + 2] == "{":
            close = text.find("}", i + 3)
            if close != -1:
                try:
                    out.append(chr(int(text[i + 3 : close], 16)))
                    i = close + 1
                    continue
                except ValueError:
                    pass
        out.append(esc)
        i += 2
    return "".join(out)
