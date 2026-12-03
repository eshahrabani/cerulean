"""Canonical type representation for the Cerulean checker and interpreter."""

from __future__ import annotations

from dataclasses import dataclass

PRIMITIVES = {
    "bool",
    "char",
    "i8",
    "i16",
    "i32",
    "i64",
    "u8",
    "u16",
    "u32",
    "u64",
    "isize",
    "usize",
    "f32",
    "f64",
    "Text",
    "Bytes",
}
INTEGER_TYPES = {
    "i8",
    "i16",
    "i32",
    "i64",
    "u8",
    "u16",
    "u32",
    "u64",
    "isize",
    "usize",
}
FLOAT_TYPES = {"f32", "f64"}
SIGNED = {"i8", "i16", "i32", "i64", "isize"}
UNSIGNED = {"u8", "u16", "u32", "u64", "usize"}
BITS = {
    "i8": 8,
    "i16": 16,
    "i32": 32,
    "i64": 64,
    "u8": 8,
    "u16": 16,
    "u32": 32,
    "u64": 64,
    "isize": 64,
    "usize": 64,
    "f32": 32,
    "f64": 64,
}
CAPABILITY_NAMES = {
    "Fs",
    "Net",
    "Clock",
    "Rng",
    "Env",
    "Proc",
    "Spawn",
    "Args",
    "Stdin",
}
KNOWN_UNKNOWN_TAGS = {
    "Null",
    "Bool",
    "Int",
    "Float",
    "Text",
    "Bytes",
    "List",
    "Map",
}


@dataclass(frozen=True)
class Type:
    kind: str
    name: str = ""
    args: tuple["Type", ...] = ()
    size: int | None = None

    def __str__(self) -> str:
        return display_type(self)

    def is_copy_like(self) -> bool:
        if self.kind == "prim":
            return True
        if self.kind in ("unit", "never"):
            return True
        if self.kind == "tuple":
            return all(a.is_copy_like() for a in self.args)
        if self.kind == "array":
            return self.args[0].is_copy_like()
        if self.kind == "fn":
            return True
        if self.kind in ("option", "result"):
            return all(a.is_copy_like() for a in self.args if a.kind != "error")
        return False

    def is_numeric(self) -> bool:
        return self.kind == "prim" and (self.name in INTEGER_TYPES or self.name in FLOAT_TYPES)

    def is_integer(self) -> bool:
        return self.kind == "prim" and self.name in INTEGER_TYPES

    def is_float(self) -> bool:
        return self.kind == "prim" and self.name in FLOAT_TYPES


UNIT = Type("unit")
NEVER = Type("never")
UNKNOWN = Type("unknown")
ERROR_TYPE = Type("error")
BOOL = Type("prim", "bool")
CHAR = Type("prim", "char")
TEXT = Type("prim", "Text")
BYTES = Type("prim", "Bytes")
I32 = Type("prim", "i32")
I64 = Type("prim", "i64")
U64 = Type("prim", "u64")
USIZE = Type("prim", "usize")
F64 = Type("prim", "f64")
CAPS = Type("caps", "Caps")


def prim(name: str) -> Type:
    if name == "Never":
        return NEVER
    if name == "unknown":
        return UNKNOWN
    return Type("prim", name)


def tuple_type(items: list[Type] | tuple[Type, ...]) -> Type:
    if not items:
        return UNIT
    return Type("tuple", args=tuple(items))


def array_type(elem: Type, size: int | None) -> Type:
    return Type("array", args=(elem,), size=size)


def slice_type(elem: Type) -> Type:
    return Type("slice", args=(elem,))


def list_type(elem: Type) -> Type:
    return Type("list", args=(elem,))


def map_type(key: Type, value: Type) -> Type:
    return Type("map", args=(key, value))


def set_type(elem: Type) -> Type:
    return Type("set", args=(elem,))


def option_type(inner: Type) -> Type:
    return Type("option", args=(inner,))


def result_type(ok: Type, err: Type) -> Type:
    return Type("result", args=(ok, err))


def fn_type(params: list[Type] | tuple[Type, ...], ret: Type) -> Type:
    return Type("fn", args=tuple(params) + (ret,))


def ptr_type(inner: Type, mutable: bool = False) -> Type:
    return Type("ptr", name="mut" if mutable else "const", args=(inner,))


def view_type(inner: Type) -> Type:
    return Type("view", args=(inner,))


def struct_type(name: str, args: tuple[Type, ...] = ()) -> Type:
    return Type("struct", name=name, args=args)


def enum_type(name: str, args: tuple[Type, ...] = ()) -> Type:
    return Type("enum", name=name, args=args)


def interface_type(name: str, args: tuple[Type, ...] = ()) -> Type:
    return Type("interface", name=name, args=args)


def dyn_type(name: str) -> Type:
    return Type("dyn", name=name)


def type_param(name: str) -> Type:
    return Type("typeparam", name=name)


def future_type(inner: Type) -> Type:
    return Type("future", args=(inner,))


def task_type(inner: Type) -> Type:
    return Type("task", args=(inner,))


def deref_view(ty: Type) -> Type:
    return ty.args[0] if ty.kind == "view" and ty.args else ty


