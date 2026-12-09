# Compilation APIs

    import restructuredpython as repy
    output = repy.compile_file("main.repy", check=True, optimization=0)

## Signatures

    compile_file(filename, output=None, *, check=False, include_root=None,
                 max_unroll=None, optimization=None, incremental=None)

    compile_project(filename, *, mode=None, check=False, max_unroll=None,
                    optimization=None, incremental=None, workers=None,
                    cache_headers=None)

The first returns an output Path; the second returns output paths in
deterministic source order. Check mode returns planned paths without
writing. Project paths may be relative to the working directory.
Outputs must be regular Python files, not aliases of source files.

Guard programmatic multiprocessing entrypoints with
if __name__ == "__main__". Workers do not publish outputs; the parent
stages results and performs best-effort rollback on publication failure.

## Header utilities

    compile_header_file(header_filename, mode="classic", *,
                        max_unroll=None, optimization=None)
    process_includes(code, input_file=".", mode="classic", *,
                     include_root=None, max_unroll=None)

The first returns transpiled header text; the second returns a pair of
compiled headers and remaining source. Root confinement and cycle
detection apply. Headers are textual inclusion, not independent imports.

## AOT

See [AOT](../../guides/aot.md) for restructuredpython.aot.build_module
and build_modules. Native artifacts require a trusted toolchain and
a new destination.
