"""Guarded runtime dispatch for compiler-recognized native kernels."""
import builtins
import functools
import os
import sys

_LEN = builtins.len
if os.environ.get("REPY_PURE_PYTHON") == "1":
    _native = None
else:
    try:
        from . import _native
    except ImportError:
        _native = None


def native_function(kernel):
    if kernel not in {"sum_lengths", "sum_ints", "contains_any"}:
        raise ValueError(f"Unknown native kernel: {kernel}")

    def decorate(function):
        implementation = getattr(_native, kernel, None)
        if implementation is None:
            return function
        arity = 2 if kernel == "contains_any" else 1

        @functools.wraps(function)
        def call(*args, **kwargs):
            if (kwargs or len(args) != arity or sys.gettrace() is not None
                    or sys.getprofile() is not None):
                return function(*args, **kwargs)
            # Do not bypass a global or custom builtins override of len.
            if kernel == "sum_lengths" and function.__globals__.get(
                    "len", function.__builtins__.get("len")) is not _LEN:
                return function(*args)
            result = implementation(*args)
            if result is NotImplemented:
                return function(*args)
            return result

        call.__repy_native_kernel__ = kernel
        return call

    return decorate
