"""Prelude types, capability interfaces, and built-in methods."""

from __future__ import annotations

from dataclasses import dataclass, field

from .types import (
    BOOL,
    BYTES,
    CAPABILITY_NAMES,
    CAPS,
    CHAR,
    ERROR_TYPE,
    F64,
    I64,
    NEVER,
    TEXT,
    Type,
    UNIT,
    UNKNOWN,
    USIZE,
    array_type,
    dyn_type,
    enum_type,
    fn_type,
    future_type,
    interface_type,
    list_type,
    map_type,
    option_type,
    result_type,
    set_type,
    slice_type,
    struct_type,
    task_type,
    type_param,
    view_type,
)

ANY = Type("any")


@dataclass(frozen=True)
class BuiltinMethod:
    name: str
    receiver_mode: str = "shared"  # shared | inout | take
    params: tuple[Type, ...] = ()
    ret: Type = UNIT
    type_params: tuple[str, ...] = ()
    static: bool = False
    alloc: bool = False
    panic: bool = False
    capability: str | None = None


@dataclass(frozen=True)
class BuiltinFn:
    name: str
    params: tuple[Type, ...]
    ret: Type
    type_params: tuple[str, ...] = ()
    alloc: bool = False
    panic: bool = False
    capability: str | None = None
    min_args: int | None = None
    max_args: int | None = None


@dataclass
class BuiltinType:
    name: str
    kind: str  # struct | enum | interface | alias | builtin
    type_params: tuple[str, ...] = ()
    fields: dict[str, Type] = field(default_factory=dict)
    variants: dict[str, tuple[Type, ...]] = field(default_factory=dict)
    methods: dict[str, BuiltinMethod] = field(default_factory=dict)


IO_ERROR = struct_type("IoError")
PARSE_ERROR = struct_type("ParseError")
TASK_ERROR = enum_type("TaskError")
PROC_ERROR = struct_type("ProcError")
NET_ERROR = struct_type("NetError")
INSTANT = struct_type("Instant")
DURATION = struct_type("Duration")
OUTPUT = struct_type("Output")
FILE = struct_type("File")
CONN = struct_type("Conn")
LISTENER = struct_type("Listener")
SCOPE = struct_type("Scope")
OPEN_MODE = enum_type("OpenMode")
CSTR = struct_type("CStr")
CSTRING = struct_type("CString")
ERROR_INTERFACE = interface_type("Error")
FS = interface_type("Fs")
NET = interface_type("Net")
CLOCK = interface_type("Clock")
RNG = interface_type("Rng")
ENV = interface_type("Env")
PROC = interface_type("Proc")
SPAWN = interface_type("Spawn")
ARGS = interface_type("Args")
STDIN = interface_type("Stdin")
TASK_T = task_type(type_param("T"))
FUTURE_T = future_type(type_param("T"))

_PRIM_INTERFACES = {"Eq", "Ord", "Hash", "Copy", "Clone", "Debug", "Default"}
_AUTO_INTERFACES = {"Send", "Sync"}
_DERIVE_NAMES = {"Eq", "Ord", "Hash", "Clone", "Debug", "Default", "Copy"}
_ATTRS = {
    "cfg",
    "repr",
    "derive",
    "no_alloc",
    "no_panic",
    "pure",
    "unchecked",
    "inline",
    "cold",
    "deprecated",
    "must_use",
    "allow",
}


def _m(
    name: str,
    params: tuple[Type, ...] = (),
    ret: Type = UNIT,
    *,
    receiver_mode: str = "shared",
    type_params: tuple[str, ...] = (),
    static: bool = False,
    alloc: bool = False,
    panic: bool = False,
    capability: str | None = None,
) -> BuiltinMethod:
    return BuiltinMethod(
        name,
        receiver_mode,
        params,
        ret,
        type_params,
        static,
        alloc,
        panic,
        capability,
    )


