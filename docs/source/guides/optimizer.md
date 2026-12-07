# Optimizing compiler (experimental)

REPY's Python backend now has explicit optimization levels: `-O0` (default,
no new passes), `-O1` (bounded literal folding and constant expression branch
simplification), `-O2` (also immutable literal membership), and `-O3` (also bounded local integer propagation in straight-line functions).
No application code is executed during optimization.

Set `optimization = 2` in `[config]` or override with
`repy repyconfig.toml -O2`. Single-file compilation and repycl use the
nearest project config; a CLI override wins. The Python API accepts
`optimization=2`. The lower-level `optimize_python(source, level=2)`
returns an OptimizationResult object. Use result.source for generated Python and result.passes for the dictionary of applied pass counts.

This is an opt-in AST pass framework, not a native runtime backend.
Some passes overlap with CPython's own optimizer. Do not assume runtime
speedups without benchmarking. AST rewriting may change comments, formatting,
line numbers, and introspection. Dynamic calls, attribute access, arbitrary
user-defined objects, security checks and arithmetic semantics remain intact.

## O3: local integer propagation

A synchronous undecorated function consisting only of simple local assignments and a final return can be optimized when every expression is provably a bounded integer expression. For example, `units = 25; rate = 4; total = units * rate; return total + 1` (written as separate Python statements) can become `total = 100; return 101` while preserving the local assignments. Dynamic calls, unknown values, global/nonlocal declarations, branches, exception-prone arithmetic and unsupported expressions stop this pass. Integer precision is never reduced. Like other AST passes, it is explicit opt-in and can change tracing, introspection and immutable object identity. No runtime speedup is assumed without a benchmark.

The local pass deliberately excludes exponentiation, shifts, true division, annotated assignment and name-only substitutions; this keeps evaluation bounded and preserves identity for simple aliases. Its operator allowlist is explicit.

## Modern Python syntax preservation

The AST optimizer does not rewrite annotations, lazy type aliases (Python 3.12+), generic type parameter bounds/defaults (Python 3.12/3.13+) or template-string interpolation subtrees (Python 3.14+). Such constructs have observable deferred evaluation or expression spelling. Other eligible expressions can still be optimized. O0 remains exact source passthrough for ordinary Python; opt-in AST roundtripping may normalize formatting.

O3 local propagation conservatively skips functions containing private double-underscore identifiers, since Python class name mangling can make distinct AST names refer to the same local binding. Other eligible literal optimizations are unaffected.
