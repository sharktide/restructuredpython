# Explicit compile-time constants and expressions

Use const NAME = expression to compute bounded immutable data during
transpilation. Use constexpr name(parameters) = expression to declare a
pure, single-expression function usable in later const declarations in
the same source unit.

```repy
constexpr capacity(workers, batch) = workers * batch
const MAX_ITEMS = capacity(8, 128)
const DEFAULTS = ("text", MAX_ITEMS, (True, None))
```

Generated Python contains ordinary assignments and a normal Python
function. A const declaration makes an immutable value (integers, booleans,
None, strings, bytes, nested tuples), not an immutable binding. Ordinary
Python may reassign the name; subsequent compile-time declarations use
the original build-time snapshot. No runtime imports are generated.

Expressions support bounded exact integer arithmetic, chained integer
comparisons, unary operations, conditional expressions, short-circuit boolean
operators, immutable sequence indexing and tuples. constexpr bodies can use
only their own simple parameters; no arbitrary calls, free variables,
attributes or mutable values.
Calls in const expressions may target a previously declared constexpr
function using positional arguments only. Source units (including headers)
have independent compile-time contexts. Declarations are module-level,
single-line, and explicitly limited in size, depth, node count and integer
width. No application module is imported or executed during compilation.

Runtime calls to a constexpr function are ordinary Python calls and are
not automatically specialized; compile-time calls are explicit through const.


## Boolean expressions, indexing and integer operators

```repy
constexpr valid_limit(x) = 0 < x <= 1024
constexpr choose(x, fallback) = x or fallback
const LIMIT = choose(0, 128)
const IS_VALID = valid_limit(LIMIT)
const MASK = (1 << 8) - 1
const BUFFER = 2 ** 16
const DEFAULT = ("small", "large")[-1]
const FIRST = b"ABC"[0]
const LAZY = False and (1 // 0)
```

* `and` and `or` return the selected operand, not a coerced boolean; unselected
  operands are not evaluated. Chained comparisons evaluate each selected
  operand once and stop at the first false comparison. Comparisons require
  exact integers.
* Indexing supports tuples, strings and bytes, including negative exact integer
  indices. Slicing, boolean indices, mutable containers and arbitrary objects
  are unsupported. An out-of-range index is a compile-time error.
* Shifts and integer exponentiation require exact integers and a nonnegative
  right operand no greater than 256. Results still must fit 256 bits.
  Excessive shift counts and exponents are rejected before computation; the
  largest intermediate integer power is bounded by the operand limits.
* These additions are selected only through explicit const/constexpr syntax.
  Ordinary Python is untouched. Compile-time checks are not applied to
  ordinary runtime calls to the emitted Python function.


## Resource limits and errors

| Limit | Value |
| --- | --- |
| Expression text | 4,096 characters |
| Parsed expression nodes | 512 |
| Evaluation steps | 512 |
| Evaluation nesting depth | 32 |
| Exact integer width | 256 bits |
| Tuple literal items | 128 |
| Parameters per constexpr function | 16 |
| Declarations per source unit | 256 |
| Expanded literal rendering | 4,096-character budget |

The compiler checks expanded representations before serializing them, so
reused tuples cannot bypass the output budget. Excessive arithmetic, invalid
indices, division by zero, unsupported values and duplicate declarations fail
compilation rather than evaluating arbitrary application code. These limits
are implementation bounds, not configurable performance knobs.

## Build-time versus runtime values

    constexpr twice(x) = x * 2
    const BASE = 5
    BASE = 10
    const NEXT = twice(BASE)

The emitted BASE binding is 10 at runtime, but NEXT is 10 because
the compile-time BASE snapshot remains 5. Use normal Python assignments
and calls for dynamic data. Calls to the emitted twice function at
runtime use ordinary Python behavior, not the bounded evaluator.