# Option / Result -----------------------------------------------------
_OPTION_METHODS = {
    "is_some": _m("is_some", ret=BOOL),
    "is_none": _m("is_none", ret=BOOL),
    "unwrap": _m("unwrap", ret=type_param("T"), panic=True),
    "expect": _m("expect", (TEXT,), type_param("T"), panic=True),
    "unwrap_or": _m("unwrap_or", (type_param("T"),), type_param("T")),
    "map": _m(
        "map",
        (fn_type((type_param("T"),), type_param("U")),),
        option_type(type_param("U")),
        type_params=("T", "U"),
        alloc=True,
    ),
}
_RESULT_METHODS = {
    "is_ok": _m("is_ok", ret=BOOL),
    "is_err": _m("is_err", ret=BOOL),
    "unwrap": _m("unwrap", ret=type_param("T"), panic=True),
    "expect": _m("expect", (TEXT,), type_param("T"), panic=True),
    "unwrap_err": _m("unwrap_err", ret=type_param("E"), panic=True),
    "map": _m(
        "map",
        (fn_type((type_param("T"),), type_param("U")),),
        result_type(type_param("U"), type_param("E")),
        type_params=("T", "E", "U"),
        alloc=True,
    ),
    "map_err": _m(
        "map_err",
        (fn_type((type_param("E"),), type_param("F")),),
        result_type(type_param("T"), type_param("F")),
        type_params=("T", "E", "F"),
        alloc=True,
    ),
    "ok": _m("ok", ret=option_type(type_param("T"))),
    "err": _m("err", ret=option_type(type_param("E"))),
}

# Containers ----------------------------------------------------------
_LIST_METHODS = {
    "push": _m("push", (type_param("T"),), receiver_mode="inout", alloc=True),
    "pop": _m("pop", ret=option_type(type_param("T")), receiver_mode="inout"),
    "len": _m("len", ret=USIZE),
    "is_empty": _m("is_empty", ret=BOOL),
    "get": _m("get", (USIZE,), option_type(type_param("T"))),
    "set": _m("set", (USIZE, type_param("T")), receiver_mode="inout"),
    "insert": _m("insert", (USIZE, type_param("T")), receiver_mode="inout", alloc=True),
    "remove": _m("remove", (USIZE,), type_param("T"), receiver_mode="inout", panic=True),
    "clear": _m("clear", receiver_mode="inout"),
    "clone": _m("clone", ret=list_type(type_param("T")), alloc=True),
    "contains": _m("contains", (type_param("T"),), BOOL),
}
_MAP_METHODS = {
    "insert": _m(
        "insert",
        (type_param("K"), type_param("V")),
        option_type(type_param("V")),
        receiver_mode="inout",
        alloc=True,
    ),
    "get": _m("get", (type_param("K"),), option_type(type_param("V"))),
    "remove": _m("remove", (type_param("K"),), option_type(type_param("V")), receiver_mode="inout"),
    "contains_key": _m("contains_key", (type_param("K"),), BOOL),
    "len": _m("len", ret=USIZE),
    "keys": _m("keys", ret=list_type(type_param("K")), alloc=True),
    "values": _m("values", ret=list_type(type_param("V")), alloc=True),
    "clone": _m("clone", ret=map_type(type_param("K"), type_param("V")), alloc=True),
}
_SET_METHODS = {
    "insert": _m("insert", (type_param("T"),), BOOL, receiver_mode="inout", alloc=True),
    "remove": _m("remove", (type_param("T"),), BOOL, receiver_mode="inout"),
    "contains": _m("contains", (type_param("T"),), BOOL),
    "len": _m("len", ret=USIZE),
    "clone": _m("clone", ret=set_type(type_param("T")), alloc=True),
}
_SEQ_METHODS = {
    "len": _m("len", ret=USIZE),
    "is_empty": _m("is_empty", ret=BOOL),
    "get": _m("get", (USIZE,), option_type(type_param("T"))),
    "split_at": _m(
        "split_at",
        (USIZE,),
        Type("tuple", args=(slice_type(type_param("T")), slice_type(type_param("T")))),
        panic=True,
    ),
}
_TEXT_METHODS = {
    "byte_len": _m("byte_len", ret=USIZE),
    "len": _m("len", ret=USIZE),
    "is_empty": _m("is_empty", ret=BOOL),
    "clone": _m("clone", ret=TEXT, alloc=True),
    "contains": _m("contains", (TEXT,), BOOL),
    "starts_with": _m("starts_with", (TEXT,), BOOL),
    "ends_with": _m("ends_with", (TEXT,), BOOL),
    "to_upper": _m("to_upper", ret=TEXT, alloc=True),
    "to_lower": _m("to_lower", ret=TEXT, alloc=True),
    "bytes": _m("bytes", ret=BYTES, alloc=True),
    "as_bytes": _m("as_bytes", ret=BYTES, alloc=True),
    "chars": _m("chars", ret=list_type(TEXT), alloc=True),
    "split": _m("split", (TEXT,), list_type(TEXT), alloc=True),
}
_BYTES_METHODS = {
    "len": _m("len", ret=USIZE),
    "is_empty": _m("is_empty", ret=BOOL),
    "push": _m("push", (Type("prim", "u8"),), receiver_mode="inout", alloc=True),
    "get": _m("get", (USIZE,), option_type(Type("prim", "u8"))),
    "clone": _m("clone", ret=BYTES, alloc=True),
    "to_text": _m("to_text", ret=result_type(TEXT, IO_ERROR), alloc=True),
}

