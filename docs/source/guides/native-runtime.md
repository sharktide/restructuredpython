# Native runtime specialization (experimental)

`<OPTIMIZE native=True>` on a module-level synchronous function selects a
compiler-recognized native kernel. The function must use a supported
body shape and simple positional parameters, without defaults, keyword-only
parameters, varargs or additional decorators. Type annotations do not
select the kernel and do not coerce runtime values.

## Kernel catalog

The table summarizes recognized shapes, not arbitrary Python expressions.
The sections below document each shape and its additional limits.

| Operation | Representative loop body | Native inputs |
| --- | --- | --- |
| Integer sum | `total += item` | Exact integer list/tuple, bytes, eligible immutable integer view |
| Float sum | `total += item` with initial `0.0` | Exact finite floats or eligible immutable float view |
| String lengths | `total += len(item)` | Exact Unicode strings in list/tuple |
| Integer record sum | `total += item['tokens']` | Exact dictionaries with exact string keys and integer values |
| Record string lengths | `total += len(item['message']['content'])` | Exact dictionaries, supported nested path and Unicode value |
| Fused record sums | Two independent literal-field sums | Exact dictionaries; returned pair of totals |
| Arithmetic reduction | `total += x*x + 3*x - 7` | Exact integer list/tuple, bounded IR |
| Conditional reduction | `if x > 0: total += x // 3` | Exact integer list/tuple, bounded IR |
| Mapping | `out.append(x*x + 3*x - 7)` | Exact integer list/tuple, integer-valued IR |
| Filtering | `if x % 3 == 0: out.append(x)` | Exact integer list/tuple, bounded IR |
| Equality count | `if item == target: total += 1` | Immutable bytes or exact integer list/tuple |
| Dot product | `for x, y in zip(left, right): total += x*y` | Exact integer sequences or eligible paired immutable int32 views |
| Substring membership | `if needle in text: return True` | Exact Unicode text and exact string list/tuple |

See the [complete runnable example](../tutorials/Example_Programs.rst)
for representative functions. Use ordinary Python for unsupported shapes
or select an explicit [AOT backend](aot.md).

Example:

```repy
<OPTIMIZE native=True>
def count_chars(values: list[str]) -> int {
    total = 0
    for item in values {
        total += len(item)
    }
    return total
}
```

The compiler retains the original function and emits guarded dispatch to
ahead-of-time compiled C kernels shipped in the REPY native extension.
No compiler or subprocess is invoked on application startup. It is not
arbitrary function-to-C code generation. Unsupported source shapes fail
compilation rather than silently promising a speedup.

Exact built-in lists/tuples, strings and integers are optimized. Subclasses,
iterators, overflow, keyword arguments, tracing/profiling and overridden len
use the original Python function. Arithmetic never wraps or coerces integers.
Mutable-object kernels hold the GIL and use no user callbacks. Immutable
byte scans have a separate bounded GIL-release path. General sequence
fast paths are limited to 32,768 items; record, byte and substring kernels
have their own limits below. Larger workloads fall back to Python. Active Python monitoring also falls back. REPY_PURE_PYTHON=1 or a
missing extension uses the original function. Opt-in wrappers change function
introspection and do not promise identical tracing/timing. Do not use this
as a substitute for authorization or billing correctness tests.

On Python 3.12+, dispatch checks all six monitoring tool slots directly on
unmonitored calls, without building a generator or repeatedly resolving the
method. A registered tool in any slot still forces Python fallback even if it
has no active events; registration is never cached, and trace/profile guards
are unchanged. The runtime benchmark includes a small integer reduction to
make dispatch overhead visible. Older Python versions do not have monitoring
and retain the original trace/profile guard.

Do not combine native=True with other OPTIMIZE options or decorators.

The GIL stays held for short, bounded kernels over borrowed references from mutable Python lists. Releasing it mid-scan would permit concurrent list mutation and unsafe borrowed-pointer access. Pending signals are checked before and after bounded fast paths, not while borrowing objects; larger workloads use the original Python implementation.

Record fast paths accept exact built-in dictionaries with only exact string keys, up to 32 fields per record, 8,192 records, and literal field names up to 128 code points. Unsupported values, missing keys, custom key behavior, and integer overflow fall back to Python. These kernels are suitable for homogeneous JSON-derived message records; unsupported values in the selected field use the original Python path; unrelated fields are not inspected. Do not use this as a substitute for tokenization or financial arithmetic.

Nested literal dictionary paths of up to four keys are supported, for example `record['usage']['tokens']` or `len(record['message']['content']['text'])`. Every traversed dictionary is checked independently for exact string keys and bounded size. A missing key, subclass, non-dictionary intermediate or unsupported final value falls back to the original Python function. No generic JSON parsing or tokenization is performed.

