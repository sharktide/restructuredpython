# Guarded loop fusion

The explicit native=True directive can recognize two independent integer
field-reduction loops over the same list or tuple of exact dictionaries.

```repy
<OPTIMIZE native=True>
def totals(records):
    prompt = 0
    for row in records:
        prompt += row["prompt_tokens"]
    completion = 0
    for row in records:
        completion += row["completion_tokens"]
    return prompt, completion
```

On supported exact built-in records, the C kernel traverses the input once
and accumulates both fields with checked arithmetic. It preserves the
original Python function for unsupported values, custom dictionaries or
keys, overflow and missing keys, so error order and user callbacks follow
the original two-loop implementation. The supported shape is deliberately
narrow: zero-initialized independent totals, literal flat string keys,
no extra loop statements, and a returned pair of totals. This is not
general loop fusion. Do not use as a substitute for financial correctness.
Benchmarks compare the original loops with the guarded native dispatch.
