# Copyright 2025 Rihaan Meher

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#     http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Public compiler API and command-line entry points."""
import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from collections import OrderedDict
import fnmatch
import os
import shutil
import stat
import sys
import tempfile
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .parser import parse_repython, split_includes, _parse_repython, _split_includes_details
from .optimizer import optimize_python, validate_optimization
from .native_compiler import validate_native_bindings
from .unroll import DEFAULT_MAX_UNROLL, validate_max_unroll
from .tempload import execute_code_temporarily
from .source_map import SourceMapResult, SourceLocation

try:
    __version__ = version("restructuredpython")
except PackageNotFoundError:
    __version__ = "2.6.0"

PREDEFINED_HEADERS_DIR = Path(__file__).resolve().parent / "predefined"
_HEADER_SUFFIXES = {".repy", ".cdata", ".py"}
_MAX_INCLUDE_DEPTH = 64


def _source_root(directory):
    # Use the nearest project config, otherwise the individual source directory.
    for candidate in (directory, *directory.parents):
        if (candidate / "repyconfig.toml").is_file():
            return candidate
    return directory


def _config_table(root):
    config_path = root / "repyconfig.toml"
    if not config_path.is_file():
        return {}
    with config_path.open("rb") as file:
        config = tomllib.load(file).get("config", {})
    if not isinstance(config, dict):
        raise ValueError("[config] must be a TOML table")
    return config


def _validate_incremental(value):
    if type(value) is not bool:
        raise ValueError("incremental must be a boolean")
    return value


def _configured_optimization(root, override):
    return validate_optimization(_config_table(root).get("optimization", 0)
                                 if override is None else override)


def _configured_unroll(root, override):
    if override is not None:
        return validate_max_unroll(override)
    return validate_max_unroll(_config_table(root).get("max_unroll", DEFAULT_MAX_UNROLL))


def _read_source(path):
    if not Path(path).is_file():
        raise OSError(f"Not a regular source file: {path}")
    return Path(path).read_text(encoding="utf-8-sig")


def _resolve_header(name, directory, root):
    """Resolve only source headers within the project or bundled header tree."""
    builtin_root = PREDEFINED_HEADERS_DIR.resolve()
    if all(part.isidentifier() for part in name.split(".")):
        candidate = builtin_root.joinpath(*name.split(".")).with_suffix(".py").resolve()
        if candidate.is_relative_to(builtin_root) and candidate.is_file():
            return candidate
    candidate = (directory / name).resolve()
    # A nested bundled header may reference another bundled header, not arbitrary
    # installation files. A user-supplied header cannot escape its source root.
    allowed = builtin_root if directory.is_relative_to(builtin_root) else root
    if not candidate.is_relative_to(allowed):
        raise ValueError(f"Include escapes allowed source root: {name!r}")
    if candidate.suffix.lower() not in _HEADER_SUFFIXES:
        raise ValueError(f"Unsupported header type: {name!r}")
    if not candidate.is_file():
        raise FileNotFoundError(f"Included file {name!r} not found (from {directory})")
    return candidate


class _HeaderCache:
    """Bounded, build-local cache of header bodies, never flattened includes."""
    MAX_CHARS = 1024 * 1024
    MAX_ENTRIES = 64

    def __init__(self):
        self.entries = OrderedDict()
        self.chars = 0
        self.split_entries = OrderedDict()
        self.split_chars = 0

    def split(self, source):
        # Cache only content-dependent successful scans. Never cache paths,
        # recursive results, or filesystem metadata.
        if "include" not in source or len(source) > self.MAX_CHARS:
            return _split_includes_details(source)
        if source in self.split_entries:
            self.split_entries.move_to_end(source)
            return self.split_entries[source][0]
        includes, body, known_python = _split_includes_details(source)
        result = (tuple(includes), body, known_python)
        size = len(source) + len(body) + sum(map(len, includes))
        if size > self.MAX_CHARS:
            return result
        while self.split_entries and (len(self.split_entries) >= self.MAX_ENTRIES
                                      or self.split_chars + size > self.MAX_CHARS):
            _, (_, old_size) = self.split_entries.popitem(last=False)
            self.split_chars -= old_size
        self.split_entries[source] = (result, size)
        self.split_chars += size
        return result

    def transpile(self, body, mode, max_unroll):
        key = (body, mode, max_unroll)
        if key in self.entries:
            self.entries.move_to_end(key)
            return self.entries[key]
        result = parse_repython(body, mode, max_unroll=max_unroll)
        size = len(body) + len(result)
        if size > self.MAX_CHARS:
            return result
        while self.entries and (len(self.entries) >= self.MAX_ENTRIES
                                or self.chars + size > self.MAX_CHARS):
            old_key, old_value = self.entries.popitem(last=False)
            self.chars -= len(old_key[0]) + len(old_value)
        self.entries[key] = result
        self.chars += size
        return result