def display_type(ty: Type) -> str:
    kind = ty.kind
    if kind == "prim":
        return ty.name
    if kind == "unit":
        return "()"
    if kind == "never":
        return "Never"
    if kind == "unknown":
        return "unknown"
    if kind == "error":
        return "<error>"
    if kind == "tuple":
        if not ty.args:
            return "()"
        if len(ty.args) == 1:
            return f"({display_type(ty.args[0])},)"
        return "(" + ", ".join(display_type(a) for a in ty.args) + ")"
    if kind == "array":
        elem = display_type(ty.args[0])
        return f"[{elem}]" if ty.size is None else f"[{elem}; {ty.size}]"
    if kind == "slice":
        return f"[{display_type(ty.args[0])}]"
    if kind == "list":
        return f"List[{display_type(ty.args[0])}]"
    if kind == "map":
        return f"Map[{display_type(ty.args[0])}, {display_type(ty.args[1])}]"
    if kind == "set":
        return f"Set[{display_type(ty.args[0])}]"
    if kind == "option":
        inner = display_type(ty.args[0])
        if ty.args[0].kind in ("fn", "tuple"):
            inner = f"({inner})"
        return inner + "?"
    if kind == "result":
        return f"Result[{display_type(ty.args[0])}, {display_type(ty.args[1])}]"
    if kind == "fn":
        params = ", ".join(display_type(a) for a in ty.args[:-1])
        return f"fn({params}) -> {display_type(ty.args[-1])}"
    if kind == "ptr":
        return f"*{ty.name} {display_type(ty.args[0])}"
    if kind == "view":
        return "&" + display_type(ty.args[0])
    if kind == "struct":
        name = short_name(ty.name)
        return name + _args(ty.args)
    if kind == "enum":
        name = short_name(ty.name)
        return name + _args(ty.args)
    if kind == "interface":
        return short_name(ty.name) + _args(ty.args)
    if kind == "dyn":
        return "dyn " + short_name(ty.name)
    if kind == "typeparam":
        return ty.name
    if kind == "caps":
        return "Caps"
    if kind == "future":
        return f"Future[{display_type(ty.args[0])}]"
    if kind == "task":
        return f"Task[{display_type(ty.args[0])}]"
    if kind == "module":
        return ty.name
    return f"<{kind}>"


def _args(args: tuple[Type, ...]) -> str:
    return "[" + ", ".join(display_type(a) for a in args) + "]" if args else ""


def short_name(qualified: str) -> str:
    return qualified.rsplit(".", 1)[-1] if "." in qualified else qualified


def substitute(ty: Type, subst: dict[str, Type]) -> Type:
    if ty.kind == "typeparam" and ty.name in subst:
        return subst[ty.name]
    if ty.args:
        return Type(
            ty.kind,
            ty.name,
            tuple(substitute(a, subst) for a in ty.args),
            ty.size,
        )
    return ty


def contains_type_param(ty: Type) -> bool:
    if ty.kind == "typeparam":
        return True
    return any(contains_type_param(a) for a in ty.args)


def unify(pattern: Type, actual: Type, subst: dict[str, Type]) -> bool:
    """Unify a declared (possibly generic) type with an actual type."""
    if pattern.kind == "typeparam":
        existing = subst.get(pattern.name)
        if existing is None:
            subst[pattern.name] = actual
            return True
        return existing == actual
    if pattern.kind == "error" or actual.kind == "error":
        return True
    if pattern.kind == "never":
        return True
    if pattern.kind != actual.kind:
        # array -> slice at a call/assignment boundary
        if pattern.kind == "slice" and actual.kind == "array":
            return unify(pattern.args[0], actual.args[0], subst)
        if pattern.kind == "view":
            return unify(pattern.args[0], actual, subst)
        if actual.kind == "view":
            return unify(pattern, actual.args[0], subst)
        return False
    if pattern.kind in ("struct", "enum", "interface", "dyn") and pattern.name != actual.name:
        return False
    if pattern.kind == "array" and pattern.size is not None and actual.size is not None:
        if pattern.size != actual.size:
            return False
    if len(pattern.args) != len(actual.args):
        return False
    return all(unify(p, a, subst) for p, a in zip(pattern.args, actual.args))


def lossless_cast(src: Type, dst: Type) -> bool:
    if src == dst:
        return True
    if src.kind != "prim" or dst.kind != "prim":
        return False
    s, d = src.name, dst.name
    if s in INTEGER_TYPES and d in INTEGER_TYPES:
        sb, db = BITS[s], BITS[d]
        if s in UNSIGNED and d in SIGNED:
            return db > sb
        if s in SIGNED and d in UNSIGNED:
            return False
        return db >= sb
    if s == "f32" and d == "f64":
        return True
    if s in INTEGER_TYPES and d in FLOAT_TYPES:
        bits = BITS[s]
        if d == "f32":
            return bits <= 16
        return bits <= 32
    return False


def numeric_cast_allowed(src: Type, dst: Type) -> bool:
    return src.is_numeric() and dst.is_numeric()


def fits_integer(value: int, name: str) -> bool:
    bits = BITS[name]
    if name in SIGNED:
        return -(1 << (bits - 1)) <= value < (1 << (bits - 1))
    return 0 <= value < (1 << bits)