## Integer expression reductions

A native sum loop can now accumulate an expression built from the loop item, signed 32-bit literal integers, addition, subtraction, multiplication, floor division, modulo, comparisons, conditional expressions and unary negation. For example, `total += x*x + 3*x - 7`. The compiler emits a bounded postfix IR, validated again by the C backend; it does not execute arbitrary code or emit executable machine code dynamically. Exact integer inputs, checked signed arithmetic, checked full-width multiplication and bounded instruction counts preserve the original Python fallback. Arbitrary precision, subclasses, floats, iterators and unsupported arithmetic retain Python semantics. The grammar excludes calls, free variables, true division, shifts and powers. Benchmark before deploying.

## Conditional integer reductions

A single `if` guarding an integer accumulation, or an integer conditional expression such as `x if x > 0 else -x`, can use native IR. Floor division and modulo follow Python's negative-operand rules. Speculative evaluation of both branches is safe only for exact integer inputs: if either branch cannot be evaluated within the native range (including division by zero), the original function runs, preserving Python's lazy branch evaluation and exception behavior. Native comparisons produce integer truth values internally; the reduction's accumulator remains an integer. No dynamic callbacks, short-circuit boolean operators or arbitrary statements are compiled by this pass.

## Immutable byte kernels

An existing `total += item` reduction also accepts exact `bytes`. A two-argument function with a zero-initialized counter, `for item in data`, `if item == target: total += 1`, and `return total` can use the byte-count kernel. The fast path accepts exact immutable bytes and exact integer targets, with up to 64 MiB per scan; out-of-range integer targets return zero. For the byte-count path, mutable bytearrays, memoryviews, custom iterators
and subclasses use the original Python implementation. See the separate
integer equality count and immutable numeric-view sum sections for other
supported containers. For chunks of at least 64 KiB the native loop releases the GIL, because immutable bytes cannot be modified while a strong reference is held; signals are checked between chunks of at most 256 KiB. This enables concurrent native work on independent buffers and allows the C compiler to vectorize the simple loops where supported. No SIMD instruction-set guarantee is made. Use a normal built-in bytes operation when it already expresses the task.

## Native integer mapping and filtering

An explicit native function may initialize an empty list, iterate its sole argument, append an integer expression, and return the list. For example `out.append(x*x + 3*x - 7)`. Mapping supports the arithmetic-only IR grammar (no comparison or conditional result types), and excludes direct identity maps. Filtering supports a single `if` whose body appends the unchanged loop item. Filtered objects retain their original identities. Exact lists and tuples of exact integers use a bounded native kernel; custom values, iterators, overflow or speculative errors run the original function. Native work holds the GIL for mutable inputs. List creation, memory exhaustion and signal timing may differ in opt-in mode. As with all native kernels, benchmark representative inputs; a list comprehension or existing built-in may already be efficient.

## Ordered floating-point sums and contiguous buffers

A native function initialized with `total = 0.0`, looping over its only argument with `total += item`, and returning the total can accelerate exact finite float lists and tuples. It also accepts one-dimensional C-contiguous native-format `f` or `d` memoryviews backed by exact immutable bytes, including unaligned slices. The C implementation uses `memcpy` for unaligned elements and holds the GIL and a buffer export throughout the scan. Mutable exporters, noncontiguous/unsupported views, released views, custom values, nonfinite values or intermediate results, and oversized sequences fall back to the original Python loop. Accumulation follows Python's original left-to-right order with double rounding at each step, not a reassociated or compensated sum. Do not build the extension with fast-math flags. No financial rounding or arbitrary-precision semantics are changed. This is a narrow typed-buffer kernel, not a general array compiler or a promised SIMD implementation.

## Explicit SIMD byte processing

The native immutable-byte sum and count kernels use 128-bit SSE2 on supported x86-64 compiler targets and NEON on supported AArch64 targets. These are baseline instructions for the selected 64-bit architecture; there is no AVX requirement or unchecked runtime dispatch to optional CPU features. Other targets use the scalar implementation. Full vector loads stay within each bounded chunk; scalar tails cover remaining bytes. The existing GIL-release and signal-check contract is unchanged. Use the same explicit `native=True` directive. The built-in extension exposes `_native.byte_kernel_backend()` for diagnostics (`sse2`, `neon` or `scalar`). A source build with the C preprocessor definition `REPY_DISABLE_SIMD` selects the scalar implementation. Performance depends on CPU and compiler, including auto-vectorization of scalar code; no universal speedup is claimed.

## Contiguous signed integer buffers