def _expand_header(path, mode, stack, seen, root, max_unroll, origins=None, cache=None):
    if path in stack:
        cycle = " -> ".join(str(item) for item in (*stack, path))
        raise SyntaxError(f"Circular include: {cycle}")
    if path in seen:
        return ""
    if len(stack) >= _MAX_INCLUDE_DEPTH:
        raise SyntaxError(f"Maximum include depth ({_MAX_INCLUDE_DEPTH}) exceeded")
    source = _read_source(path)
    scanned = cache.split(source) if cache is not None and origins is None else None
    headers, body, known_python = _process_includes(source, path.parent, mode,
                                      (*stack, path), seen, root, max_unroll, origins, cache,
                                      scanned=scanned)
    seen.add(path)
    if known_python:
        generated = _mapped_body(body, mode, max_unroll, path, root, origins, known_python=True)
    elif cache is not None and origins is None:
        generated = cache.transpile(body, mode, max_unroll)
    else:
        generated = _mapped_body(body, mode, max_unroll, path, root, origins)
    return headers + generated + "\n"


def _process_includes(code, directory, mode, stack, seen, root, max_unroll, origins=None, cache=None, *, scanned=None):
    includes, body, known_python = _split_includes_details(code) if scanned is None else scanned
    headers = []
    for name in includes:
        path = _resolve_header(name, directory, root)
        headers.append(_expand_header(path, mode, stack, seen, root, max_unroll, origins, cache))
    return "".join(headers), body, known_python


def compile_header_file(header_filename, mode="classic", *, max_unroll=None, optimization=None):
    """Transpile a header, resolving nested includes inside its source tree."""
    path = Path(header_filename).resolve()
    root = _source_root(path.parent)
    generated = _expand_header(path, mode, (), set(), root, _configured_unroll(root, max_unroll))
    if generated != _read_source(path) + "\n":
        generated = validate_native_bindings(generated)
    return optimize_python(generated, _configured_optimization(root, optimization)).source


def process_includes(code, input_file=".", mode="classic", *, include_root=None,
                     max_unroll=None, _origins=None, _header_cache=None):
    """Return compiled headers and source; disallow includes outside include_root."""
    if not isinstance(code, str):
        raise TypeError("source code must be a string")
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    if str(input_file) == ".":
        directory, stack = Path.cwd().resolve(), ()
    else:
        source = Path(input_file).resolve()
        directory, stack = source.parent, (source,)
    root = Path(include_root).resolve() if include_root is not None else _source_root(directory)
    if not directory.is_relative_to(root):
        raise ValueError(f"Source is outside the include root: {directory}")
    headers, body, _ = _process_includes(code, directory, mode, stack, set(), root,
                                         _configured_unroll(root, max_unroll), _origins, _header_cache)
    return headers, body


def _mapped_body(body, mode, max_unroll, path, root, origins, *, known_python=False):
    lower = _parse_repython if known_python else parse_repython
    options = {"known_python": True} if known_python else {}
    if origins is None:
        return lower(body, mode, max_unroll=max_unroll, **options)
    lines = []
    result = lower(body, mode, max_unroll=max_unroll, _line_origins=lines, **options)
    builtin_root = PREDEFINED_HEADERS_DIR.resolve()
    if path is None:
        name = '<input>'
    elif path.is_relative_to(root):
        name = path.relative_to(root).as_posix()
    elif path.is_relative_to(builtin_root):
        name = '@builtin/' + path.relative_to(builtin_root).as_posix()
    else:
        raise ValueError('Cannot map a source outside the allowed roots')
    origins.extend(SourceLocation(name, line) if line is not None else None for line in lines)
    return result


