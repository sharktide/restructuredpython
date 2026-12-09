"""Versioned compiler targets. Plugins are trusted host Python code."""
from __future__ import annotations

import ast
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
import re
from types import MappingProxyType
from typing import Callable, Mapping
from .parser import _parse_repython

API_VERSION = 1
ENTRY_POINT_GROUP = "restructuredpython.plugins"
MAX_SOURCE_BYTES = 256 * 1024
MAX_AST_NODES = 20_000
MAX_AST_DEPTH = 100
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
_SUFFIX = re.compile(r"\.[a-z0-9][a-z0-9.-]{0,31}\Z")


class PluginError(ValueError):
    """Plugin configuration or compilation failure."""


@dataclass(frozen=True)
class CompilationUnit:
    filename: str
    source: str
    tree: ast.Module
    line_origins: tuple[int | None, ...]

    def error(self, node: ast.AST, message: str) -> PluginError:
        line = getattr(node, "lineno", None)
        origin = self.line_origins[line - 1] if line and line <= len(self.line_origins) else None
        where = f"{self.filename}:{origin}" if origin is not None else f"{self.filename}:generated:{line or '?'}"
        return PluginError(f"{where}: {message}")


def _validate_tree(tree: ast.Module) -> None:
    if not isinstance(tree, ast.Module):
        raise PluginError("AST transformation must return ast.Module")
    stack = [(tree, 1)]
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > MAX_AST_NODES or depth > MAX_AST_DEPTH:
            raise PluginError("AST exceeds compiler budget")
        stack.extend((child, depth + 1) for child in ast.iter_child_nodes(node))


def parse_ast(source: str, *, filename: str = "<source>") -> CompilationUnit:
    """Syntax-only frontend; no includes, project config, native or constexpr directives."""
    if not isinstance(source, str):
        raise TypeError("source must be str")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise PluginError("Source exceeds compiler byte budget")
    origins: list[int | None] = []
    try:
        lowered = _parse_repython(source, _line_origins=origins, restricted=True)
        if len(lowered.encode("utf-8")) > MAX_SOURCE_BYTES * 4:
            raise PluginError("Lowered source exceeds compiler byte budget")
        tree = ast.parse(lowered, filename=filename)
        _validate_tree(tree)
    except (RecursionError, OverflowError) as exc:
        raise PluginError("Source exceeds compiler complexity budget") from exc
    return CompilationUnit(filename, lowered, tree, tuple(origins))


@dataclass(frozen=True)
class Target:
    name: str
    suffix: str
    emit: Callable[[CompilationUnit, "TargetContext"], str]
    validators: tuple[Callable[[CompilationUnit, "TargetContext"], None], ...] = ()
    passes: tuple[Callable[[CompilationUnit, "TargetContext"], ast.Module], ...] = ()
    artifact_validators: tuple[Callable[[str, "TargetContext"], None], ...] = ()


@dataclass(frozen=True)
class TargetContext:
    types: Mapping[str, object]
    intrinsics: Mapping[str, object]


class Registry:
    """Per-compilation registry; no automatic activation."""
    def __init__(self):
        self._targets: dict[str, Target] = {}
        self._types: dict[str, dict[str, object]] = {}
        self._intrinsics: dict[str, dict[str, object]] = {}

    def register_target(self, target: Target) -> None:
        if (not isinstance(target, Target) or not _NAME.fullmatch(target.name)
                or target.name == "python" or not _SUFFIX.fullmatch(target.suffix)
                or not callable(target.emit)):
            raise PluginError("Invalid or reserved compiler target")
        if target.name in self._targets:
            raise PluginError(f"Duplicate compiler target: {target.name}")
        self._targets[target.name] = target

    def _register(self, table, target, name, descriptor):
        if target not in self._targets or not isinstance(name, str) or not name.isidentifier():
            raise PluginError("Register a target first and use identifier names")
        entries = table.setdefault(target, {})
        if name in entries:
            raise PluginError(f"Duplicate registration: {target}.{name}")
        entries[name] = descriptor

    def register_type(self, target: str, name: str, descriptor: object) -> None:
        self._register(self._types, target, name, descriptor)

    def register_intrinsic(self, target: str, name: str, descriptor: object) -> None:
        self._register(self._intrinsics, target, name, descriptor)

    def target(self, name: str) -> Target:
        try:
            return self._targets[name]
        except KeyError as exc:
            raise PluginError(f"Unknown compiler target: {name}") from exc

    def context(self, name: str) -> TargetContext:
        self.target(name)
        return TargetContext(MappingProxyType(dict(self._types.get(name, {}))),
                             MappingProxyType(dict(self._intrinsics.get(name, {}))))

    def activate(self, names: list[str]) -> None:
        if not names or len(names) > 16 or len(set(names)) != len(names):
            raise PluginError("Specify distinct plugin names (1–16)")
        if any(not _NAME.fullmatch(name) for name in names):
            raise PluginError("Invalid plugin name")
        entries = metadata.entry_points(group=ENTRY_POINT_GROUP)
        selected = []
        for name in names:
            matches = [entry for entry in entries if entry.name == name]
            if len(matches) != 1:
                raise PluginError(f"Expected exactly one installed entry point for {name}")
            selected.append(matches[0])
        for entry in selected:
            try:
                plugin = entry.load()
                version = getattr(plugin, "api_version", None)
                if type(version) is not int or version != API_VERSION:
                    raise PluginError(f"Incompatible plugin API: {entry.name}")
                plugin.register(self)
            except PluginError:
                raise
            except Exception as exc:
                raise PluginError(f"Plugin {entry.name} activation failed: {exc}") from exc


def compile_source(source: str, *, target: str, registry: Registry,
                   filename: str = "<source>") -> str:
    spec = registry.target(target)
    context = registry.context(target)
    unit = parse_ast(source, filename=filename)
    for validator in spec.validators:
        validator(unit, context)
    for transform in spec.passes:
        tree = transform(unit, context)
        _validate_tree(tree)
        unit = CompilationUnit(unit.filename, unit.source, tree,
                               tuple(None for _ in unit.line_origins))
    for validator in spec.validators:
        validator(unit, context)
    artifact = spec.emit(unit, context)
    if not isinstance(artifact, str) or len(artifact.encode("utf-8")) > MAX_ARTIFACT_BYTES:
        raise PluginError("Target must return a bounded UTF-8 text artifact")
    for validator in spec.artifact_validators:
        validator(artifact, context)
    return artifact


def compile_file(filename, *, target: str, plugins: list[str], output=None,
                 check: bool = False) -> Path:
    source = Path(filename)
    if source.suffix.lower() != ".repy":
        raise PluginError("Expected a .repy file")
    if not source.is_file():
        raise PluginError("Source must be a regular file")
    with source.open("rb") as stream:
        raw = stream.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise PluginError("Source exceeds compiler byte budget")
    registry = Registry()
    registry.activate(plugins)
    spec = registry.target(target)
    destination = Path(output) if output is not None else source.with_suffix(spec.suffix)
    if not destination.name.endswith(spec.suffix) or destination.resolve() == source.resolve():
        raise PluginError(f"Output must have suffix {spec.suffix} and cannot replace source")
    artifact = compile_source(raw.decode("utf-8"), target=target, registry=registry,
                              filename=str(source))
    if not check:
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(artifact)
    return destination
