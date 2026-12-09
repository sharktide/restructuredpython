# Analysis and source maps

## Optimization API

    from restructuredpython import optimize_python
    result = optimize_python("x = 2 + 3\n", level=1)
    print(result.source, result.passes)

The OptimizationResult contains generated source and a dictionary of pass
counts. This low-level API defaults to level 1; the public compiler
defaults to O0 unless configured. Level 0 preserves input verbatim.

## Source maps

    from restructuredpython import parse_with_source_map
    result = parse_with_source_map("if True {\n    value = 1 |> str\n}\n")
    origin = result.lookup(2)
    assert origin is not None and origin.line == 2
    print(result.to_dict())

Lookup is one-based; invalid indices raise IndexError. Unknown origins
are None. Serialized maps contain relative locations, not generated text.
See [source maps](../../guides/source-maps.md).

## Inspection

    from restructuredpython.inspection import inspect_source
    report = inspect_source("x = 2 + 3", optimization=1, python_only=True)
    print(report)

Inspection returns a JSON-serializable report, not measurements.
The default is O0. inspect_direct_c(filename, optimization=0, module=None)
plans direct C compilation. See [inspection](../../guides/inspection.md).