def parse(source_code, *, filename=".", mode="classic", include_root=None,
          max_unroll=None, optimization=None, _origins=None, _header_cache=None):
    """Transpile text without executing it; includes are confined to the source root."""
    if not isinstance(source_code, str):
        raise TypeError("source code must be a string")
    path = None if str(filename) == "." else Path(filename).resolve()
    directory = Path.cwd().resolve() if path is None else path.parent
    root = Path(include_root).resolve() if include_root is not None else _source_root(directory)
    max_unroll = _configured_unroll(root, max_unroll)
    if not directory.is_relative_to(root):
        raise ValueError(f"Source is outside the include root: {directory}")
    normalized = source_code.replace("\r\n", "\n").replace("\r", "\n")
    stack = () if path is None else (path,)
    headers, body, known_python = _process_includes(normalized, directory, mode, stack, set(),
                                                     root, max_unroll, _origins, _header_cache)
    generated = headers + _mapped_body(body, mode, max_unroll, path, root, _origins,
                                       known_python=known_python)
    # Plain Python must not be subject to compiler-internal name reservations.
    if generated != normalized:
        generated = validate_native_bindings(generated)
    result = optimize_python(generated, _configured_optimization(root, optimization)).source
    if _origins is not None and (result != generated or len(_origins) != (result.count('\n') + 1)):
        _origins[:] = [None] * len(result.split('\n'))
    return result


def parse_with_source_map(source_code, *, filename='.', mode='classic', include_root=None,
                          max_unroll=None, optimization=None):
    """Compile with conservative generated-line provenance (no execution)."""
    origins = []
    generated = parse(source_code, filename=filename, mode=mode, include_root=include_root,
                      max_unroll=max_unroll, optimization=optimization, _origins=origins)
    return SourceMapResult(generated, tuple(origins))


def _validate_output_path(source, output=None, *, resolved_source=None):
    """Return a validated output and its resolved path from one preflight."""
    target = Path(output) if output is not None else source.with_suffix(".py")
    if target.suffix.lower() != ".py":
        raise ValueError(f"Output must be a .py file: {target}")
    try:
        metadata = target.lstat()
    except FileNotFoundError:
        metadata = None
    if metadata is not None and stat.S_ISLNK(metadata.st_mode):
        raise ValueError(f"Output must not be a symbolic link: {target}")
    resolved_target = target.resolve()
    if resolved_source is None:
        resolved_source = source.resolve()
    if resolved_target == resolved_source:
        raise ValueError("Output must not overwrite the source file")
    if metadata is not None:
        # Compare file identity, not just spelling, to reject hardlinks.
        # Use stat on the target (rather than lstat metadata) for Windows
        # junction/reparse-point behavior consistent with Path.samefile.
        try:
            source_metadata = source.stat()
        except FileNotFoundError:
            source_metadata = None
        target_metadata = target.stat()
        if source_metadata is not None and os.path.samestat(source_metadata, target_metadata):
            raise ValueError("Output must not overwrite the source file")
        if not stat.S_ISREG(target_metadata.st_mode):
            raise ValueError(f"Output must be a regular file: {target}")
    return target, resolved_target


def _output_path(source, output=None):
    return _validate_output_path(source, output)[0]


def _generate(source, *, include_root=None, mode="classic", max_unroll=None, optimization=None, _header_cache=None):
    if source.suffix.lower() != ".repy":
        raise ValueError(f"Expected a .repy source file: {source}")
    text = _read_source(source)
    # Project builds already resolve settings and supply explicit validated
    # O0 and unroll values. A successful CPython compile proves that ordinary
    # Python wins over REPY syntax, just as the parser's AST probe does.
    # Keep the normal pipeline for ambiguous REPY input and failed probes.
    if (type(optimization) is int and optimization == 0 and type(max_unroll) is int
            and include_root is not None and mode == "classic"
            and not any(marker in text for marker in ("|>", "??", "<OPTIMIZE", "/*",
                                                       "include ", "unless ", "const ", "constexpr "))):
        root = Path(include_root).resolve()
        if source.resolve().parent.is_relative_to(root):
            validate_max_unroll(max_unroll)
            try:
                compiled = compile(text, str(source), "exec")
            except (SyntaxError, ValueError):
                pass
            else:
                return text, compiled
    code = parse(text, filename=source, mode=mode, include_root=include_root,
                 max_unroll=max_unroll, optimization=optimization, _header_cache=_header_cache)
    compiled = compile(code, str(source), "exec")
    return code, compiled


