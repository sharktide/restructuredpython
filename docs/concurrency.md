# Bounded structured concurrency

Explicitly import the helper from the runtime in ordinary Python or REPY:

```python
from restructuredpython.concurrency import bounded_map

async def fetch_batch(requests):
    return await bounded_map(fetch_one, requests, limit=8)
```

Only an exact list or tuple of up to 100,000 items is accepted. The helper
snapshots the input references, creates at most 256 workers (default 8),
and returns results in input order. It does not allocate one task per
item. Python 3.11 TaskGroup cancels and awaits sibling tasks when a worker
raises; exceptions are grouped. Parent cancellation also awaits cleanup.
A callable that suppresses cancellation can still delay shutdown.

No implicit retry, caching, timeout, rate-limit bypass, or parallel loop
rewriting occurs. This is concurrency, not a CPU speedup or a global
service rate limiter. Use it for independent, bounded I/O tasks; never
assume it makes financial reservations or externally visible side effects
atomic. Limits apply per call, not across the application. Inputs and
results remain in memory; use a separate streaming design for unbounded
workloads. The runtime package is required.

A callback that raises CancelledError independently is reported as a failure rather than returning an incomplete list. If a worker is explicitly cancelled, the helper does not return incomplete results. Workers do not claim further items after a cancellation request, even if a callback suppresses that cancellation.
