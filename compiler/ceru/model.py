"""Resolved program model shared by the checker, tooling, and interpreter."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import ast
from .source import Source, SourceMap, Span
from .types import Type


@dataclass
class FieldInfo:
    name: str
    ty: Type
    pub: bool
    span: Span


@dataclass
class VariantInfo:
    name: str
    fields: dict[str, FieldInfo] | None
    positional: tuple[Type, ...] | None
    span: Span


@dataclass
class ParamInfo:
    name: str
    mode: str | None
    ty: Type
    span: Span
    mutable: bool = False


@dataclass
class ContractInfo:
    kind: str
    expr: ast.Expr
    span: Span


@dataclass
class FnInfo:
    name: str
    qualified: str
    module: str
    params: list[ParamInfo]
    ret: Type
    type_params: list[str] = field(default_factory=list)
    bounds: dict[str, list[str]] = field(default_factory=dict)
    contracts: list[ContractInfo] = field(default_factory=list)
    pub: bool = False
    is_method: bool = False
    owner: Type | None = None
    attrs: list[ast.Attribute] = field(default_factory=list)
    decl: ast.FnDecl | None = None
    span: Span | None = None
    is_foreign: bool = False
    foreign_module: str | None = None
    is_async: bool = False
    is_unsafe: bool = False
    # filled by enclosing impl/interface where needed
    is_static: bool = False

    @property
    def type_param_bounds(self) -> dict[str, list[str]]:
        return self.bounds


@dataclass
class TypeDef:
    name: str  # qualified
    short: str
    kind: str  # struct | enum | interface | alias | builtin | caps
    module: str
    type_params: list[str] = field(default_factory=list)
    fields: dict[str, FieldInfo] = field(default_factory=dict)
    variants: dict[str, VariantInfo] = field(default_factory=dict)
    methods: dict[str, FnInfo] = field(default_factory=dict)
    invariant: ast.Expr | None = None
    copy: bool = False
    drop: bool = False
    attrs: list[ast.Attribute] = field(default_factory=list)
    decl: ast.Node | None = None
    pub: bool = True
    builtin: bool = False
    span: Span | None = None
    object_safe: bool = True
    alias_of: Type | None = None


@dataclass
class ConstInfo:
    name: str
    qualified: str
    module: str
    ty: Type
    value: ast.Expr
    pub: bool
    span: Span
    mutable: bool = False


@dataclass
class ForeignInfo:
    name: str
    module: str
    abi: str
    functions: dict[str, FnInfo] = field(default_factory=dict)
    includes: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    code: list[ast.CodeBlock] = field(default_factory=list)
    decl: ast.ForeignDecl | None = None
    pub: bool = False


@dataclass
class ImplInfo:
    interface: Type | None
    target: Type
    methods: dict[str, FnInfo]
    module: str
    span: Span


@dataclass
class TestInfo:
    name: str
    kind: str  # test | property
    params: list[ParamInfo]
    body: ast.Block
    module: str
    attrs: list[ast.Attribute]
    span: Span
    decl: ast.Node | None = None


@dataclass
class ModuleInfo:
    name: str
    path: str
    ast: ast.Program
    source: Source
    symbols: dict[str, object] = field(default_factory=dict)
    imports: list[ast.ImportDecl] = field(default_factory=list)
    import_targets: dict[str, str] = field(default_factory=dict)  # local name -> module
    used_imports: set[str] = field(default_factory=set)
    is_src: bool = False


@dataclass
class Certificate:
    source_hash: str
    artifact_hash: str
    toolchain: str
    target: str
    policy_ok: bool
    capabilities: list[str] = field(default_factory=list)
    unsafe: list[str] = field(default_factory=list)
    foreign: list[str] = field(default_factory=list)


@dataclass
class ProgramInfo:
    modules: dict[str, ModuleInfo] = field(default_factory=dict)
    types: dict[str, TypeDef] = field(default_factory=dict)
    functions: dict[str, FnInfo] = field(default_factory=dict)
    methods: dict[tuple[str, str], FnInfo] = field(default_factory=dict)
    consts: dict[str, ConstInfo] = field(default_factory=dict)
    statics: dict[str, ConstInfo] = field(default_factory=dict)
    foreigns: dict[str, ForeignInfo] = field(default_factory=dict)
    impls: list[ImplInfo] = field(default_factory=list)
    impl_map: dict[tuple[str, str], ImplInfo] = field(default_factory=dict)
    tests: list[TestInfo] = field(default_factory=list)
    sources: SourceMap = field(default_factory=SourceMap)
    package_name: str = ""
    package_version: str = ""
    lockfile_hash: str = ""
    manifest_hash: str = ""
    diagnostics: object | None = None
    call_graph: dict[str, set[str]] = field(default_factory=dict)
    callers: dict[str, set[str]] = field(default_factory=dict)
    capabilities: dict[str, set[str]] = field(default_factory=dict)
    capability_paths: dict[str, list[str]] = field(default_factory=dict)
    unsafe_sites: list[tuple[str, str, Span]] = field(default_factory=list)  # module, reason, span
    attributes: dict[str, list[str]] = field(default_factory=dict)  # qualified fn -> attrs
    cfg: dict[str, str] = field(default_factory=dict)
    features: set[str] = field(default_factory=set)
    policy_deny: set[str] = field(default_factory=set)
    policy_least_authority: bool = False
    broad_authority: dict[str, bool] = field(default_factory=dict)
    entry_module: str | None = None

    def module_of(self, fn_qualified: str) -> str | None:
        if "." in fn_qualified:
            return fn_qualified.rsplit(".", 1)[0]
        return None

    def find_symbol(self, module: str, name: str):
        mod = self.modules.get(module)
        return mod.symbols.get(name) if mod else None

    def short(self, ty: Type) -> str:
        from .types import display_type

        return display_type(ty)


def fn_qualified(module: str, name: str) -> str:
    return f"{module}.{name}" if module else name
