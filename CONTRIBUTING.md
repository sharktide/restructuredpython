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