# Capability interfaces -------------------------------------------------
_FS_METHODS = {
    "read_text": _m("read_text", (TEXT,), result_type(TEXT, IO_ERROR), capability="Fs", alloc=True),
    "write_text": _m(
        "write_text", (TEXT, TEXT), result_type(UNIT, IO_ERROR), capability="Fs", alloc=True
    ),
    "open": _m("open", (TEXT, OPEN_MODE), result_type(FILE, IO_ERROR), capability="Fs", alloc=True),
    "scope": _m("scope", (TEXT,), result_type(FS, IO_ERROR), capability="Fs"),
}
_NET_METHODS = {
    "connect": _m("connect", (TEXT,), result_type(CONN, NET_ERROR), capability="Net"),
    "listen": _m("listen", (TEXT,), result_type(LISTENER, NET_ERROR), capability="Net"),
    "scope": _m("scope", (TEXT, Type("prim", "u16")), result_type(NET, NET_ERROR), capability="Net"),
}
_CONN_METHODS = {
    "write": _m("write", (BYTES,), result_type(Type("prim", "usize"), NET_ERROR)),
    "write_text": _m("write_text", (TEXT,), result_type(Type("prim", "usize"), NET_ERROR)),
    "read": _m("read", (Type("prim", "usize"),), result_type(BYTES, NET_ERROR), alloc=True),
    "read_text": _m("read_text", (), result_type(TEXT, NET_ERROR), alloc=True),
    "close": _m("close", (), UNIT),
}
_LISTENER_METHODS = {
    "accept": _m("accept", (), result_type(CONN, NET_ERROR)),
    "close": _m("close", (), UNIT),
}
_CLOCK_METHODS = {
    "now": _m("now", ret=INSTANT, capability="Clock"),
    "sleep": _m("sleep", (DURATION,), capability="Clock"),
}
_RNG_METHODS = {
    "next_u64": _m("next_u64", ret=Type("prim", "u64"), capability="Rng"),
    "fill": _m("fill", (slice_type(Type("prim", "u8")),), receiver_mode="inout", capability="Rng"),
}
_ENV_METHODS = {
    "get": _m("get", (TEXT,), option_type(TEXT), capability="Env"),
    "scope": _m("scope", (slice_type(TEXT),), ENV, capability="Env"),
}
_PROC_METHODS = {
    "run": _m(
        "run", (TEXT, slice_type(TEXT)), result_type(OUTPUT, PROC_ERROR), capability="Proc"
    ),
    "scope": _m("scope", (slice_type(TEXT),), PROC, capability="Proc"),
}
_ARGS_METHODS = {"values": _m("values", ret=slice_type(TEXT), capability="Args")}
_STDIN_METHODS = {
    "read_line": _m("read_line", ret=result_type(TEXT, IO_ERROR), capability="Stdin"),
    "read_all": _m("read_all", ret=result_type(BYTES, IO_ERROR), capability="Stdin"),
}
_SPAWN_METHODS = {
    "scope": _m(
        "scope",
        (fn_type((SCOPE,), type_param("T")),),
        type_param("T"),
        type_params=("T",),
        capability="Spawn",
    ),
    "task": _m(
        "task",
        (fn_type((), type_param("T")),),
        task_type(type_param("T")),
        type_params=("T",),
        receiver_mode="shared",
        capability="Spawn",
    ),
    "limited": _m("limited", (USIZE,), SPAWN, capability="Spawn"),
}

