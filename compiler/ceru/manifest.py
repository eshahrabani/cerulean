"""Declarative Cerulean package manifests and deterministic lockfiles.

The loader consumes only local, content-addressed package roots.  Resolution
never executes build scripts or fetches from the network; a lockfile pins the
exact source graph and hashes.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_NAME = "cerulean.toml"
LOCK_NAME = "cerulean.lock"


class ManifestError(Exception):
    def __init__(self, message: str, path: Path | None = None):
        super().__init__(message)
        self.message = message
        self.path = path


@dataclass
class DependencySpec:
    name: str
    version: str = ""
    hash: str = ""
    path: str = ""
    optional: bool = False


@dataclass
class Package:
    name: str
    version: str = "0.1.0"
    edition: str = "2026"
    license: str = ""


@dataclass
class Manifest:
    root: Path
    package: Package
    dependencies: dict[str, DependencySpec] = field(default_factory=dict)
    features: set[str] = field(default_factory=set)
    deny: set[str] = field(default_factory=set)
    require_least_authority: bool = False
    foreign: dict[str, dict] = field(default_factory=dict)
    profile: dict[str, dict] = field(default_factory=dict)
    path: Path | None = None


@dataclass
class LockedPackage:
    name: str
    version: str
    source: str
    hash: str
    dependencies: list[str] = field(default_factory=list)


@dataclass
class Lockfile:
    packages: list[LockedPackage]
    path: Path | None = None

    def canonical_text(self) -> str:
        lines = ["version = 1", ""]
        for package in sorted(self.packages, key=lambda p: p.name):
            lines.append("[[package]]")
            lines.append(f'name = "{_escape(package.name)}"')
            lines.append(f'version = "{_escape(package.version)}"')
            lines.append(f'source = "{_escape(package.source)}"')
            lines.append(f'hash = "{_escape(package.hash)}"')
            if package.dependencies:
                lines.append("dependencies = [" + ", ".join(f'"{_escape(d)}"' for d in sorted(package.dependencies)) + "]")
            lines.append("")
        return "\n".join(lines)


@dataclass
class Resolution:
    manifest: Manifest
    roots: list[Path]
    packages: list[LockedPackage]
    lock: Lockfile
    lock_text: str

    @property
    def lock_hash(self) -> str:
        return "sha256:" + hashlib.sha256(self.lock_text.encode("utf-8")).hexdigest()


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def find_manifest(start: Path | str) -> Path | None:
    path = Path(start).resolve()
    if path.is_file():
        path = path.parent
    for candidate in (path, *path.parents):
        manifest = candidate / MANIFEST_NAME
        if manifest.is_file():
            return manifest
    return None


def _table(data: dict, key: str) -> dict:
    value = data.get(key, {})
    return value if isinstance(value, dict) else {}


def load_manifest(path: Path | str) -> Manifest:
    manifest_path = Path(path)
    if manifest_path.is_dir():
        manifest_path = manifest_path / MANIFEST_NAME
    if not manifest_path.is_file():
        raise ManifestError(f"manifest not found: {manifest_path}", manifest_path)
    try:
        data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ManifestError(f"invalid manifest: {exc}", manifest_path) from exc
    package_data = _table(data, "package")
    name = str(package_data.get("name", manifest_path.parent.name))
    package = Package(
        name=name,
        version=str(package_data.get("version", "0.1.0")),
        edition=str(package_data.get("edition", "2026")),
        license=str(package_data.get("license", "")),
    )
    dependencies: dict[str, DependencySpec] = {}
    for dep_name, raw in _table(data, "dependencies").items():
        if isinstance(raw, str):
            dependencies[dep_name] = DependencySpec(dep_name, version=raw)
        elif isinstance(raw, dict):
            dependencies[dep_name] = DependencySpec(
                dep_name,
                version=str(raw.get("version", "")),
                hash=str(raw.get("hash", "")),
                path=str(raw.get("path", "")),
                optional=bool(raw.get("optional", False)),
            )
        else:
            raise ManifestError(f"dependency `{dep_name}` must be a string or table", manifest_path)
    features = set()
    feature_data = _table(data, "features")
    for key, values in feature_data.items():
        features.add(key)
        if isinstance(values, list):
            features.update(str(v) for v in values)
    policy = _table(data, "policy")
    deny = set(str(v) for v in policy.get("deny", []) if isinstance(v, str))
    return Manifest(
        root=manifest_path.parent,
        package=package,
        dependencies=dependencies,
        features=features,
        deny=deny,
        require_least_authority=bool(policy.get("require_least_authority", False)),
        foreign=_table(data, "foreign"),
        profile=_table(data, "profile"),
        path=manifest_path,
    )


def package_hash(root: Path) -> str:
    """Hash package sources and manifest content, not timestamps or paths."""
    root = root.resolve()
    files: list[Path] = []
    src = root / "src"
    if src.is_dir():
        files.extend(sorted(p for p in src.rglob("*") if p.is_file()))
    manifest = root / MANIFEST_NAME
    if manifest.is_file():
        files.append(manifest)
    foreign = root / "foreign"
    if foreign.is_dir():
        files.extend(sorted(p for p in foreign.rglob("*") if p.is_file()))
    digest = hashlib.sha256()
    for path in sorted(set(files), key=lambda p: p.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix().encode("utf-8")
        data = path.read_bytes()
        digest.update(len(rel).to_bytes(8, "big"))
        digest.update(rel)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return "sha256:" + digest.hexdigest()


def dependency_root(manifest: Manifest, dep: DependencySpec) -> Path:
    if dep.path:
        candidate = (manifest.root / dep.path).resolve()
    else:
        candidate = manifest.root / "vendor" / dep.name
        if not candidate.is_dir():
            candidate = manifest.root / "deps" / dep.name
    if not candidate.is_dir():
        raise ManifestError(f"dependency `{dep.name}` has no local source root", manifest.path)
    return candidate


def parse_lockfile(path: Path | str) -> Lockfile:
    lock_path = Path(path)
    try:
        data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ManifestError(f"invalid lockfile: {exc}", lock_path) from exc
    packages = []
    for item in data.get("package", []):
        if not isinstance(item, dict):
            continue
        packages.append(
            LockedPackage(
                name=str(item.get("name", "")),
                version=str(item.get("version", "")),
                source=str(item.get("source", "")),
                hash=str(item.get("hash", "")),
                dependencies=[str(d) for d in item.get("dependencies", [])],
            )
        )
    return Lockfile(packages, lock_path)


def _resolve_dependency(manifest: Manifest, dep: DependencySpec, seen: set[str], packages: list[LockedPackage], roots: list[Path]) -> None:
    root = dependency_root(manifest, dep)
    try:
        child = load_manifest(root)
    except ManifestError:
        child = Manifest(root=root, package=Package(dep.name, dep.version or "0.1.0"), path=root / MANIFEST_NAME)
    name = child.package.name or dep.name
    if name in seen:
        return
    seen.add(name)
    actual_hash = package_hash(root)
    if dep.hash and dep.hash != actual_hash:
        raise ManifestError(f"dependency `{name}` hash mismatch: expected {dep.hash}, got {actual_hash}", dep.path or root)
    if dep.path:
        source = Path(dep.path).as_posix()
    elif root.is_relative_to(manifest.root / "vendor"):
        source = root.relative_to(manifest.root).as_posix()
    elif root.is_relative_to(manifest.root / "deps"):
        source = root.relative_to(manifest.root).as_posix()
    else:
        source = os.path.relpath(root, manifest.root).replace(os.sep, "/")
    packages.append(
        LockedPackage(
            name=name,
            version=child.package.version,
            source=source,
            hash=actual_hash,
            dependencies=sorted(child.dependencies),
        )
    )
    roots.append(root)
    for child_dep in child.dependencies.values():
        _resolve_dependency(child, child_dep, seen, packages, roots)


def resolve(manifest: Manifest, *, lock_path: Path | None = None, validate_lock: bool = True) -> Resolution:
    root_hash = package_hash(manifest.root)
    packages = [
        LockedPackage(
            name=manifest.package.name,
            version=manifest.package.version,
            source=".",
            hash=root_hash,
            dependencies=sorted(manifest.dependencies),
        )
    ]
    roots = [manifest.root]
    seen = {manifest.package.name}
    for dep in manifest.dependencies.values():
        _resolve_dependency(manifest, dep, seen, packages, roots)
    lock = Lockfile(packages)
    lock_text = lock.canonical_text()
    resolved = Resolution(manifest, roots, packages, lock, lock_text)
    lock_path = lock_path or manifest.root / LOCK_NAME
    if validate_lock and lock_path.is_file():
        existing = parse_lockfile(lock_path)
        if existing.canonical_text() != lock_text:
            raise ManifestError("lockfile is stale; run `ceru lock`", lock_path)
    return resolved


def write_lock(resolution: Resolution, path: Path | None = None) -> Path:
    out = path or resolution.manifest.root / LOCK_NAME
    out.write_text(resolution.lock_text, encoding="utf-8")
    return out


def vendor(manifest: Manifest) -> list[Path]:
    vendor_root = manifest.root / "vendor"
    vendor_root.mkdir(exist_ok=True)
    out: list[Path] = []
    for dep in manifest.dependencies.values():
        source = dependency_root(manifest, dep)
        target = vendor_root / dep.name
        if source.resolve() == target.resolve():
            out.append(target)
            continue
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        out.append(target)
    return out


def _dependency_line(name: str, path: str, version: str, digest: str) -> str:
    return f'{name} = {{ path = "{_escape(path)}", version = "{_escape(version)}", hash = "{_escape(digest)}" }}'


def add_dependency(manifest_path: Path, name: str, path: str, version: str = "", digest: str = "") -> Manifest:
    manifest_path = Path(manifest_path)
    text = manifest_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    dep_start = None
    dep_end = len(lines)
    for i, line in enumerate(lines):
        if line.strip() == "[dependencies]":
            dep_start = i
            for j in range(i + 1, len(lines)):
                if lines[j].lstrip().startswith("[") and not lines[j].lstrip().startswith("#"):
                    dep_end = j
                    break
            break
    dependency_path = (manifest_path.parent / path).resolve()
    if not digest:
        digest = package_hash(dependency_path)
    if not version:
        try:
            version = load_manifest(dependency_path).package.version
        except ManifestError:
            version = "0.1.0"
    line = _dependency_line(name, path, version, digest)
    if dep_start is None:
        lines.extend(["", "[dependencies]", line])
    else:
        filtered = [item for item in lines[dep_start + 1 : dep_end] if not item.strip().startswith(name + " =")]
        lines = lines[: dep_start + 1] + filtered + [line] + lines[dep_end:]
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return load_manifest(manifest_path)


def remove_dependency(manifest_path: Path, name: str) -> Manifest:
    manifest_path = Path(manifest_path)
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if not line.strip().startswith(name + " =")]
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return load_manifest(manifest_path)
