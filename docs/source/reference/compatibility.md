# Compatibility and opt-in contract

Default O0 compilation must preserve the logical behavior of valid
Python. The compiler does not automatically change evaluation order,
arithmetic precision, types, caching, concurrency or runtime dependencies.
The installed interpreter's grammar determines supported Python syntax.

## Automatic behavior

The optional C scanner accelerates lexical and structural work; the
reference scanners retain the same lowering contract. Ordinary Python
accepted by the grammar probe is returned unchanged after line-ending
normalization. File reads also accept UTF-8 BOMs. File/project builds
validate generated Python before publication. The parse API lowers
source but is not a substitute for final CPython compilation.

## Explicit opt-ins

| Selection | Contract |
| --- | --- |
| Brace suites, pipelines, headers, comments, unless/until, None operators | Lower only explicitly authored syntax. |
| const/constexpr | Bounded build-time evaluation and snapshots; runtime bindings remain mutable. |
| O1–O3 | AST rewriting, including possible formatting, identity and introspection changes. |
| unroll > 1 | Expanded loops and generated locals; no implicit parallelism. |
| native=True | Recognized functions, guarded exact types/arithmetic, Python fallback. |
| AOT | Explicit ABI-specific extension build; typed mode may change accepted types/precision. |
| bounded_map / legacy wrappers | Explicit concurrency, caching or other runtime effects. |
| Workers, header cache, incremental writes | Explicit build scheduling/reuse; no application rewrite. |

Valid Python-only modules take precedence over REPY grammar. Mixed
files use a narrow explicit grammar; report a reproducible ambiguity
as a compatibility bug.

## Limitations

REPY is not a sandbox, type checker, replacement interpreter or general
native optimizer. Traceback columns, tracing, timing and exact emitted
formatting are not guaranteed for opted-in transformations. Native paths
may differ in signal timing, memory usage or immutable identity where
documented. A Python 3.14 program is not automatically backported to 3.11.

See [production adoption](../guides/production.rst) and
[security](../guides/security.md).
