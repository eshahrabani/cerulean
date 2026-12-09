"""Load source files, validate module paths, resolve imports, and cfg-gate items."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import ast
from .diag import DiagnosticSink, Edit, Fix, Related, target_triple
from .model import ModuleInfo, ProgramInfo
from .parser import parse_source
from .source import Source, SourceMap, Span, posix


@dataclass
class LoadOptions:
    target: str | None = None
    features: set[str] | None = None
    debug: bool = False
    test: bool = False
    package_roots: list[str] = field(default_factory=list)


def cfg_values(target: str, features: set[str], debug: bool, test: bool) -> dict[str, str]:
    parts = target.split("-")
    arch = parts[0] if parts else "x86_64"
    os_name = "linux"
    for part in parts[1:]:
        if part in ("linux", "macos", "windows", "freebsd", "android", "ios"):
            os_name = part
            break
    family = "windows" if os_name == "windows" else "unix"
    return {
        "target_arch": arch,
        "target_os": os_name,
        "target_family": family,
        "debug": "true" if debug else "false",
        "test": "true" if test else "false",
    }


def attr_name(attr: ast.Attribute) -> str:
    return attr.name


def item_cfg_active(
    attrs: list[ast.Attribute],
    cfg: dict[str, str],
    features: set[str],
    sink: DiagnosticSink,
    span: Span,
    *,
    strict: bool = True,
) -> bool:
    active = True
    for attr in attrs:
        if attr.name != "cfg":
            continue
        for arg in attr.args:
            if arg.name is None:
                if strict:
                    sink.error(
                        "E0806",
                        "invalid @cfg key",
                        arg.span,
                        expected={"key": "target_arch|target_os|target_family|feature|debug|test"},
                    )
                active = False
                continue
            key = arg.name
            value = arg.value
            if key == "feature":
                if not isinstance(value, str):
                    if strict:
                        sink.error("E0805", "feature cfg value must be a string", arg.span)
                    active = False
                    continue
                if value not in features:
                    active = False
                continue
            if key not in cfg:
                if strict:
                    sink.error("E0805", f"unknown cfg key `{key}`", arg.span)
                active = False
                continue
            want = str(value).lower() if isinstance(value, bool) else str(value)
            if cfg[key].lower() != want:
                active = False
    return active


def _module_span(program: ast.Program) -> Span:
    # Find the module path span from tokens between `module` and `;`.
    tokens = program.tokens
    for i, tok in enumerate(tokens):
        if tok.kind == "kw" and tok.value == "module":
            start = tok.end
            end = start
            for nxt in tokens[i + 1 :]:
                if nxt.kind == "op" and nxt.value == ";":
                    end = nxt.start
                    return Span(program.source_path, start, end)
                if nxt.kind == "eof":
                    break
            return Span(program.source_path, start, end)
    return program.span


def _expected_module(path: Path, root: Path | None, under_src: bool) -> str | None:
    if under_src and root is not None:
        try:
            rel = path.relative_to(root / "src")
        except ValueError:
            return None
        return rel.with_suffix("").as_posix().replace("/", ".")
    stem = path.stem
    return stem.replace("-", "_")


class Loader:
    def __init__(self, sink: DiagnosticSink, options: LoadOptions | None = None):
        self.sink = sink
        self.options = options or LoadOptions()
        self.program = ProgramInfo()
        self.sources = SourceMap()
        self.program.sources = self.sources
        self.cfg = cfg_values(
            self.options.target or target_triple(),
            self.options.features or set(),
            self.options.debug,
            self.options.test,
        )
        self.features = self.options.features or set()
        self.program.cfg = self.cfg
        self.program.features = self.features
        self.roots: list[Path] = []
        self.files: dict[str, Path] = {}
        self._parsed: dict[str, ModuleInfo] = {}
        self._queue: list[ModuleInfo] = []

    def load(self, paths: list[str]) -> ProgramInfo:
        # The standard library is a source tree shipped with the compiler.
        # It is searched only when a user module imports a `std.*` module; it
        # is never silently injected into the program graph.
        stdlib_env = os.environ.get("CERULEAN_STDLIB")
        stdlib_root = Path(stdlib_env).resolve() if stdlib_env else Path(__file__).resolve().parents[3] / "stdlib"
        if stdlib_root.is_dir():
            self.roots.append(stdlib_root)
        files: list[Path] = []
        for raw in self.options.package_roots:
            root = Path(raw).resolve()
            if not root.is_dir():
                continue
            self.roots.append(root)
            src = root / "src"
            files.extend(sorted((src if src.is_dir() else root).rglob("*.ceru")))
        for raw in paths or ["."]:
            p = Path(raw)
            if p.is_dir():
                src = p / "src"
                if src.is_dir():
                    self.roots.append(p)
                    files.extend(sorted(src.rglob("*.ceru")))
                else:
                    self.roots.append(p)
                    files.extend(sorted(p.rglob("*.ceru")))
            elif p.is_file():
                files.append(p)
                # Determine whether this path is under a src directory.
                root = None
                under_src = False
                for parent in p.resolve().parents:
                    if parent.name == "src":
                        root = parent.parent
                        under_src = True
                        break
                if root is not None:
                    self.roots.append(root)
                else:
                    self.roots.append(p.parent)
            else:
                self.sink.error(
                    "E0806",
                    f"input path does not exist: {raw}",
                    Span(posix(raw), 0, 0),
                )
        # Deduplicate files.
        seen: set[str] = set()
        for f in files:
            key = str(f.resolve())
            if key not in seen:
                seen.add(key)
                self._parse_file(f)
        # Resolve imports until no new files are discovered.
        idx = 0
        while idx < len(self._queue):
            mod = self._queue[idx]
            idx += 1
            self._resolve_imports(mod)
        # Validate cycles.
        self._validate_cycles()
        for mod in sorted(self.program.modules.values(), key=lambda m: m.name):
            self.program.modules[mod.name] = mod
        return self.program

    def _parse_file(self, path: Path) -> ModuleInfo | None:
        try:
            data = path.read_bytes()
        except OSError as exc:
            self.sink.error("E0806", f"cannot read {path}: {exc}", Span(posix(str(path)), 0, 0))
            return None
        source = Source(posix(str(path)), data)
        self.sources.add(source)
        # Determine expectation and root.
        under_src = False
        root: Path | None = None
        for parent in path.resolve().parents:
            if parent.name == "src":
                under_src = True
                root = parent.parent
                break
        if root is None:
            root = path.resolve().parent
        expected = None
        if under_src or self._has_src_root(path):
            expected = _expected_module(path.resolve(), root, True)
        else:
            expected = path.stem.replace("-", "_")
        program = parse_source(source, self.sink, expected.split(".") if expected else None)
        declared = program.module_path
        declared_name = ".".join(declared)
        span = program.span
        if expected is not None and declared_name != expected:
            mspan = _module_span(program)
            self.sink.error(
                "E0106",
                f"module declaration `{declared_name}` does not match path (expected `{expected}`)",
                mspan,
                expected={"module": expected},
                found={"module": declared_name},
                fixes=[
                    Fix(
                        f"change module to `{expected}`",
                        0.97,
                        True,
                        (Edit(source.path, mspan.start, mspan.end, expected),),
                    )
                ],
            )
        mod = ModuleInfo(
            declared_name,
            source.path,
            program,
            source,
            imports=[i for i in program.items if isinstance(i, ast.ImportDecl)],
            is_src=under_src,
        )
        if declared_name in self.program.modules:
            prev = self.program.modules[declared_name]
            self.sink.error(
                "E0108",
                f"duplicate module `{declared_name}`",
                span,
                labels=[],
                related=[Related("E0108", "first defined here", prev.ast.span)],
            )
            return None
        self.program.modules[declared_name] = mod
        self._parsed[source.path] = mod
        self._queue.append(mod)
        return mod

    def _has_src_root(self, path: Path) -> bool:
        for root in self.roots:
            try:
                path.resolve().relative_to((root / "src").resolve())
                return True
            except ValueError:
                continue
        return False

    def _resolve_imports(self, mod: ModuleInfo) -> None:
        seen_names: dict[str, ast.ImportDecl] = {}
        for imp in mod.imports:
            name = ".".join(imp.path)
            local = imp.path[-1]
            if local in seen_names:
                self.sink.error(
                    "E0103",
                    f"duplicate import `{name}`",
                    imp.span,
                    related=[
                        {
                            "code": "E0103",
                            "message": "first import binds the same name",
                            "span": seen_names[local].span,
                        }
                    ],
                )
                continue
            seen_names[local] = imp
            target = self.program.modules.get(name)
            if target is None:
                target = self._find_and_parse(name)
            if target is None:
                self.sink.error(
                    "E0101",
                    f"unknown module `{name}`",
                    imp.span,
                    expected={"module": name},
                )
                continue
            mod.import_targets[local] = name
            # Full module prefixes are also usable at use sites.
            parts = name.split(".")
            for i in range(1, len(parts)):
                mod.import_targets[parts[i - 1]] = ".".join(parts[:i])

    def _find_and_parse(self, name: str) -> ModuleInfo | None:
        rel = name.replace(".", os.sep) + ".ceru"
        for root in self.roots:
            for candidate in (root / "src" / rel, root / rel):
                if candidate.is_file():
                    key = str(candidate.resolve())
                    if key in self._parsed:
                        return self._parsed[key]
                    parsed = self._parse_file(candidate)
                    if parsed is not None:
                        return parsed
        return None

    def _validate_cycles(self) -> None:
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {name: WHITE for name in self.program.modules}
        reported: set[tuple[str, ...]] = set()

        def visit(name: str, stack: list[str]) -> None:
            color[name] = GRAY
            stack.append(name)
            mod = self.program.modules[name]
            for imp in mod.imports:
                target_name = ".".join(imp.path)
                if target_name not in self.program.modules:
                    continue
                if color.get(target_name) == GRAY:
                    idx = stack.index(target_name)
                    cycle = tuple(stack[idx:] + [target_name])
                    key = tuple(sorted(cycle))
                    if key not in reported:
                        reported.add(key)
                        self.sink.error(
                            "E0104",
                            "import cycle: " + " -> ".join(cycle),
                            imp.span,
                            expected={"acyclic": True},
                            found={"cycle": " -> ".join(cycle)},
                        )
                elif color.get(target_name) == WHITE:
                    visit(target_name, stack)
            stack.pop()
            color[name] = BLACK

        for name in sorted(self.program.modules):
            if color[name] == WHITE:
                visit(name, [])


def load_program(
    paths: list[str], sink: DiagnosticSink, options: LoadOptions | None = None
) -> ProgramInfo:
    return Loader(sink, options).load(paths)
