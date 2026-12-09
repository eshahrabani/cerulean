"""C, C++, and assembly foreign blocks for the reference interpreter.

Foreign code is compiled with the host toolchain into a shared object and
called through the C ABI. This is a trust boundary: callers must already be
inside an ``unsafe`` block checked by the front end.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .model import ForeignInfo, FnInfo
from .types import Type, display_type


class ForeignBuildError(Exception):
    pass


def _ctypes_type(ty: Type):
    if ty.kind == "prim":
        name = ty.name
        mapping = {
            "bool": ctypes.c_bool,
            "char": ctypes.c_char,
            "i8": ctypes.c_int8,
            "i16": ctypes.c_int16,
            "i32": ctypes.c_int32,
            "i64": ctypes.c_int64,
            "u8": ctypes.c_uint8,
            "u16": ctypes.c_uint16,
            "u32": ctypes.c_uint32,
            "u64": ctypes.c_uint64,
            "isize": ctypes.c_ssize_t,
            "usize": ctypes.c_size_t,
            "f32": ctypes.c_float,
            "f64": ctypes.c_double,
        }
        if name in mapping:
            return mapping[name]
        if name == "Text":
            return ctypes.c_char_p
        if name == "Bytes":
            return ctypes.POINTER(ctypes.c_uint8)
    if ty.kind == "ptr":
        return ctypes.c_void_p
    if ty.kind == "unit":
        return None
    return ctypes.c_void_p


def _unwrap(value):
    from .interp import (
        BoolV,
        BytesV,
        CharV,
        FloatV,
        IntV,
        TextV,
        UnitV,
        read_value,
    )

    value = read_value(value)
    if isinstance(value, UnitV):
        return None
    if isinstance(value, BoolV):
        return value.value
    if isinstance(value, IntV):
        return value.value
    if isinstance(value, FloatV):
        return value.value
    if isinstance(value, CharV):
        return value.value.encode("latin-1")
    if isinstance(value, TextV):
        return value.value.encode("utf-8")
    if isinstance(value, BytesV):
        return (ctypes.c_uint8 * len(value.value)).from_buffer(value.value)
    return value


def _wrap(value, ty: Type):
    from .interp import BoolV, BytesV, CharV, FloatV, IntV, TextV, UNIT_V

    if ty.kind == "unit" or value is None:
        return UNIT_V
    if ty.kind == "prim":
        name = ty.name
        if name == "bool":
            return BoolV(bool(value))
        if name == "char":
            return CharV(bytes(value).decode("latin-1"))
        if name in ("f32", "f64"):
            return FloatV(float(value), name)
        if name == "Text":
            return TextV(value.decode("utf-8") if isinstance(value, bytes) else str(value))
        if name == "Bytes":
            return BytesV(bytearray(value))
        return IntV(int(value), name)
    if ty.kind == "ptr":
        return IntV(int(value or 0), "usize")
    return IntV(int(value), "i64")


class ForeignRuntime:
    def __init__(self, module: ForeignInfo, libpath: str):
        self.module = module
        self.lib = ctypes.CDLL(libpath)
        self.functions = {}

    @classmethod
    def build(cls, module: ForeignInfo):
        abi = module.abi.lower()
        code = "\n".join(block.body for block in module.code).strip()
        if not code:
            return None
        tmp = tempfile.mkdtemp(prefix="ceru-foreign-")
        try:
            if abi == "c":
                src = os.path.join(tmp, "foreign.c")
                Path(src).write_text(code + "\n", encoding="utf-8")
                lib = os.path.join(tmp, "libforeign.so")
                cmd = ["gcc", "-shared", "-fPIC", "-O0", "-o", lib, src]
            elif abi == "c++":
                src = os.path.join(tmp, "foreign.cpp")
                Path(src).write_text(code + "\n", encoding="utf-8")
                lib = os.path.join(tmp, "libforeign.so")
                cmd = ["g++", "-shared", "-fPIC", "-O0", "-o", lib, src]
            elif abi == "asm":
                src = os.path.join(tmp, "foreign.S")
                Path(src).write_text(code + "\n", encoding="utf-8")
                lib = os.path.join(tmp, "libforeign.so")
                cmd = ["gcc", "-shared", "-fPIC", "-o", lib, src]
            elif abi == "rust":
                raise ForeignBuildError("the Rust foreign toolchain is not installed")
            else:
                raise ForeignBuildError(f"unsupported foreign ABI `{module.abi}`")
            for link in module.links:
                cmd.append(f"-l{link}")
            proc = subprocess.run(cmd, cwd=tmp, text=True, capture_output=True)
            if proc.returncode != 0:
                raise ForeignBuildError(
                    f"foreign compilation failed for `{module.name}`:\n{proc.stderr.strip()}"
                )
            runtime = cls(module, lib)
            runtime._bind()
            runtime._tmp = tmp
            return runtime
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    def _bind(self) -> None:
        for name, fn in self.module.functions.items():
            try:
                symbol = getattr(self.lib, name)
            except AttributeError:
                raise ForeignBuildError(
                    f"foreign module `{self.module.name}` does not define `{name}`"
                )
            argtypes = [_ctypes_type(p.ty) for p in fn.params]
            restype = _ctypes_type(fn.ret)
            symbol.argtypes = argtypes
            symbol.restype = restype
            self.functions[name] = (symbol, fn)

    def call(self, fn: FnInfo, args):
        name = fn.name
        if name not in self.functions:
            raise ForeignBuildError(f"foreign function `{name}` is not bound")
        symbol, info = self.functions[name]
        raw = [_unwrap(a) for a in args]
        try:
            result = symbol(*raw)
        except Exception as exc:
            raise ForeignBuildError(f"foreign call `{name}` failed: {exc}")
        return _wrap(result, info.ret)
