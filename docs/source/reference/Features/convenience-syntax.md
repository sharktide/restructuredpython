# Optional conditional syntax

REPY adds three explicit conveniences that never affect valid Python source.

```repy
unless response.ok {
    report_error(response)
}

timeout = None
timeout ??= 30
```

`unless condition` is exactly `if not (condition)`. It accepts an indented
suite opened by a colon or a brace and supports ordinary else/elif suites.
The condition is evaluated once, using Python's normal truth testing.
Only single-line headers are supported.

`name ??= expression` is a None-only assignment. It is exactly
`if name is None: name = expression`. Zero, empty strings, False and empty
collections remain unchanged. The name must already exist in the applicable
Python scope. The right-hand expression is evaluated only when needed.
Only simple variable names and a single balanced logical line are supported;
attribute/index targets and semicolon-separated statements are rejected.
Use ordinary Python for more complex assignments.

These features preserve ordinary Python identifiers named `unless` or `until` and
strings/comments containing either spelling. They do not introduce any
runtime dependency.


## Until loops

```repy
attempts = 0
until attempts >= 3 {
    attempts += 1
}
else {
    print("Completed")
}
```

`until condition` is exactly `while not (condition)`. The condition is
evaluated once before each iteration and uses Python truth testing, so the
loop may execute zero times. Both brace suites and ordinary colon suites are
supported. A normal loop `else` executes when the condition becomes true,
but not after `break`; `continue`, exceptions and returns retain normal Python
semantics. Conditions must be balanced single-line expressions. Pipelines
may be used in the condition under their existing evaluation rules.

No temporary names, helpers or runtime dependencies are generated. The
spelling is only recognized in an explicit header; ordinary Python variables,
annotations, subscripts, strings and comments using the name `until` remain
ordinary Python. Use an ordinary `while not (...)` loop if combining with
an OPTIMIZE loop directive.
