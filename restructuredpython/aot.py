"""Explicit, offline AOT builds for trusted REPY modules.

Cython is an optional build-time backend. Runtime imports never build code.
The generated Python is retained next to the platform-specific extension.
"""
import argparse
import io
import importlib.machinery
import keyword
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
import os
import re
import shutil
import sys
import tempfile
import tokenize
from pathlib import Path

from .restructuredpython import parse
from .optimizer import optimize_python, validate_optimization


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


def _build_direct_extension(plan, build, output):
    try:
        from setuptools import Distribution, Extension
    except ImportError as error:
        raise RuntimeError("Install setuptools to build the direct C backend") from error
    source = build / "kernel.c"
    source.write_text(plan.c_source, encoding="ascii")
    distribution = Distribution({"name": "repy-direct-c-local",
                                 "ext_modules": [Extension(plan.companion, [str(source)])]})
    command = distribution.get_command_obj("build_ext")
    command.ensure_finalized()
    command.build_lib = str(output)
    command.build_temp = str(build / "objects")
    command.inplace = False
    command.force = True
    command.run()
    binary = Path(command.get_ext_fullpath(plan.companion))
    if (not binary.is_file() or not binary.resolve().is_relative_to(output.resolve())
            or not any(binary.name.endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES)):
        raise RuntimeError("Direct C backend did not produce a valid extension artifact")
    return binary


def _generated_bytes(source, optimization):
    if source.suffix.lower() == ".repy":
        generated = parse(source.read_text(encoding="utf-8-sig"), filename=source,
                          optimization=optimization)
        data = generated.encode("utf-8")
    else:
        # Ordinary Python is not passed through the REPY parser. Preserve the
        # original encoding, BOM, comments, newline style and source bytes.
        data = source.read_bytes()
        if optimization is not None and validate_optimization(optimization) != 0:
            encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
            original = data.decode(encoding)
            # Cython's leading directive comments affect native semantics.
            # Avoid AST roundtripping when such a source explicitly asks for
            # optimization: rejecting the combination is safer than dropping
            # or relocating compiler settings.
            comments = tokenize.generate_tokens(io.StringIO(original).readline)
            if any(t.type == tokenize.COMMENT and re.match(r"#\s*(?:cython|distutils)\s*:", t.string)
                   for t in comments):
                raise ValueError("AST optimization of Python files with Cython/distutils directives is not supported; use -O0")
            result = optimize_python(original, optimization)
            if result.passes:
                # ast.unparse removes encoding cookies; generated source is UTF-8.
                data = result.source.encode("utf-8")
    compile(data, str(source), "exec")
    return data


def build_module(filename, output_dir, *, module=None, typed=False, python_only=False,
                 overlay=False, optimization=None, backend="cython"):
    """Build one trusted source into a new output directory; return artifact paths.

    The destination must not exist. Build in a sibling temporary directory,
    so failed compilation never replaces an existing application artifact.
    """
    if backend not in {"cython", "c"}:
        raise ValueError("Unknown AOT backend")
    if backend == "c" and (typed or overlay):
        raise ValueError("Direct C backend does not support --typed or --overlay")
    source = Path(filename).resolve()
    if source.suffix.lower() not in {".repy", ".py"} or not source.is_file():
        raise ValueError("Expected a regular .repy or .py source file")
    module = source.stem if module is None else module
    parts = _module_parts(module)
    if len(parts) > 1 and not overlay:
        raise ValueError("Dotted modules require --overlay: copy artifacts into the existing package tree")
    destination = Path(output_dir).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output directory already exists: {destination}")
    if not destination.parent.is_dir():
        raise ValueError("Output directory parent must already exist")
    with tempfile.TemporaryDirectory(prefix=".repy-aot-", dir=destination.parent) as temp:
        staging = Path(temp)
        output = staging / "output"
        paths = _stage_module(source, module, parts, staging / "build", output,
                              typed=typed, python_only=python_only,
                              optimization=optimization, backend=backend)
        _publish_directory(output, destination)
    return [destination / path for path in paths]


def _stage_module(source, module, parts, build, output, *, typed, python_only,
                  optimization, backend):
    """Build a module in a private, caller-owned staging tree."""
    generated = _generated_bytes(source, optimization)
    plan = None
    if backend == "c":
        from .direct_c import plan_direct_c
        plan = plan_direct_c(generated, module)
    relative = Path(*parts).with_suffix(".py")
    fallback = output / relative
    fallback.parent.mkdir(parents=True, exist_ok=True)
    published = plan.wrapper(generated) if plan is not None and not python_only else generated
    compile(published, str(source), "exec")
    if fallback.exists():
        raise ValueError("AOT artifact name collision")
    fallback.write_bytes(published)
    artifacts = [relative]
    if not python_only:
        build.mkdir()
        build_source = build / relative
        build_source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fallback, build_source)
        binary = (_build_direct_extension(plan, build, output) if plan is not None
                  else _build_extension(module, build_source, build, output, typed))
        artifacts.append(binary.relative_to(output))
    return artifacts


def _publish_directory(output, destination):
    # Reserve without overwriting an existing directory. Copying is not atomic.
    destination.mkdir()
    try:
        shutil.copytree(output, destination, dirs_exist_ok=True)
    except BaseException:
        shutil.rmtree(destination)
        raise