# Fake capabilities -----------------------------------------------------
_FAKE_FS_METHODS = {
    "new": _m("new", ret=struct_type("FakeFs"), static=True, alloc=True),
    **_FS_METHODS,
    "with_file": _m(
        "with_file",
        (TEXT, TEXT),
        struct_type("FakeFs"),
        static=True,
        alloc=True,
    ),
    "exists": _m("exists", (TEXT,), BOOL),
}
_FAKE_CLOCK_METHODS = {
    "new": _m("new", ret=struct_type("FakeClock"), static=True, alloc=True),
    **_CLOCK_METHODS,
    "advance": _m("advance", (DURATION,), receiver_mode="inout"),
}
_FAKE_RNG_METHODS = {
    "new": _m("new", ret=struct_type("FakeRng"), static=True, alloc=True),
    "_seeded": _m("_seeded", (Type("prim", "u64"),), struct_type("FakeRng"), static=True, alloc=True),
    **_RNG_METHODS,
}
_FAKE_NET_METHODS = {
    "new": _m("new", ret=struct_type("FakeNet"), static=True, alloc=True),
    **_NET_METHODS,
}
_FAKE_ENV_METHODS = {
    "new": _m("new", ret=struct_type("FakeEnv"), static=True, alloc=True),
    **_ENV_METHODS,
}
_FAKE_PROC_METHODS = {
    "new": _m("new", ret=struct_type("FakeProc"), static=True, alloc=True),
    **_PROC_METHODS,
}
_FAKE_ARGS_METHODS = {
    "new": _m("new", ret=struct_type("FakeArgs"), static=True, alloc=True),
    **_ARGS_METHODS,
}
_FAKE_STDIN_METHODS = {
    "new": _m("new", ret=struct_type("FakeStdin"), static=True, alloc=True),
    **_STDIN_METHODS,
}

STATIC_METHODS = {
    "List": {
        "new": _m("new", ret=list_type(type_param("T")), type_params=("T",), static=True, alloc=True),
        "with_capacity": _m("with_capacity", (USIZE,), list_type(type_param("T")), type_params=("T",), static=True, alloc=True),
        "filled": _m("filled", (USIZE, type_param("T")), list_type(type_param("T")), type_params=("T",), static=True, alloc=True),
    },
    "Map": {
        "new": _m("new", ret=map_type(type_param("K"), type_param("V")), type_params=("K", "V"), static=True, alloc=True),
        "with_capacity": _m("with_capacity", (USIZE,), map_type(type_param("K"), type_param("V")), type_params=("K", "V"), static=True, alloc=True),
    },
    "Set": {"new": _m("new", ret=set_type(type_param("T")), type_params=("T",), static=True, alloc=True)},
    "Bytes": {"new": _m("new", ret=BYTES, static=True, alloc=True), "from_utf8": _m("from_utf8", (TEXT,), BYTES, static=True, alloc=True)},
    "Text": {"from_utf8": _m("from_utf8", (BYTES,), result_type(TEXT, IO_ERROR), static=True, alloc=True), "from_bytes_range": _m("from_bytes_range", (BYTES, I64, I64), result_type(TEXT, IO_ERROR), static=True, alloc=True)},
    "FakeFs": _FAKE_FS_METHODS,
    "FakeClock": _FAKE_CLOCK_METHODS,
    "FakeRng": _FAKE_RNG_METHODS,
    "FakeNet": _FAKE_NET_METHODS,
    "FakeEnv": _FAKE_ENV_METHODS,
    "FakeProc": _FAKE_PROC_METHODS,
    "FakeArgs": _FAKE_ARGS_METHODS,
    "FakeStdin": _FAKE_STDIN_METHODS,
}


INTERFACE_METHODS = {
    "Fs": _FS_METHODS,
    "Net": _NET_METHODS,
    "Clock": _CLOCK_METHODS,
    "Rng": _RNG_METHODS,
    "Env": _ENV_METHODS,
    "Proc": _PROC_METHODS,
    "Spawn": _SPAWN_METHODS,
    "Args": _ARGS_METHODS,
    "Stdin": _STDIN_METHODS,
}

CAPS_FIELDS = {
    "fs": FS,
    "net": NET,
    "clock": CLOCK,
    "rng": RNG,
    "env": ENV,
    "proc": PROC,
    "spawn": SPAWN,
    "args": ARGS,
    "stdin": STDIN,
}