def _stage_file(target, *, code=None, backup=False):
    """Create a sibling staging file; never truncate an existing output."""
    fd, name = tempfile.mkstemp(prefix=".repy-", suffix=".tmp", dir=target.parent)
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as file:
            if backup:
                with target.open("rb") as source:
                    shutil.copyfileobj(source, file)
            else:
                file.write(code.encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        if target.exists():
            if backup:
                shutil.copymode(target, staged)
            else:
                os.chmod(staged, stat.S_IMODE(target.stat().st_mode) & 0o777)
        return staged
    except BaseException:
        staged.unlink(missing_ok=True)
        raise


def _write_outputs(outputs, *, incremental=False):
    """Stage all writes, atomically replace each target, roll back on failure.

    This is best-effort project rollback, not a filesystem-wide transaction:
    external processes must not edit the same targets during compilation.
    """
    staged = []
    backups = {}
    committed = []
    retained = set()
    try:
        for target, code in outputs:
            # Recheck after validation to catch changed output types.
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"Unsafe output target: {target}")
            if incremental and target.exists():
                # Compare exact generated bytes, never mtimes or an untrusted cache.
                expected = code.encode("utf-8")
                metadata = target.stat()
                if metadata.st_nlink == 1 and metadata.st_size == len(expected):
                    with target.open("rb") as file:
                        if file.read(len(expected) + 1) == expected:
                            continue
            if target.exists():
                backups[target] = _stage_file(target, backup=True)
            staged.append((target, _stage_file(target, code=code)))
        for target, temporary in staged:
            os.replace(temporary, target)
            committed.append(target)
    except BaseException as error:
        failures = []
        for target in reversed(committed):
            try:
                if target in backups:
                    os.replace(backups[target], target)
                else:
                    target.unlink()
            except OSError as rollback_error:
                if target in backups:
                    retained.add(backups[target])
                failures.append(f"{target}: {rollback_error}")
        if failures:
            raise OSError(
                f"Output rollback failed: {'; '.join(failures)}. "
                f"Retained backups: {', '.join(map(str, retained))}"
            ) from error
        raise
    finally:
        for temporary in [path for _, path in staged] + list(backups.values()):
            if temporary not in retained:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    # A temporary-file cleanup failure must not hide the real error.
                    pass


def compile_file(filename, output=None, *, check=False, include_root=None,
                 max_unroll=None, optimization=None, incremental=None):
    """Validate and compile a .repy file, returning the output path."""
    source = Path(filename)
    target = _output_path(source, output)
    code, _ = _generate(source, include_root=include_root, max_unroll=max_unroll, optimization=optimization)
    root = Path(include_root).resolve() if include_root is not None else _source_root(source.resolve().parent)
    incremental = _validate_incremental(_config_table(root).get("incremental", False) if incremental is None else incremental)
    if not check:
        _write_outputs([(target, code)], incremental=incremental)
    return target


def _validate_workers(workers):
    if type(workers) is not int or not 1 <= workers <= 16:
        raise ValueError("workers must be an integer from 1 to 16")
    return workers


