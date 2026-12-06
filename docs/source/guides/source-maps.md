# Generated-line source maps

The explicit Python API parse_with_source_map returns a SourceMapResult
containing generated Python and a tuple of one-based generated-line origins.
Use result.lookup(line) to look up a generated traceback line and
result.to_dict() to serialize the map. Paths are relative to the project
root, or @builtin/ for bundled headers; in-memory source is <input>.

O0 syntax-only lowering preserves original line positions. Flattened
headers have their own file and line identities. Transformations that
change line structure (AST optimization, native or runtime directives)
are conservatively marked unknown; never guess a location. Columns are
not mapped, and the compiler does not modify Python's traceback machinery.
Maps include the trailing empty line if the generated source ends in a
newline. This is an API foundation, not a complete debugger/source-map format.
