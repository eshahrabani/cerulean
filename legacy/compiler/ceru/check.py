"""Name resolution, type checking, ownership checking, contracts, and capabilities."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from . import ast
from .builtins import (
    ANY,
    ATTRS,
    BUILTIN_CONSTANTS,
    BUILTIN_FUNCTIONS,
    CAPS_FIELDS,
    DERIVES,
    INTERFACE_METHODS,
    PRIM_INTERFACES,
    STATIC_METHODS,
    TYPE_METHODS,
    BuiltinFn,
    BuiltinMethod,
    BuiltinType,
    bind_method,
    builtin_implements,
    builtin_types,
)
from .diag import DiagnosticSink, Edit, Fix, Label, Related
from .model import (
    ConstInfo,
    ContractInfo,
    FieldInfo,
    FnInfo,
    ForeignInfo,
    ImplInfo,
    ModuleInfo,
    ParamInfo,
    ProgramInfo,
    TestInfo,
    TypeDef,
    VariantInfo,
    fn_qualified,
)
from .program import item_cfg_active
from .source import Span
from .types import (
    BITS,
    BOOL,
    BYTES,
    CAPABILITY_NAMES,
    CAPS,
    CHAR,
    ERROR_TYPE,
    F64,
    I32,
    I64,
    INTEGER_TYPES,
    NEVER,
    SIGNED,
    TEXT,
    Type,
    UNKNOWN,
    UNIT,
    UNSIGNED,
    USIZE,
    array_type,
    contains_type_param,
    display_type,
    dyn_type,
    enum_type,
    fits_integer,
    fn_type,
    interface_type,
    list_type,
    lossless_cast,
    map_type,
    numeric_cast_allowed,
    option_type,
    prim,
    ptr_type,
    result_type,
    set_type,
    short_name,
    slice_type,
    struct_type,
    substitute,
    task_type,
    tuple_type,
    type_param,
    unify,
    view_type,
)
from .builtins import IO_ERROR, TASK_ERROR, TASK_T, SCOPE, OUTPUT, PROC_ERROR, NET_ERROR, INSTANT, DURATION, FILE, CONN, LISTENER, OPEN_MODE


def is_active(item: ast.Node, program: ProgramInfo, sink: DiagnosticSink) -> bool:
    attrs = getattr(item, "attrs", [])
    if not attrs:
        return True
    return item_cfg_active(
        attrs, program.cfg, program.features, sink, item.span, strict=True
    )


def upper_camel(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Za-z0-9]*", name))


def lower_snake(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z_][a-z0-9_]*", name))


def screaming_snake(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Z0-9_]*", name))


@dataclass
class Local:
    name: str
    ty: Type
    mutable: bool
    span: Span
    kind: str = "local"  # local | param | self | pattern
    is_view: bool = False
    view_root: str | None = None
    view_end: int = 0
    is_param: bool = False
    underscore: bool = False
    deferred_init: bool = False


@dataclass
class Place:
    root: str
    ty: Type
    mutable: bool
    projections: list[str] = field(default_factory=list)
    span: Span | None = None
    local: Local | None = None


@dataclass
class Borrow:
    root: str
    mode: str  # shared | exclusive
    start: int
    end: int
    span: Span
    local: str | None = None


@dataclass
class PathResolution:
    kind: str  # local | const | static | function | builtin_fn | builtin_const | type | variant | foreign | module | error
    ty: Type
    obj: object | None = None
    local: Local | None = None
    module: str | None = None
    receiver: ast.Expr | None = None
    variant_owner: Type | None = None
    remaining: list[str] = field(default_factory=list)


class Checker:
    def __init__(self, program: ProgramInfo, sink: DiagnosticSink):
        self.program = program
        self.sink = sink
        self._builtin_types = builtin_types()
        self.module: ModuleInfo | None = None
        self.fn: FnInfo | None = None
        self.ret_type: Type = UNIT
        self.self_ty: Type | None = None
        self.in_method = False
        self.in_async = False
        self.unsafe_depth = 0
        self.unsafe_reason = ""
        self.in_property = False
        self.contract_kind: str | None = None
        self.in_contract = False
        self.loop_depth = 0
        self.loop_breaks: list[bool] = []
        self.async_depth = 0
        self.allow_codes: set[str] = set()
        self.scopes: list[dict[str, Local]] = []
        self.state: dict[str, list[bool]] = {}  # name -> [initialized, moved]
        self.borrows: list[Borrow] = []
        self.moved_paths: set[tuple[str, tuple[str, ...]]] = set()
        self.used: set[str] = set()
        self.locals_declared: list[Local] = []
        self.last_use: dict[str, int] = {}
        self.current_contract_calls: list[tuple[FnInfo, Span]] = []
        self.function_direct_alloc: dict[str, bool] = {}
        self.function_direct_panic: dict[str, bool] = {}
        self.function_direct_io: dict[str, bool] = {}
        self.function_direct_unsafe: dict[str, bool] = {}
        self.function_direct_caps: dict[str, set[str]] = {}
        self.function_call_sites: dict[str, list[tuple[str, Span]]] = {}
        self.function_contract_calls: dict[str, list[tuple[str, Span]]] = {}
        self.impl_map: dict[tuple[str, str], ImplInfo] = program.impl_map
        self._registered_types: set[str] = set()
        self._checked_fn: set[str] = set()
        self._suppress: int = 0
        self._phase = "types"
        self.type_param_env: dict[str, Type] = {}

    # -- utilities ----------------------------------------------------
    def error(self, code: str, message: str, span: Span, **kw) -> None:
        if self._suppress:
            return
        self.sink.error(code, message, span, **kw)

    def warning(self, code: str, message: str, span: Span, **kw) -> None:
        if self._suppress:
            return
        if code in self.allow_codes:
            return
        self.sink.warning(code, message, span, **kw)

    def qualified(self, name: str) -> str:
        mod = self.module.name if self.module else ""
        return fn_qualified(mod, name)

    def type_by_name(self, name: str, module: str | None = None) -> TypeDef | None:
        if module:
            return self.program.types.get(f"{module}.{name}")
        return self.program.types.get(name)

    def prelude_names(self) -> set[str]:
        names = set(self._builtin_types)
        names.update(BUILTIN_FUNCTIONS)
        names.update(BUILTIN_CONSTANTS)
        names.update({"self", "result", "old", "implies"})
        return names

    # -- pass driver --------------------------------------------------
    def check(self) -> ProgramInfo:
        self._install_builtins()
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.module = mod
            self._register_module_types(mod)
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.module = mod
            self._resolve_module_types(mod)
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.module = mod
            self._register_module_values(mod)
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.module = mod
            self._register_impls(mod)
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.module = mod
            self._check_module(mod)
        self._analyze_attributes()
        self._analyze_capabilities()
        return self.program

    # -- builtins -----------------------------------------------------
    def _install_builtins(self) -> None:
        for name, bt in self._builtin_types.items():
            kind = "builtin"
            if bt.kind == "interface":
                kind = "interface"
            elif bt.kind == "struct":
                kind = "struct"
            elif bt.kind == "enum":
                kind = "enum"
            elif bt.kind == "caps":
                kind = "caps"
            fields = {
                fname: FieldInfo(fname, fty, True, Span("", 0, 0))
                for fname, fty in bt.fields.items()
            }
            variants = {
                vname: VariantInfo(vname, None, tuple(types), Span("", 0, 0))
                for vname, types in bt.variants.items()
            }
            copy = name in {
                "Instant",
                "Duration",
            } or name in {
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
            }
            td = TypeDef(
                name,
                name,
                kind,
                "",
                list(bt.type_params),
                fields,
                variants,
                {},
                None,
                copy,
                False,
                [],
                bt,
                True,
                True,
                Span("", 0, 0),
            )
            if name == "Drop":
                td.drop = True
            if bt.methods:
                td.methods.update(bt.methods)
            self.program.types[name] = td
        # Prelude values are visible through module symbol lookup fallbacks.
        for fname, bf in BUILTIN_FUNCTIONS.items():
            self.program.functions.setdefault(
                fname,
                FnInfo(
                    fname,
                    fname,
                    "",
                    [ParamInfo(f"arg{i}", None, p, Span("", 0, 0)) for i, p in enumerate(bf.params)],
                    bf.ret,
                    list(bf.type_params),
                    {},
                    [],
                    True,
                    False,
                    None,
                    [],
                    None,
                    Span("", 0, 0),
                ),
            )
        for cname, cty in BUILTIN_CONSTANTS.items():
            self.program.consts.setdefault(
                cname,
                ConstInfo(cname, cname, "", cty, ast.UnitLit(Span("", 0, 0)), True, Span("", 0, 0)),
            )

    def _check_name(self, name: str, kind: str, span: Span) -> None:
        if kind == "type":
            ok = upper_camel(name)
            expected = "UpperCamelCase"
        elif kind == "const":
            ok = screaming_snake(name)
            expected = "SCREAMING_SNAKE_CASE"
        else:
            ok = lower_snake(name)
            expected = "lower_snake_case"
        if not ok:
            self.error(
                "E0113",
                f"{kind} `{name}` does not follow {expected}",
                span,
                expected={"case": expected},
                found={"name": name},
            )

    # -- registration -------------------------------------------------
    def _register_module_types(self, mod: ModuleInfo) -> None:
        for item in mod.ast.items:
            if not is_active(item, self.program, self.sink):
                continue
            if isinstance(item, (ast.StructDecl, ast.EnumDecl, ast.InterfaceDecl, ast.TypeAlias)):
                name = item.name
                if name in mod.symbols:
                    self.error(
                        "E0108",
                        f"duplicate definition of `{name}`",
                        item.span,
                        labels=[Label(mod.symbols[name].span, "first defined here")] if hasattr(mod.symbols[name], "span") and mod.symbols[name].span else [],
                    )
                    continue
                if name in self.prelude_names() and name not in ("Text", "Bytes"):
                    self.error(
                        "E0105",
                        f"`{name}` is reserved by the prelude and cannot be redefined",
                        item.span,
                    )
                    continue
                self._check_name(name, "type", item.span)
                qualified = f"{mod.name}.{name}"
                kind = {
                    ast.StructDecl: "struct",
                    ast.EnumDecl: "enum",
                    ast.InterfaceDecl: "interface",
                    ast.TypeAlias: "alias",
                }[type(item)]
                td = TypeDef(
                    qualified,
                    name,
                    kind,
                    mod.name,
                    [p.name for p in getattr(item, "type_params", [])],
                    {},
                    {},
                    {},
                    getattr(item, "invariant", None),
                    False,
                    False,
                    getattr(item, "attrs", []),
                    item,
                    getattr(item, "pub", False),
                    False,
                    item.span,
                )
                self.program.types[qualified] = td
                mod.symbols[name] = td
            elif isinstance(item, ast.ForeignDecl):
                self._check_name(item.name, "module", item.span)
                if item.name in mod.symbols:
                    self.error("E0108", f"duplicate definition of `{item.name}`", item.span)
                    continue
                fi = ForeignInfo(item.name, mod.name, item.abi, decl=item, pub=item.pub)
                mod.symbols[item.name] = fi
                self.program.foreigns[f"{mod.name}.{item.name}"] = fi

    def _resolve_module_types(self, mod: ModuleInfo) -> None:
        for item in mod.ast.items:
            if not is_active(item, self.program, self.sink):
                continue
            if isinstance(item, ast.StructDecl):
                td = mod.symbols.get(item.name)
                if not isinstance(td, TypeDef) or td.builtin:
                    continue
                params = {p.name: type_param(p.name) for p in item.type_params}
                bounds: dict[str, list[str]] = {}
                for p in item.type_params:
                    if p.bounds:
                        bounds[p.name] = [self._bound_name(b, mod) for b in p.bounds]
                seen: set[str] = set()
                for f in item.fields:
                    if f.name in seen:
                        self.error("E0108", f"duplicate field `{f.name}`", f.span)
                        continue
                    seen.add(f.name)
                    self._check_name(f.name, "field", f.span)
                    fty = self.resolve_type(f.ty, mod, params)
                    td.fields[f.name] = FieldInfo(f.name, fty, f.pub, f.span)
                self._validate_type_params(item.type_params, bounds, item.span)
                td.copy = self._derive_copy(item.attrs) and all(
                    f.ty.is_copy_like() for f in td.fields.values()
                )
                if td.name in self.program.types:
                    self.program.types[td.name].copy = td.copy
            elif isinstance(item, ast.EnumDecl):
                td = mod.symbols.get(item.name)
                if not isinstance(td, TypeDef) or td.builtin:
                    continue
                params = {p.name: type_param(p.name) for p in item.type_params}
                for v in item.variants:
                    if v.name in td.variants:
                        self.error("E0108", f"duplicate variant `{v.name}`", v.span)
                        continue
                    self._check_name(v.name, "type", v.span)
                    fields: dict[str, FieldInfo] = {}
                    if v.fields is not None:
                        for f in v.fields:
                            if f.name in fields:
                                self.error("E0108", f"duplicate field `{f.name}`", f.span)
                                continue
                            self._check_name(f.name, "field", f.span)
                            fields[f.name] = FieldInfo(
                                f.name, self.resolve_type(f.ty, mod, params), f.pub, f.span
                            )
                    positional = None
                    if v.positional is not None:
                        positional = tuple(
                            self.resolve_type(t, mod, params) for t in v.positional
                        )
                    td.variants[v.name] = VariantInfo(v.name, fields if v.fields is not None else None, positional, v.span)
                td.copy = self._derive_copy(item.attrs) and all(
                    (all(f.ty.is_copy_like() for f in v.fields.values()) if v.fields else True)
                    and (all(t.is_copy_like() for t in v.positional) if v.positional else True)
                    for v in td.variants.values()
                )
            elif isinstance(item, ast.InterfaceDecl):
                td = mod.symbols.get(item.name)
                if not isinstance(td, TypeDef) or td.builtin:
                    continue
                params = {p.name: type_param(p.name) for p in item.type_params}
                seen: set[str] = set()
                for sig in item.methods:
                    if sig.name in seen:
                        self.error("E0108", f"duplicate interface method `{sig.name}`", sig.span)
                        continue
                    seen.add(sig.name)
                    fn = self._make_fn_info(
                        sig, mod, td.name, owner=interface_type(td.name), pub=True, decl=None
                    )
                    if fn is not None:
                        td.methods[sig.name] = fn
                        if any(p.name == "self" and p.mode == "take" for p in fn.params):
                            td.object_safe = False
            elif isinstance(item, ast.TypeAlias):
                td = mod.symbols.get(item.name)
                if not isinstance(td, TypeDef):
                    continue
                resolved = self.resolve_type(item.ty, mod, {})
                if resolved.kind == "error":
                    continue
                if resolved.kind in ("struct", "enum", "interface") and resolved.name == td.name:
                    self.error("E0202", f"type alias `{item.name}` refers to itself", item.span)
                    td.alias_of = ERROR_TYPE
                else:
                    td.alias_of = resolved
                if td.name in self.program.types:
                    self.program.types[td.name].alias_of = td.alias_of

    def _register_module_values(self, mod: ModuleInfo) -> None:
        for item in mod.ast.items:
            if not is_active(item, self.program, self.sink):
                continue
            if isinstance(item, ast.FnDecl):
                self._check_name(item.name, "function", item.span)
                if item.name in mod.symbols:
                    self.error("E0108", f"duplicate definition of `{item.name}`", item.span)
                    continue
                fn = self._make_fn_info(item, mod, fn_qualified(mod.name, item.name), pub=item.pub, decl=item)
                if fn is not None:
                    mod.symbols[item.name] = fn
                    self.program.functions[fn.qualified] = fn
            elif isinstance(item, ast.ConstDecl):
                self._check_name(item.name, "const", item.span)
                if item.name in mod.symbols:
                    self.error("E0108", f"duplicate definition of `{item.name}`", item.span)
                    continue
                ty = self.resolve_type(item.ty, mod, {})
                info = ConstInfo(item.name, f"{mod.name}.{item.name}", mod.name, ty, item.value, item.pub, item.span)
                mod.symbols[item.name] = info
                self.program.consts[info.qualified] = info
            elif isinstance(item, ast.StaticDecl):
                self._check_name(item.name, "const", item.span)
                if item.name in mod.symbols:
                    self.error("E0108", f"duplicate definition of `{item.name}`", item.span)
                    continue
                if item.mutable:
                    self.error(
                        "E0601",
                        "`static mut` requires an unsafe block at every access",
                        item.span,
                    )
                ty = self.resolve_type(item.ty, mod, {})
                info = ConstInfo(
                    item.name, f"{mod.name}.{item.name}", mod.name, ty, item.value, item.pub, item.span, True
                )
                mod.symbols[item.name] = info
                self.program.statics[info.qualified] = info
            elif isinstance(item, ast.ForeignDecl):
                fi = mod.symbols.get(item.name)
                if not isinstance(fi, ForeignInfo):
                    continue
                for sub in item.items:
                    if isinstance(sub, ast.ForeignInclude):
                        fi.includes.append(sub.path)
                    elif isinstance(sub, ast.ForeignLink):
                        fi.links.append(sub.name)
                    elif isinstance(sub, ast.ForeignFn):
                        sig = sub.sig
                        fn = self._make_fn_info(
                            sig,
                            mod,
                            f"{mod.name}.{item.name}.{sig.name}",
                            pub=sub.pub,
                            decl=None,
                            owner=None,
                            foreign=True,
                            foreign_module=item.name,
                        )
                        if fn is not None:
                            fi.functions[sig.name] = fn
                            self.program.functions[fn.qualified] = fn
                    elif isinstance(sub, ast.CodeBlock):
                        fi.code.append(sub)
                if item.abi.lower() not in ("c", "c++", "rust", "asm", "intrinsic"):
                    self.error("E0609", f"unsupported foreign ABI `{item.abi}`", item.span)
                for cb in fi.code:
                    if cb.lang.lower() != item.abi.lower() and not (
                        item.abi.lower() == "c" and cb.lang == "C"
                    ):
                        if item.abi.lower() != cb.lang.lower():
                            self.error(
                                "E0609",
                                f"code block language `{cb.lang}` does not match foreign ABI `{item.abi}`",
                                cb.span,
                            )
            elif isinstance(item, ast.TestDecl):
                t = TestInfo(
                    item.name, "test", [], item.body, mod.name, item.attrs, item.span, item
                )
                self.program.tests.append(t)
            elif isinstance(item, ast.PropertyDecl):
                params = []
                for p in item.params:
                    params.append(
                        ParamInfo(
                            p.name,
                            p.mode,
                            self.resolve_type(p.ty, mod, {}),
                            p.span,
                            p.mode == "inout" or p.mode == "take",
                        )
                    )
                t = TestInfo(
                    item.name, "property", params, item.body, mod.name, item.attrs, item.span, item
                )
                self.program.tests.append(t)

    def _make_fn_info(
        self,
        sig,
        mod: ModuleInfo,
        qualified: str,
        *,
        pub: bool,
        decl: ast.FnDecl | None,
        owner: Type | None = None,
        foreign: bool = False,
        foreign_module: str | None = None,
        impl_target: Type | None = None,
    ) -> FnInfo | None:
        type_params = [p.name for p in getattr(sig, "type_params", [])]
        params_scope = {name: type_param(name) for name in type_params}
        bounds: dict[str, list[str]] = {}
        for p in getattr(sig, "type_params", []):
            for b in p.bounds:
                bname = self._bound_name(b, mod, params_scope)
                bounds.setdefault(p.name, []).append(bname)
        params: list[ParamInfo] = []
        owner = impl_target or owner
        self_ty = owner
        for p in sig.params:
            if p.name != "self":
                self._check_name(p.name, "parameter", p.span)
            if p.name == "self":
                if self_ty is None:
                    self.error("E0114", "`self` used outside a method", p.span)
                    pty = ERROR_TYPE
                else:
                    pty = self_ty
                params.append(
                    ParamInfo(
                        "self",
                        p.mode,
                        pty,
                        p.span,
                        p.mode in ("inout", "take"),
                    )
                )
            else:
                pty = self.resolve_type(p.ty, mod, params_scope)
                params.append(
                    ParamInfo(
                        p.name,
                        p.mode,
                        pty,
                        p.span,
                        p.mode in ("inout", "take"),
                    )
                )
        ret = self.resolve_type(sig.ret, mod, params_scope)
        contracts = [
            ContractInfo(c.kind, c.expr, c.span) for c in getattr(sig, "contracts", [])
        ]
        fn = FnInfo(
            getattr(sig, "name", qualified.rsplit(".", 1)[-1]),
            qualified,
            mod.name,
            params,
            ret,
            type_params,
            bounds,
            contracts,
            pub,
            owner is not None,
            owner,
            getattr(sig, "attrs", []),
            decl,
            sig.span,
            foreign,
            foreign_module,
            getattr(sig, "is_async", False),
            getattr(sig, "is_unsafe", False),
        )
        return fn

    def _register_impls(self, mod: ModuleInfo) -> None:
        for item in mod.ast.items:
            if not isinstance(item, ast.ImplDecl) or not is_active(item, self.program, self.sink):
                continue
            target = self.resolve_type(item.target, mod, {})
            interface = self.resolve_type(item.interface, mod, {}) if item.interface else None
            if target.kind == "error":
                continue
            if interface is not None and interface.kind != "interface":
                self.error("E0202", "`impl ... for ...` requires an interface before `for`", item.span)
                continue
            target_def = self._typedef_of(target)
            interface_def = self._typedef_of(interface) if interface else None
            if target_def is None:
                if not (target.kind in ("prim", "struct", "enum") or target.kind in ("option", "result", "list", "map", "set", "slice", "array")):
                    self.error("E0201", f"cannot implement methods for `{display_type(target)}`", item.span)
                    continue
            if interface is not None:
                if target_def is not None and target_def.module not in ("", mod.name) and (
                    interface_def is not None and interface_def.module not in ("", mod.name)
                ):
                    self.error(
                        "E0109",
                        "orphan implementation: either the type or interface must be defined in this module",
                        item.span,
                        expected={"module": mod.name},
                    )
                    continue
                key = (interface.name, self.type_key(target))
                if key in self.impl_map:
                    prev = self.impl_map[key]
                    self.error(
                        "E0110",
                        f"duplicate implementation of `{short_name(interface.name)}` for `{display_type(target)}`",
                        item.span,
                        related=[Related("E0110", "first implementation here", prev.span)],
                    )
                    continue
                impl = ImplInfo(interface, target, {}, mod.name, item.span)
                self.impl_map[key] = impl
                self.program.impls.append(impl)
                interface_methods = interface_def.methods if interface_def else {}
                for mdecl in item.methods:
                    fn = self._make_fn_info(
                        mdecl,
                        mod,
                        f"{mod.name}.{short_name(target.name)}.{mdecl.name}",
                        pub=mdecl.pub,
                        decl=mdecl,
                        impl_target=target,
                    )
                    if fn is None:
                        continue
                    fn.is_method = True
                    fn.owner = target
                    if mdecl.name in impl.methods:
                        self.error("E0108", f"duplicate method `{mdecl.name}`", mdecl.span)
                        continue
                    expected = interface_methods.get(mdecl.name)
                    if interface is not None:
                        if expected is None:
                            self.error(
                                "E0110",
                                f"interface `{short_name(interface.name)}` has no method `{mdecl.name}`",
                                mdecl.span,
                            )
                        else:
                            self._check_method_compat(fn, expected, mdecl.span)
                    impl.methods[mdecl.name] = fn
                    if target_def is not None:
                        if mdecl.name in target_def.methods:
                            self.error(
                                "E0110",
                                f"method `{mdecl.name}` is implemented more than once for `{display_type(target)}`",
                                mdecl.span,
                            )
                        else:
                            target_def.methods[mdecl.name] = fn
                    self.program.functions[fn.qualified] = fn
                if interface is not None and short_name(interface.name) == "Drop" and target_def is not None:
                    target_def.drop = True
                if interface is not None and interface_def is not None:
                    for name, sig in interface_methods.items():
                        if name not in impl.methods and not any(
                            p.name == "self" and p.mode == "take" for p in sig.params
                        ):
                            self.error(
                                "E0110",
                                f"missing implementation of `{name}` for `{short_name(interface.name)}`",
                                item.span,
                            )
            else:
                # Inherent implementation.
                if target_def is not None and target_def.module not in ("", mod.name):
                    self.error(
                        "E0109",
                        "orphan implementation: the type is defined in another module",
                        item.span,
                    )
                    continue
                impl = ImplInfo(None, target, {}, mod.name, item.span)
                self.program.impls.append(impl)
                for mdecl in item.methods:
                    fn = self._make_fn_info(
                        mdecl,
                        mod,
                        f"{mod.name}.{short_name(target.name)}.{mdecl.name}",
                        pub=mdecl.pub,
                        decl=mdecl,
                        impl_target=target,
                    )
                    if fn is None:
                        continue
                    fn.is_method = True
                    fn.owner = target
                    impl.methods[mdecl.name] = fn
                    if target_def is not None:
                        if mdecl.name in target_def.methods:
                            self.error(
                                "E0110",
                                f"method `{mdecl.name}` is implemented more than once for `{display_type(target)}`",
                                mdecl.span,
                            )
                        else:
                            target_def.methods[mdecl.name] = fn
                    self.program.functions[fn.qualified] = fn
                if target_def is not None and interface is None:
                    pass

    def _check_method_compat(self, fn: FnInfo, sig: FnInfo, span: Span) -> None:
        if len(fn.params) != len(sig.params):
            self.error("E0110", f"method `{fn.name}` has the wrong number of parameters", span)
            return
        for a, b in zip(fn.params, sig.params):
            if a.name == "self" and b.name == "self":
                if a.mode != b.mode:
                    self.error(
                        "E0201",
                        f"method `{fn.name}` receiver mode does not match the interface",
                        span,
                        expected={"mode": b.mode or "shared"},
                        found={"mode": a.mode or "shared"},
                    )
                    return
                continue
            if a.mode != b.mode or a.ty != b.ty:
                self.error(
                    "E0201",
                    f"method `{fn.name}` does not match the interface signature",
                    span,
                    expected={"signature": self._fn_display(sig)},
                    found={"signature": self._fn_display(fn)},
                )
                return
        if fn.ret != sig.ret:
            self.error(
                "E0201",
                f"method `{fn.name}` return type does not match the interface",
                span,
                expected={"type": display_type(sig.ret)},
                found={"type": display_type(fn.ret)},
            )

    def _fn_display(self, fn: FnInfo) -> str:
        ps = ", ".join(
            (p.name + (": " + (p.mode + " " if p.mode else "") + display_type(p.ty)))
            for p in fn.params
        )
        return f"fn {fn.name}({ps}) -> {display_type(fn.ret)}"

    # -- type resolution ---------------------------------------------
    def _bound_name(self, node: ast.TypeNode, mod: ModuleInfo, type_params: dict | None = None) -> str:
        ty = self.resolve_type(node, mod, type_params or {})
        return self.type_key(ty)

    def _validate_type_params(self, params: list[ast.TypeParam], bounds: dict[str, list[str]], span: Span) -> None:
        seen: set[str] = set()
        for p in params:
            if p.name in seen:
                self.error("E0108", f"duplicate type parameter `{p.name}`", p.span)
            seen.add(p.name)
            for b in bounds.get(p.name, []):
                if b not in self.program.types:
                    self.error("E0207", f"unknown bound `{b}`", p.span)

    def resolve_type(
        self, node: ast.TypeNode, mod: ModuleInfo, type_params: dict[str, Type]
    ) -> Type:
        if isinstance(node, ast.OptionalType):
            inner = self.resolve_type(node.inner, mod, type_params)
            if inner.kind == "option":
                self.error("E0216", "nested optional type", node.span)
                return inner
            return option_type(inner)
        if isinstance(node, ast.TupleTypeNode):
            return tuple_type([self.resolve_type(t, mod, type_params) for t in node.elems])
        if isinstance(node, ast.ArrayTypeNode):
            elem = self.resolve_type(node.elem, mod, type_params)
            return slice_type(elem) if node.size is None else array_type(elem, node.size)
        if isinstance(node, ast.FnTypeNode):
            params = [self.resolve_type(t, mod, type_params) for t in node.params]
            ret = self.resolve_type(node.ret, mod, type_params)
            return fn_type(params, ret)
        if isinstance(node, ast.DynTypeNode):
            path, args = node.path, node.args
            if len(path) == 1 and path[0] in type_params:
                self.error("E0212", "a type parameter cannot be used as an interface object", node.span)
                return ERROR_TYPE
            if args:
                base = self.resolve_type(ast.TypePath(node.span, path, args), mod, type_params)
            else:
                base = self.resolve_type(ast.TypePath(node.span, path, []), mod, type_params)
            if base.kind != "interface":
                self.error("E0212", f"`{display_type(base)}` is not an interface", node.span)
                return ERROR_TYPE
            return dyn_type(base.name)
        if isinstance(node, ast.PtrTypeNode):
            inner = self.resolve_type(node.inner, mod, type_params)
            return ptr_type(inner, node.mutable)
        if isinstance(node, ast.TypePath):
            return self._resolve_type_path(node, mod, type_params)
        return ERROR_TYPE

    def _resolve_type_path(
        self, node: ast.TypePath, mod: ModuleInfo, type_params: dict[str, Type]
    ) -> Type:
        path = node.path
        if len(path) == 1 and path[0] in type_params:
            if node.args:
                self.error("E0208", f"type parameter `{path[0]}` cannot take type arguments", node.span)
            return type_params[path[0]]
        name = path[-1]
        td = self._lookup_type_path(path, mod, node.span)
        if td is None:
            if name in self._builtin_types:
                td = self._builtin_types[name]  # type: ignore[assignment]
            else:
                self.error(
                    "E0202",
                    f"unknown type `{'.'.join(path)}`",
                    node.span,
                    expected={"type": ".".join(path)},
                )
                return ERROR_TYPE
        args = tuple(self.resolve_type(a, mod, type_params) for a in node.args)
        if isinstance(td, BuiltinType):
            return self._builtin_type_value(td, args, node.span)
        assert isinstance(td, TypeDef)
        if td.kind == "alias":
            if node.args:
                self.error("E0208", f"type alias `{td.short}` cannot take type arguments", node.span)
            return td.alias_of or ERROR_TYPE
        if len(args) != len(td.type_params):
            if not (td.kind == "builtin" and not td.type_params):
                self.error(
                    "E0208",
                    f"type `{td.short}` expects {len(td.type_params)} type argument(s), found {len(args)}",
                    node.span,
                    expected={"type_arguments": len(td.type_params)},
                    found={"type_arguments": len(args)},
                )
                return ERROR_TYPE
        if td.kind == "interface":
            return interface_type(td.name, args)
        if td.kind == "struct":
            return struct_type(td.name, args)
        if td.kind == "enum":
            return enum_type(td.name, args)
        if td.kind == "caps":
            return CAPS
        if td.builtin:
            return self._builtin_type_value_name(td.short, args)
        return Type(td.kind, td.name, args)

    def _builtin_type_value_name(self, name: str, args: tuple[Type, ...]) -> Type:
        if name == "Option":
            return option_type(args[0] if args else ERROR_TYPE)
        if name == "Result":
            return result_type(args[0] if args else ERROR_TYPE, args[1] if len(args) > 1 else ERROR_TYPE)
        if name == "List":
            return list_type(args[0] if args else ERROR_TYPE)
        if name == "Map":
            return map_type(args[0] if args else ERROR_TYPE, args[1] if len(args) > 1 else ERROR_TYPE)
        if name == "Set":
            return set_type(args[0] if args else ERROR_TYPE)
        if name == "unknown":
            return UNKNOWN
        if name == "Never":
            return NEVER
        if name == "Task":
            return task_type(args[0] if args else ERROR_TYPE)
        if name == "Future":
            from .types import future_type

            return future_type(args[0] if args else ERROR_TYPE)
        td = self.program.types.get(name)
        if td is not None and td.builtin:
            if td.kind == "interface":
                return interface_type(td.name, args)
            if td.kind == "enum":
                return enum_type(td.name, args)
            if td.kind == "caps":
                return CAPS
            if td.kind == "struct":
                return struct_type(td.name, args)
        return Type("prim", name)

    def _builtin_type_value(self, bt: BuiltinType, args: tuple[Type, ...], span: Span) -> Type:
        if bt.name in ("Option", "Result", "List", "Map", "Set", "Task", "Future"):
            if len(args) != len(bt.type_params):
                self.error(
                    "E0208",
                    f"type `{bt.name}` expects {len(bt.type_params)} type argument(s)",
                    span,
                )
                return ERROR_TYPE
        return self._builtin_type_value_name(bt.name, args)

    def _lookup_type_path(self, path: list[str], mod: ModuleInfo, span: Span):
        # Single local/prelude type.
        if len(path) == 1:
            name = path[0]
            if name in mod.symbols:
                sym = mod.symbols[name]
                return sym if isinstance(sym, TypeDef) else None
            if name in self.program.types:
                return self.program.types[name]
            if name in self._builtin_types:
                return self._builtin_types[name]
            return None
        # Longest module prefix.
        for i in range(len(path) - 1, 0, -1):
            module_name = ".".join(path[:i])
            target = self._resolve_module_name(module_name, mod)
            if target is not None:
                tmod = self.program.modules[target]
                sym = tmod.symbols.get(path[i])
                if isinstance(sym, TypeDef):
                    if target != mod.name and not sym.pub:
                        self.error("E0111", f"type `{sym.short}` is private to module `{target}`", span)
                    return sym
                return None
        # Imported alias + one type segment.
        first = path[0]
        target_name = mod.import_targets.get(first)
        if target_name is not None:
            tmod = self.program.modules.get(target_name)
            if tmod is not None:
                sym = tmod.symbols.get(path[1])
                if isinstance(sym, TypeDef):
                    if target_name != mod.name and not sym.pub:
                        self.error("E0111", f"type `{sym.short}` is private to module `{target_name}`", span)
                    return sym
        return None

    def _resolve_module_name(self, name: str, mod: ModuleInfo) -> str | None:
        if name in self.program.modules and name == mod.name:
            return name
        if name in mod.import_targets:
            mod.used_imports.add(name.split(".")[0])
            return mod.import_targets[name]
        if name in self.program.modules:
            first = name.split(".")[0]
            if first in mod.import_targets:
                mod.used_imports.add(first)
            return name
        return None

    def _typedef_of(self, ty: Type | None) -> TypeDef | None:
        if ty is None:
            return None
        if ty.kind in ("struct", "enum", "interface", "caps"):
            return self.program.types.get(ty.name)
        if ty.kind in ("option", "result", "list", "map", "set", "slice", "array", "prim", "tuple"):
            name = {"option": "Option", "result": "Result", "list": "List", "map": "Map", "set": "Set"}.get(ty.kind)
            if name:
                return self.program.types.get(name)
            if ty.kind == "prim":
                return self.program.types.get(ty.name)
        return None

    def type_key(self, ty: Type) -> str:
        if ty.kind in ("struct", "enum", "interface"):
            return ty.name
        if ty.kind in ("option", "result", "list", "map", "set", "slice", "array"):
            return ty.kind
        if ty.kind == "prim":
            return ty.name
        return display_type(ty)

    def _derive_copy(self, attrs: list[ast.Attribute]) -> bool:
        for attr in attrs:
            if attr.name == "derive":
                for arg in attr.args:
                    if arg.name == "Copy" and (arg.value is True):
                        return True
                    if arg.name is None and arg.value == "Copy":
                        return True
        return False

    def _attrs_derive(self, attrs: list[ast.Attribute]) -> set[str]:
        out: set[str] = set()
        for attr in attrs:
            if attr.name == "derive":
                for arg in attr.args:
                    if isinstance(arg.value, str):
                        out.add(arg.value)
                    elif arg.name:
                        out.add(arg.name)
        return out

    # -- module check -------------------------------------------------
    def _check_module(self, mod: ModuleInfo) -> None:
        self.module = mod
        for seg in mod.name.split("."):
            if not re.fullmatch(r"[a-z][a-z0-9_]*", seg):
                self.error("E0113", f"module `{mod.name}` does not follow lower_snake_case", mod.ast.span)
        # Contracts and bodies for free functions.
        for item in mod.ast.items:
            if not is_active(item, self.program, self.sink):
                continue
            if isinstance(item, ast.FnDecl):
                fn = mod.symbols.get(item.name)
                if isinstance(fn, FnInfo):
                    self._check_fn(fn)
            elif isinstance(item, ast.ImplDecl):
                # Methods were registered; find them in the target type.
                target = self.resolve_type(item.target, mod, {})
                for mdecl in item.methods:
                    fn = None
                    for impl in self.program.impls:
                        if impl.module == mod.name and impl.span == item.span:
                            fn = impl.methods.get(mdecl.name)
                            break
                    if fn is not None:
                        self._check_fn(fn)
            elif isinstance(item, ast.StructDecl):
                td = mod.symbols.get(item.name)
                if isinstance(td, TypeDef) and td.invariant is not None:
                    self._check_invariant(td, item)
            elif isinstance(item, ast.ConstDecl):
                info = mod.symbols.get(item.name)
                if isinstance(info, ConstInfo):
                    self._with_fn(
                        None,
                        info.ty,
                        None,
                        lambda: self._check_const(info),
                        module=mod,
                    )
            elif isinstance(item, ast.StaticDecl):
                info = mod.symbols.get(item.name)
                if isinstance(info, ConstInfo):
                    self._with_fn(None, info.ty, None, lambda: self._check_const(info), module=mod)
            elif isinstance(item, ast.TestDecl):
                self._check_test(item)
            elif isinstance(item, ast.PropertyDecl):
                self._check_property(item)
        # Unused imports.
        for imp in mod.imports:
            local = imp.path[-1]
            if local not in mod.used_imports:
                self.error(
                    "E0107",
                    f"unused import `{'.'.join(imp.path)}`",
                    imp.span,
                    fixes=[
                        Fix(
                            "remove the import",
                            0.95,
                            True,
                            (Edit(mod.path, imp.span.start, imp.span.end, ""),),
                        )
                    ],
                )

    def _with_fn(self, fn: FnInfo | None, ret: Type, self_ty: Type | None, body, *, module: ModuleInfo):
        old = (
            self.fn,
            self.ret_type,
            self.self_ty,
            self.type_param_env,
            self.in_method,
            self.in_async,
            self.unsafe_depth,
            self.in_property,
            self.contract_kind,
            self.in_contract,
            self.loop_depth,
            self.loop_breaks,
            self.allow_codes,
        )
        self.fn = fn
        self.ret_type = ret
        self.self_ty = self_ty
        self.type_param_env = {p: type_param(p) for p in (fn.type_params if fn else [])}
        self.in_method = self_ty is not None
        self.in_async = fn.is_async if fn else False
        self.unsafe_depth = 0
        self.in_property = False
        self.contract_kind = None
        self.in_contract = False
        self.loop_depth = 0
        self.loop_breaks = []
        self.allow_codes = self._allowed_codes(fn.attrs if fn else [])
        try:
            body()
        finally:
            (
                self.fn,
                self.ret_type,
                self.self_ty,
                self.type_param_env,
                self.in_method,
                self.in_async,
                self.unsafe_depth,
                self.in_property,
                self.contract_kind,
                self.in_contract,
                self.loop_depth,
                self.loop_breaks,
                self.allow_codes,
            ) = old

    def _allowed_codes(self, attrs: list[ast.Attribute]) -> set[str]:
        out: set[str] = set()
        for attr in attrs:
            if attr.name == "allow":
                for arg in attr.args:
                    if isinstance(arg.value, str) and re.fullmatch(r"[EWR]\d{4}", arg.value):
                        out.add(arg.value)
                    elif arg.name and re.fullmatch(r"[EWR]\d{4}", arg.name):
                        out.add(arg.name)
        return out

    def _check_const(self, info: ConstInfo) -> None:
        self.scopes = [{}]
        self.state = {}
        self.borrows = []
        self.moved_paths = set()
        self.used = set()
        self.locals_declared = []
        ty = self.check_expr(info.value, info.ty)
        self.check_assignable(ty, info.ty, info.value.span, info.value)
        self._check_unused(require_params=False)

    # -- function check ----------------------------------------------
    def _check_fn(self, fn: FnInfo) -> None:
        if fn.qualified in self._checked_fn:
            return
        if fn.decl is None:
            return
        self._checked_fn.add(fn.qualified)
        decl = fn.decl
        self._with_fn(fn, fn.ret, fn.owner, lambda: self._check_fn_body(fn, decl), module=self.module)
        self._check_contracts(fn)

    def _check_fn_body(self, fn: FnInfo, decl: ast.FnDecl) -> None:
        self.scopes = [{}]
        self.state = {}
        self.borrows = []
        self.moved_paths = set()
        self.used = set()
        self.locals_declared = []
        self.last_use = self._compute_last_use(decl.body)
        for p in fn.params:
            if p.name == "self":
                if self.self_ty is None:
                    self.error("E0114", "`self` used outside a method", p.span)
                local = Local(
                    "self",
                    p.ty,
                    p.mutable,
                    p.span,
                    "self",
                    False,
                    None,
                    0,
                    True,
                    False,
                )
            else:
                local = Local(
                    p.name,
                    p.ty,
                    p.mutable,
                    p.span,
                    "param",
                    False,
                    None,
                    0,
                    True,
                    p.name.startswith("_"),
                )
            self._declare(local, check_shadow=False)
            self.state[local.name] = [True, False]
        # Contracts are checked separately, but count their uses for unused params.
        self._mark_contract_uses(fn)
        ty, diverges = self.check_block(decl.body, None, new_scope=False)
        if isinstance(ty, Type) and not diverges:
            if fn.ret.kind == "unit":
                if ty.kind not in ("unit", "never", "error"):
                    self.error(
                        "E0201",
                        "function body value does not match the declared unit return type",
                        decl.body.tail.span if decl.body.tail else decl.span,
                        expected={"type": "()"},
                        found={"type": display_type(ty)},
                    )
            elif decl.body.tail is not None:
                self.check_assignable(ty, fn.ret, decl.body.tail.span, decl.body.tail)
            else:
                self.error(
                    "E0209",
                    f"missing return in `{fn.name}`",
                    decl.span,
                    expected={"type": display_type(fn.ret)},
                )
        self._check_unused(require_params=True)

    def _mark_contract_uses(self, fn: FnInfo) -> None:
        for c in fn.contracts:
            for node in ast.walk(c.expr):
                if isinstance(node, ast.PathExpr) and node.path:
                    self.used.add(node.path[0])

    def _compute_last_use(self, block: ast.Block) -> dict[str, int]:
        last: dict[str, int] = {}
        for node in ast.walk(block):
            if isinstance(node, ast.PathExpr) and node.path:
                last[node.path[0]] = max(last.get(node.path[0], 0), node.span.end)
            elif isinstance(node, ast.SelfExpr):
                last["self"] = max(last.get("self", 0), node.span.end)
        return last

    def _check_unused(self, require_params: bool) -> None:
        for local in self.locals_declared:
            if local.underscore or local.name == "self":
                continue
            if local.name not in self.used:
                if local.kind == "param" and not require_params:
                    continue
                self.error(
                    "E0112",
                    f"unused {'parameter' if local.kind == 'param' else 'local'} `{local.name}`",
                    local.span,
                    fixes=[
                        Fix(
                            f"prefix with `_`",
                            0.9,
                            True,
                            (Edit(local.span.file, local.span.start, local.span.start, "_"),),
                        )
                    ],
                )

    # -- contracts ----------------------------------------------------
    def _check_contracts(self, fn: FnInfo) -> None:
        if not fn.contracts:
            return
        unchecked = any(a.name == "unchecked" for a in fn.attrs)
        for c in fn.contracts:
            self._with_fn(fn, fn.ret, fn.owner, lambda c=c: self._check_contract_expr(fn, c), module=self.module)
            if unchecked:
                for attr in fn.attrs:
                    if attr.name == "unchecked":
                        reason = self._attr_reason(attr)
                        if not reason:
                            self.error("E0404", "`@unchecked` requires a non-empty reason", attr.span)

    def _attr_reason(self, attr: ast.Attribute) -> str:
        for arg in attr.args:
            if arg.name is None and isinstance(arg.value, str):
                return arg.value
        return ""

    def _check_contract_expr(self, fn: FnInfo, c: ContractInfo) -> None:
        self.in_contract = True
        self.contract_kind = c.kind
        self.scopes = [{}]
        self.state = {}
        self.borrows = []
        self.moved_paths = set()
        self.locals_declared = []
        self.used = set()
        for p in fn.params:
            local = Local(p.name, p.ty, False, p.span, "param", False, None, 0, True, p.name.startswith("_"))
            self._declare(local, check_shadow=False)
            self.state[local.name] = [True, False]
        # Special names are handled in path resolution.
        ty = self.check_expr(c.expr)
        if ty.kind not in ("error", "never") and ty != BOOL:
            self.error(
                "E0401",
                f"contract expression must be `bool`, found `{display_type(ty)}`",
                c.expr.span,
                expected={"type": "bool"},
                found={"type": display_type(ty)},
            )
        self.in_contract = False

    def _check_invariant(self, td: TypeDef, item: ast.StructDecl) -> None:
        if td.invariant is None:
            return
        scope: dict[str, Local] = {}
        for fname, f in td.fields.items():
            scope[fname] = Local(fname, f.ty, False, f.span, "field", False, None, 0, True, False)
        self.scopes = [scope]
        self.state = {n: [True, False] for n in scope}
        self.borrows = []
        self.moved_paths = set()
        self.used = set()
        self.locals_declared = []
        ty = self.check_expr(td.invariant)
        if ty.kind not in ("error", "never") and ty != BOOL:
            self.error(
                "E0405",
                f"invariant must be `bool`, found `{display_type(ty)}`",
                td.invariant.span,
                expected={"type": "bool"},
                found={"type": display_type(ty)},
            )

    def _check_test(self, item: ast.TestDecl) -> None:
        fn = FnInfo(
            item.name,
            f"{self.module.name}.test.{item.name}",
            self.module.name,
            [],
            UNIT,
            attrs=item.attrs,
            decl=None,
            span=item.span,
        )
        self._with_fn(fn, UNIT, None, lambda: self._run_test_body(item.body), module=self.module)

    def _check_property(self, item: ast.PropertyDecl) -> None:
        self.in_property = True
        fn = FnInfo(
            item.name,
            f"{self.module.name}.property.{item.name}",
            self.module.name,
            [],
            UNIT,
            attrs=item.attrs,
            span=item.span,
        )
        def body():
            self.in_property = True
            self.scopes = [{}]
            self.state = {}
            self.borrows = []
            self.moved_paths = set()
            self.used = set()
            self.locals_declared = []
            for p in item.params:
                pty = self.resolve_type(p.ty, self.module, self.type_param_env)
                local = Local(p.name, pty, False, p.span, "param", False, None, 0, True, p.name.startswith("_"))
                self._declare(local, check_shadow=False)
                self.state[p.name] = [True, False]
            ty, diverges = self.check_block(item.body, None, new_scope=False)
            self._check_unused(require_params=True)
            self.in_property = False
        self._with_fn(fn, UNIT, None, body, module=self.module)

    def _run_test_body(self, block: ast.Block) -> None:
        self.scopes = [{}]
        self.state = {}
        self.borrows = []
        self.moved_paths = set()
        self.used = set()
        self.locals_declared = []
        self.check_block(block, None, new_scope=False)
        self._check_unused(require_params=False)

    # -- scopes/ownership --------------------------------------------
    def _declare(self, local: Local, *, check_shadow: bool = True) -> None:
        name = local.name
        if name == "_":
            self.locals_declared.append(local)
            return
        if check_shadow:
            for scope in reversed(self.scopes):
                if name in scope:
                    prev = scope[name]
                    self.error(
                        "E0105",
                        f"shadowing `{name}` is forbidden",
                        local.span,
                        labels=[Label(prev.span, "previously bound here")],
                        fixes=[
                            Fix(
                                f"rename `{name}`",
                                0.6,
                                False,
                                (),
                            )
                        ] if False else [],
                    )
                    break
            if self.module is not None and name in self.module.symbols:
                sym = self.module.symbols[name]
                span = getattr(sym, "span", None)
                self.error(
                    "E0105",
                    f"local `{name}` shadows a module item",
                    local.span,
                    labels=[Label(span, "item defined here")] if span else [],
                )
        if self.scopes:
            self.scopes[-1][name] = local
        self.locals_declared.append(local)
        self.state.setdefault(name, [False, False])

    def lookup_local(self, name: str) -> Local | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def _mark_used(self, name: str) -> None:
        self.used.add(name)

    def _local_state(self, name: str) -> list[bool]:
        return self.state.setdefault(name, [True, False])

    def live_borrow(self, root: str, pos: int) -> Borrow | None:
        for b in self.borrows:
            if b.root == root and b.start <= pos <= b.end:
                return b
        return None

    def _check_exclusive(self, place: Place, pos: int, span: Span, mutation: bool = True) -> None:
        b = self.live_borrow(place.root, pos)
        if b is not None:
            code = "E0305" if (b.mode == "shared" and mutation) else "E0306"
            msg = (
                f"cannot mutate `{place.root}` while it is borrowed"
                if b.mode == "shared" and mutation
                else f"conflicting exclusive borrow of `{place.root}`"
            )
            self.error(
                code,
                msg,
                span,
                labels=[Label(b.span, "borrow starts here")],
                expected={"borrow": "none"},
                found={"borrow": b.mode},
                fixes=[],
            )

    def _check_place(
        self, place: Place, mode: str, span: Span
    ) -> None:
        """mode: read | move | mutate | borrow_shared | borrow_exclusive | init"""
        state = self._local_state(place.root)
        local = place.local or self.lookup_local(place.root)
        if mode != "init":
            self._mark_used(place.root)
        if mode not in ("init",):
            if not state[0]:
                self.error(
                    "E0302",
                    f"`{place.root}` is used before initialization",
                    span,
                    expected={"state": "initialized"},
                    found={"state": "uninitialized"},
                )
            elif state[1]:
                self.error(
                    "E0301",
                    f"`{place.root}` is used after move",
                    span,
                    expected={"state": "initialized"},
                    found={"state": "moved"},
                )
        if mode == "init":
            if local is not None and not local.mutable and not local.deferred_init:
                self.error("E0308", f"cannot assign to immutable `{place.root}`", span)
            return
        if mode == "move":
            if local is not None and local.is_view:
                self.error("E0309", "a view cannot be moved or rebound", span)
                return
            if place.projections and place.projections[-1].startswith("["):
                self.error("E0313", "cannot move out of an indexed collection", span)
                return
            b = self.live_borrow(place.root, span.start)
            if b is not None:
                self.error(
                    "E0303",
                    f"cannot move `{place.root}` while it is borrowed",
                    span,
                    labels=[Label(b.span, "borrow starts here")],
                    expected={"borrow": "none"},
                    found={"borrow": b.mode},
                )
            if place.projections:
                self.moved_paths.add((place.root, tuple(place.projections)))
            elif not self._copy_type(place.ty) and local is not None and not local.is_view:
                state[1] = True
            return
        if mode in ("mutate", "borrow_exclusive"):
            if local is not None and not local.mutable:
                self.error(
                    "E0308",
                    f"`{place.root}` is not a mutable place",
                    span,
                    fixes=[],
                )
            self._check_exclusive(place, span.start, span, mutation=True)
            return
        if mode == "borrow_shared":
            # shared borrows may coexist, but not with an exclusive borrow
            for b in self.borrows:
                if b.root == place.root and b.start <= span.start <= b.end and b.mode == "exclusive":
                    self.error(
                        "E0306",
                        f"conflicting exclusive borrow of `{place.root}`",
                        span,
                        labels=[Label(b.span, "exclusive borrow starts here")],
                    )
                    break
            return
        # read: shared borrows are fine, exclusive borrows are not.
        for b in self.borrows:
            if b.root == place.root and b.start <= span.start <= b.end and b.mode == "exclusive":
                self.error(
                    "E0306",
                    f"cannot read `{place.root}` while it is exclusively borrowed",
                    span,
                    labels=[Label(b.span, "exclusive borrow starts here")],
                )
                break
        if local is not None and local.is_view:
            return

    def _copy_type(self, ty: Type) -> bool:
        if ty.kind == "view":
            return True
        if ty.kind in ("struct", "enum"):
            td = self._typedef_of(ty)
            return bool(td and td.copy)
        return ty.is_copy_like()

    # -- places -------------------------------------------------------
    def place_of(self, expr: ast.Expr) -> Place | None:
        if isinstance(expr, ast.ParenExpr):
            return None
        if isinstance(expr, ast.PathExpr):
            return self._place_of_path(expr)
        if isinstance(expr, ast.SelfExpr):
            local = self.lookup_local("self")
            if local is None:
                return None
            return Place("self", local.ty, local.mutable, [], expr.span, local)
        if isinstance(expr, ast.FieldExpr):
            base = self.place_of(expr.base)
            if base is None:
                return None
            fty = self.field_type(base.ty, expr.name, expr.span, optional=False)
            if fty is None:
                return None
            return Place(
                base.root,
                fty,
                base.mutable,
                base.projections + [expr.name],
                expr.span,
                base.local,
            )
        if isinstance(expr, ast.IndexExpr):
            base = self.place_of(expr.base)
            if base is None:
                return None
            elem = self.index_type(base.ty, expr.index, expr.span)
            if elem is None:
                return None
            return Place(
                base.root,
                elem,
                base.mutable,
                base.projections + ["[index]"],
                expr.span,
                base.local,
            )
        return None

    def _place_of_path(self, expr: ast.PathExpr) -> Place | None:
        if not expr.path:
            return None
        local = self.lookup_local(expr.path[0])
        if local is None:
            return None
        ty = local.ty
        projections: list[str] = []
        for seg in expr.path[1:]:
            fty = self.field_type(ty, seg, expr.span, optional=False)
            if fty is None:
                return None
            ty = fty
            projections.append(seg)
        return Place(expr.path[0], ty, local.mutable, projections, expr.span, local)

    def field_type(
        self, ty: Type, name: str, span: Span, *, optional: bool, emit: bool = True
    ) -> Type | None:
        ty = self._unwrap_view(ty)
        if ty.kind == "option" and optional:
            inner = self.field_type(ty.args[0], name, span, optional=False, emit=emit)
            return option_type(inner) if inner is not None else None
        if ty.kind == "option" and not optional:
            if emit:
                self.error("E0210", "optional type requires `?.` for field access", span)
            return None
        if ty.kind == "caps":
            cap = CAPS_FIELDS.get(name)
            if cap is None:
                if emit:
                    self.error("E0203", f"`Caps` has no field `{name}`", span)
                return None
            if self.fn is not None:
                self._record_capability(self.fn.qualified, cap.name)
            return cap
        if ty.kind in ("struct", "enum", "interface", "prim"):
            td = self._typedef_of(ty)
            if td is not None:
                field = td.fields.get(name)
                if field is not None:
                    if emit and self.module is not None and td.module not in ("", self.module.name) and not field.pub:
                        self.error("E0111", f"field `{name}` is private", span)
                    return substitute(field.ty, self._type_subst(td, ty))
        if ty.kind == "result":
            if name == "error":
                return ty.args[1]
            if name == "value":
                return ty.args[0]
        if ty.kind == "dyn":
            td = self.program.types.get(ty.name)
            if td is not None:
                field = td.fields.get(name)
                if field is not None:
                    return field.ty
        if emit:
            self.error(
                "E0203",
                f"type `{display_type(ty)}` has no field `{name}`",
                span,
                expected={"field": name},
                found={"type": display_type(ty)},
            )
        return None

    def _unwrap_view(self, ty: Type) -> Type:
        return ty.args[0] if ty.kind == "view" and ty.args else ty

    def _type_subst(self, td: TypeDef, ty: Type) -> dict[str, Type]:
        return {name: arg for name, arg in zip(td.type_params, ty.args)}

    def index_type(self, ty: Type, index: ast.Expr, span: Span) -> Type | None:
        ty = self._unwrap_view(ty)
        idx_ty = self.check_expr(index, USIZE)
        self.check_assignable(idx_ty, USIZE, index.span, index)
        if ty.kind in ("array", "slice", "list"):
            if self.fn is not None:
                self.function_direct_panic[self.fn.qualified] = True
            return ty.args[0]
        if ty.kind == "prim" and ty.name == "Bytes":
            if self.fn is not None:
                self.function_direct_panic[self.fn.qualified] = True
            return Type("prim", "u8")
        if ty.kind == "prim" and ty.name == "Text":
            self.error(
                "E0201",
                "Text is not indexable by integer; use bytes() or chars()",
                span,
            )
            return None
        self.error("E0201", f"type `{display_type(ty)}` is not indexable", span)
        return None

    # -- type compatibility ------------------------------------------
    def check_assignable(
        self, actual: Type, expected: Type, span: Span, expr: ast.Expr | None = None, *, quiet: bool = False
    ) -> bool:
        if actual.kind == "error" or expected.kind == "error":
            return True
        if actual == expected:
            return True
        if actual.kind == "never":
            return True
        if (
            actual.kind == "option"
            and expected.kind == "option"
            and actual.args
            and actual.args[0].kind == "never"
            and expected.args
        ):
            return True
        if actual.kind == "view":
            if self.check_assignable(actual.args[0], expected, span, expr, quiet=quiet):
                return True
        if expected.kind == "view":
            return self.check_assignable(actual, expected.args[0], span, expr, quiet=quiet)
        if expected.kind == "slice" and actual.kind == "array":
            return self.check_assignable(actual.args[0], expected.args[0], span, expr, quiet=quiet)
        if expected.kind in ("dyn", "interface"):
            if self.implements(actual, expected.name):
                return True
            if expected.name == "Error" and self._is_error_type(actual):
                return True
        if expected.kind == "prim" and expected.name in ("f32", "f64") and actual.kind == "prim":
            pass
        if not quiet:
            self.error(
                "E0201",
                f"type mismatch: expected `{display_type(expected)}`, found `{display_type(actual)}`",
                span,
                expected={"type": display_type(expected)},
                found={"type": display_type(actual)},
                fixes=[],
            )
        return False

    def _is_error_type(self, ty: Type) -> bool:
        td = self._typedef_of(ty)
        if td is None:
            return False
        if td.kind in ("struct", "enum"):
            return True
        return td.name in {
            "IoError",
            "ParseError",
            "TaskError",
            "ProcError",
            "NetError",
        } or any(i.interface and i.interface.name == "Error" for i in self.program.impls if i.target.name == ty.name)

    def implements(self, ty: Type, interface: str) -> bool:
        if ty.kind == "dyn":
            return ty.name == interface
        if ty.kind == "interface":
            return ty.name == interface
        if builtin_implements(ty, interface):
            return True
        key = (interface, self.type_key(ty))
        if key in self.impl_map:
            return True
        td = self._typedef_of(ty)
        if td is not None and interface in self._attrs_derive(td.attrs):
            return True
        return False

    # -- expressions --------------------------------------------------
    def check_expr(self, expr: ast.Expr, expected: Type | None = None) -> Type:
        ty = self._check_expr(expr, expected)
        expr.ty = ty
        return ty

    def _check_expr(self, expr: ast.Expr, expected: Type | None) -> Type:
        if isinstance(expr, ast.ParenExpr):
            return self.check_expr(expr.expr, expected)
        if isinstance(expr, ast.IntLit):
            return self._check_int_lit(expr, expected)
        if isinstance(expr, ast.FloatLit):
            return self._check_float_lit(expr, expected)
        if isinstance(expr, ast.StringLit):
            if expr.kind == "char":
                ty = CHAR
            elif expr.kind == "bytestr":
                ty = BYTES
            else:
                ty = TEXT
            if expected is not None and expected.kind not in ("error", "never"):
                self.check_assignable(ty, expected, expr.span, expr)
            return ty
        if isinstance(expr, ast.FStringLit):
            for part in expr.parts:
                if isinstance(part, ast.Expr):
                    self.check_expr(part)
            if expected is not None:
                self.check_assignable(TEXT, expected, expr.span, expr)
            return TEXT
        if isinstance(expr, ast.BoolLit):
            if expected is not None:
                self.check_assignable(BOOL, expected, expr.span, expr)
            return BOOL
        if isinstance(expr, ast.UnitLit):
            if expected is not None:
                self.check_assignable(UNIT, expected, expr.span, expr)
            return UNIT
        if isinstance(expr, ast.TupleLit):
            if expected is not None and expected.kind == "tuple" and len(expected.args) == len(expr.elems):
                return tuple_type([self.check_expr(e, t) for e, t in zip(expr.elems, expected.args)])
            return tuple_type([self.check_expr(e) for e in expr.elems])
        if isinstance(expr, ast.ArrayLit):
            return self._check_array_lit(expr, expected)
        if isinstance(expr, ast.PathExpr):
            if expr.path and self.lookup_local(expr.path[0]) is not None:
                self._mark_used(expr.path[0])
                if len(expr.path) > 1:
                    focus = (expr.path[0], tuple(expr.path[1:]))
                    for moved_root, moved_proj in self.moved_paths:
                        if moved_root == focus[0] and focus[1][: len(moved_proj)] == moved_proj:
                            self.error("E0301", f"`{'.'.join(expr.path)}` is used after move", expr.span)
                            break
            res = self.resolve_path(expr)
            if res.kind == "local" and res.local is not None:
                state = self._local_state(res.local.name)
                if self._suppressed_context:
                    pass
                if not state[0]:
                    self.error("E0302", f"`{res.local.name}` is used before initialization", expr.span)
                elif state[1]:
                    self.error("E0301", f"`{res.local.name}` is used after move", expr.span)
                self._mark_used(res.local.name)
            elif res.kind in ("function", "builtin_fn"):
                if self.fn is not None:
                    self._record_call_target(res)
            if expected is not None:
                self.check_assignable(res.ty, expected, expr.span, expr)
            return res.ty
        if isinstance(expr, ast.SelfExpr):
            local = self.lookup_local("self")
            if local is None:
                self.error("E0114", "`self` used outside a method", expr.span)
                return ERROR_TYPE
            return local.ty
        if isinstance(expr, ast.CallExpr):
            return self.check_call(expr, expected)
        if isinstance(expr, ast.IndexExpr):
            base = self.check_expr(expr.base)
            elem = self.index_type(base, expr.index, expr.span)
            return elem or ERROR_TYPE
        if isinstance(expr, ast.FieldExpr):
            if isinstance(expr.base, ast.PathExpr) and expr.base.path:
                self._mark_used(expr.base.path[0])
            base = self.check_expr(expr.base)
            if expr.optional:
                inner = base
                if base.kind == "option":
                    inner = base.args[0]
                fty = self.field_type(inner, expr.name, expr.span, optional=True)
                return option_type(fty) if fty is not None else ERROR_TYPE
            fty = self.field_type(base, expr.name, expr.span, optional=False)
            return fty or ERROR_TYPE
        if isinstance(expr, ast.StructInitExpr):
            return self.check_struct_init(expr, expected)
        if isinstance(expr, ast.CastExpr):
            return self.check_cast(expr, expected)
        if isinstance(expr, ast.IsExpr):
            return self.check_is(expr)
        if isinstance(expr, ast.UnaryExpr):
            return self._check_unary(expr, expected)
        if isinstance(expr, ast.BinaryExpr):
            return self._check_binary(expr, expected)
        if isinstance(expr, ast.RangeExpr):
            ty = self.check_expr(expr.left, expected)
            self.check_expr(expr.right, ty if ty.is_numeric() or ty.kind == "prim" and ty.name == "char" else None)
            return ty
        if isinstance(expr, ast.IfExpr):
            return self.check_if(expr, expected)
        if isinstance(expr, ast.MatchExpr):
            return self.check_match(expr, expected)
        if isinstance(expr, ast.BlockExpr):
            ty, _ = self.check_block(expr.block, expected)
            return ty
        if isinstance(expr, ast.UnsafeExpr):
            if not expr.reason.strip():
                self.error("E0602", "unsafe block requires a non-empty reason", expr.span)
            self.unsafe_depth += 1
            old_reason = self.unsafe_reason
            self.unsafe_reason = expr.reason
            if self.fn is not None:
                self.function_direct_unsafe[self.fn.qualified] = True
                self.program.unsafe_sites.append((self.fn.qualified, expr.reason, expr.span))
            try:
                ty, _ = self.check_block(expr.block, expected)
            finally:
                self.unsafe_depth -= 1
                self.unsafe_reason = old_reason
            return ty
        if isinstance(expr, ast.AsmExpr):
            if self.unsafe_depth == 0:
                self.error("E0612", "inline asm requires an unsafe block", expr.span)
            if self.fn is not None:
                self.function_direct_unsafe[self.fn.qualified] = True
            out_types = []
            for op in expr.operands:
                if op.kind in ("in", "const") and op.expr is not None:
                    self.check_expr(op.expr)
                elif op.kind in ("out", "inout"):
                    if op.ty is None:
                        out_types.append(ERROR_TYPE)
                    else:
                        out_types.append(self.resolve_type(op.ty, self.module, self.type_param_env))
                    if op.kind == "inout" and op.names:
                        local = self._declare_pattern_name(op.names[0], out_types[-1], expr.span, mutable=True)
            return tuple_type(out_types)
        if isinstance(expr, ast.ClosureExpr):
            return self.check_closure(expr, expected)
        return ERROR_TYPE

    _suppressed_context = False

    def _check_int_lit(self, expr: ast.IntLit, expected: Type | None) -> Type:
        suffix = expr.suffix
        if suffix:
            ty = prim(suffix)
            if expected is not None and expected.kind not in ("error", "never") and expected != ty:
                self.check_assignable(ty, expected, expr.span, expr)
            if not fits_integer(expr.value, suffix):
                self.error(
                    "E0201",
                    f"integer literal `{expr.value}` does not fit in `{suffix}`",
                    expr.span,
                    expected={"type": suffix},
                    found={"value": expr.value},
                )
            return ty
        if expected is not None and expected.kind == "prim" and expected.name in INTEGER_TYPES:
            if not fits_integer(expr.value, expected.name):
                self.error(
                    "E0201",
                    f"integer literal `{expr.value}` does not fit in `{expected.name}`",
                    expr.span,
                    expected={"type": expected.name},
                    found={"value": expr.value},
                )
            return expected
        if expected is not None and expected.kind == "prim" and expected.name in ("f32", "f64"):
            self.error(
                "E0201",
                f"expected `{expected.name}`, found an integer literal; write a float literal",
                expr.span,
                expected={"type": expected.name},
                found={"type": "i32"},
            )
            return expected
        if expected is not None and expected.kind not in ("error", "never"):
            self.check_assignable(I32, expected, expr.span, expr)
        if not fits_integer(expr.value, "i32"):
            # Default is i32; an out-of-range unsuffixed literal is an error.
            self.error(
                "E0201",
                f"integer literal `{expr.value}` does not fit in `i32`; add a suffix or annotation",
                expr.span,
                expected={"type": "i32"},
                found={"value": expr.value},
            )
        return I32

    def _check_float_lit(self, expr: ast.FloatLit, expected: Type | None) -> Type:
        suffix = expr.suffix
        ty = prim(suffix) if suffix else F64
        if expected is not None and expected.kind == "prim" and expected.name in ("f32", "f64"):
            ty = expected
        elif expected is not None and expected.kind not in ("error", "never"):
            self.check_assignable(ty, expected, expr.span, expr)
        return ty

    def _check_array_lit(self, expr: ast.ArrayLit, expected: Type | None) -> Type:
        elem_expected: Type | None = None
        if expected is not None:
            if expected.kind in ("array", "slice", "list") and expected.args:
                elem_expected = expected.args[0]
        if elem_expected is not None:
            for item in expr.items:
                ity = self.check_expr(item, elem_expected)
                if ity.kind == "view":
                    self.error("E0310", "a view cannot be stored in a collection", item.span)
            return array_type(elem_expected, len(expr.items))
        if not expr.items:
            self.error("E0205", "cannot infer the element type of an empty array literal", expr.span)
            return array_type(ERROR_TYPE, 0)
        first = self.check_expr(expr.items[0])
        if first.kind == "view":
            self.error("E0310", "a view cannot be stored in a collection", expr.items[0].span)
        for item in expr.items[1:]:
            ity = self.check_expr(item, first)
            if ity.kind == "view":
                self.error("E0310", "a view cannot be stored in a collection", item.span)
        return array_type(first, len(expr.items))

    def _check_unary(self, expr: ast.UnaryExpr, expected: Type | None) -> Type:
        op = expr.op
        if op == "&":
            if isinstance(expr.expr, ast.PathExpr) and len(expr.expr.path) == 1:
                inner_local = self.lookup_local(expr.expr.path[0])
                if inner_local is not None and (inner_local.is_view or inner_local.ty.kind == "view"):
                    self.error("E0309", "cannot borrow a view again", expr.span)
            place = self.place_of(expr.expr)
            if place is None:
                self.error("E0314", "cannot borrow a temporary; `&` requires a place", expr.span)
                self.check_expr(expr.expr)
                return ERROR_TYPE
            borrow_local = place.local or self.lookup_local(place.root)
            if borrow_local is not None and (borrow_local.is_view or borrow_local.ty.kind == "view"):
                self.error("E0309", "cannot borrow a view again", expr.span)
            self._check_place(place, "borrow_shared", expr.span)
            return view_type(place.ty)
        if op == "!":
            ty = self.check_expr(expr.expr, BOOL)
            self.check_assignable(ty, BOOL, expr.expr.span, expr.expr)
            return BOOL
        if op == "-":
            ty = self.check_expr(expr.expr, expected if expected and expected.is_numeric() else None)
            if ty.kind == "prim" and ty.name in UNSIGNED:
                self.error("E0201", "unary `-` requires a signed numeric type", expr.span)
            if not ty.is_numeric() and ty.kind != "error":
                self.error("E0201", f"unary `-` requires a number, found `{display_type(ty)}`", expr.span)
            return ty
        if op == "try":
            return self._check_try(expr)
        if op == "await":
            ty = self.check_expr(expr.expr)
            if not self.in_async and not self.async_depth:
                self.error("E0703", "`await` outside an async function", expr.span)
            if ty.kind == "future":
                return ty.args[0]
            self.error("E0201", f"`await` requires a future, found `{display_type(ty)}`", expr.span)
            return ERROR_TYPE
        return ERROR_TYPE

    def _check_try(self, expr: ast.UnaryExpr) -> Type:
        ty = self.check_expr(expr.expr)
        if ty.kind == "error":
            return ERROR_TYPE
        if ty.kind != "result":
            self.error(
                "E0201",
                f"`try` requires a Result, found `{display_type(ty)}`",
                expr.span,
                expected={"type": "Result[_, _]"},
                found={"type": display_type(ty)},
            )
            return ERROR_TYPE
        if self.ret_type.kind != "result":
            self.error(
                "E0201",
                "`try` requires the enclosing function to return Result",
                expr.span,
                expected={"type": "Result[_, _]"},
                found={"type": display_type(self.ret_type)},
            )
            return ty.args[0]
        expected_err = self.ret_type.args[1]
        actual_err = ty.args[1]
        if actual_err == expected_err:
            return ty.args[0]
        if expected_err.kind == "dyn" and expected_err.name == "Error" and self._is_error_type(actual_err):
            return ty.args[0]
        self.error(
            "E0201",
            f"error type `{display_type(actual_err)}` does not match `{display_type(expected_err)}`",
            expr.span,
            expected={"type": display_type(expected_err)},
            found={"type": display_type(actual_err)},
            fixes=[],
        )
        return ty.args[0]

    def _check_binary(self, expr: ast.BinaryExpr, expected: Type | None) -> Type:
        op = expr.op
        if op == "implies":
            lty = self.check_expr(expr.left)
            rty = self.check_expr(expr.right)
            self.check_assignable(lty, BOOL, expr.left.span, expr.left)
            self.check_assignable(rty, BOOL, expr.right.span, expr.right)
            return BOOL
        if op in ("&&", "||"):
            lty = self.check_expr(expr.left, BOOL)
            rty = self.check_expr(expr.right, BOOL)
            self.check_assignable(lty, BOOL, expr.left.span, expr.left)
            self.check_assignable(rty, BOOL, expr.right.span, expr.right)
            return BOOL
        if op == "??":
            lty = self.check_expr(expr.left)
            if lty.kind != "option":
                self.error("E0201", f"`??` requires an Option, found `{display_type(lty)}`", expr.left.span)
                inner = ERROR_TYPE
            else:
                inner = lty.args[0]
            rty = self.check_expr(expr.right, inner if inner.kind != "error" else expected)
            if inner.kind != "error":
                self.check_assignable(rty, inner, expr.right.span, expr.right)
            return inner if inner.kind != "error" else rty
        if op in ("==", "!="):
            lty = self._unwrap_view(self.check_expr(expr.left))
            rty = self._unwrap_view(self.check_expr(expr.right, lty if lty.kind != "error" else None))
            if lty.kind != "error" and rty.kind != "error":
                if not self._comparable(lty, rty):
                    self.error(
                        "E0201",
                        f"cannot compare `{display_type(lty)}` and `{display_type(rty)}` with `{op}`",
                        expr.span,
                    )
            return BOOL
        if op in ("<", "<=", ">", ">="):
            lty = self._unwrap_view(self.check_expr(expr.left))
            rty = self._unwrap_view(self.check_expr(expr.right, lty if lty.kind != "error" else None))
            if lty.kind != "error":
                self.check_assignable(rty, lty, expr.right.span, expr.right)
            if not (
                lty.is_numeric()
                or (lty.kind == "prim" and lty.name in ("char", "Text", "Bytes"))
            ):
                self.error("E0201", f"operator `{op}` requires ordered operands", expr.span)
            return BOOL
        if op in ("+", "-", "*", "/", "%", "<<", ">>", "&", "|", "^"):
            lty = self._unwrap_view(self.check_expr(expr.left, expected if expected and expected.is_numeric() else None))
            if lty.kind == "error":
                self.check_expr(expr.right)
                return ERROR_TYPE
            rty = self.check_expr(expr.right, lty)
            self.check_assignable(rty, lty, expr.right.span, expr.right)
            if not lty.is_numeric():
                if lty.kind == "prim" and lty.name == "Text" and op == "+":
                    return lty
                self.error(
                    "E0201",
                    f"operator `{op}` requires numeric operands, found `{display_type(lty)}`",
                    expr.span,
                )
            if op in ("/", "%"):
                if self.fn is not None:
                    self.function_direct_panic[self.fn.qualified] = True
            return lty
        return ERROR_TYPE

    def _comparable(self, a: Type, b: Type) -> bool:
        if a == b:
            if a.kind == "prim" or a.kind in ("option", "result", "tuple", "array"):
                return True
            td = self._typedef_of(a)
            return bool(td and ("Eq" in self._attrs_derive(td.attrs) or td.builtin))
        if a.kind == "prim" and b.kind == "prim":
            return a.name == b.name
        return False

    def check_is(self, expr: ast.IsExpr) -> Type:
        lty = self.check_expr(expr.expr)
        if lty.kind != "unknown":
            self.error(
                "E0201",
                "`is` is allowed only on `unknown` values",
                expr.expr.span,
                expected={"type": "unknown"},
                found={"type": display_type(lty)},
            )
        target = self.resolve_type(expr.target, self.module, self.type_param_env)
        expr.is_target = target
        if target.kind == "error":
            return BOOL
        if target.kind == "prim" and target.name in ("Text", "Bytes"):
            pass
        return BOOL

    def check_cast(self, expr: ast.CastExpr, expected: Type | None) -> Type:
        src = self.check_expr(expr.expr)
        dst = self.resolve_type(expr.target, self.module, self.type_param_env)
        expr.cast_target = dst
        if expr.kind == "as":
            if not lossless_cast(src, dst):
                self.error(
                    "E0206",
                    f"`as` requires a lossless conversion, found `{display_type(src)}` as `{display_type(dst)}`",
                    expr.span,
                    expected={"cast": "lossless"},
                    found={"from": display_type(src), "to": display_type(dst)},
                )
            return dst
        if expr.kind == "as?":
            if not numeric_cast_allowed(src, dst) and not (
                src.kind == "unknown" and self._unknown_target_ok(dst)
            ):
                self.error(
                    "E0206",
                    f"`as?` cannot convert `{display_type(src)}` to `{display_type(dst)}`",
                    expr.span,
                )
            return option_type(dst)
        if expr.kind == "as!":
            if self.unsafe_depth == 0:
                self.error("E0601", "`as!` is an unchecked cast and requires `unsafe`", expr.span)
            return dst
        return dst

    def _unknown_target_ok(self, ty: Type) -> bool:
        return ty.kind == "prim" or ty.kind in (
            "struct",
            "enum",
            "list",
            "map",
            "set",
            "option",
            "result",
            "tuple",
        )

    # -- if/match/block ----------------------------------------------
    def check_if(self, expr: ast.IfExpr, expected: Type | None) -> Type:
        cond_ty = self.check_expr(expr.cond, BOOL)
        self.check_assignable(cond_ty, BOOL, expr.cond.span, expr.cond)
        narrow_name: str | None = None
        narrow_ty: Type | None = None
        if isinstance(expr.cond, ast.IsExpr) and isinstance(expr.cond.expr, ast.PathExpr):
            if len(expr.cond.expr.path) == 1:
                local = self.lookup_local(expr.cond.expr.path[0])
                if local is not None and local.ty.kind == "unknown":
                    target = self.resolve_type(expr.cond.target, self.module, self.type_param_env)
                    if target.kind != "error":
                        narrow_name, narrow_ty = local.name, target
        base_state = copy.deepcopy(self.state)
        base_borrows = list(self.borrows)
        base_used = set(self.used)
        base_scope_len = len(self.scopes)
        old_ty = None
        if narrow_name is not None:
            local = self.lookup_local(narrow_name)
            if local is not None:
                old_ty = local.ty
                local.ty = narrow_ty
        then_ty, then_div = self.check_block(expr.then_block, expected)
        then_state = copy.deepcopy(self.state)
        then_borrows = list(self.borrows)
        then_used = set(self.used)
        self.state = base_state
        self.borrows = base_borrows
        self.used = base_used
        del self.scopes[base_scope_len:]
        if narrow_name is not None and old_ty is not None:
            local = self.lookup_local(narrow_name)
            if local is not None:
                local.ty = old_ty
        else_ty = UNIT
        else_div = False
        if expr.else_expr is not None:
            else_ty = self.check_expr(expr.else_expr, expected)
            else_state = copy.deepcopy(self.state)
            else_borrows = list(self.borrows)
            else_used = set(self.used)
        else:
            else_state = base_state
            else_borrows = base_borrows
            else_used = base_used
        self.state = base_state
        self.borrows = base_borrows
        self.used = base_used
        del self.scopes[base_scope_len:]
        # Merge states.
        for name in set(base_state) | set(then_state) | set(else_state):
            if name not in base_state:
                continue
            a = then_state.get(name, [True, False])
            b = else_state.get(name, [True, False])
            self.state[name] = [a[0] and b[0], a[1] or b[1]]
        for b in then_borrows + else_borrows:
            if b not in self.borrows:
                self.borrows.append(b)
        self.used |= then_used | else_used
        if expr.else_expr is None:
            self.check_assignable(then_ty, UNIT, expr.then_block.span, None, quiet=False)
            return UNIT
        if then_ty.kind == "never":
            result = else_ty
        elif else_ty.kind == "never":
            result = then_ty
        else:
            result = then_ty
            self.check_assignable(else_ty, then_ty, expr.else_expr.span, expr.else_expr)
        if expected is not None:
            self.check_assignable(result, expected, expr.span, expr)
        return result

    def check_match(self, expr: ast.MatchExpr, expected: Type | None) -> Type:
        scrut_ty = self.check_expr(expr.scrutinee)
        place = self.place_of(expr.scrutinee)
        if expr.take:
            if place is None:
                self.error("E0307", "`match (take ...)` requires a place", expr.scrutinee.span)
            else:
                self._check_place(place, "move", expr.scrutinee.span)
        elif place is not None:
            self._check_place(place, "borrow_shared", expr.scrutinee.span)
            self.borrows.append(
                Borrow(place.root, "shared", expr.scrutinee.span.start, expr.span.end, expr.span)
            )
        base_state = copy.deepcopy(self.state)
        base_borrows = list(self.borrows)
        base_used = set(self.used)
        base_scope_len = len(self.scopes)
        arm_types: list[Type] = []
        all_div = True
        patterns: list[ast.Pattern] = []
        pattern_narrow: dict[str, Type] = {}
        for arm in expr.arms:
            self.state = copy.deepcopy(base_state)
            self.borrows = list(base_borrows)
            self.used = set(base_used)
            del self.scopes[base_scope_len:]
            self.scopes.append({})
            self._check_pattern(arm.pattern, scrut_ty)
            if arm.guard is not None:
                gty = self.check_expr(arm.guard, BOOL)
                self.check_assignable(gty, BOOL, arm.guard.span, arm.guard)
            body_ty = self.check_expr(arm.body, expected)
            arm_types.append(body_ty)
            patterns.append(arm.pattern)
            if arm.guard is not None:
                all_div = False
            arm_state = copy.deepcopy(self.state)
            arm_used = set(self.used)
            arm_borrows = list(self.borrows)
            # Merge the arm effect into the base conservatively.
            for name in base_state:
                if name in arm_state:
                    base_state[name][0] = base_state[name][0] and arm_state[name][0]
                    base_state[name][1] = base_state[name][1] or arm_state[name][1]
            base_used |= arm_used
            for b in arm_borrows:
                if b not in base_borrows:
                    base_borrows.append(b)
            self.scopes.pop()
            if body_ty.kind != "never":
                all_div = False
        self.state = base_state
        self.borrows = base_borrows
        self.used = base_used
        del self.scopes[base_scope_len:]
        result = UNIT
        non_never = [t for t in arm_types if t.kind != "never"]
        if non_never:
            result = non_never[0]
            for t in non_never[1:]:
                self.check_assignable(t, result, expr.span)
        if expected is not None and result.kind != "never":
            self.check_assignable(result, expected, expr.span, expr)
        self._check_exhaustive(scrut_ty, expr.arms, expr.span)
        if all_div:
            return NEVER
        return result

    def _check_pattern(self, pattern: ast.Pattern, ty: Type) -> None:
        ty = self._unwrap_view(ty)
        if isinstance(pattern, ast.WildcardPattern):
            return
        if isinstance(pattern, ast.BindingPattern):
            self._declare_pattern_name(pattern.name, ty, pattern.span, mutable=False)
            return
        if isinstance(pattern, ast.LiteralPattern):
            self.check_expr(pattern.value, ty)
            pattern.ty = ty
            return
        if isinstance(pattern, ast.RangePattern):
            self.check_expr(pattern.start, ty)
            self.check_expr(pattern.end, ty)
            if not (ty.is_numeric() or (ty.kind == "prim" and ty.name == "char")):
                self.error("E0201", "range patterns require integer or char types", pattern.span)
            pattern.ty = ty
            return
        if isinstance(pattern, ast.TuplePattern):
            if ty.kind != "tuple" or len(ty.args) != len(pattern.elems):
                self.error(
                    "E0214",
                    f"tuple pattern arity does not match `{display_type(ty)}`",
                    pattern.span,
                    expected={"arity": len(ty.args) if ty.kind == "tuple" else 0},
                    found={"arity": len(pattern.elems)},
                )
                return
            for p, t in zip(pattern.elems, ty.args):
                self._check_pattern(p, t)
            return
        if isinstance(pattern, ast.PathPattern):
            self._check_path_pattern(pattern, ty)
            return

    def _check_path_pattern(self, pattern: ast.PathPattern, ty: Type) -> None:
        path = pattern.path
        # Binding: a single unresolved lowercase identifier.
        if len(path) == 1 and pattern.fields is None and pattern.positional is None:
            name = path[0]
            if name in ("_",):
                return
            variant = self._find_variant(ty, name)
            if variant is not None:
                self._check_variant_pattern(pattern, ty, variant)
                return
            if self._type_like_pattern(name) and ty.kind == "unknown":
                target = self._type_pattern_type(name)
                if target is not None:
                    if pattern.positional is None or len(pattern.positional) != 1:
                        self.error("E0211", f"type pattern `{name}` requires one payload binding", pattern.span)
                    else:
                        self._check_pattern(pattern.positional[0], target)
                    return
            self._declare_pattern_name(name, ty, pattern.span, mutable=False)
            return
        # Type patterns for unknown: Text(t), Int(n), ...
        if ty.kind == "unknown" and len(path) == 1 and self._type_like_pattern(path[0]):
            target = self._type_pattern_type(path[0])
            if target is None:
                self.error("E0211", f"`{path[0]}` is not a valid type pattern", pattern.span)
                return
            if pattern.positional is None or len(pattern.positional) != 1:
                self.error("E0211", f"type pattern `{path[0]}` requires one payload binding", pattern.span)
                return
            self._check_pattern(pattern.positional[0], target)
            return
        # Enum variant path.
        variant = self._find_variant(ty, path[-1])
        if variant is not None:
            self._check_variant_pattern(pattern, ty, variant)
            return
        # Type-like pattern on unknown with named fields.
        if ty.kind == "unknown" and len(path) == 1 and self._type_like_pattern(path[0]):
            target = self._type_pattern_type(path[0])
            if target is not None and pattern.positional and len(pattern.positional) == 1:
                self._check_pattern(pattern.positional[0], target)
                return
        self.error(
            "E0211",
            f"pattern `{'.'.join(path)}` does not match `{display_type(ty)}`",
            pattern.span,
            expected={"type": display_type(ty)},
        )

    def _type_like_pattern(self, name: str) -> bool:
        return name in {
            "Text",
            "Int",
            "Float",
            "Bool",
            "Bytes",
            "List",
            "Map",
            "Null",
        }

    def _type_pattern_type(self, name: str) -> Type | None:
        return {
            "Text": TEXT,
            "Int": I64,
            "Float": F64,
            "Bool": BOOL,
            "Bytes": BYTES,
            "List": list_type(UNKNOWN),
            "Map": map_type(TEXT, UNKNOWN),
            "Null": UNIT,
        }.get(name)

    def _find_variant(self, ty: Type, name: str) -> VariantInfo | None:
        if ty.kind == "option":
            if name == "Some":
                return VariantInfo("Some", None, (ty.args[0],), Span("", 0, 0))
            if name == "None":
                return VariantInfo("None", None, (), Span("", 0, 0))
        if ty.kind == "result":
            if name == "Ok":
                return VariantInfo("Ok", None, (ty.args[0],), Span("", 0, 0))
            if name == "Err":
                return VariantInfo("Err", None, (ty.args[1],), Span("", 0, 0))
        if ty.kind == "enum":
            td = self.program.types.get(ty.name)
            if td is not None:
                v = td.variants.get(name)
                if v is not None:
                    subst = self._type_subst(td, ty)
                    fields = v.fields
                    if fields is not None:
                        fields = {
                            k: FieldInfo(k, substitute(f.ty, subst), f.pub, f.span)
                            for k, f in fields.items()
                        }
                    positional = (
                        tuple(substitute(t, subst) for t in v.positional)
                        if v.positional is not None
                        else None
                    )
                    return VariantInfo(v.name, fields, positional, v.span)
        return None

    def _check_variant_pattern(self, pattern: ast.PathPattern, ty: Type, variant: VariantInfo) -> None:
        if variant.fields is not None:
            if pattern.positional is not None:
                self.error("E0211", f"variant `{variant.name}` has named fields", pattern.span)
                return
            seen: set[str] = set()
            for fp in pattern.fields or []:
                if fp.name not in variant.fields:
                    self.error("E0203", f"variant `{variant.name}` has no field `{fp.name}`", fp.span)
                    continue
                seen.add(fp.name)
                fty = variant.fields[fp.name].ty
                if fp.pattern is None:
                    self._declare_pattern_name(fp.name, fty, fp.span, mutable=False)
                else:
                    self._check_pattern(fp.pattern, fty)
        elif variant.positional is not None:
            if pattern.fields is not None:
                self.error("E0211", f"variant `{variant.name}` has positional fields", pattern.span)
                return
            pats = pattern.positional or []
            if len(pats) != len(variant.positional):
                self.error(
                    "E0214",
                    f"variant `{variant.name}` expects {len(variant.positional)} pattern(s), found {len(pats)}",
                    pattern.span,
                )
            for p, t in zip(pats, variant.positional):
                self._check_pattern(p, t)
        else:
            if pattern.fields is not None or pattern.positional is not None:
                self.error("E0211", f"unit variant `{variant.name}` takes no fields", pattern.span)

    def _declare_pattern_name(self, name: str, ty: Type, span: Span, *, mutable: bool) -> Local:
        local = Local(name, ty, mutable, span, "pattern", False, None, 0, False, name.startswith("_"))
        self._declare(local, check_shadow=True)
        self.state[name] = [True, False]
        return local

    def _check_exhaustive(self, ty: Type, arms: list[ast.MatchArm], span: Span) -> None:
        ty = self._unwrap_view(ty)
        unguarded = [a.pattern for a in arms if a.guard is None]
        if any(isinstance(p, (ast.WildcardPattern, ast.BindingPattern)) for p in unguarded):
            return
        if any(isinstance(p, ast.PathPattern) and len(p.path) == 1 and p.path[0] not in ("None",) and
               p.fields is None and p.positional is None and p.path[0] not in self._type_like_patterns()
               for p in unguarded):
            # Single lowercase identifiers are bindings, which are irrefutable.
            for p in unguarded:
                if isinstance(p, ast.PathPattern) and len(p.path) == 1 and p.fields is None and p.positional is None:
                    if self._find_variant(ty, p.path[0]) is None and not self._type_like_pattern(p.path[0]):
                        return
        if ty.kind == "option":
            covered = {p.path[-1] for p in unguarded if isinstance(p, ast.PathPattern) and p.path}
            missing = [v for v in ("None", "Some") if v not in covered]
        elif ty.kind == "result":
            covered = {p.path[-1] for p in unguarded if isinstance(p, ast.PathPattern) and p.path}
            missing = [v for v in ("Ok", "Err") if v not in covered]
        elif ty.kind == "enum":
            td = self.program.types.get(ty.name)
            covered = {p.path[-1] for p in unguarded if isinstance(p, ast.PathPattern) and p.path}
            missing = [v for v in (td.variants if td else {}) if v not in covered]
        elif ty.kind == "prim" and ty.name == "bool":
            covered = set()
            for p in unguarded:
                if isinstance(p, ast.LiteralPattern) and isinstance(p.value, ast.BoolLit):
                    covered.add(p.value.value)
            missing = [str(v).lower() for v in (False, True) if v not in covered]
        elif ty.kind == "unknown":
            covered = set()
            wildcard = False
            for p in unguarded:
                if isinstance(p, ast.PathPattern) and len(p.path) == 1:
                    if self._type_like_pattern(p.path[0]):
                        covered.add(p.path[0])
            missing = [t for t in ("Null", "Bool", "Int", "Float", "Text", "Bytes", "List", "Map") if t not in covered]
            if not missing or covered:
                if len(missing) == 0:
                    return
        else:
            missing = ["_"]
        if missing:
            self.error(
                "E0204",
                "non-exhaustive match; missing " + ", ".join(missing),
                span,
                expected={"missing": missing},
                found={"covered": len(unguarded)},
                fixes=[],
            )

    def _type_like_patterns(self) -> set[str]:
        return {
            "Text",
            "Int",
            "Float",
            "Bool",
            "Bytes",
            "List",
            "Map",
            "Null",
        }

    # -- blocks/statements -------------------------------------------
    def check_block(
        self, block: ast.Block, expected: Type | None = None, *, new_scope: bool = True
    ) -> tuple[Type, bool]:
        scope_len = len(self.scopes)
        if new_scope:
            self.scopes.append({})
        state_names = set(self.state)
        diverged = False
        for stmt in block.statements:
            if diverged:
                self.error("E0115", "unreachable code", stmt.span, fixes=[Fix("remove unreachable code", 0.6, True, ())] if False else [])
            stmt_div = self.check_stmt(stmt)
            if stmt_div:
                diverged = True
        tail_ty: Type = UNIT
        if block.tail is not None:
            if diverged:
                self.error("E0115", "unreachable code", block.tail.span)
            tail_ty = self.check_expr(block.tail, expected)
            if tail_ty.kind == "never":
                diverged = True
        if new_scope:
            del self.scopes[scope_len:]
            for name in list(self.state):
                if name not in state_names:
                    self.state.pop(name, None)
        return (NEVER if diverged else tail_ty), diverged

    def check_stmt(self, stmt: ast.Stmt) -> bool:
        if isinstance(stmt, ast.LetStmt):
            self._check_let(stmt)
            return False
        if isinstance(stmt, ast.VarStmt):
            self._check_var(stmt)
            return False
        if isinstance(stmt, ast.AssignStmt):
            self._check_assign(stmt)
            return False
        if isinstance(stmt, ast.ExprStmt):
            ty = self.check_expr(stmt.expr)
            if isinstance(stmt.expr, ast.CallExpr):
                target = getattr(stmt.expr, "must_use", None)
                if target:
                    self.warning("W0102", "ignored `@must_use` result", stmt.span)
            return ty.kind == "never"
        if isinstance(stmt, ast.WhileStmt):
            cty = self.check_expr(stmt.cond, BOOL)
            self.check_assignable(cty, BOOL, stmt.cond.span, stmt.cond)
            base_state = copy.deepcopy(self.state)
            base_borrows = list(self.borrows)
            base_used = set(self.used)
            self.loop_depth += 1
            self.loop_breaks.append(False)
            self.check_block(stmt.body)
            self.loop_depth -= 1
            self.loop_breaks.pop()
            for name in base_state:
                if name in self.state:
                    base_state[name][1] = base_state[name][1] or self.state[name][1]
            used_after = set(self.used)
            self.state = base_state
            self.borrows = base_borrows
            self.used = base_used | used_after
            return False
        if isinstance(stmt, ast.ForStmt):
            self._check_for(stmt)
            return False
        if isinstance(stmt, ast.LoopStmt):
            base_state = copy.deepcopy(self.state)
            base_borrows = list(self.borrows)
            base_used = set(self.used)
            self.loop_depth += 1
            self.loop_breaks.append(False)
            self.check_block(stmt.body)
            had_break = self.loop_breaks.pop()
            self.loop_depth -= 1
            used_after = set(self.used)
            self.state = base_state
            self.borrows = base_borrows
            self.used = base_used | used_after
            return not had_break
        if isinstance(stmt, ast.ReturnStmt):
            if stmt.value is None:
                if self.ret_type.kind not in ("unit", "never", "error"):
                    self.error(
                        "E0209",
                        f"returning without a value from a function returning `{display_type(self.ret_type)}`",
                        stmt.span,
                    )
            else:
                ty = self.check_expr(stmt.value, self.ret_type)
                if self.ret_type.kind == "unit":
                    if ty.kind not in ("unit", "never"):
                        self.error("E0201", "function returns unit but a value was returned", stmt.span)
                else:
                    self.check_assignable(ty, self.ret_type, stmt.value.span, stmt.value)
                if ty.kind == "view":
                    self.error("E0304", "cannot return a view", stmt.value.span)
                self._move_if_place(stmt.value, "return")
            return True
        if isinstance(stmt, ast.BreakStmt):
            if self.loop_depth == 0:
                self.error("E0001", "`break` outside a loop", stmt.span)
            else:
                self.loop_breaks[-1] = True
            return True
        if isinstance(stmt, ast.ContinueStmt):
            if self.loop_depth == 0:
                self.error("E0001", "`continue` outside a loop", stmt.span)
            return True
        if isinstance(stmt, ast.AssumeStmt):
            if not self.in_property:
                self.error("E0409", "`assume` is only valid in a property test", stmt.span)
            ty = self.check_expr(stmt.expr, BOOL)
            self.check_assignable(ty, BOOL, stmt.expr.span, stmt.expr)
            return False
        return False

    def _check_let(self, stmt: ast.LetStmt) -> None:
        init_ty: Type | None = None
        declared: Type | None = None
        if stmt.ty is not None:
            declared = self.resolve_type(stmt.ty, self.module, self.type_param_env)
        view_info: tuple[ast.Expr, Place] | None = None
        if stmt.init is not None:
            if isinstance(stmt.init, ast.UnaryExpr) and stmt.init.op == "&":
                place = self.place_of(stmt.init.expr)
                if place is not None:
                    borrow_local = place.local or self.lookup_local(place.root)
                    if borrow_local is not None and (borrow_local.is_view or borrow_local.ty.kind == "view"):
                        self.error("E0309", "cannot borrow a view again", stmt.init.span)
                    view_info = (stmt.init.expr, place)
                    self._check_place(place, "borrow_shared", stmt.init.span)
                    init_ty = view_type(place.ty)
                else:
                    init_ty = self.check_expr(stmt.init, declared)
            else:
                init_ty = self.check_expr(stmt.init, declared)
            if declared is None:
                declared = init_ty
            else:
                self.check_assignable(init_ty, declared, stmt.init.span, stmt.init)
        if declared is None:
            self.error(
                "E0205",
                "cannot infer a type for this binding; add an annotation",
                stmt.span,
            )
            declared = ERROR_TYPE
        names: list[tuple[str, Type, Span]] = []
        if isinstance(stmt.pattern, ast.WildcardPattern):
            pass
        elif isinstance(stmt.pattern, ast.BindingPattern):
            names.append((stmt.pattern.name, declared, stmt.pattern.span))
        elif isinstance(stmt.pattern, ast.PathPattern) and len(stmt.pattern.path) == 1 and stmt.pattern.fields is None and stmt.pattern.positional is None:
            names.append((stmt.pattern.path[0], declared, stmt.pattern.span))
        elif isinstance(stmt.pattern, ast.TuplePattern):
            if declared.kind != "tuple" or len(declared.args) != len(stmt.pattern.elems):
                self.error("E0214", "tuple pattern arity mismatch", stmt.pattern.span)
            else:
                for p, t in zip(stmt.pattern.elems, declared.args):
                    pname = _pattern_binding_name(p)
                    if pname is not None:
                        names.append((pname, t, p.span))
                    elif isinstance(p, ast.WildcardPattern):
                        pass
                    else:
                        self.error("E0201", "only identifiers are supported in let patterns", p.span)
        else:
            self.error("E0201", "invalid `let` pattern", stmt.pattern.span)
        is_view = init_ty.kind == "view" if init_ty else False
        if is_view and not (stmt.init is not None and isinstance(stmt.init, ast.UnaryExpr) and stmt.init.op == "&"):
            self.error("E0309", "a view cannot be rebound to another local", stmt.span)
        for name, ty, span in names:
            local = Local(
                name,
                ty,
                False,
                span,
                "local",
                is_view,
                view_info[1].root if is_view and view_info else None,
                0,
                False,
                name.startswith("_"),
                deferred_init=(stmt.init is None and not is_view),
            )
            if is_view and view_info is not None:
                local.view_end = self.last_use.get(name, stmt.span.end)
                self.borrows.append(
                    Borrow(
                        view_info[1].root,
                        "shared",
                        stmt.init.span.start if stmt.init else stmt.span.start,
                        local.view_end,
                        stmt.init.span if stmt.init else stmt.span,
                        name,
                    )
                )
            self._declare(local)
            self.state[name] = [stmt.init is not None, False]
        if stmt.init is not None and not is_view:
            # Constructing a value from a place moves a move-only source.
            self._move_if_place(stmt.init, "let")

    def _check_var(self, stmt: ast.VarStmt) -> None:
        declared: Type | None = None
        if stmt.ty is not None:
            declared = self.resolve_type(stmt.ty, self.module, self.type_param_env)
        init_ty = None
        if stmt.init is not None:
            init_ty = self.check_expr(stmt.init, declared)
            if declared is None:
                declared = init_ty
            else:
                self.check_assignable(init_ty, declared, stmt.init.span, stmt.init)
        if declared is None:
            self.error("E0205", "cannot infer a type for this variable; add an annotation", stmt.span)
            declared = ERROR_TYPE
        local = Local(
            stmt.name,
            declared,
            True,
            stmt.span,
            "local",
            False,
            None,
            0,
            False,
            stmt.name.startswith("_"),
        )
        self._declare(local)
        self.state[stmt.name] = [stmt.init is not None, False]
        if stmt.init is not None:
            self._move_if_place(stmt.init, "let")

    def _check_assign(self, stmt: ast.AssignStmt) -> None:
        place = self.place_of(stmt.target)
        if place is None:
            self.error("E0308", "assignment target is not a place", stmt.target.span)
            self.check_expr(stmt.value)
            return
        local = place.local or self.lookup_local(place.root)
        if local is not None and local.is_view:
            self.error("E0309", "a view cannot be rebound", stmt.target.span)
        state = self._local_state(place.root)
        if not state[0]:
            # Assignment initializes an uninitialized local.
            mode = "init"
        else:
            mode = "mutate"
        self._check_place(place, mode, stmt.target.span)
        if stmt.op == "=":
            value_ty = self.check_expr(stmt.value, place.ty)
            view_value = value_ty.kind == "view"
            if view_value:
                self.error("E0310", "a view cannot be stored", stmt.value.span)
            self.check_assignable(value_ty, place.ty, stmt.value.span, stmt.value)
            self._move_if_place(stmt.value, "assign")
        else:
            op = stmt.op[:-1]
            if not state[0]:
                self.error("E0302", f"`{place.root}` is used before initialization", stmt.target.span)
            elif state[1]:
                self.error("E0301", f"`{place.root}` is used after move", stmt.target.span)
            rhs_ty = self.check_expr(stmt.value, place.ty)
            self.check_assignable(rhs_ty, place.ty, stmt.value.span, stmt.value)
            if not place.ty.is_numeric():
                self.error(
                    "E0201",
                    f"operator `{stmt.op}` requires a numeric place",
                    stmt.span,
                )
            self._move_if_place(stmt.value, "read")
        self.state[place.root] = [True, False]

    def _check_for(self, stmt: ast.ForStmt) -> None:
        iter_ty = self.check_expr(stmt.iter)
        place = self.place_of(stmt.iter)
        elem_ty: Type
        if iter_ty.kind in ("slice", "array", "list"):
            elem_ty = iter_ty.args[0]
        elif iter_ty.kind == "error":
            elem_ty = ERROR_TYPE
        else:
            self.error(
                "E0201",
                f"`for` requires an iterable slice, found `{display_type(iter_ty)}`",
                stmt.iter.span,
            )
            elem_ty = ERROR_TYPE
        mode = stmt.mode
        if mode == "take":
            if place is None:
                self.error("E0307", "`for (take ...)` requires a place", stmt.iter.span)
            else:
                self._check_place(place, "move", stmt.iter.span)
        elif mode == "inout":
            if place is None:
                self.error("E0308", "`for (inout ...)` requires a place", stmt.iter.span)
            else:
                self._check_place(place, "borrow_exclusive", stmt.iter.span)
                self.borrows.append(
                    Borrow(place.root, "exclusive", stmt.iter.span.start, stmt.span.end, stmt.span)
                )
        else:
            if place is not None:
                self._check_place(place, "borrow_shared", stmt.iter.span)
                self.borrows.append(
                    Borrow(place.root, "shared", stmt.iter.span.start, stmt.span.end, stmt.span)
                )
        base_state = copy.deepcopy(self.state)
        base_borrows = list(self.borrows)
        base_used = set(self.used)
        self.loop_depth += 1
        self.loop_breaks.append(False)
        self.scopes.append({})
        if isinstance(stmt.pattern, ast.WildcardPattern):
            pass
        elif isinstance(stmt.pattern, ast.BindingPattern):
            local = self._declare_pattern_name(
                stmt.pattern.name, elem_ty, stmt.pattern.span, mutable=(mode == "inout")
            )
        elif isinstance(stmt.pattern, ast.PathPattern) and len(stmt.pattern.path) == 1 and stmt.pattern.fields is None and stmt.pattern.positional is None:
            self._declare_pattern_name(
                stmt.pattern.path[0], elem_ty, stmt.pattern.span, mutable=(mode == "inout")
            )
        elif isinstance(stmt.pattern, ast.TuplePattern):
            if elem_ty.kind == "tuple":
                for p, t in zip(stmt.pattern.elems, elem_ty.args):
                    if isinstance(p, ast.BindingPattern):
                        self._declare_pattern_name(p.name, t, p.span, mutable=(mode == "inout"))
            else:
                self.error("E0214", "tuple pattern requires a tuple element type", stmt.pattern.span)
        else:
            self.error("E0201", "unsupported `for` pattern", stmt.pattern.span)
        self.check_block(stmt.body, new_scope=False)
        self.scopes.pop()
        self.loop_depth -= 1
        self.loop_breaks.pop()
        for name in base_state:
            if name in self.state:
                base_state[name][1] = base_state[name][1] or self.state[name][1]
        used_after = set(self.used)
        self.state = base_state
        self.borrows = base_borrows
        self.used = base_used | used_after

    def _move_if_place(self, expr: ast.Expr, context: str) -> None:
        place = self.place_of(expr)
        if place is None:
            return
        if self._copy_type(place.ty):
            self._check_place(place, "read", expr.span)
            return
        if context == "return":
            if place.ty.kind == "view":
                self.error("E0304", "cannot return a view", expr.span)
                return
            self._check_place(place, "move", expr.span)
        elif context == "let":
            self._check_place(place, "move", expr.span)
        elif context == "assign":
            self._check_place(place, "move", expr.span)
        elif context == "read":
            self._check_place(place, "read", expr.span)
        else:
            self._check_place(place, "read", expr.span)

    # -- path and call resolution ------------------------------------
    def resolve_path(self, expr: ast.PathExpr, *, emit: bool = True) -> PathResolution:
        path = expr.path
        if not path:
            return PathResolution("error", ERROR_TYPE)
        first = path[0]
        # Local values, including field chains.
        local = self.lookup_local(first) if first != "self" else self.lookup_local("self")
        if local is not None:
            ty = local.ty if len(path) == 1 else self._unwrap_view(local.ty)
            for seg in path[1:]:
                fty = self.field_type(ty, seg, expr.span, optional=False, emit=emit)
                if fty is None:
                    return PathResolution("error", ERROR_TYPE, local=local)
                ty = fty
            state = self._local_state(local.name)
            if not state[0] and emit:
                self.error("E0302", f"`{local.name}` is used before initialization", expr.span)
            elif state[1] and emit:
                self.error("E0301", f"`{local.name}` is used after move", expr.span)
            if emit:
                self._mark_used(local.name)
            expr.path_kind = "local"
            expr.path_local = local
            return PathResolution("local", ty, local=local)
        # Contract pseudo-values.
        if self.in_contract:
            if first == "result" and len(path) == 1:
                if self.contract_kind != "ensures":
                    if emit:
                        self.error("E0411", "`result` is only valid in an ensures clause", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                return PathResolution("result", self.ret_type)
            if first == "old":
                if emit:
                    self.error("E0410", "`old(...)` is only valid in an ensures clause", expr.span)
                return PathResolution("error", ERROR_TYPE)
        # Singular prelude.
        if len(path) == 1:
            name = first
            if name in BUILTIN_CONSTANTS:
                expr.path_kind = "builtin_const"
                return PathResolution("builtin_const", BUILTIN_CONSTANTS[name], obj=name)
            if name in BUILTIN_FUNCTIONS:
                bf = BUILTIN_FUNCTIONS[name]
                ty = fn_type(bf.params, bf.ret)
                expr.path_kind = "builtin_fn"
                expr.path_obj = bf
                return PathResolution("builtin_fn", ty, obj=bf)
            if self.module is not None and name in self.module.symbols:
                sym = self.module.symbols[name]
                return self._symbol_resolution(expr, sym, name, emit=emit)
            if self.module is not None and name in self.module.import_targets:
                if emit:
                    self.error("E0102", f"module `{name}` cannot be used as a value", expr.span)
                return PathResolution("error", ERROR_TYPE)
            if name in self.program.types or name in self._builtin_types:
                td = self.program.types.get(name)
                if td is not None:
                    if emit:
                        self.error("E0102", f"type `{name}` cannot be used as a value", expr.span)
                    return PathResolution("type", Type(td.kind, td.name), obj=td)
            if name in self.program.functions:
                return self._symbol_resolution(expr, self.program.functions[name], name, emit=emit)
            if emit:
                self.error(
                    "E0102",
                    f"unknown symbol `{name}`",
                    expr.span,
                    expected={"symbol": name},
                )
            return PathResolution("error", ERROR_TYPE)
        # Multi-segment: module-qualified path, enum variant, or type static.
        # Foreign module: fastmath.fast_sqrt.
        if self.module is not None and first in self.module.symbols:
            sym = self.module.symbols[first]
            if isinstance(sym, ForeignInfo):
                if len(path) != 2:
                    if emit:
                        self.error("E0102", f"unknown symbol `{'.'.join(path)}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                fn = sym.functions.get(path[1])
                if fn is None:
                    if emit:
                        self.error("E0102", f"foreign module `{sym.name}` has no function `{path[1]}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                return PathResolution("foreign_fn", fn_type([p.ty for p in fn.params], fn.ret), obj=fn)
            if isinstance(sym, TypeDef):
                return self._type_member_resolution(expr, sym, path[1:], emit=emit)
        # Full module path prefix.
        if self.module is not None:
            for i in range(len(path) - 1, 0, -1):
                module_name = ".".join(path[:i])
                target = self._resolve_module_name(module_name, self.module)
                if target is None:
                    continue
                tmod = self.program.modules.get(target)
                if tmod is None:
                    continue
                rest = path[i:]
                if target != self.module.name:
                    self.module.used_imports.add(path[0] if path[0] in self.module.import_targets else tmod.name.split(".")[-1])
                if not rest:
                    if emit:
                        self.error("E0102", f"module `{module_name}` cannot be used as a value", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                sym = tmod.symbols.get(rest[0])
                if sym is None:
                    if emit:
                        self.error("E0102", f"module `{target}` has no symbol `{rest[0]}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                if target != self.module.name and not getattr(sym, "pub", False):
                    if emit:
                        self.error("E0111", f"`{rest[0]}` is private to module `{target}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                if isinstance(sym, TypeDef):
                    return self._type_member_resolution(expr, sym, rest[1:], emit=emit)
                if len(rest) > 1:
                    if emit:
                        self.error("E0102", f"unknown symbol `{'.'.join(path)}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                return self._symbol_resolution(expr, sym, rest[0], emit=emit)
        # Import alias binding.
        if self.module is not None and first in self.module.import_targets:
            target = self.module.import_targets[first]
            tmod = self.program.modules.get(target)
            if tmod is not None:
                self.module.used_imports.add(first)
                rest = path[1:]
                if not rest:
                    if emit:
                        self.error("E0102", f"module `{target}` cannot be used as a value", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                sym = tmod.symbols.get(rest[0])
                if sym is None:
                    if emit:
                        self.error("E0102", f"module `{target}` has no symbol `{rest[0]}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                if target != self.module.name and not getattr(sym, "pub", False):
                    if emit:
                        self.error("E0111", f"`{rest[0]}` is private to module `{target}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                if isinstance(sym, TypeDef):
                    if target != self.module.name and not sym.pub and emit:
                        self.error("E0111", f"type `{sym.short}` is private to module `{target}`", expr.span)
                    return self._type_member_resolution(expr, sym, rest[1:], emit=emit)
                if len(rest) > 1:
                    if emit:
                        self.error("E0102", f"unknown symbol `{'.'.join(path)}`", expr.span)
                    return PathResolution("error", ERROR_TYPE)
                if target != self.module.name:
                    pub = getattr(sym, "pub", False)
                    if not pub and emit:
                        self.error("E0111", f"`{rest[0]}` is private to module `{target}`", expr.span)
                return self._symbol_resolution(expr, sym, rest[0], emit=emit)
        # Prelude type member (List.new, etc.) is handled by calls.
        if first in self.program.types or first in self._builtin_types:
            td = self.program.types.get(first)
            if td is not None:
                return self._type_member_resolution(expr, td, path[1:], emit=emit)
        if emit:
            self.error("E0102", f"unknown symbol `{'.'.join(path)}`", expr.span)
        return PathResolution("error", ERROR_TYPE)

    def _symbol_resolution(self, expr: ast.PathExpr, sym, name: str, *, emit: bool) -> PathResolution:
        if isinstance(sym, FnInfo):
            expr.path_kind = "function"
            expr.path_obj = sym
            if sym.attrs and any(a.name == "deprecated" for a in sym.attrs):
                self.warning("W0101", f"`{name}` is deprecated", expr.span)
            return PathResolution("function", fn_type([p.ty for p in sym.params], sym.ret), obj=sym)
        if isinstance(sym, ConstInfo):
            expr.path_kind = "const"
            expr.path_obj = sym
            if self.fn is not None:
                self._record_call_target_name(sym.qualified)
            return PathResolution("const", sym.ty, obj=sym)
        if isinstance(sym, TypeDef):
            if emit:
                self.error("E0102", f"type `{name}` cannot be used as a value", expr.span)
            return PathResolution("type", Type(sym.kind, sym.name), obj=sym)
        return PathResolution("error", ERROR_TYPE)

    def _type_member_resolution(
        self, expr: ast.PathExpr, td: TypeDef, rest: list[str], *, emit: bool
    ) -> PathResolution:
        if not rest:
            return PathResolution("type", Type(td.kind, td.name), obj=td)
        member = rest[0]
        # Enum variant.
        variant = td.variants.get(member)
        if variant is not None:
            enum_ty = enum_type(td.name, tuple(type_param(p) for p in td.type_params))
            if variant.fields is not None or variant.positional is not None:
                ctor_ty = enum_ty
            else:
                ctor_ty = enum_ty
            if len(rest) > 1:
                if emit:
                    self.error("E0102", f"variant `{member}` has no member `{rest[1]}`", expr.span)
                return PathResolution("error", ERROR_TYPE)
            expr.path_kind = "variant"
            expr.path_obj = (td, variant)
            return PathResolution("variant", ctor_ty, obj=(td, variant), variant_owner=enum_ty)
        # Built-in interface method/static type member.
        methods = INTERFACE_METHODS.get(td.short)
        if methods and member in methods:
            return PathResolution("static_method", ERROR_TYPE, obj=(td, methods[member]))
        # Builtin static constructors.
        if td.builtin and td.short in STATIC_METHODS and member in STATIC_METHODS[td.short]:
            return PathResolution("static_method", ERROR_TYPE, obj=(td, STATIC_METHODS[td.short][member]))
        if emit:
            self.error("E0102", f"type `{td.short}` has no member `{member}`", expr.span)
        return PathResolution("error", ERROR_TYPE)

    def _record_call_target(self, res: PathResolution) -> None:
        if isinstance(res.obj, FnInfo):
            self._record_call_target_name(res.obj.qualified)

    def _record_call_target_name(self, target: str) -> None:
        if self.fn is not None:
            self.function_call_sites.setdefault(self.fn.qualified, []).append((target, Span("", 0, 0)))
            self.program.call_graph.setdefault(self.fn.qualified, set()).add(target)
            self.program.callers.setdefault(target, set()).add(self.fn.qualified)

    def _record_capability(self, fn: str, cap: str) -> None:
        self.function_direct_caps.setdefault(fn, set()).add(cap)

    def _infer_path_type(self, path: list[str]) -> tuple[str, object] | None:
        """Classify a dotted path without emitting diagnostics or changing state."""
        if not path:
            return None
        first = path[0]
        local = self.lookup_local(first) if first != "self" else self.lookup_local("self")
        if local is not None:
            ty = local.ty if len(path) == 1 else self._unwrap_view(local.ty)
            for seg in path[1:]:
                fty = self.field_type(ty, seg, Span("", 0, 0), optional=False, emit=False)
                if fty is None:
                    return None
                ty = fty
            return ("value", ty)
        if self.module is not None and first in self.module.symbols:
            sym = self.module.symbols[first]
            if isinstance(sym, ForeignInfo):
                return ("foreign", sym)
            if isinstance(sym, TypeDef):
                return ("type", sym)
            if isinstance(sym, FnInfo):
                return ("function", sym)
            if isinstance(sym, ConstInfo):
                return ("value", sym.ty)
        if first in self._builtin_types or first in self.program.types:
            return ("type", self.program.types.get(first))
        if self.module is not None:
            for i in range(len(path), 0, -1):
                name = ".".join(path[:i])
                target = self._resolve_module_name(name, self.module)
                if target is not None:
                    tmod = self.program.modules.get(target)
                    if tmod is None:
                        continue
                    rest = path[i:]
                    if target != self.module.name and path[0] in self.module.import_targets:
                        self.module.used_imports.add(path[0])
                    if not rest:
                        return ("module", tmod)
                    sym = tmod.symbols.get(rest[0])
                    if sym is None:
                        return None
                    if isinstance(sym, TypeDef):
                        return ("type", sym)
                    if isinstance(sym, ForeignInfo):
                        return ("foreign", sym)
                    if isinstance(sym, FnInfo):
                        return ("function", sym)
                    if isinstance(sym, ConstInfo):
                        return ("value", sym.ty)
                    return ("module", tmod)
        return None

    def lookup_method(self, ty: Type, name: str) -> tuple[object, str, Type] | None:
        ty = self._unwrap_view(ty)
        if ty.kind == "typeparam" and self.fn is not None:
            for bound in self.fn.bounds.get(ty.name, []):
                td = self.program.types.get(bound)
                if td is None:
                    td = self.program.types.get(short_name(bound))
                if td is not None and name in td.methods:
                    fn = td.methods[name]
                    mode = fn.params[0].mode if fn.params and fn.params[0].name == "self" else "shared"
                    if mode == "take":
                        return None
                    return (fn, mode or "shared", interface_type(td.name))
                methods = INTERFACE_METHODS.get(short_name(bound))
                if methods and name in methods:
                    m = methods[name]
                    return (m, m.receiver_mode, interface_type(bound))
        if ty.kind == "dyn":
            td = self.program.types.get(ty.name)
            if td is not None and name in td.methods:
                fn = td.methods[name]
                mode = fn.params[0].mode if fn.params and fn.params[0].name == "self" else "shared"
                if mode == "take":
                    return None
                return (fn, mode or "shared", interface_type(td.name))
        if ty.kind == "interface":
            td = self.program.types.get(ty.name)
            if td is not None and name in td.methods:
                fn = td.methods[name]
                mode = fn.params[0].mode if fn.params and fn.params[0].name == "self" else "shared"
                return (fn, mode or "shared", ty)
            methods = INTERFACE_METHODS.get(short_name(ty.name))
            if methods and name in methods:
                m = methods[name]
                return (m, m.receiver_mode, ty)
            return None
        if ty.kind in ("struct", "enum", "caps", "prim"):
            td = self._typedef_of(ty)
            if td is not None and name in td.methods:
                fn = td.methods[name]
                mode = fn.params[0].mode if fn.params and fn.params[0].name == "self" else "shared"
                return (fn, mode or "shared", ty)
            if ty.kind == "prim" and ty.name == "Text":
                m = TYPE_METHODS.get("prim", {}).get(name) or _text_method(name)
                if m is not None:
                    return (m, m.receiver_mode, ty)
            if ty.kind == "prim" and ty.name == "Bytes":
                m = _bytes_method(name)
                if m is not None:
                    return (m, m.receiver_mode, ty)
            if td is not None and td.builtin:
                methods = STATIC_METHODS.get(td.short, {})
                if name in methods:
                    m = methods[name]
                    return (m, "shared", ty)
                if td.short == "Scope":
                    m = TYPE_METHODS.get("scope", {}).get(name)
                    if m is not None:
                        return (m, "shared", ty)
            return None
        if ty.kind in ("option", "result", "list", "map", "set", "slice", "array", "task", "future", "struct"):
            table = TYPE_METHODS.get(ty.kind, {})
            if ty.kind == "struct" and ty.name == "Scope":
                table = TYPE_METHODS.get("scope", {})
            m = table.get(name)
            if m is not None:
                return (m, m.receiver_mode, ty)
            return None
        return None

    def _method_signature(
        self,
        method: object,
        receiver_ty: Type,
        expected: Type | None,
        args: list[ast.CallArg] | None = None,
    ) -> tuple[list[Type], Type, dict[str, Type]] | None:
        if isinstance(method, BuiltinMethod):
            subst: dict[str, Type] = {}
            names = {
                "list": ("T",),
                "set": ("T",),
                "slice": ("T",),
                "array": ("T",),
                "map": ("K", "V"),
                "option": ("T",),
                "result": ("T", "E"),
                "task": ("T",),
                "future": ("T",),
            }.get(receiver_ty.kind, ())
            for name, arg in zip(names, receiver_ty.args):
                subst[name] = arg
            if expected is not None:
                unify(method.ret, expected, subst)
            for arg, pty in zip(args or [], method.params):
                if contains_type_param(pty):
                    aty = self._peek_type(arg.expr)
                    unify(pty, aty, subst)
            if expected is not None:
                unify(method.ret, expected, subst)
            params = [substitute(p, subst) for p in method.params]
            ret = substitute(method.ret, subst)
            return params, ret, subst
        if isinstance(method, FnInfo):
            td = self._typedef_of(receiver_ty)
            subst: dict[str, Type] = {}
            if td is not None:
                subst.update(self._type_subst(td, receiver_ty))
            if expected is not None and method.type_params:
                unify(method.ret, expected, subst)
            for arg, p in zip(args or [], method.params[1:]):
                if contains_type_param(p.ty):
                    aty = self._peek_type(arg.expr)
                    unify(p.ty, aty, subst)
            params = [substitute(p.ty, subst) for p in method.params[1:]]
            ret = substitute(method.ret, subst)
            return params, ret, subst
        return None

    def check_call(self, call: ast.CallExpr, expected: Type | None) -> Type:
        callee = call.callee
        if isinstance(callee, ast.PathExpr):
            if callee.path and self.lookup_local(callee.path[0]) is not None:
                self._mark_used(callee.path[0])
            path = callee.path
            if self.in_contract and path and path[0] == "result" and len(path) >= 2:
                if self.contract_kind != "ensures":
                    self.error("E0411", "`result` is only valid in an ensures clause", callee.span)
                found = self.lookup_method(self.ret_type, path[-1])
                if found is None:
                    self.error("E0102", f"`{display_type(self.ret_type)}` has no method `{path[-1]}`", callee.span)
                    return ERROR_TYPE
                sig = self._method_signature(found[0], self.ret_type, expected, call.args)
                if sig is None:
                    return ERROR_TYPE
                params, ret, _ = sig
                self._check_args(call.args, [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(params)], call.span, generic=False)
                call.resolved_kind = "contract_method"
                call.method = found[0]
                return ret
            # Contract pseudo-call.
            if self.in_contract and path == ["old"]:
                if self.contract_kind != "ensures":
                    self.error("E0410", "`old(...)` is only valid in an ensures clause", call.span)
                if len(call.args) != 1:
                    self.error("E0208", "`old` takes exactly one argument", call.span)
                ty = self.check_expr(call.args[0].expr) if call.args else ERROR_TYPE
                call.resolved_kind = "old"
                return ty
            if len(path) == 1 and path[0] in BUILTIN_FUNCTIONS:
                return self._check_builtin_call(call, BUILTIN_FUNCTIONS[path[0]], expected)
            if len(path) == 1 and path == ["None"]:
                self.error("E0208", "`None` is not callable", call.span)
                return ERROR_TYPE
            # Method on a value/place.
            if len(path) >= 2:
                first = path[0]
                classed = self._infer_path_type(path[:-1])
                if classed is not None and classed[0] == "value":
                    recv_ty = classed[1]  # type: ignore[assignment]
                    return self._check_method_call(call, path[:-1], path[-1], recv_ty, expected)
                if classed is not None and classed[0] == "type":
                    return self._check_static_call(call, classed[1], path[-1], expected)
                if classed is not None and classed[0] == "foreign":
                    fi = classed[1]
                    return self._check_foreign_call(call, fi, path[-1])
                if classed is not None and classed[0] == "function":
                    # A qualified free function path.
                    res = self.resolve_path(callee)
                    if isinstance(res.obj, FnInfo):
                        return self._check_free_call(call, res.obj, expected)
                    return ERROR_TYPE
                if first in self.module.symbols if self.module else False:
                    sym = self.module.symbols[first]
                    if isinstance(sym, TypeDef):
                        return self._check_static_call(call, sym, path[-1], expected)
                # Imported module-qualified free function or foreign function.
                res = self.resolve_path(callee)
                if isinstance(res.obj, FnInfo):
                    return self._check_free_call(call, res.obj, expected)
                if res.kind == "variant":
                    return self._check_variant_call(call, res, expected)
                if res.kind == "static_method":
                    return self._check_static_member_call(call, res, expected)
                return ERROR_TYPE
            # Single-segment free function, static, builtin constant, local fn.
            res = self.resolve_path(callee)
            if isinstance(res.obj, FnInfo):
                return self._check_free_call(call, res.obj, expected, mode_required=True)
            if isinstance(res.obj, BuiltinFn):
                return self._check_builtin_call(call, res.obj, expected)
            if res.kind == "local":
                fty = res.ty
                if fty.kind == "fn":
                    return self._check_indirect_call(call, fty, expected)
                self.error("E0201", f"`{'.'.join(path)}` is not callable", callee.span)
                return ERROR_TYPE
            if res.kind == "variant":
                return self._check_variant_call(call, res, expected)
            if res.kind == "static_method":
                return self._check_static_member_call(call, res, expected)
            if res.kind == "builtin_const":
                self.error("E0201", f"`{'.'.join(path)}` is not callable", callee.span)
                return ERROR_TYPE
            return ERROR_TYPE
        if isinstance(callee, ast.FieldExpr) and not callee.optional:
            if isinstance(callee.base, ast.PathExpr) and callee.base.path:
                self._mark_used(callee.base.path[0])
            recv_ty = self.check_expr(callee.base)
            found = self.lookup_method(recv_ty, callee.name)
            if found is None:
                self.error(
                    "E0102",
                    f"`{display_type(recv_ty)}` has no method `{callee.name}`",
                    callee.span,
                    expected={"method": callee.name},
                    found={"type": display_type(recv_ty)},
                )
                return ERROR_TYPE
            method, mode, owner_ty = found
            if isinstance(method, FnInfo) and self.module is not None and method.module not in ("", self.module.name) and not method.pub:
                self.error("E0111", f"method `{callee.name}` is private to module `{method.module}`", callee.span)
            place = self.place_of(callee.base)
            if place is not None:
                self._mark_used(place.root)
            receiver_borrow = None
            if mode == "inout":
                if place is None:
                    self.error("E0308", "mutable method requires a place receiver", callee.span)
                else:
                    self._check_place(place, "mutate", callee.span)
                    receiver_borrow = Borrow(place.root, "exclusive", callee.span.start, call.span.end, callee.span)
                    self.borrows.append(receiver_borrow)
            elif mode == "take":
                if place is None:
                    self.error("E0307", "`take self` method requires a place receiver", callee.span)
                else:
                    self._check_place(place, "move", callee.span)
            elif place is not None:
                self._check_place(place, "read", callee.span)
            sig = self._method_signature(method, recv_ty, expected, call.args)
            if sig is None:
                return ERROR_TYPE
            params, ret, _ = sig
            self._check_args(call.args, [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(params)], call.span, generic=isinstance(method, FnInfo), allow_bytes=(callee.name == "write_text" and recv_ty.name in ("Fs", "FakeFs")))
            if receiver_borrow is not None and receiver_borrow in self.borrows:
                self.borrows.remove(receiver_borrow)
            call.resolved_kind = "method"
            call.method = method
            call.receiver = callee.base
            call.owner_type = owner_ty
            if isinstance(method, FnInfo):
                self._record_call_target_name(method.qualified)
                if any(a.name == "must_use" for a in method.attrs):
                    call.must_use = True
            return ret
        if isinstance(callee, ast.FieldExpr) and callee.optional:
            recv = self.check_expr(callee.base)
            inner = recv.args[0] if recv.kind == "option" else recv
            found = self.lookup_method(inner, callee.name)
            if found is None:
                self.error("E0102", f"`{display_type(inner)}` has no method `{callee.name}`", callee.span)
                return ERROR_TYPE
            sig = self._method_signature(found[0], inner, expected, call.args)
            if sig is None:
                return ERROR_TYPE
            params, ret, _ = sig
            self._check_args(call.args, [ParamInfo(f"arg{i}", None, p, a.span) for i, (p, a) in enumerate(zip(params, call.args))], call.span, generic=False)
            call.resolved_kind = "optional_method"
            call.method = found[0]
            call.receiver = callee.base
            return option_type(ret)
        fty = self.check_expr(callee)
        if fty.kind == "fn":
            return self._check_indirect_call(call, fty, expected)
        self.error("E0201", f"type `{display_type(fty)}` is not callable", callee.span)
        return ERROR_TYPE

    def _check_method_call(
        self, call: ast.CallExpr, recv_path: list[str], name: str, recv_ty: Type, expected: Type | None
    ) -> Type:
        found = self.lookup_method(recv_ty, name)
        if found is None:
            self.error(
                "E0102",
                f"`{display_type(recv_ty)}` has no method `{name}`",
                call.callee.span,
                expected={"method": name},
                found={"type": display_type(recv_ty)},
            )
            return ERROR_TYPE
        method, mode, owner_ty = found
        if isinstance(method, FnInfo) and self.module is not None and method.module not in ("", self.module.name) and not method.pub:
            self.error("E0111", f"method `{name}` is private to module `{method.module}`", call.callee.span)
        receiver = ast.PathExpr(call.callee.span, recv_path)
        receiver.ty = recv_ty
        place = self.place_of(receiver)
        if place is not None:
            self._mark_used(place.root)
        receiver_borrow = None
        if mode == "inout":
            if place is None:
                self.error("E0308", "mutable method requires a place receiver", call.callee.span)
            else:
                self._check_place(place, "mutate", call.callee.span)
                receiver_borrow = Borrow(place.root, "exclusive", call.callee.span.start, call.span.end, call.callee.span)
                self.borrows.append(receiver_borrow)
        elif mode == "take":
            if place is None:
                self.error("E0307", "`take self` method requires a place receiver", call.callee.span)
            else:
                self._check_place(place, "move", call.callee.span)
        else:
            if place is not None:
                self._check_place(place, "read", call.callee.span)
            else:
                self.check_expr(receiver)
        sig = self._method_signature(method, recv_ty, expected, call.args)
        if sig is None:
            return ERROR_TYPE
        params, ret, _ = sig
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(params)],
            call.span,
            generic=isinstance(method, FnInfo),
            allow_bytes=(name == "write_text" and recv_ty.name in ("Fs", "FakeFs")),
        )
        if receiver_borrow is not None and receiver_borrow in self.borrows:
            self.borrows.remove(receiver_borrow)
        call.resolved_kind = "method"
        call.method = method
        call.receiver = receiver
        call.owner_type = owner_ty
        if isinstance(method, FnInfo):
            self._record_call_target_name(method.qualified)
            if method.attrs and any(a.name == "must_use" for a in method.attrs):
                call.must_use = True
        if isinstance(method, BuiltinMethod) and method.capability and not isinstance(self._typedef_of(recv_ty), TypeDef):
            if self.fn is not None:
                self._record_capability(self.fn.qualified, method.capability)
        elif isinstance(method, BuiltinMethod) and method.capability:
            td = self._typedef_of(recv_ty)
            if td is None or td.short not in {
                "FakeFs",
                "FakeClock",
                "FakeRng",
                "FakeNet",
                "FakeEnv",
                "FakeProc",
                "FakeArgs",
                "FakeStdin",
            }:
                if self.fn is not None:
                    self._record_capability(self.fn.qualified, method.capability)
        if isinstance(method, BuiltinMethod) and method.alloc:
            if self.fn is not None:
                self.function_direct_alloc[self.fn.qualified] = True
        if isinstance(method, BuiltinMethod) and method.panic:
            if self.fn is not None:
                self.function_direct_panic[self.fn.qualified] = True
        return ret

    def _check_static_call(self, call: ast.CallExpr, td, name: str, expected: Type | None) -> Type:
        if isinstance(td, TypeDef):
            variant = td.variants.get(name)
            if variant is not None:
                res = PathResolution("variant", enum_type(td.name), obj=(td, variant))
                return self._check_variant_call(call, res, expected)
            methods = STATIC_METHODS.get(td.short, {})
            if isinstance(td.decl, ast.StructDecl) or td.kind in ("struct", "caps", "interface", "enum"):
                pass
            m = methods.get(name)
            if m is None:
                # User-defined associated functions are not in v0.1.
                self.error("E0102", f"type `{td.short}` has no static method `{name}`", call.callee.span)
                return ERROR_TYPE
            return self._check_builtin_method_call(call, m, Type(td.kind, td.name), expected, static=True)
        if isinstance(td, BuiltinType):
            m = STATIC_METHODS.get(td.name, {}).get(name)
            if m is None:
                self.error("E0102", f"type `{td.name}` has no static method `{name}`", call.callee.span)
                return ERROR_TYPE
            return self._check_builtin_method_call(call, m, Type("prim", td.name), expected, static=True)
        return ERROR_TYPE

    def _check_static_member_call(self, call: ast.CallExpr, res: PathResolution, expected: Type | None) -> Type:
        td, method = res.obj  # type: ignore[misc]
        receiver = Type("prim", td.name) if isinstance(td, BuiltinType) else Type(td.kind, td.name)
        return self._check_builtin_method_call(call, method, receiver, expected, static=True)

    def _check_builtin_method_call(
        self, call: ast.CallExpr, method: BuiltinMethod, receiver: Type, expected: Type | None, *, static: bool = False
    ) -> Type:
        bound = bind_method(method, receiver, expected)
        if bound is None:
            # Infer remaining type params from arguments and expected result.
            subst: dict[str, Type] = {}
            if expected is not None:
                unify(method.ret, expected, subst)
            for arg, p in zip(call.args, method.params):
                if contains_type_param(p):
                    aty = self._peek_type(arg.expr)
                    unify(p, aty, subst)
            if expected is not None:
                unify(method.ret, expected, subst)
            missing = [p for p in method.type_params if p not in subst]
            if missing:
                if expected is None and not call.args:
                    self.error(
                        "E0205",
                        f"cannot infer type argument(s) {', '.join(missing)}; add a type annotation",
                        call.span,
                    )
                    return ERROR_TYPE
            params = [substitute(p, subst) for p in method.params]
            ret = substitute(method.ret, subst)
        else:
            ret, params = bound
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(params)],
            call.span,
            generic=False,
            allow_bytes=(method.name == "write_text" and receiver.name in ("Fs", "FakeFs")),
        )
        call.resolved_kind = "static" if static else "builtin_method"
        call.method = method
        if method.alloc and self.fn is not None:
            self.function_direct_alloc[self.fn.qualified] = True
        if method.panic and self.fn is not None:
            self.function_direct_panic[self.fn.qualified] = True
        if method.capability and self.fn is not None:
            self._record_capability(self.fn.qualified, method.capability)
        return ret

    def _check_foreign_call(self, call: ast.CallExpr, fi: ForeignInfo, name: str) -> Type:
        fn = fi.functions.get(name)
        if fn is None:
            self.error("E0102", f"foreign module `{fi.name}` has no function `{name}`", call.callee.span)
            return ERROR_TYPE
        if self.module is not None and fi.module != self.module.name and not fn.pub:
            self.error("E0111", f"foreign function `{fi.name}.{name}` is private", call.callee.span)
        if self.unsafe_depth == 0:
            self.error(
                "E0611",
                f"foreign call `{fi.name}.{name}` requires an `unsafe` block",
                call.span,
                fixes=[
                    Fix(
                        "wrap the call in `unsafe \"reason\" { ... }`",
                        0.8,
                        False,
                        (),
                    )
                ] if False else [],
            )
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", p.mode, p.ty, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(fn.params)],
            call.span,
            generic=False,
        )
        call.resolved_kind = "foreign"
        call.foreign = fn
        call.foreign_module = fi
        return fn.ret

    def _check_free_call(
        self, call: ast.CallExpr, fn: FnInfo, expected: Type | None, *, mode_required: bool = True
    ) -> Type:
        subst: dict[str, Type] = {}
        # Inference from arguments and the expected return type.
        if expected is not None:
            unify(fn.ret, expected, subst)
        for arg, p in zip(call.args, fn.params):
            if contains_type_param(p.ty):
                aty = self._peek_type(arg.expr)
                unify(p.ty, aty, subst)
        missing = [p for p in fn.type_params if p not in subst]
        if missing:
            self.error(
                "E0205",
                f"cannot infer type argument(s) {', '.join(missing)}",
                call.span,
                expected={"type_parameters": missing},
            )
            return ERROR_TYPE
        for name, bounds in fn.bounds.items():
            actual = subst.get(name)
            if actual is None:
                continue
            for bound in bounds:
                if not self.implements(actual, bound):
                    self.error(
                        "E0207",
                        f"type `{display_type(actual)}` does not satisfy bound `{bound}`",
                        call.span,
                    )
        params = [
            ParamInfo(p.name, p.mode, substitute(p.ty, subst), call.args[i].span if i < len(call.args) else p.span)
            for i, p in enumerate(fn.params)
        ]
        if fn.is_unsafe and self.unsafe_depth == 0:
            self.error("E0601", f"call to unsafe function `{fn.name}` requires an unsafe block", call.span)
        self._check_args(call.args, params, call.span, generic=False, mode_required=mode_required)
        call.resolved_kind = "function"
        call.fn = fn
        self._record_call_target_name(fn.qualified)
        if any(a.name == "must_use" for a in fn.attrs):
            call.must_use = True
        return substitute(fn.ret, subst)

    def _check_indirect_call(self, call: ast.CallExpr, fty: Type, expected: Type | None) -> Type:
        params = list(fty.args[:-1])
        ret = fty.args[-1]
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(params)],
            call.span,
            generic=False,
            mode_required=False,
        )
        call.resolved_kind = "indirect"
        return ret

    def _check_variant_call(self, call: ast.CallExpr, res: PathResolution, expected: Type | None) -> Type:
        td, variant = res.obj  # type: ignore[misc]
        if variant.positional is None:
            self.error("E0208", f"variant `{variant.name}` takes named fields, not arguments", call.span)
            return ERROR_TYPE
        owner: Type
        if expected is not None and expected.kind == "enum" and expected.name == td.name:
            owner = expected
        else:
            owner = enum_type(td.name, tuple(type_param(p) for p in td.type_params))
        subst = {name: arg for name, arg in zip(td.type_params, owner.args)}
        fields = tuple(substitute(t, subst) for t in variant.positional)
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", None, t, call.args[i].span if i < len(call.args) else call.span) for i, t in enumerate(fields)],
            call.span,
            generic=False,
            mode_required=False,
        )
        call.resolved_kind = "variant"
        call.variant = (td, variant)
        return owner

    def _check_builtin_call(self, call: ast.CallExpr, bf: BuiltinFn, expected: Type | None) -> Type:
        n = len(call.args)
        lo = bf.min_args if bf.min_args is not None else len(bf.params)
        hi = bf.max_args if bf.max_args is not None else len(bf.params)
        if not (lo <= n <= hi):
            self.error(
                "E0208",
                f"`{bf.name}` expects {lo if lo == hi else f'{lo}..{hi}'} argument(s), found {n}",
                call.span,
            )
            return bf.ret
        if bf.name in ("Some", "Ok", "Err"):
            arg_ty = self.check_expr(call.args[0].expr) if call.args else ERROR_TYPE
            if bf.name == "Some":
                ret = option_type(arg_ty)
                if expected is not None:
                    self.check_assignable(ret, expected, call.span, call)
            elif bf.name == "Ok":
                if expected is None or expected.kind != "result":
                    self.error("E0205", "cannot infer the error type of `Ok`; add a Result annotation", call.span)
                    err = ERROR_TYPE
                else:
                    err = expected.args[1]
                ret = result_type(arg_ty, err)
                if expected is not None:
                    self.check_assignable(ret, expected, call.span, call)
            else:
                if expected is None or expected.kind != "result":
                    self.error("E0205", "cannot infer the success type of `Err`; add a Result annotation", call.span)
                    ok = ERROR_TYPE
                else:
                    ok = expected.args[0]
                ret = result_type(ok, arg_ty)
                if expected is not None:
                    self.check_assignable(ret, expected, call.span, call)
            call.resolved_kind = "builtin"
            call.builtin = bf
            return ret
        if bf.name in ("print", "eprint"):
            for i, arg in enumerate(call.args):
                ty = self.check_expr(arg.expr)
                if i == 1:
                    self.check_assignable(ty, TEXT, arg.span, arg.expr)
            if self.fn is not None:
                self.function_direct_io[self.fn.qualified] = True
            call.resolved_kind = "builtin"
            call.builtin = bf
            return UNIT
        if bf.name == "assert":
            ty = self.check_expr(call.args[0].expr, BOOL)
            self.check_assignable(ty, BOOL, call.args[0].span, call.args[0].expr)
            if len(call.args) > 1:
                mty = self.check_expr(call.args[1].expr, TEXT)
                self.check_assignable(mty, TEXT, call.args[1].span, call.args[1].expr)
            if self.fn is not None:
                self.function_direct_panic[self.fn.qualified] = True
            call.resolved_kind = "builtin"
            call.builtin = bf
            return UNIT
        if bf.name == "panic":
            if call.args:
                ty = self.check_expr(call.args[0].expr, TEXT)
                self.check_assignable(ty, TEXT, call.args[0].span, call.args[0].expr)
            if self.fn is not None:
                self.function_direct_panic[self.fn.qualified] = True
            call.resolved_kind = "builtin"
            call.builtin = bf
            return NEVER
        if bf.name == "assume":
            if not self.in_property:
                self.error("E0409", "`assume` is only valid in a property test", call.span)
            ty = self.check_expr(call.args[0].expr, BOOL)
            self.check_assignable(ty, BOOL, call.args[0].span, call.args[0].expr)
            call.resolved_kind = "builtin"
            call.builtin = bf
            return UNIT
        # unknown dynamic constructors
        self._check_args(
            call.args,
            [ParamInfo(f"arg{i}", None, p, call.args[i].span if i < len(call.args) else call.span) for i, p in enumerate(bf.params)],
            call.span,
            generic=False,
            mode_required=False,
        )
        call.resolved_kind = "builtin"
        call.builtin = bf
        return bf.ret

    def _peek_type(self, expr: ast.Expr) -> Type:
        old_state = copy.deepcopy(self.state)
        old_borrows = list(self.borrows)
        old_used = set(self.used)
        old_scopes = copy.deepcopy(self.scopes)
        old_suppress = self._suppress
        self._suppress += 1
        try:
            return self.check_expr(expr)
        finally:
            self.state = old_state
            self.borrows = old_borrows
            self.used = old_used
            self.scopes = old_scopes
            self._suppress = old_suppress

    def _check_args(
        self,
        args: list[ast.CallArg],
        params: list[ParamInfo],
        span: Span,
        *,
        generic: bool,
        mode_required: bool = True,
        allow_bytes: bool = False,
    ) -> None:
        if len(args) != len(params):
            self.error(
                "E0208",
                f"wrong number of arguments: expected {len(params)}, found {len(args)}",
                span,
                expected={"arguments": len(params)},
                found={"arguments": len(args)},
            )
        temp_borrows: list[Borrow] = []
        for i, (arg, p) in enumerate(zip(args, params)):
            expected_mode = p.mode
            if expected_mode in ("inout", "take"):
                if arg.mode != expected_mode:
                    code = "E0307" if expected_mode == "take" else "E0308"
                    self.error(
                        code,
                        f"argument {i + 1} must be passed with `{expected_mode}`",
                        arg.span,
                        expected={"mode": expected_mode},
                        found={"mode": arg.mode or "shared"},
                    )
            elif arg.mode is not None:
                self.error(
                    "E0307" if arg.mode == "take" else "E0308",
                    f"parameter {i + 1} is a shared borrow; remove `{arg.mode}`",
                    arg.span,
                )
            allow_b = allow_bytes and i == len(params) - 1
            ty = self.check_expr(arg.expr) if allow_b else self.check_expr(arg.expr, p.ty)
            if not (allow_b and ty == BYTES):
                self.check_assignable(ty, p.ty, arg.expr.span, arg.expr)
            if ty.kind == "view" and expected_mode in ("inout", "take"):
                self.error("E0309", "a view cannot be passed by inout or take", arg.span)
            if expected_mode == "take":
                place = self.place_of(arg.expr)
                if place is None:
                    self.error("E0307", "`take` requires an owned place", arg.expr.span)
                else:
                    self._check_place(place, "move", arg.expr.span)
            elif expected_mode == "inout":
                place = self.place_of(arg.expr)
                if place is None:
                    self.error("E0308", "`inout` requires a mutable place", arg.expr.span)
                else:
                    self._check_place(place, "mutate", arg.expr.span)
                    temp_borrows.append(
                        Borrow(place.root, "exclusive", arg.span.start, span.end, arg.span)
                    )
                    self.borrows.append(temp_borrows[-1])
            else:
                # Shared read: views are allowed, places are read but not moved.
                place = self.place_of(arg.expr)
                if place is not None:
                    self._check_place(place, "read", arg.expr.span)
                if ty.kind == "view" and self.place_of(arg.expr) is None:
                    pass
        for borrow in temp_borrows:
            if borrow in self.borrows:
                self.borrows.remove(borrow)

    # -- construction -------------------------------------------------
    def check_struct_init(self, expr: ast.StructInitExpr, expected: Type | None) -> Type:
        if not isinstance(expr.base, ast.PathExpr):
            self.error("E0201", "struct literal requires a type or variant path", expr.base.span)
            return ERROR_TYPE
        path = expr.base.path
        if len(path) >= 2:
            owner_classed = self._infer_path_type(path[:-1])
            if owner_classed is not None and owner_classed[0] == "type" and isinstance(owner_classed[1], TypeDef):
                td = owner_classed[1]
                variant = td.variants.get(path[-1])
                if variant is not None:
                    owner = expected if expected is not None and expected.kind == "enum" and expected.name == td.name else enum_type(td.name, tuple(type_param(p) for p in td.type_params))
                    if variant.fields is None:
                        self.error("E0208", f"variant `{variant.name}` has no named fields", expr.span)
                        return owner
                    subst = {name: arg for name, arg in zip(td.type_params, owner.args)}
                    self._check_variant_fields(expr, variant, subst, expr.span)
                    expr.struct_def = td
                    expr.variant = variant
                    expr.owner_type = owner
                    return owner
        classed = self._infer_path_type(path)
        if classed is not None and classed[0] == "type" and isinstance(classed[1], TypeDef):
            td = classed[1]
            if td.kind == "caps":
                self.error("E0507", "real capabilities cannot be constructed by user code", expr.span)
                return CAPS
            if td.kind == "interface":
                self.error("E0201", f"interface `{td.short}` cannot be constructed directly", expr.span)
                return ERROR_TYPE
            return self._check_struct_fields(expr, td, expected)
        res = self.resolve_path(expr.base)
        if res.kind == "type" and isinstance(res.obj, TypeDef):
            td = res.obj
            if td.kind == "caps" or td.name == "Caps":
                self.error("E0507", "real capabilities cannot be constructed by user code", expr.span)
                return CAPS
            return self._check_struct_fields(expr, td, expected)
        if res.kind == "variant":
            td, variant = res.obj  # type: ignore[misc]
            owner = res.variant_owner or enum_type(td.name)
            if expected is not None and expected.kind == "enum" and expected.name == td.name:
                owner = expected
            if variant.fields is None:
                self.error("E0208", f"variant `{variant.name}` has no named fields", expr.span)
                return owner
            subst = {name: arg for name, arg in zip(td.type_params, owner.args)}
            self._check_variant_fields(expr, variant, subst, expr.span)
            expr.struct_def = td
            expr.variant = variant
            expr.owner_type = owner
            return owner
        if isinstance(res.obj, TypeDef):
            return self._check_struct_fields(expr, res.obj, expected)
        self.error("E0201", f"`{'.'.join(path)}` is not a constructible type", expr.base.span)
        return ERROR_TYPE

    def _check_struct_fields(self, expr: ast.StructInitExpr, td: TypeDef, expected: Type | None) -> Type:
        if expected is not None and expected.kind == "struct" and expected.name == td.name:
            args = expected.args
        elif td.type_params:
            self.error(
                "E0205",
                f"cannot infer type arguments for `{td.short}`; add an annotation",
                expr.span,
            )
            args = tuple(ERROR_TYPE for _ in td.type_params)
        else:
            args = ()
        owner = struct_type(td.name, args)
        expr.struct_def = td
        expr.owner_type = owner
        subst = {name: arg for name, arg in zip(td.type_params, args)}
        seen: set[str] = set()
        for f in expr.fields:
            if f.name in seen:
                self.error("E0203", f"duplicate field `{f.name}`", f.span)
                continue
            seen.add(f.name)
            info = td.fields.get(f.name)
            if info is None:
                self.error(
                    "E0203",
                    f"`{td.short}` has no field `{f.name}`",
                    f.span,
                    expected={"fields": list(td.fields)},
                    fixes=[],
                )
                self.check_expr(f.expr)
                continue
            if self.module is not None and td.module not in ("", self.module.name) and not info.pub:
                self.error("E0111", f"field `{f.name}` is private", f.span)
            fty = substitute(info.ty, subst)
            vty = self.check_expr(f.expr, fty)
            self.check_assignable(vty, fty, f.expr.span, f.expr)
            if vty.kind == "view":
                self.error("E0310", "a view cannot be stored in a field", f.expr.span)
        for name, info in td.fields.items():
            if name not in seen:
                self.error(
                    "E0203",
                    f"missing field `{name}` in `{td.short}` literal",
                    expr.span,
                    expected={"field": name},
                    fixes=[],
                )
        return owner

    def _check_variant_fields(
        self, expr: ast.StructInitExpr, variant: VariantInfo, subst: dict[str, Type], span: Span
    ) -> None:
        assert variant.fields is not None
        seen: set[str] = set()
        for f in expr.fields:
            if f.name in seen:
                self.error("E0203", f"duplicate field `{f.name}`", f.span)
                continue
            seen.add(f.name)
            info = variant.fields.get(f.name)
            if info is None:
                self.error("E0203", f"variant `{variant.name}` has no field `{f.name}`", f.span)
                continue
            fty = substitute(info.ty, subst)
            vty = self.check_expr(f.expr, fty)
            self.check_assignable(vty, fty, f.expr.span, f.expr)
            if vty.kind == "view":
                self.error("E0310", "a view cannot be stored in a field", f.expr.span)
        for name in variant.fields:
            if name not in seen:
                self.error("E0203", f"missing field `{name}` in `{variant.name}` literal", span)

    # -- closures -----------------------------------------------------
    def check_closure(self, expr: ast.ClosureExpr, expected: Type | None) -> Type:
        expected_fn = expected if expected is not None and expected.kind == "fn" else None
        param_types: list[Type] = []
        for i, p in enumerate(expr.params):
            if p.ty is not None:
                pty = self.resolve_type(p.ty, self.module, self.type_param_env)
            elif expected_fn is not None and i < len(expected_fn.args) - 1:
                pty = expected_fn.args[i]
            else:
                self.error(
                    "E0205",
                    f"cannot infer the type of closure parameter `{p.name}`",
                    p.span,
                )
                pty = ERROR_TYPE
            param_types.append(pty)
        ret_expected = None
        if expected_fn is not None:
            ret_expected = expected_fn.args[-1]
        self.scopes.append({})
        for p, pty in zip(expr.params, param_types):
            local = Local(p.name, pty, False, p.span, "param", False, None, 0, True, p.name.startswith("_"))
            self._declare(local, check_shadow=False)
            self.state[p.name] = [True, False]
        scope_len = len(self.scopes)
        captures = self._capture_names(expr.body, param_types)
        body_ty = self.check_expr(expr.body, ret_expected)
        del self.scopes[scope_len - 1 :]
        ret = ret_expected if ret_expected is not None else body_ty
        if body_ty.kind != "never":
            self.check_assignable(body_ty, ret, expr.body.span, expr.body)
        if expr.is_move:
            for name in captures:
                local = self.lookup_local(name)
                if local is not None and not self._copy_type(local.ty):
                    self._check_place(Place(name, local.ty, local.mutable, [], expr.span, local), "move", expr.span)
        else:
            for name in captures:
                local = self.lookup_local(name)
                if local is not None:
                    self.borrows.append(
                        Borrow(name, "shared", expr.span.start, expr.span.end, expr.span, name)
                    )
        expr.captures = captures
        return fn_type(param_types, ret)

    def _capture_names(self, body: ast.Expr, params: list[Type]) -> list[str]:
        names: set[str] = set()
        param_names = set()
        for node in ast.walk(body):
            if isinstance(node, ast.PathExpr) and node.path:
                name = node.path[0]
                if name in ("self",):
                    continue
                if self.lookup_local(name) is not None:
                    names.add(name)
        return sorted(names)

    # -- attribute, purity, capability analyses ----------------------
    def _analyze_attributes(self) -> None:
        known = ATTRS
        for mod in self.program.modules.values():
            for item in mod.ast.items:
                attrs = getattr(item, "attrs", [])
                for attr in attrs:
                    if attr.name not in known:
                        self.error("E0001", f"unknown attribute `@{attr.name}`", attr.span)
                for attr in attrs:
                    if attr.name == "unchecked" and not self._attr_reason(attr):
                        self.error("E0404", "`@unchecked` requires a non-empty reason", attr.span)
                if any(a.name == "derive" for a in attrs):
                    for arg in next(a for a in attrs if a.name == "derive").args:
                        name = arg.value if arg.name is None else arg.name
                        if name not in DERIVES:
                            self.error("E0206", f"unsupported derive `{name}`", arg.span)
        # Purity / allocation / panic fixpoints.
        call_graph = self.program.call_graph
        alloc = dict(self.function_direct_alloc)
        panic = dict(self.function_direct_panic)
        impure = {k for k, v in self.function_direct_io.items() if v}
        impure |= {k for k, v in self.function_direct_unsafe.items() if v}
        impure |= {k for k, caps in self.function_direct_caps.items() if caps}
        changed = True
        while changed:
            changed = False
            for fn, callees in call_graph.items():
                for callee in callees:
                    if alloc.get(callee) and not alloc.get(fn):
                        alloc[fn] = True
                        changed = True
                    if panic.get(callee) and not panic.get(fn):
                        panic[fn] = True
                        changed = True
                    if callee in impure and fn not in impure:
                        impure.add(fn)
                        changed = True
        self.function_direct_alloc = alloc
        self.function_direct_panic = panic
        self._impure = impure
        for fn in self.program.functions.values():
            if fn.decl is None:
                continue
            attrs = {a.name for a in fn.attrs}
            path = self._call_path(fn.qualified, call_graph, impure)
            if "no_alloc" in attrs and alloc.get(fn.qualified):
                self.error(
                    "E0406",
                    "@no_alloc function may allocate" + (": " + " -> ".join(path) if path else ""),
                    fn.span or fn.decl.span,
                )
            if "no_panic" in attrs and panic.get(fn.qualified):
                self.error(
                    "E0407",
                    "@no_panic function may panic" + (": " + " -> ".join(path) if path else ""),
                    fn.span or fn.decl.span,
                )
            if "pure" in attrs and (fn.qualified in impure or alloc.get(fn.qualified) or panic.get(fn.qualified)):
                self.error(
                    "E0408",
                    "@pure function performs an impure operation" + (": " + " -> ".join(path) if path else ""),
                    fn.span or fn.decl.span,
                )
            for contract in fn.contracts:
                for node in ast.walk(contract.expr):
                    if isinstance(node, ast.CallExpr) and getattr(node, "resolved_kind", "") == "function":
                        callee = getattr(node, "fn", None)
                        if isinstance(callee, FnInfo):
                            if callee.qualified in impure:
                                self.error(
                                    "E0402",
                                    f"contract calls impure function `{callee.name}`",
                                    node.span,
                                )
                            if alloc.get(callee.qualified):
                                self.error(
                                    "E0403",
                                    f"contract calls allocating function `{callee.name}`",
                                    node.span,
                                )
                            if panic.get(callee.qualified):
                                self.error(
                                    "E0403",
                                    f"contract calls panicking function `{callee.name}`",
                                    node.span,
                                )

    def _call_path(self, start: str, graph: dict[str, set[str]], bad: set[str]) -> list[str]:
        stack = [(start, [start])]
        seen: set[str] = set()
        while stack:
            node, path = stack.pop(0)
            if node in seen:
                continue
            seen.add(node)
            for callee in sorted(graph.get(node, ())):
                if callee in bad:
                    return path + [callee]
                stack.append((callee, path + [callee]))
        return []

    def _analyze_capabilities(self) -> None:
        graph = self.program.call_graph
        direct = self.function_direct_caps
        caps: dict[str, set[str]] = {fn: set(v) for fn, v in direct.items()}
        changed = True
        while changed:
            changed = False
            for fn, callees in graph.items():
                target = caps.setdefault(fn, set())
                for callee in callees:
                    for cap in caps.get(callee, set()):
                        if cap not in target:
                            target.add(cap)
                            changed = True
        for fn in self.program.functions.values():
            caps.setdefault(fn.qualified, set())
        self.program.capabilities = caps
        # Broad authority.
        broad: dict[str, bool] = {}
        for fn in self.program.functions.values():
            broad[fn.qualified] = any(p.ty.kind == "caps" for p in fn.params)
        self.program.broad_authority = broad
        # Policy denial, checked on reachable functions.
        reachable: set[str] = set()
        roots = [fn.qualified for fn in self.program.functions.values() if fn.pub or fn.name == "main"]
        stack = list(roots)
        while stack:
            node = stack.pop()
            if node in reachable:
                continue
            reachable.add(node)
            stack.extend(graph.get(node, ()))
        denied = {d[:1].upper() + d[1:].lower() for d in self.program.policy_deny}
        if denied:
            for fn in self.program.functions.values():
                if fn.qualified not in reachable:
                    continue
                bad = sorted(denied & caps.get(fn.qualified, set()))
                if bad:
                    self.error(
                        "E0502",
                        f"capability {', '.join(bad)} denied by policy",
                        fn.span or (fn.decl.span if fn.decl else Span("", 0, 0)),
                        expected={"denied": sorted(denied)},
                        found={"required": bad},
                    )
        if self.program.policy_least_authority:
            for fn in self.program.functions.values():
                if fn.pub and broad.get(fn.qualified):
                    self.error(
                        "E0504",
                        "broad authority is disallowed by policy",
                        fn.span or Span("", 0, 0),
                    )


def _text_method(name: str):
    return TYPE_METHODS["prim"].get(name) if "prim" in TYPE_METHODS else None


def _bytes_method(name: str):
    return TYPE_METHODS.get("prim", {}).get(name)


def _pattern_binding_name(pat: ast.Pattern) -> str | None:
    if isinstance(pat, ast.BindingPattern):
        return pat.name
    if isinstance(pat, ast.PathPattern) and len(pat.path) == 1 and pat.fields is None and pat.positional is None:
        return pat.path[0]
    return None
