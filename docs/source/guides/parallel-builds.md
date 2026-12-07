# Parallel project builds

For large projects, explicitly enable parallel transpilation:

```shell
repy repyconfig.toml -j 4 --incremental
```

The project configuration accepts `workers = 4` in `[config]` or a selected mode, and the Python API accepts `compile_project(path, workers=4)`. The default is one worker, with a maximum of 16. Processes are spawned instead of forked. Sources, dependencies, and settings must stay unchanged during a build. Workers only compile and validate; they do not execute source or write generated files. The parent publishes outputs in deterministic sorted order only after every source succeeds. This preserves the existing staged-write and rollback design.

Process startup and serialization cost can outweigh gains on small projects. Benchmark a representative build; no application runtime speedup is implied. Programmatic callers using multiprocessing must use the normal Python main-module guard. Do not invoke parallel builds from a non-importable interactive main module; use the CLI instead.

For large sets of small modules, the scheduler automatically batches up to 16 independent tasks per process-pool submission, retaining at least approximately eight chunks per worker when possible. Results and exceptions remain ordered by the original sorted source list. File discovery also filters non-REPY suffixes and excluded paths before testing file type. The report-only `benchmarks/project.py` compares individual tasks against adaptive batching, including process startup and compilation but excluding file publication. Heterogeneous projects or slow filesystems may see little benefit.
