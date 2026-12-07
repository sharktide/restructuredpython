# Compiler optimization reports

Use the read-only inspection command before selecting optimization settings:

```shell
repy-inspect processing.repy -O3
repy-inspect processing.py -O2
```

The JSON report includes the selected optimization level, source and generated character counts, whether syntax lowering or AST optimization changed the source, actual pass counts, and counts of recognized native dispatch decorators. It never runs the program or writes generated files. It does not include source text, absolute paths, runtime payloads or function names. Compiler warnings and errors may still appear on stderr.

The default report level is O0, independent of project optimization config; choose the desired level explicitly to compare builds. REPY includes are resolved normally and may be read; Python files are inspected as Python rather than transpiled. The report measures declared native sites, not whether the native extension is available or whether runtime type guards succeed. Manually authored decorators using internal generated names may also be counted. Use runtime benchmarks for measured performance. Source and generated text have bounded reporting limits; inspection is not a sandbox for untrusted input.

The Python API is `from restructuredpython.inspection import inspect_source, inspect_file`. It returns a versioned JSON-serializable dictionary.
