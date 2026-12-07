# Command-line tools

| Command | Result | Executes application? |
| --- | --- | --- |
| repy | Generated Python or validation-only | No, except explicit --launch |
| repycl | Run without writing generated Python | Yes |
| repy-inspect | JSON optimization or direct C plan | No |
| repy-profile record | Local runtime baseline profile | Yes |
| repy-profile plan | Ranked hotspots from saved report | No |
| repy-aot | Native/Python build artifacts | Trusted build operation |

See [repy](repy.rst), [repycl](repycl.rst) and
[project configuration](repyconfig.toml.rst). Consult installed command
help for version-specific options.

## Inspection

    repy-inspect main.repy -O3
    repy-inspect kernels.py --direct-c --module kernels

-O accepts 0–3 and defaults to 0 regardless of project config.
--direct-c plans the restricted C backend; --module selects its flat
module name. Inspection does not run source or invoke a C compiler.

## Profiling

    repy-profile record --output profile.json main.repy argument
    repy-profile plan profile.json --limit 20 --min-calls 100

Recording executes trusted code, forwards arguments after the filename,
and requires a new output file. Planning reads a local report. Paths
and function names may be sensitive. See [profiling](../guides/profiling.md).

## AOT

    repy-aot kernels.py --backend c --output-dir build-kernels
    repy-aot module.repy --module mypackage.module --overlay --output-dir build-overlay
    repy-aot alpha.py beta.py --batch --workers 2 --output-dir build-batch

| Option | Purpose |
| --- | --- |
| --output-dir | Required new destination. |
| --backend cython/c | Cython (default) or restricted direct C. |
| --typed | Explicit Cython annotation typing. |
| --python-only | Emit fallback without native build. |
| -O 0–3 | Explicit AST optimization. |
| --module NAME | Override single input module name. |
| --overlay | Dotted Cython module for an existing package. |
| --batch | Up to 64 independent flat modules; no module override/overlay. |
| --workers N | Batch workers, 1–8; default 1. |

AOT accepts .py and .repy; .py inputs do not pass through REPY lowering.
Build only trusted source. See [AOT](../guides/aot.md),
[typed AOT](../guides/typed-aot.md) and [direct C](../guides/direct-c.md).
