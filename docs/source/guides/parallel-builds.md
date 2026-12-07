# Parallel project builds

For large projects, explicitly enable parallel transpilation:

```shell
repy repyconfig.toml -j 4 --incremental
```

The project configuration accepts `workers = 4` in `[config]` or a selected mode, and the Python API accepts `compile_project(path, workers=4)`. The default is one worker, with a maximum of 16. Processes are spawned instead of forked. Sources, dependencies, and settings must stay unchanged during a build. Workers only compile and validate; they do not execute source or write generated files. The parent publishes outputs in deterministic sorted order only after every source succeeds. This preserves the existing staged-write and rollback design.

Process startup and serialization cost can outweigh gains on small projects. Benchmark a representative build; no application runtime speedup is implied. Programmatic callers using multiprocessing must use the normal Python main-module guard. Do not invoke parallel builds from a non-importable interactive main module; use the CLI instead.