def _stage_batch_worker(task):
    source, build, output, typed, python_only, optimization, backend = task
    return _stage_module(source, source.stem, [source.stem], build, output,
                         typed=typed, python_only=python_only,
                         optimization=optimization, backend=backend)


def build_modules(filenames, output_dir, *, typed=False, python_only=False,
                  optimization=None, backend="cython", workers=1):
    """Build independent flat modules before publishing any output."""
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("AOT workers must be an integer from 1 to 8")
    if type(filenames) not in (list, tuple) or not 1 <= len(filenames) <= 64:
        raise ValueError("Batch AOT accepts a list or tuple of 1–64 source paths")
    if backend not in {"cython", "c"}:
        raise ValueError("Unknown AOT backend")
    if backend == "c" and typed:
        raise ValueError("Direct C backend does not support --typed")
    sources = [Path(filename).resolve() for filename in filenames]
    names = set()
    for source in sources:
        if source.suffix.lower() not in {".py", ".repy"} or not source.is_file():
            raise ValueError("Expected regular .py or .repy sources")
        if len(_module_parts(source.stem)) != 1 or source.stem.startswith("_repy_c_"):
            raise ValueError("Batch AOT requires flat module names outside the companion namespace")
        name = source.stem.casefold()
        if name in names:
            raise ValueError("Batch AOT module names must be unique (case-insensitive)")
        names.add(name)
    destination = Path(output_dir).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output directory already exists: {destination}")
    if not destination.parent.is_dir():
        raise ValueError("Output directory parent must already exist")

    artifacts = []
    with tempfile.TemporaryDirectory(prefix=".repy-aot-", dir=destination.parent) as temp:
        staging = Path(temp)
        output = staging / "output"
        output.mkdir()
        occupied = set()
        parallel = workers > 1 and len(sources) > 1
        tasks = [(source, staging / f"b{index}",
                  staging / f"o{index}" if parallel else output,
                  typed, python_only, optimization, backend)
                 for index, source in enumerate(sources)]
        if parallel:
            # Toolchains may modify process-wide settings. Spawn isolated
            # workers instead of using threads; only the parent publishes.
            with ProcessPoolExecutor(max_workers=min(workers, len(tasks)),
                                     mp_context=multiprocessing.get_context("spawn")) as pool:
                results = list(pool.map(_stage_batch_worker, tasks))
        else:
            results = [_stage_batch_worker(task) for task in tasks]
        for task, paths in zip(tasks, results):
            for path in paths:
                if path.name.casefold() in occupied or path.parent != Path("."):
                    raise ValueError("Batch AOT artifact name collision or unexpected path")
                occupied.add(path.name.casefold())
                if parallel:
                    artifact = task[2] / path
                    if not artifact.is_file() or not artifact.resolve().is_relative_to(task[2].resolve()):
                        raise RuntimeError("Unexpected parallel AOT artifact")
                    shutil.copyfile(artifact, output / path)
                artifacts.append(path.name)
        _publish_directory(output, destination)
    return [destination / name for name in artifacts]


def main(argv=None):
    cli = argparse.ArgumentParser(prog="repy-aot", description="Build trusted REPY or Python modules ahead of time.")
    cli.add_argument("filename", nargs="+")
    cli.add_argument("--batch", action="store_true", help="Build up to 64 independent flat modules together")
    cli.add_argument("--workers", type=int, choices=range(1, 9), default=1,
                     help="Independent batch AOT workers (default: 1)")
    cli.add_argument("--output-dir", required=True, help="A new output directory")
    cli.add_argument("--module", help="Dotted Python import name (default: source stem)")
    cli.add_argument("--overlay", action="store_true", help="Emit a dotted module for overlay into an existing package tree")
    cli.add_argument("-O", "--optimization", type=int, choices=range(4),
                     help="Explicit AST optimization level; Python defaults to O0")
    cli.add_argument("--backend", choices=("cython", "c"), default="cython",
                     help="AOT backend; c opts into bounded direct C generation")
    cli.add_argument("--typed", action="store_true", help="Opt into Cython annotation typing (may change semantics)")
    cli.add_argument("--python-only", action="store_true", help="Emit just the generated Python fallback")
    args = cli.parse_args(argv)
    if args.batch and (args.module is not None or args.overlay):
        cli.error("--batch does not support --module or --overlay")
    if not args.batch and args.workers != 1:
        cli.error("--workers requires --batch")
    if not args.batch and len(args.filename) != 1:
        cli.error("Multiple sources require --batch")
    try:
        if args.batch:
            files = build_modules(args.filename, args.output_dir, typed=args.typed,
                                  python_only=args.python_only, optimization=args.optimization, backend=args.backend,
                                  workers=args.workers)
        else:
            files = build_module(args.filename[0], args.output_dir, module=args.module,
                                 typed=args.typed, python_only=args.python_only, overlay=args.overlay,
                                 optimization=args.optimization, backend=args.backend)
    except Exception as error:
        print(f"repy-aot: {error}", file=sys.stderr)
        return 1
    for artifact in files:
        print(artifact)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
