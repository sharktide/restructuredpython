# Modern examples

Use a compiler built from the same revision as these examples. The installed
PyPI release may lag behind development. These programs use only synthetic data.

From the repository root:

    repycl examples/modern/syntax.repy
    repycl examples/modern/native.repy
    repycl examples/modern/unroll.repy
    repycl examples/modern/concurrency.repy
    repycl -O3 examples/modern/optimizer.repy
    repy-inspect examples/modern/optimizer.repy -O3
    repy examples/modern/project/repyconfig.toml --check

The first five scripts contain assertions. Set REPY_PURE_PYTHON=1 before
starting the interpreter to compare the guarded native fallback.
Project compilation without --check writes sibling Python files.

For trusted native builds (new output directories only):

    repy-inspect examples/modern/direct_c.py --direct-c
    repy-aot examples/modern/direct_c.py --backend c --output-dir build-direct
    repy-aot examples/modern/typed.repy --typed --output-dir build-typed

Typed mode may change semantics. The C and Cython builds require a native
toolchain; install the optional AOT dependencies before building. Use the
performance guide to measure rather than assume a speedup.