def builtin_types() -> dict[str, BuiltinType]:
    types: dict[str, BuiltinType] = {}

    def add(name: str, kind: str, **kw) -> None:
        types[name] = BuiltinType(name, kind, **kw)

    for name in ("bool", "char", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "isize", "usize", "f32", "f64", "Text", "Bytes", "Never", "unknown"):
        add(name, "builtin")
    add("Option", "builtin", type_params=("T",), variants={"None": (), "Some": (type_param("T"),)}, methods=_OPTION_METHODS)
    add("Result", "builtin", type_params=("T", "E"), variants={"Ok": (type_param("T"),), "Err": (type_param("E"),)}, methods=_RESULT_METHODS)
    add("List", "builtin", type_params=("T",), methods=_LIST_METHODS)
    add("Map", "builtin", type_params=("K", "V"), methods=_MAP_METHODS)
    add("Set", "builtin", type_params=("T",), methods=_SET_METHODS)
    add("Caps", "caps", fields=CAPS_FIELDS)
    add("Error", "interface")
    add("IoError", "struct", fields={"message": TEXT})
    add("ParseError", "struct", fields={"message": TEXT})
    add("TaskError", "enum", variants={"Panic": (TEXT,), "Cancelled": ()})
    add("ProcError", "struct", fields={"message": TEXT})
    add("NetError", "struct", fields={"message": TEXT})
    add("Instant", "struct", fields={"nanos": Type("prim", "u64")})
    add("Duration", "struct", fields={"nanos": Type("prim", "u64")})
    add("Output", "struct", fields={"status": Type("prim", "i32"), "stdout": TEXT, "stderr": TEXT})
    add("File", "struct", fields={})
    add("Conn", "struct", fields={}, methods=_CONN_METHODS)
    add("Listener", "struct", fields={}, methods=_LISTENER_METHODS)
    add("Scope", "struct", fields={})
    add("OpenMode", "enum", variants={"Read": (), "Write": (), "Append": (), "ReadWrite": ()})
    add("CStr", "struct", fields={})
    add("CString", "struct", fields={})
    add("Task", "builtin", type_params=("T",))
    add("Future", "builtin", type_params=("T",))
    add("Mutex", "builtin", type_params=("T",))
    add("RwLock", "builtin", type_params=("T",))
    add("Chan", "builtin", type_params=("T",))
    add("Arc", "builtin", type_params=("T",))
    add("Rc", "builtin", type_params=("T",))
    for iface in CAPABILITY_NAMES | _PRIM_INTERFACES | _AUTO_INTERFACES | {"Gen"}:
        add(iface, "interface", methods=INTERFACE_METHODS.get(iface, {}))
    for name in ("FakeFs", "FakeClock", "FakeRng", "FakeNet", "FakeEnv", "FakeProc", "FakeArgs", "FakeStdin"):
        add(name, "struct", methods=STATIC_METHODS[name])
    return types


BUILTIN_FUNCTIONS = {
    "print": BuiltinFn("print", (ANY,), UNIT, min_args=0, max_args=2),
    "eprint": BuiltinFn("eprint", (ANY,), UNIT, min_args=0, max_args=2),
    "assert": BuiltinFn("assert", (BOOL,), UNIT, min_args=1, max_args=2, panic=True),
    "panic": BuiltinFn("panic", (TEXT,), NEVER, panic=True),
    "assume": BuiltinFn("assume", (BOOL,), UNIT, min_args=1, max_args=1),
    "Some": BuiltinFn("Some", (type_param("T"),), option_type(type_param("T")), type_params=("T",)),
    "Ok": BuiltinFn("Ok", (type_param("T"),), result_type(type_param("T"), type_param("E")), type_params=("T", "E")),
    "Err": BuiltinFn("Err", (type_param("E"),), result_type(type_param("T"), type_param("E")), type_params=("T", "E")),
    "Bool": BuiltinFn("Bool", (BOOL,), UNKNOWN, min_args=1, max_args=1),
    "Int": BuiltinFn("Int", (I64,), UNKNOWN, min_args=1, max_args=1),
    "Float": BuiltinFn("Float", (F64,), UNKNOWN, min_args=1, max_args=1),
    "Text": BuiltinFn("Text", (TEXT,), UNKNOWN, min_args=1, max_args=1),
    "Bytes": BuiltinFn("Bytes", (BYTES,), UNKNOWN, min_args=1, max_args=1),
    "List": BuiltinFn("List", (list_type(UNKNOWN),), UNKNOWN, min_args=1, max_args=1),
    "Map": BuiltinFn("Map", (map_type(TEXT, UNKNOWN),), UNKNOWN, min_args=1, max_args=1),
    "Null": BuiltinFn("Null", (), UNKNOWN, min_args=0, max_args=0),
}

