# reStructuredPython

Python-first source compilation, optional language conveniences and explicit
runtime acceleration. Ordinary Python remains the default; optimization is
never silently enabled.

[![PyPI](https://img.shields.io/pypi/v/restructuredpython)](https://pypi.org/project/restructuredpython/)
[![Python](https://img.shields.io/pypi/pyversions/restructuredpython)](https://pypi.org/project/restructuredpython/)
[![Tests](https://github.com/sharktide/restructuredpython/actions/workflows/PR.yml/badge.svg)](https://github.com/sharktide/restructuredpython/actions/workflows/PR.yml)
[![License](https://img.shields.io/github/license/sharktide/restructuredpython)](LICENSE)

[Documentation](https://restructuredpython.readthedocs.io) · [Website](https://restructuredpython.rf.gd) · [VS Code](https://marketplace.visualstudio.com/items?itemName=RihaanMeher.restructuredpython) · [Examples](examples/modern)

## Quick start

Requires Python 3.11+. Supported CPython wheels include the C accelerator;
source builds can fall back to Python. There are no third-party base runtime
dependencies. Development docs may describe features not yet on PyPI.

    python -m pip install restructuredpython
    repy --version

Save as main.repy:

```python
constexpr capacity(workers, batch) = workers * batch
const LIMIT = capacity(4, 32)

def greet(name) {
    return f"Hello, {name}!"
}

"  Python  " |> str.strip |> greet |> print
```

    repy main.repy
    python main.py
    repycl main.repy
    repy main.repy --check

Brace blocks retain Python indentation. Includes, pipelines and compile-time
expressions are optional. Syntax-only output normally runs without REPY.

## Performance

| Technique | Selection |
| --- | --- |
| Compiler C scanners | Automatic when available |
| AST transformations | -O1 through -O3; default O0 |
| Native kernels | Explicit OPTIMIZE native=True |
| Loop expansion | Explicit OPTIMIZE unroll=N |
| Direct C / Cython AOT | repy-aot |
| Project workers, header caching, incremental output | Explicit config or CLI |
| Structured concurrency | Explicit bounded_map call |

    repy-inspect main.repy -O3
    repy-profile record --output profile.json main.repy
    repy-profile plan profile.json
    repy-aot kernels.py --backend c --output-dir build-kernels

Measure representative workloads. Compiler throughput is not application
latency. Native kernels preserve fallback for unsupported types/overflow;
typed AOT may explicitly change semantics. Build and execute only trusted code.

## Compiler plugins

Install a trusted plugin that implements the versioned compiler SDK, then select it explicitly:

```sh
repy model.repy --plugin example --target example --check
```

The example target must be supplied by an installed plugin; it is not built into REPY. Ordinary Python compilation is unchanged. See the [compiler plugin reference](docs/source/reference/compiler_plugins.rst) for the API and trust boundaries.

## Documentation

- [Installation](docs/source/guides/Install.rst) and [getting started](docs/source/guides/Getting_Started.rst)
- [Syntax guide](docs/source/reference/Syntax_Guide.rst) and [compatibility](docs/source/reference/compatibility.md)
- [CLI](docs/source/reference/cli.md), [configuration](docs/source/reference/repyconfig.toml.rst) and [API](docs/source/reference/Exposed_APIs/index.rst)
- [Performance](docs/source/guides/performance.rst), [production](docs/source/guides/production.rst) and [security](docs/source/guides/security.md)
- [Runnable examples](examples/modern/README.md)

## Development

    python -m pip install -e .
    python -m unittest discover -s tests -v
    python -m compileall -q restructuredpython
    python -m pip install -r docs/requirements.txt
    python -m sphinx -b html docs/source docs/_build/html -W --keep-going

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [Apache-2.0](LICENSE).
