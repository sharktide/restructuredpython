# Contributing

Bug reports and pull requests are welcome. Include the Python version, operating system, minimal REPY source, expected behavior, and actual output when reporting compiler bugs.

## Local development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python -m compileall -q restructuredpython
```

When changing parsing behavior, add a regression test in `tests/test_compiler.py` or another `test_*.py` file. Existing examples in `tests/.repy` are compiled but not executed by the regression suite. Update documentation when public syntax or CLI behavior changes.

Use a separate branch and pull request. Keep version changes and release publication separate from ordinary fixes; package publication is a deliberate workflow dispatch.

When editing the C compiler accelerator, run the same tests with `REPY_PURE_PYTHON=1`, and use `python benchmarks/compiler.py` to compare native and reference throughput. Native wheels must pass backend-parity tests; source-only installation remains supported.

## Python compatibility: release-blocking invariant

REPY is a Python superset. Valid Python source must preserve its logical behavior under the default compiler configuration. No new syntax, optimization, runtime dependency, static typing, native compilation, memoization, concurrency, changed evaluation order, or changed error behavior may be imposed on ordinary Python. A developer may explicitly opt in through a documented REPY syntax construct, directive, CLI flag, config setting, or API option. Opt-ins must define their semantic contract and limitations; even then prefer equivalent behavior and safe fallback where practical. Never silently approximate financial arithmetic, authorization, or error handling. O0 is the default; use exact source passthrough for valid Python and regression tests comparing the generated code with CPython. Changes that violate this invariant are release blockers. Include cross-version native/fallback differential tests for new compiler features.

## Documentation changes

The maintained documentation lives in docs/source. Keep existing page paths
when possible; link new pages in a toctree. Separate implemented features
from proposed roadmap items and development changes from published releases.

For every new feature, document syntax/API, default behavior, opt-in
mechanism, evaluation order, fallback, limitations and a runnable example.
Never claim an unmeasured speedup. Include regression coverage for examples
in examples/modern and tests/test_documented_examples.py.

    python -m pip install -r docs/requirements.txt
    python -m sphinx -b html docs/source docs/_build/html -W --keep-going
    python -m unittest discover -s tests -p test_documented_examples.py -v

Review generated HTML navigation, code blocks and links before publication.
