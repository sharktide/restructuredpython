# Typed AOT kernels

For broader native compilation, use the optional Cython AOT backend rather
than attempting to fit every function into a built-in native specialization.
Install the optional build dependencies in a trusted build environment.

```shell
python -m pip install "restructuredpython[aot]"
repy-aot kernel.repy --output-dir build-kernel --typed
```

Example REPY source (Cython pure Python mode):

```repy
import cython

def sum_squares(n: cython.int) -> cython.longlong {
    i: cython.int = 0
    total: cython.longlong = 0
    for i in range(n) {
        total += i * i
    }
    return total
}
```

This uses Cython's explicit C types, not automatic conversion of ordinary
Python type hints in normal REPY compilation. C integer range and arithmetic
semantics may differ from Python arbitrary precision; test bounds and
exceptions, and do not use this example for unrestricted inputs or billing.
AOT builds enable overflow, bounds and initialization checks by default.
Cython-compatible memoryviews and explicitly GIL-independent functions
are also available through the backend, but accessing Python objects
requires the GIL. Native threading is not implicitly enabled.

Use original Python or a Python-only build for comparison. Cython pure-mode
fallbacks that explicitly import cython may need the Cython shadow runtime.
Pin dependencies and build per platform/ABI. Verify the imported module
path identifies the compiled extension, not a fallback.