def _project_chunksize(task_count, workers):
    # Keep enough chunks for heterogeneous source sizes while amortizing IPC
    # and serialization overhead for large collections of small modules.
    return max(1, min(16, task_count // (workers * 8)))


def _compile_project_source(task, cache=None):
    source, root, max_unroll, optimization, check = task
    generated, _ = _generate(source, include_root=root, max_unroll=max_unroll,
                             optimization=optimization, _header_cache=cache)
    # Validation still compiles the full source to catch scope errors.
    # Check-only workers need not serialize or retain generated text.
    return None if check else generated


_worker_cache = None


def _init_worker_cache(enabled):
    global _worker_cache
    _worker_cache = _HeaderCache() if enabled else None


def _compile_worker_source(task):
    return _compile_project_source(task, _worker_cache)


def compile_project(filename, *, mode=None, check=False, max_unroll=None,
                    optimization=None, incremental=None, workers=None, cache_headers=None):
    """Compile sources relative to the directory containing the config."""
    config_path = Path(filename).resolve()
    with config_path.open("rb") as file:
        data = tomllib.load(file)
    config = data.get("config", {})
    if not isinstance(config, dict):
        raise ValueError("[config] must be a TOML table")
    if mode is not None:
        modes = data.get("modes", {})
        if not isinstance(modes, dict) or not isinstance(modes.get(mode), dict):
            raise ValueError(f"Unknown compile mode: {mode}")
        config = {**config, **modes[mode]}
    if config.get("compile") != "all":
        raise ValueError("config.compile must be 'all'")
    max_unroll = validate_max_unroll(config.get("max_unroll", DEFAULT_MAX_UNROLL)
                                     if max_unroll is None else max_unroll)
    optimization = validate_optimization(config.get("optimization", 0) if optimization is None else optimization)
    incremental = _validate_incremental(config.get("incremental", False) if incremental is None else incremental)
    workers = _validate_workers(config.get("workers", 1) if workers is None else workers)
    cache_headers = config.get("cache_headers", False) if cache_headers is None else cache_headers
    if type(cache_headers) is not bool:
        raise ValueError("cache_headers must be a boolean")
    root = config_path.parent
    patterns = config.get("exclude", [])
    if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
        raise ValueError("config.exclude must be a list of glob strings")
    patterns = [p.removeprefix("./").replace("\\", "/") for p in patterns]

    def excluded(path):
        name = path.relative_to(root).as_posix()
        return any(fnmatch.fnmatchcase(name, pattern)
                   or (pattern.endswith("/") and name.startswith(pattern))
                   for pattern in patterns)

    files = sorted(p for p in root.rglob("*")
                   if p.suffix.lower() == ".repy" and not excluded(p) and p.is_file())
    pairs = []
    seen = {}
    for source in files:
        resolved_source = source.resolve()
        if not resolved_source.is_relative_to(root):
            raise ValueError(f"Project source escapes project root: {source}")
        target, resolved_target = _validate_output_path(source, resolved_source=resolved_source)
        # Conservative case-folding prevents collisions on case-insensitive
        # filesystems, including macOS volumes.
        key = str(resolved_target).casefold()
        if key in seen:
            raise ValueError(f"Output collision: {seen[key]} and {source} -> {target}")
        seen[key] = source
        pairs.append((source, target))
    # Compile each source once and stage every result before replacing any output.
    tasks = [(source, root, max_unroll, optimization, check) for source, _ in pairs]
    if workers > 1 and len(tasks) > 1:
        # Spawn avoids inheriting arbitrary parent process state through fork.
        # Workers only transpile/validate, and never publish generated files.
        with ProcessPoolExecutor(max_workers=min(workers, len(tasks)),
                                 mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_init_worker_cache, initargs=(cache_headers,)) as pool:
            generated = list(pool.map(_compile_worker_source, tasks,
                                      chunksize=_project_chunksize(len(tasks), min(workers, len(tasks)))))
    else:
        cache = _HeaderCache() if cache_headers else None
        generated = [_compile_project_source(task, cache) for task in tasks]
    if not check:
        _write_outputs([(target, code) for (_, target), code in zip(pairs, generated)],
                       incremental=incremental)
    cwd = Path.cwd().resolve()
    return [target.relative_to(cwd) if target.is_relative_to(cwd) else target
            for _, target in pairs]


def _prepare_run(filename, max_unroll=None, optimization=None):
    source = Path(filename).resolve()
    _, compiled = _generate(source, mode="launch", max_unroll=max_unroll, optimization=optimization)
    return source, compiled


def run_file(filename, args=(), *, max_unroll=None, optimization=None):
    """Run trusted code in a fresh main namespace (not a security sandbox)."""
    source, compiled = _prepare_run(filename, max_unroll, optimization)
    execute_code_temporarily(compiled, source, args)


def _configure_windows_stdio():
    """Use UTF-8 for redirected Windows CLI streams, unless explicitly configured."""
    if os.name != "nt" or os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def _version_option(parser):
    parser.add_argument("-v", "--version", action="version",
                        version=f"reStructuredPython {__version__}")


def _report_error(error):
    print(f"repy: {error}", file=sys.stderr)
    return 1


def _launch_cli(filename, args=(), *, max_unroll=None, optimization=None):
    try:
        source, compiled = _prepare_run(filename, max_unroll, optimization)
    except (OSError, SyntaxError, ValueError, RuntimeError) as error:
        return _report_error(error)
    # Keep user-script tracebacks separate from compiler diagnostics.
    execute_code_temporarily(compiled, source, args)
    return 0


def main(argv=None):
    """CLI compiler; return an exit status (use compile_file for programmatic calls)."""
    _configure_windows_stdio()
    parser = argparse.ArgumentParser(prog="repy", description="Compile REPY to Python.")
    _version_option(parser)
    parser.add_argument("-O", "--optimization", type=int, choices=range(4), help="Compiler optimization level (default 0)")
    parser.add_argument("filename", help="A .repy file or repyconfig.toml")
    parser.add_argument("--max-unroll", type=int, help="Maximum explicit loop unroll factor (default 128)")
    parser.add_argument("-j", "--workers", type=int, help="Project compiler processes (1–16; default 1)")
    parser.add_argument("-o", "--output", help="Output path for a single source")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    parser.add_argument("--incremental", action=argparse.BooleanOptionalAction, default=None,
                        help="Avoid rewriting byte-identical generated outputs")
    parser.add_argument("--cache-headers", action=argparse.BooleanOptionalAction, default=None,
                        help="Reuse identical header transpilation within a project build")
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress success output")
    parser.add_argument("-m", "--mode", help="Named project compile configuration")
    parser.add_argument("-l", "--launch", action="store_true", help="Run instead of compiling")
    parser.add_argument("--target", help="Explicit compiler plugin target (default: Python)")
    parser.add_argument("--plugin", action="append", default=[], help="Explicitly activate an installed compiler plugin")
    args = parser.parse_args(argv)
    if args.target or args.plugin:
        if not args.target or not args.plugin:
            parser.error("--target and --plugin must be supplied together")
        if (args.launch or args.mode or args.workers is not None or args.cache_headers is not None
                or args.incremental is not None or args.optimization is not None or args.max_unroll is not None
                or Path(args.filename).suffix.lower() != ".repy"):
            parser.error("Plugin targets support single-file builds only; Python-specific options are unavailable")
        try:
            from .plugins import compile_file as compile_plugin_file
            output = compile_plugin_file(args.filename, target=args.target, plugins=args.plugin,
                                         output=args.output, check=args.check)
            if not args.quiet:
                print(f"{'Checked' if args.check else 'Compiled'}: {output}")
            return 0
        except (OSError, SyntaxError, ValueError, RuntimeError) as error:
            return _report_error(error)
    if args.launch:
        if args.output or args.check or args.mode or args.incremental is not None or args.workers is not None or args.cache_headers is not None:
            parser.error("--launch cannot be combined with --output, --check, --mode, --incremental, --workers or --cache-headers")
        return _launch_cli(args.filename, max_unroll=args.max_unroll, optimization=args.optimization)
    try:
        if Path(args.filename).name == "repyconfig.toml":
            if args.output:
                parser.error("--output is only supported for single-file compilation")
            outputs = compile_project(args.filename, mode=args.mode, check=args.check, max_unroll=args.max_unroll, optimization=args.optimization, incremental=args.incremental, workers=args.workers, cache_headers=args.cache_headers)
        else:
            if args.mode or args.workers is not None or args.cache_headers is not None:
                parser.error("--mode, --workers and --cache-headers require repyconfig.toml")
            outputs = [compile_file(args.filename, args.output, check=args.check,
                                    max_unroll=args.max_unroll, optimization=args.optimization, incremental=args.incremental)]
        if not args.quiet:
            action = "Checked" if args.check else "Compiled"
            for output in outputs:
                print(f"{action}: {output}")
        return 0
    except (OSError, SyntaxError, ValueError, RuntimeError) as error:
        return _report_error(error)


def launch(argv=None):
    """Run a REPY script, forwarding arguments and preserving exception tracebacks."""
    _configure_windows_stdio()
    parser = argparse.ArgumentParser(prog="repycl", description="Run a REPY script.")
    _version_option(parser)
    parser.add_argument("-O", "--optimization", type=int, choices=range(4), help="Compiler optimization level (default 0)")
    parser.add_argument("--max-unroll", type=int, default=None)
    parser.add_argument("filename")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Arguments for the script")
    args = parser.parse_args(argv)
    return _launch_cli(args.filename, args.args, max_unroll=args.max_unroll, optimization=args.optimization)


if __name__ == "__main__":
    raise SystemExit(main())
