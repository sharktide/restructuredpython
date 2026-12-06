# Optional conditional syntax

REPY adds two explicit conveniences that never affect valid Python source.

```python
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

Both features preserve ordinary Python identifiers named `unless` and
strings/comments containing either spelling. They do not introduce any
runtime dependency.
