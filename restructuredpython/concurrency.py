"""Explicit structured concurrency helpers; never rewrite Python loops."""
import asyncio
from collections.abc import Sequence
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")
R = TypeVar("R")
MAX_CONCURRENCY = 256
MAX_ITEMS = 100_000


async def bounded_map(
    function: Callable[[T], Awaitable[R]],
    values: Sequence[T],
    *,
    limit: int = 8,
) -> list[R]:
    """Map an async callable over a finite sequence, preserving result order.

    Failures cancel and await sibling tasks via TaskGroup. Exceptions are
    grouped according to asyncio's structured concurrency rules. There is
    no implicit retry, timeout, thread creation or caching.
    """
    if type(limit) is not int or not 1 <= limit <= MAX_CONCURRENCY:
        raise ValueError(f"limit must be an integer from 1 to {MAX_CONCURRENCY}")
    if not isinstance(values, (list, tuple)) or type(values) not in (list, tuple):
        raise TypeError("bounded_map requires an exact list or tuple")
    if len(values) > MAX_ITEMS:
        raise ValueError(f"bounded_map accepts at most {MAX_ITEMS} items")
    if not callable(function):
        raise TypeError("function must be callable")
    # Snapshot before starting tasks, so caller list mutation cannot change
    # the work set. Item objects remain shared as in normal Python.
    items = tuple(values)
    results = [None] * len(items)
    next_index = 0

    async def worker():
        nonlocal next_index
        while next_index < len(items):
            index = next_index
            next_index += 1
            results[index] = await function(items[index])

    async with asyncio.TaskGroup() as group:
        for _ in range(min(limit, len(items))):
            group.create_task(worker())
    return results
