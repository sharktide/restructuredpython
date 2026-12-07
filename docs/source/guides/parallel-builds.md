# Parallel project builds

For large projects, explicitly enable parallel transpilation:

```shell
repy repyconfig.toml -j 4 --incremental
```

The project configuration accepts `workers = 4` in `[config]` or a selected mode, and the Python API accepts `compile_project(path, workers=4)`. The default is one worker, with a maximum of 16. Processes are spawned instead of forked. Sources, dependencies, and settings must stay unchanged during a build. Workers only compile and validate; they do not execute source or write generated files. The parent publishes outputs in deterministic sorted order only after every source succeeds. This preserves the existing staged-write and rollback design.

Process startup and serialization cost can outweigh gains on small projects. Benchmark a representative build; no application runtime speedup is implied. Programmatic callers using multiprocessing must use the normal Python main-module guard. Do not invoke parallel builds from a non-importable interactive main module; use the CLI instead.

For large sets of small modules, the scheduler automatically batches up to 16 independent tasks per process-pool submission, retaining at least approximately eight chunks per worker when possible. Results and exceptions remain ordered by the original sorted source list. File discovery also filters non-REPY suffixes and excluded paths before testing file type. The report-only `benchmarks/project.py` compares individual tasks against adaptive batching, including process startup and compilation but excluding file publication. Heterogeneous projects or slow filesystems may see little benefit.

Check-only project builds retain complete Python syntax and scope validation but discard generated text inside each worker. This avoids transferring large generated strings to the parent and retaining them for publication that will never occur. Output path ordering, error propagation, and no-write behavior remain unchanged.

For project inputs with explicit O0 settings and no likely REPY-specific tokens, the compiler first attempts a complete CPython compilation. A successful compilation returns the unchanged source and the resulting code object without a separate AST-only probe. Unsuccessful probes, likely REPY syntax and nonzero optimization levels use the normal parser. Root and unroll validation are retained, and `parse()` itself is unchanged. The project benchmark reports an isolated 25,000-line ordinary Python comparison.

Project preflight reuses the resolved source and output paths, avoiding repeated filesystem metadata requests while retaining symbolic-link, hardlink, regular-file and case-insensitive collision checks. Output types are still rechecked before staging. As with existing transactional publication, concurrent external modification of source/output directories is not supported. The project benchmark isolates preflight cost for new outputs.