BUILTIN_CONSTANTS = {
    "None": Type("option", args=(NEVER,)),
}

ATTRS = _ATTRS
DERIVES = _DERIVE_NAMES
AUTO_INTERFACES = _AUTO_INTERFACES
PRIM_INTERFACES = _PRIM_INTERFACES

# Built-in implementations of interfaces, used by bounds and dyn coercion.
_FAKE_IMPLEMENTS = {
    "FakeFs": "Fs",
    "FakeClock": "Clock",
    "FakeRng": "Rng",
    "FakeNet": "Net",
    "FakeEnv": "Env",
    "FakeProc": "Proc",
    "FakeArgs": "Args",
    "FakeStdin": "Stdin",
}

_TASK_METHODS = {
    "join": _m("join", ret=result_type(type_param("T"), TASK_ERROR), panic=True),
    "cancel": _m("cancel", receiver_mode="inout"),
}
_FUTURE_METHODS = {
    "await": _m("await", ret=type_param("T")),
}
_SCOPE_METHODS = {
    "task": _m("task", (fn_type((), type_param("T")),), task_type(type_param("T")), type_params=("T",), alloc=True),
}

TYPE_METHODS = {
    "prim": {**_TEXT_METHODS, **_BYTES_METHODS},
    "task": _TASK_METHODS,
    "future": _FUTURE_METHODS,
    "scope": _SCOPE_METHODS,
    "option": _OPTION_METHODS,
    "result": _RESULT_METHODS,
    "list": _LIST_METHODS,
    "map": _MAP_METHODS,
    "set": _SET_METHODS,
    "slice": _SEQ_METHODS,
    "array": _SEQ_METHODS,
}


def builtin_implements(ty: Type, interface: str) -> bool:
    if ty.kind == "struct" and ty.name in _FAKE_IMPLEMENTS:
        return _FAKE_IMPLEMENTS[ty.name] == interface
    if ty.kind == "struct" and ty.name == "Scope":
        return interface == "Scope"
    if interface == "Error":
        return ty.kind in ("struct", "enum") or ty.name in {
            "Text",
            "IoError",
            "ParseError",
            "TaskError",
            "ProcError",
            "NetError",
        }
    if interface in _PRIM_INTERFACES:
        if ty.kind == "prim":
            return True
        if interface == "Default":
            return ty.kind in ("option", "result", "list", "map", "set", "tuple", "array", "unit")
        if interface == "Clone":
            return ty.kind in ("option", "result", "list", "map", "set", "tuple", "array", "struct", "enum")
        return ty.is_copy_like()
    if interface in _AUTO_INTERFACES:
        return ty.kind not in ("ptr",)
    return False


def bind_method(method: BuiltinMethod, ty: Type, expected: Type | None = None) -> tuple[Type, tuple[Type, ...]] | None:
    """Substitute receiver generic arguments into a method signature."""
    subst: dict[str, Type] = {}
    params = method.type_params
    recv_args: tuple[Type, ...]
    if ty.kind in ("list", "set", "slice", "array"):
        recv_args = (ty.args[0],)
    elif ty.kind == "map":
        recv_args = (ty.args[0], ty.args[1])
    elif ty.kind in ("option",):
        recv_args = (ty.args[0],)
    elif ty.kind == "result":
        recv_args = (ty.args[0], ty.args[1])
    else:
        recv_args = ()
    names = {"list": ("T",), "set": ("T",), "slice": ("T",), "array": ("T",), "map": ("K", "V"), "option": ("T",), "result": ("T", "E")}.get(ty.kind, ())
    for name, arg in zip(names, recv_args):
        subst[name] = arg
    from .types import substitute, unify

    if expected is not None:
        unify(method.ret, expected, subst)
    resolved_params = tuple(substitute(p, subst) for p in method.params)
    ret = substitute(method.ret, subst)
    if method.static and method.type_params:
        # Static constructors infer from the expected type when provided.
        if expected is not None and expected.kind == ty.kind and expected.args:
            for name, arg in zip(method.type_params, expected.args):
                subst.setdefault(name, arg)
            resolved_params = tuple(substitute(p, subst) for p in method.params)
            ret = substitute(method.ret, subst)
        if any(p.kind == "typeparam" and p.name not in subst for p in method.params + (method.ret,)):
            return None
    return ret, resolved_params
