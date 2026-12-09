# Troubleshooting

## Command not found

Activate the environment containing REPY, run python -m pip show
restructuredpython and python -m restructuredpython --help. Verify
the editor executable path. Main-branch docs may be ahead of PyPI.

## Syntax and include errors

Run repy main.repy --check. Keep indentation in brace suites, closing
braces on separate lines and Python's elif. Includes must be module-level,
inside the allowed root; inspect the nearest repyconfig.toml.
See the [error index](../error_index/index.rst) for numbered diagnostics.

## Native directive rejected

Use a documented shape, module-level synchronous function and no
additional decorators. The recognizer is not a general C compiler.
Unsupported source shapes are errors; use normal Python or AOT.

## Native execution is not faster

    python -c "from restructuredpython.parser import NATIVE_AVAILABLE; print(NATIVE_AVAILABLE)"

Check exact built-in input types, sizes, overflow and tracing.
Profiling intentionally uses Python fallback. Small workloads can be
slower due to dispatch. Inspect and benchmark representative inputs.

## AOT import/build failure

Use a new destination, compatible C toolchain and matching ABI. Verify
the imported module path. A broken recognized extension can raise
rather than fall back; try a Python-only build.

## Unexpected generated code

Reproduce at -O0 and remove explicit directives one by one. Compare
generated source with equivalent Python. Use parse_with_source_map
for conservative line origins. Report default-semantics regressions
as release blockers.
