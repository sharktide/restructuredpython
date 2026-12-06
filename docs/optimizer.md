# Optimizing compiler (experimental)

REPY's Python backend now has explicit optimization levels: `-O0` (default,
no new passes), `-O1` (bounded literal folding and constant expression branch
simplification), and `-O2`/`-O3` (also immutable literal membership).
Levels 2 and 3 currently have identical behavior, reserved for further passes.
No application code is executed during optimization.

Set `optimization = 2` in `[config]` or override with
`repy repyconfig.toml -O2`. Single-file compilation and repycl use the
nearest project config; a CLI override wins. The Python API accepts
`optimization=2`. The lower-level `optimize_python(source, level=2)`
returns a source string and pass counts via an OptimizationResult.

This is an opt-in AST pass framework, not a native runtime backend.
Some passes overlap with CPython's own optimizer. Do not assume runtime
speedups without benchmarking. AST rewriting may change comments, formatting,
line numbers, and introspection. Dynamic calls, attribute access, arbitrary
user-defined objects, security checks and arithmetic semantics remain intact.
