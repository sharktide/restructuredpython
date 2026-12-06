"""Explicit, offline AOT builds for trusted REPY modules.

Cython is an optional build-time backend. Runtime imports never build code.
The generated Python is retained next to the platform-specific extension.
"""
import argparse
import importlib.machinery
import keyword
import os
import shutil
import sys
import tempfile
from pathlib import Path

from .restructuredpython import parse


def _module_parts(name):
    parts = name.split(".")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if not all(part.upper() not in reserved and part.isascii() and part.isidentifier() and not keyword.iskeyword(part)
               and part != "__init__" for part in parts):
        raise ValueError("module must be a dotted ASCII Python module name, not a package initializer")
    return parts


def _build_extension(module, source, build, output, typed):
    try:
        from Cython.Build import cythonize
        from setuptools import Distribution, Extension
    except ImportError as error:
        raise RuntimeError("Install the optional AOT build dependencies: pip install 'restructuredpython[aot]'") from error
    # Keep safety checks enabled. Explicit Cython directives in trusted source
    # can override settings; this is not a compiler sandbox.
    directives = {
        "language_level": 3, "annotation_typing": typed,
        "infer_types": False, "binding": True,
        "boundscheck": True, "wraparound": True, "nonecheck": True,
        "initializedcheck": True, "overflowcheck": True, "cdivision": False,
    }
    extensions = cythonize(
        [Extension(module, [str(source)])],
        compiler_directives=directives, build_dir=str(build / "cython"),
        quiet=True, force=True,
    )
    distribution = Distribution({"name": "repy-aot-local", "ext_modules": extensions})
    command = distribution.get_command_obj("build_ext")
    command.ensure_finalized()
    command.build_lib = str(output)
    command.build_temp = str(build / "objects")
    command.inplace = False
    command.force = True
    command.run()
    binary = Path(command.get_ext_fullpath(module))
    if not binary.is_file() or not any(binary.name.endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES):
        raise RuntimeError("AOT backend did not produce a loadable extension artifact")
    if not binary.resolve().is_relative_to(output.resolve()):
        raise RuntimeError("AOT backend produced an artifact outside the output tree")
    return binary


def build_module(filename, output_dir, *, module=None, typed=False, python_only=False, overlay=False):
    """Build one trusted source into a new output directory; return artifact paths.

    The destination must not exist. Build in a sibling temporary directory,
    so failed compilation never replaces an existing application artifact.
    """
    source = Path(filename).resolve()
    if source.suffix.lower() != ".repy" or not source.is_file():
        raise ValueError("Expected a regular .repy source file")
    module = source.stem if module is None else module
    parts = _module_parts(module)
    if len(parts) > 1 and not overlay:
        raise ValueError("Dotted modules require --overlay: copy artifacts into the existing package tree")
    destination = Path(output_dir).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output directory already exists: {destination}")
    if not destination.parent.is_dir():
        raise ValueError("Output directory parent must already exist")
    generated = parse(source.read_text(encoding="utf-8-sig"), filename=source)
    compile(generated, str(source), "exec")
    relative = Path(*parts).with_suffix(".py")
    with tempfile.TemporaryDirectory(prefix=".repy-aot-", dir=destination.parent) as temp:
        staging = Path(temp)
        output = staging / "output"
        fallback = output / relative
        fallback.parent.mkdir(parents=True)
        fallback.write_text(generated, encoding="utf-8")
        artifacts = [relative]
        if not python_only:
            build = staging / "build"
            build.mkdir()
            # Cython generates files from a separate source copy; do not
            # publish generated C, object files or build metadata.
            build_source = build / relative
            build_source.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(fallback, build_source)
            binary = _build_extension(module, build_source, build, output, typed)
            artifacts.append(binary.relative_to(output))
        # mkdir reserves the destination without replacing an existing directory.
        # The build is complete before publication; directory copying is not atomic.
        destination.mkdir()
        try:
            shutil.copytree(output, destination, dirs_exist_ok=True)
        except BaseException:
            shutil.rmtree(destination)
            raise
    return [destination / path for path in artifacts]


def main(argv=None):
    cli = argparse.ArgumentParser(prog="repy-aot", description="Build trusted REPY modules ahead of time.")
    cli.add_argument("filename")
    cli.add_argument("--output-dir", required=True, help="A new output directory")
    cli.add_argument("--module", help="Dotted Python import name (default: source stem)")
    cli.add_argument("--overlay", action="store_true", help="Emit a dotted module for overlay into an existing package tree")
    cli.add_argument("--typed", action="store_true", help="Opt into Cython annotation typing (may change semantics)")
    cli.add_argument("--python-only", action="store_true", help="Emit just the generated Python fallback")
    args = cli.parse_args(argv)
    try:
        files = build_module(args.filename, args.output_dir, module=args.module,
                             typed=args.typed, python_only=args.python_only, overlay=args.overlay)
    except Exception as error:
        print(f"repy-aot: {error}", file=sys.stderr)
        return 1
    for artifact in files:
        print(artifact)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
