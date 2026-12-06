# Explicit expression conveniences

## Pipeline argument placeholder

```python
text |> str.replace(?, "old", "new")
payload |> send_request(url, body=?)
```

Exactly one unquoted `?` may be placed as a direct positional or named
keyword argument in a pipeline stage. The piped expression is inserted
once, at that argument position. Other arguments follow Python's normal
call evaluation order. Nested, starred, or repeated placeholders are not
supported. The legacy bare-callable pipeline remains unchanged.

## Parenthesized None coalescing

```python
timeout = (configured_timeout ?? 30)
```

This initial form requires parentheses and a simple variable name on the
left. It lowers to `configured_timeout if configured_timeout is not None
else (30)`. The right expression is lazy; zero, False, and empty values
are preserved. The left name may be read twice when non-None, as in the
equivalent Python expression. No temporary locals or hidden lambda scopes
are introduced. For properties or side-effecting expressions, use an
explicit assignment first. Parenthesize each nested expression separately.
Normal Python and quoted operator spellings are unchanged.

Coalescing must occupy one physical line; multiline coalescing is rejected with a diagnostic. Separate comma-delimited arguments or tuple elements retain their shape. Parenthesize pipeline expressions separately from coalescing. Awaited direct-call stages are supported inside async functions.