The existing integer sum kernel also accepts one-dimensional C-contiguous native-format `i` (32-bit signed integer) and `q` (64-bit signed integer) memoryviews backed by exact immutable bytes. Loads use `memcpy` and support unaligned slices. The 32-bit fast path has a provably safe 64-bit accumulator under the 32,768-element bound; the 64-bit path checks every intermediate sum. Mutable exporters (even read-only views of mutable storage), unsigned/unsupported formats, noncontiguous or multidimensional views, released views and overflow use the original Python loop. The kernel holds the GIL and an exported buffer for the entire scan. This does not change Python's arbitrary-precision behavior or require NumPy.

## Native two-input integer dot products

A zero-initialized sum loop of the form `for x, y in zip(left, right): total += x*y`, in a two-argument explicit native function, can use a single guarded C loop over exact lists/tuples. The C kernel verifies the actual built-in zip type, so a global or custom builtins override uses Python instead. Normal non-strict zip truncation is preserved; strict zip, other iterators, custom objects, unsupported operand ranges and overflow use Python or are rejected by the recognizer. The native path uses checked signed 64-bit multiplication and accumulation. No precision is silently reduced and no financial arithmetic is changed. This is a specialized kernel, not general vector algebra.

## Full-width checked integer multiplication

The built-in native integer IR and dot-product kernels accept signed 64-bit multiplicands when the actual product fits in signed 64 bits. Small operands retain the inexpensive 32-bit guard; larger operands use sign-aware division checks before multiplication. Intermediate overflow and integers outside the native range still fall back to Python. IR literal encoding is unchanged, and the separate direct C AOT backend retains its existing multiplication guard. No wraparound or narrowing is permitted.

## Packed signed int32 dot products

The existing explicit integer `zip` dot product also accepts two one-dimensional, C-contiguous native-format signed `i` memoryviews backed by exact immutable bytes. Both buffers remain exported during the bounded scan; unaligned elements use `memcpy`, products widen to 64 bits, and every intermediate sum is checked. Non-strict zip truncation, genuine built-in zip identity, overflow fallback and the 32,768-pair limit remain unchanged. Mixed views and lists, mutable exporters (even read-only views), strided/unsupported formats and released views use the original Python path. No NumPy dependency or approximate arithmetic is introduced.

The compiler validates generated native import bindings across combined headers with two linear AST walks, including repeated identical absolute runtime imports. Other imports, including relative imports that would rebind a generated name, remain invalid collisions. Native directive discovery uses constant-time module-scope membership checks and normalizes source once when allocating the dispatch alias.

Generated native and unroll marker names use bounded decimal-prefix collision discovery after NFKC normalization. Names remain identical to the first-free substring search, including collisions with longer identifiers and Unicode-normalized spellings. A long digit run never requires conversion to an unbounded integer. Unroll expansion also reuses its set of occupied local suffixes. The report-only marker benchmark covers 5,000 colliding names.


## Homogeneous integer equality counts

The same explicit two-argument equality-count function previously used for
immutable bytes now accelerates exact lists and tuples of exact signed
64-bit Python integers:

```repy
<OPTIMIZE native=True>
def count_status(codes, target) {
    total = 0
    for code in codes {
        if code == target {
            total += 1
        }
    }
    return total
}
```

No new syntax or runtime dependencies are needed. The existing kernel ID
`count_byte` is retained for compatibility. The list/tuple path holds the
GIL throughout, accepts at most 32,768 items, checks signals before and after
the bounded scan, and invokes no user equality methods. Booleans, floats,
integer subclasses, arbitrary-precision values outside signed 64-bit range,
custom containers, iterators and larger inputs fall back to the original
Python function in the original comparison order. Bytes retain their
existing SIMD and GIL-release path. Keyword arguments and tracing or
monitoring still use Python. Ordinary functions without the explicit
directive are unaffected.

The synthetic runtime benchmark measures a homogeneous integer count
separately from the byte kernel; small lists may not benefit.


## Seeded integer extrema

Explicit native functions can now use a caller-provided initial integer and
a strict comparison to find a maximum or minimum:

```repy
<OPTIMIZE native=True>
def highest(values, initial) {
    best = initial
    for value in values {
        if value > best {
            best = value
        }
    }
    return best
}
```

Use `<` for a minimum. Empty sequences return the original initial object;
ties preserve the first selected object, including its identity. The
specialization accepts exact built-in lists and tuples of at most 32,768
exact signed 64-bit integers and an exact integer seed in the same range.
The GIL is held throughout the scan; a strong reference to the chosen object
is acquired before checking pending signals. Subclasses, booleans, floats,
arbitrary precision outside the native range, iterators, custom comparisons
and other unsupported inputs use the original Python function. Only strict
comparisons and the shown assignment shape are recognized; non-strict
comparisons and unseeded min/max are not rewritten. Benchmark against
ordinary Python and the built-in min/max where applicable.
