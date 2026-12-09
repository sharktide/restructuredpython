# reStructuredPython

A Python source-to-source compiler with optional syntax extensions, reusable headers, an opt-in optimizer, native specialization and extensible compilation targets.

[![PyPI](https://img.shields.io/pypi/v/restructuredpython)](https://pypi.org/project/restructuredpython/)
[![Python](https://img.shields.io/pypi/pyversions/restructuredpython)](https://pypi.org/project/restructuredpython/)
[![Tests](https://github.com/sharktide/restructuredpython/actions/workflows/PR.yml/badge.svg)](https://github.com/sharktide/restructuredpython/actions/workflows/PR.yml)
[![License](https://img.shields.io/github/license/sharktide/restructuredpython)](LICENSE)

[Documentation](https://restructuredpython.readthedocs.io) · [Website](https://restructuredpython.rf.gd) · [VS Code extension](https://marketplace.visualstudio.com/items?itemName=RihaanMeher.restructuredpython)

## Get started

Requires Python 3.11 or newer. Prebuilt CPython wheels include the C compiler accelerator. No external runtime dependencies are required; source installs can fall back to Python if a C compiler is unavailable.

```sh
python -m pip install restructuredpython
```

**greetings.cdata**

```python
def greet(name) {
    return f"Hello, {name}! 👋"
}
```

**main.repy**

```python
include 'greetings.cdata'

/* Read a name and transform it through a pipeline. */
name = input("Your name 🌍: ")
message = name |> str.strip |> greet

if message {
    print(message)
}
```

```sh
repy main.repy           # Compile to main.py
repycl main.repy         # Transpile and run without writing a .py file
repy --check main.repy   # Validate without writing
repy main.repy -o app.py # Choose an output file
python -m restructuredpython --help
```

Brace blocks still use Python indentation. Existing valid Python is preserved, and REPY syntax is translated to ordinary Python. Source files and headers use UTF-8 (including emoji and non-Latin scripts); UTF-8 BOM and Windows line endings are accepted.

## Python API

```python
import restructuredpython as repy

code = repy.parse('result = "你好 👋" |> str.upper')
output = repy.compile_file("main.repy")
repy.run_file("main.repy", args=["example"])
```

`parse()` returns generated source. `compile_file()` validates before writing and returns the output path. Output must be a regular `.py` file, not a source file or symbolic link. Includes are confined to the source directory (or an explicitly selected `include_root`); project compilation uses the directory containing repyconfig.toml as the root. Project outputs are staged before replacement, with best-effort rollback if replacement fails. `run_file()` executes trusted scripts in the current interpreter with serialized, fresh main namespaces; it is not a sandbox.

## Project configuration

Create a `repyconfig.toml`:

```toml
[config]
compile = "all"
exclude = ["./tests/*", "./docs/*"]

[modes.full]
exclude = []
```

```sh
repy repyconfig.toml
repy repyconfig.toml --mode full --check
```

Paths are relative to the directory containing `repyconfig.toml`. Individual files use their nearest ancestor config, if present. Explicit loop unrolling is bounded by `max_unroll = 128` (config) or `--max-unroll 512` (CLI override), with a hard factor ceiling of 4096 and a separate expansion budget.

## Runtime optimization (experimental)

Use `repy main.repy -O2` or set `optimization = 2` in `[config]`. The opt-in AST optimizer performs bounded literal folding, constant expression branch simplification and immutable membership lowering. See [optimizer documentation](docs/optimizer.md); runtime improvements must be measured separately from compiler throughput.

## Native runtime specialization (experimental)

Explicit `<OPTIMIZE native=True>` functions can use guarded native C kernels for supported integer/string reductions and ordered substring matching. See [supported shapes and fallback behavior](docs/native-runtime.md). This is distinct from accelerating the compiler itself.

## Compiler performance

The C accelerator handles Unicode-aware lexical scanning, delimiter nesting and top-level pipeline detection. Python retains the reference implementation and high-level compiler orchestration. This speeds up transpilation, not the execution of generated Python programs.

To force the reference backend, set `REPY_PURE_PYTHON=1` before importing the package. To measure both backends on identical generated source, install the native extension and run `python benchmarks/compiler.py --blocks 5000`. The benchmark reports both scanner-only and end-to-end transpilation throughput.

## Compiler plugins

Install a trusted plugin that implements the versioned compiler SDK, then select it explicitly:

```sh
repy model.repy --plugin example --target example --check
```

The example target must be supplied by an installed plugin; it is not built into REPY. Ordinary Python compilation is unchanged. See the [compiler plugin reference](docs/source/reference/compiler_plugins.rst) for the API and trust boundaries.

## Production adoption

Read the [performance guide](docs/source/guides/performance.rst), [production adoption guide](docs/source/guides/production.rst), and [language reference](docs/source/reference/Syntax_Guide.rst). Development documentation may describe unreleased features.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python -m compileall -q restructuredpython
```

See the [contributing guide](CONTRIBUTING.md), [syntax guide](https://restructuredpython.readthedocs.io/en/latest/reference/Syntax_Guide.html), and [changelog](https://restructuredpython.readthedocs.io/en/latest/changelog.html).

Licensed under [Apache-2.0](LICENSE).
