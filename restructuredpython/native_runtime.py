"""Guarded runtime dispatch for compiler-recognized native kernels."""
import builtins
import functools
import os
import sys
from types import BuiltinFunctionType
from .native_compiler import _valid_record_field, valid_integer_program

_candidate = builtins.len
_LEN = (_candidate if isinstance(_candidate, BuiltinFunctionType)
        and _candidate.__name__ == 'len' and _candidate.__self__ is builtins else None)
_MONITORING = getattr(sys, 'monitoring', None)
if os.environ.get("REPY_PURE_PYTHON") == "1":
    _native = None
else:
    try:
        from . import _native
    except ImportError:
        _native = None


def native_function(kernel, field=None):
    record_kernel = kernel in {"sum_field_lengths", "sum_field_ints", "sum_field_pair_ints"}
    expression_kernel = kernel in {"sum_integer_expression", "map_integer_expression", "filter_integer_expression"}
    if kernel not in {"max_ints", "min_ints", "dot_ints", "sum_floats", "map_integer_expression", "filter_integer_expression", "count_byte", "sum_integer_expression", "sum_lengths", "sum_ints", "contains_any", "sum_field_lengths", "sum_field_ints", "sum_field_pair_ints"}:
        raise ValueError(f"Unknown native kernel: {kernel}")
    if record_kernel and not _valid_record_field(field):
        raise ValueError("Native record kernels require one to four literal string fields of at most 128 characters each")
    if kernel == 'sum_field_pair_ints' and (type(field) is not tuple or len(field) != 2):
        raise ValueError('Fused record reductions require exactly two string fields')
    if expression_kernel and not valid_integer_program(field):
        raise ValueError('Invalid native integer expression program')
    if kernel == 'map_integer_expression' and any(op >= 8 for op in field[::2]):
        raise ValueError('Native integer mapping requires an integer-valued expression')
    if not (record_kernel or expression_kernel) and field is not None:
        raise ValueError("Unexpected field for native kernel")

    def decorate(function):
        implementation = getattr(_native, kernel, None)
        if implementation is None:
            return function
        arity = 2 if kernel in {"contains_any", "count_byte", "dot_ints", "max_ints", "min_ints"} else 1

        @functools.wraps(function)
        def call(*args, **kwargs):
            if (kwargs or args.__len__() != arity or sys.gettrace() is not None
                    or sys.getprofile() is not None):
                return function(*args, **kwargs)
            if _MONITORING is not None:
                # All six slots are checked on every call. Avoid a generator,
                # repeated attribute lookups and the range iterator on the
                # common unmonitored path; never cache tool registration.
                get_tool = _MONITORING.get_tool
                if (get_tool(0) is not None or get_tool(1) is not None
                        or get_tool(2) is not None or get_tool(3) is not None
                        or get_tool(4) is not None or get_tool(5) is not None):
                    return function(*args, **kwargs)
            # Do not bypass a global or custom builtins override of len.
            if kernel in {"sum_lengths", "sum_field_lengths"} and (_LEN is None or function.__globals__.get(
                    "len", function.__builtins__.get("len")) is not _LEN):
                return function(*args)
            if kernel == "dot_ints":
                resolved_zip = function.__globals__.get("zip", function.__builtins__.get("zip"))
                result = implementation(args[0], args[1], resolved_zip)
            else:
                result = implementation(args[0], field) if record_kernel or expression_kernel else implementation(*args)
            if result is NotImplemented:
                return function(*args)
            return result

        call.__repy_native_kernel__ = kernel
        return call

    return decorate
