"""Read-only compiler diagnostics. No application execution or persistent report."""
import argparse
import ast
from collections import Counter
import json
from pathlib import Path
import sys
import tokenize

from .native_compiler import _valid_kernel_arguments
from .optimizer import optimize_python, validate_optimization
from .restructuredpython import parse

MAX_REPORT_SOURCE = 8 * 1024 * 1024


def _native_counts(tree):
    aliases = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "restructuredpython.native_runtime" and node.level == 0:
            for name in node.names:
                if name.name == "native_function" and (name.asname or "").startswith("_repy_native_dispatch_"):
                    aliases.add(name.asname)
    counts = Counter()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            for dec in node.decorator_list:
                if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                        and dec.func.id in aliases and not dec.keywords and _valid_kernel_arguments(dec.args)):
                    counts[dec.args[0].value] += 1
    return dict(sorted(counts.items()))


def inspect_source(source, *, filename=".", optimization=0, python_only=False, include_root=None, max_unroll=None):
    """Report actual AST pass counts and declared native sites, never run source.

    Explicit optimization defaults to O0, independently of project config.
    Native counts describe emitted decorators, not measured runtime dispatch.
    """
    validate_optimization(optimization)
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if type(python_only) is not bool:
        raise ValueError("python_only must be a boolean")
    if len(source) > MAX_REPORT_SOURCE:
        raise ValueError("Report source exceeds size limit")
    if python_only:
        lowered = source
    else:
        lowered = parse(source, filename=filename, optimization=0, include_root=include_root,
                        max_unroll=max_unroll)
    if len(lowered) > MAX_REPORT_SOURCE:
        raise ValueError("Generated source exceeds report size limit")
    compile(lowered, "<repy inspection>", "exec")
    result = optimize_python(lowered, optimization)
    tree = ast.parse(result.source)
    compile(tree, "<repy inspection>", "exec")
    return {
        "schema_version": 1,
        "optimization": optimization,
        "source_characters": len(source),
        "lowered_characters": len(lowered),
        "optimized_characters": len(result.source),
        "syntax_lowering_changed": lowered != source,
        "ast_optimization_changed": result.source != lowered,
        "passes": result.passes,
        "native_sites": _native_counts(tree),
        "native_sites_kind": "declared_not_measured",
    }


def inspect_file(filename, *, optimization=0):
    path = Path(filename).resolve()
    if path.suffix.lower() not in {".py", ".repy"} or not path.is_file():
        raise ValueError("Expected a regular .py or .repy source")
    # Read bounded bytes and honor normal Python source encodings.
    with path.open("rb") as file:
        data = file.read(MAX_REPORT_SOURCE + 1)
    if len(data) > MAX_REPORT_SOURCE:
        raise ValueError("Report source exceeds size limit")
    if path.suffix.lower() == ".py":
        import io
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        source = data.decode(encoding)
    else:
        source = data.decode("utf-8-sig")
    return inspect_source(source, filename=path, optimization=optimization,
                          python_only=path.suffix.lower() == ".py")


def inspect_direct_c(filename, *, optimization=0, module=None):
    """Plan a direct C build without invoking a toolchain or importing input."""
    from .aot import _generated_bytes, _module_parts
    from .direct_c import MAX_SOURCE, plan_direct_c

    validate_optimization(optimization)
    path = Path(filename).resolve()
    if path.suffix.lower() not in {".py", ".repy"} or not path.is_file():
        raise ValueError("Expected a regular .py or .repy source")
    if path.stat().st_size > MAX_SOURCE:
        raise ValueError("Direct C source exceeds size limit")
    module = path.stem if module is None else module
    if len(_module_parts(module)) != 1:
        raise ValueError("Direct C requires a flat module name")
    generated = _generated_bytes(path, optimization)
    plan = plan_direct_c(generated, module)
    arities = Counter(str(arity) for _, arity in plan.functions)
    return {
        "schema_version": 1,
        "backend": "c",
        "optimization": optimization,
        "eligible": True,
        "function_count": len(plan.functions),
        "parameter_counts": dict(sorted(arities.items())),
        "generated_c_bytes": len(plan.c_source.encode("ascii")),
        "generated_python_bytes": len(generated),
        "verification": "plan_only_not_compiled",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="repy-inspect",
                                     description="Report compile-time transformations without executing source.")
    parser.add_argument("filename")
    parser.add_argument("-O", "--optimization", type=int, choices=range(4), default=0)
    parser.add_argument("--direct-c", action="store_true", help="Validate and report a direct C build plan")
    parser.add_argument("--module", help="Override the direct C module name")
    args = parser.parse_args(argv)
    if args.module is not None and not args.direct_c:
        parser.error("--module requires --direct-c")
    try:
        if args.direct_c:
            report = inspect_direct_c(args.filename, optimization=args.optimization, module=args.module)
        else:
            report = inspect_file(args.filename, optimization=args.optimization)
    except (OSError, SyntaxError, ValueError, RuntimeError) as error:
        print(f"repy-inspect: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
