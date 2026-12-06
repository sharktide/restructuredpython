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
import fnmatch
import os
import sys
import tomllib
from pathlib import Path
from importlib.metadata import PackageNotFoundError, version

from .parser import parse_repython, split_includes
from .tempload import execute_code_temporarily

try:
    __version__ = version("restructuredpython")
except PackageNotFoundError:
    __version__ = "2.6.0"

PREDEFINED_HEADERS_DIR = Path(__file__).resolve().parent / "predefined"


def _read_source(path):
    return Path(path).read_text(encoding="utf-8-sig")


def _resolve_header(name, directory):
    # Only dotted identifiers can resolve to built-in headers.
    if all(part.isidentifier() for part in name.split(".")):
        candidate = PREDEFINED_HEADERS_DIR.joinpath(*name.split(".")).with_suffix(".py")
        if candidate.is_file():
            return candidate
    return (directory / name).resolve()


def _expand_header(path, mode, stack, seen):
    path = Path(path).resolve()
    if path in stack:
        cycle = " -> ".join(str(item) for item in (*stack, path))
        raise SyntaxError(f"Circular include: {cycle}")
    if path in seen:
        return ""
    headers, body = _process_includes(_read_source(path), path.parent, mode,
                                      (*stack, path), seen)
    seen.add(path)
    return headers + parse_repython(body, mode) + "\n"


def _process_includes(code, directory, mode, stack, seen):
    includes, body = split_includes(code)
    headers = []
    for name in includes:
        path = _resolve_header(name, directory)
        if not path.is_file():
            raise FileNotFoundError(f"Included file {name!r} not found (from {directory})")
        headers.append(_expand_header(path, mode, stack, seen))
    return "".join(headers), body


def compile_header_file(header_filename, mode="classic"):
    """Transpile a header, resolving nested includes relative to that header."""
    return _expand_header(Path(header_filename), mode, (), set())


def process_includes(code, input_file=".", mode="classic"):
    """Return compiled includes and the remaining source."""
    if str(input_file) == ".":
        directory, stack = Path.cwd(), ()
    else:
        source = Path(input_file).resolve()
        directory, stack = source.parent, (source,)
    return _process_includes(code, directory, mode, stack, set())


def parse(source_code, *, filename=".", mode="classic"):
    """Transpile text without executing it or validating Python syntax."""
    headers, body = process_includes(source_code, filename, mode)
    return headers + parse_repython(body, mode)


def compile_file(filename, output=None, *, check=False):
    """Validate and compile a .repy file, returning the output path.

    With check=True, no file is written; the returned path is the would-be output.
    """
    source = Path(filename)
    if source.suffix.lower() != ".repy":
        raise ValueError(f"Expected a .repy source file: {source}")
    target = Path(output) if output is not None else source.with_suffix(".py")
    if source.resolve() == target.resolve():
        raise ValueError("Output must not overwrite the source file")
    if target.exists() and source.samefile(target):
        raise ValueError("Output must not overwrite the source file")
    code = parse(_read_source(source), filename=source)
    compile(code, str(source), "exec")
    if not check:
        target.write_text(code, encoding="utf-8", newline="\n")
    return target


def compile_project(filename, *, mode=None, check=False):
    """Compile matching sources using the existing working-directory config rules."""
    with Path(filename).open("rb") as file:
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
    patterns = config.get("exclude", [])
    if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
        raise ValueError("config.exclude must be a list of glob strings")
    patterns = [p.removeprefix("./").replace("\\", "/") for p in patterns]

    def excluded(path):
        name = path.as_posix()
        return any(fnmatch.fnmatchcase(name, pattern)
                   or (pattern.endswith("/") and name.startswith(pattern))
                   for pattern in patterns)

    files = sorted(p for p in Path(".").rglob("*")
                   if p.is_file() and p.suffix.lower() == ".repy" and not excluded(p))
    # Validate every source before starting to write project outputs.
    for path in files:
        compile_file(path, check=True)
    return [compile_file(path) for path in files] if not check else [
        path.with_suffix(".py") for path in files
    ]


def run_file(filename, args=()):
    """Transpile and run a script in an isolated main namespace."""
    source = Path(filename).resolve()
    if source.suffix.lower() != ".repy":
        raise ValueError(f"Expected a .repy source file: {source}")
    code = parse(_read_source(source), filename=source, mode="launch")
    execute_code_temporarily(code, source, args)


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


def main(argv=None):
    """CLI compiler; return an exit status (use compile_file for programmatic calls)."""
    parser = argparse.ArgumentParser(prog="repy", description="Compile REPY to Python.")
    _version_option(parser)
    parser.add_argument("filename", help="A .repy file or repyconfig.toml")
    parser.add_argument("-o", "--output", help="Output path for a single source")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress success output")
    parser.add_argument("-m", "--mode", help="Named project compile configuration")
    parser.add_argument("-l", "--launch", action="store_true", help="Run instead of compiling")
    args = parser.parse_args(argv)
    try:
        if args.launch:
            if args.output or args.check or args.mode:
                parser.error("--launch cannot be combined with --output, --check or --mode")
            _configure_windows_stdio()
            run_file(args.filename)
            return 0
        if Path(args.filename).name == "repyconfig.toml":
            if args.output:
                parser.error("--output is only supported for single-file compilation")
            outputs = compile_project(args.filename, mode=args.mode, check=args.check)
        else:
            if args.mode:
                parser.error("--mode requires repyconfig.toml")
            outputs = [compile_file(args.filename, args.output, check=args.check)]
        if not args.quiet:
            action = "Checked" if args.check else "Compiled"
            for output in outputs:
                print(f"{action}: {output}")
        return 0
    except (OSError, SyntaxError, UnicodeError, ValueError) as error:
        return _report_error(error)


def launch(argv=None):
    """Run a REPY script, forwarding arguments and preserving exception tracebacks."""
    parser = argparse.ArgumentParser(prog="repycl", description="Run a REPY script.")
    _version_option(parser)
    parser.add_argument("filename")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Arguments for the script")
    args = parser.parse_args(argv)
    try:
        _configure_windows_stdio()
        run_file(args.filename, args.args)
    except (OSError, SyntaxError, UnicodeError) as error:
        return _report_error(error)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
