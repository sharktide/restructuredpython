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

Expressions support bounded exact integer arithmetic, single integer
comparisons, unary operations, conditional expressions and tuples.
constexpr bodies can use only their own simple parameters; no arbitrary
calls, free variables, attributes, mutable values, exponentiation or shifts.
Calls in const expressions may target a previously declared constexpr
function using positional arguments only. Source units (including headers)
have independent compile-time contexts. Declarations are module-level,
single-line, and explicitly limited in size, depth, node count and integer
width. No application module is imported or executed during compilation.

Runtime calls to a constexpr function are ordinary Python calls and are
not automatically specialized; compile-time calls are explicit through const.
