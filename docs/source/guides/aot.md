# Ahead-of-time module builds (experimental)

For broader native code generation REPY supports an optional Cython backend.
Cython translates generated Python into C and builds a platform-specific
extension through setuptools. This is an explicit build operation, not JIT.

```bash
python -m pip install 'restructuredpython[aot]'
repy-aot kernels.repy --module kernels --output-dir build-kernels
```

The output directory must be new. It contains the generated `kernels.py`
and a CPython extension (`.so` or `.pyd`). Put the output directory on the
import path to use the native module. If the binary is absent, Python imports
the source normally; a binary with a recognized extension suffix that fails to load is an import error;
unrecognized ABI/platform suffixes are ignored by Python, which may load the fallback. Use `--python-only` to produce a fallback-only build.
Do not import binaries built for another Python ABI or platform.

Ordinary Python annotations remain ordinary by default. `--typed` explicitly
enables Cython annotation typing, which can change accepted types, overflow
and introspection semantics. Cython's pure Python mode supports explicit
C types, typed memoryviews, nogil functions and native parallel constructs
for advanced users; these are Cython backend features, not new REPY syntax.
Safety checks are enabled in our default directives; trusted source can
override them. Cython builds and source are trusted build inputs, not a sandbox.
Never build untrusted code with this command.

Dotted module names require explicit `--overlay` (API `overlay=True`) and produce an artifact tree for overlaying into the existing application's package tree. They do not create package initializers; a regular package on another import path may take precedence over a standalone namespace directory. For a standalone build use a flat module name.

Build in CI or a container builder and copy only the artifacts to production. The destination is reserved only after a successful build; publication into that new directory is not a filesystem-wide atomic transaction.
The production runtime does not need a C compiler or Cython for ordinary
generated modules. Explicit imports of Cython in fallback source may require
Cython's shadow runtime. Benchmark and compare behavior before deployment.

See [Cython pure Python mode](https://cython.readthedocs.io/en/latest/src/tutorial/pure.html)
and [setuptools compilation](https://cython.readthedocs.io/en/latest/src/userguide/compilation_setuptools.html).

## Incremental adoption in existing Python projects

```bash
repy-aot src/helper/keywords.py --module helper.keywords --overlay --output-dir build-keywords
repy-aot processing.py --output-dir build-processing -O2
```

Existing `.py` inputs never pass through the REPY syntax parser, never read REPY project optimization settings, and preserve original source bytes as the fallback unless you explicitly select a nonzero `-O` level and a transformation fires. The original input is not overwritten. Native Cython compilation is itself opt-in; it can differ in introspection and unsupported Python constructs, so run application-level compatibility tests before deployment. For `.repy` inputs, `-O` overrides the project's optimization level as usual.

Python files with Cython or distutils directive comments must use `-O0`; combining those directives with AST optimization is rejected so their settings cannot be dropped by AST unparsing. As with all AOT builds, publish into a new directory under a trusted build parent. An abrupt process kill during publication may leave an incomplete output directory; remove only the failed build directory before retrying. Ordinary exceptions clean up the reserved directory. Portable exclusive-directory creation is preferred to a POSIX rename that could overwrite an existing empty directory.

## Batch builds

```shell
repy-aot alpha.py beta.repy --batch --backend c --output-dir build-kernels
```

`--batch` accepts up to 64 independent flat module sources and uses each filename stem as its import name. Both backends and Python-only mode are supported. Case-insensitive module and artifact collisions are rejected, and all builds complete in a temporary tree before the new destination is reserved and copied. A compilation failure leaves no destination; an abrupt process kill during final copying can leave an incomplete destination. No existing output directory is overwritten. Batch builds do not resolve imports, infer dependencies, link modules together, or support dotted overlays; install and test the resulting artifacts in their intended environment. The API is `restructuredpython.aot.build_modules([...], output_dir, backend='c')`.

### Parallel batch compilation

Use `--workers 2` (up to 8) with `--batch` or `build_modules(..., workers=2)` to build independent modules in separate spawned processes. Each worker uses its own temporary toolchain and output directory; the parent checks artifact names and confinement before copying into the publication tree. The default remains sequential. Failures publish no destination, and output ordering is unchanged. Python callers using spawn-based workers must protect their entry point with `if __name__ == '__main__':`; interactive environments may not support spawning. Native toolchains may consume substantial RAM per worker, so measure before increasing concurrency. No fixed speedup is promised.
