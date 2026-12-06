"""Explicit structured concurrency helpers; never rewrite Python loops."""
import asyncio
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")
R = TypeVar("R")
MAX_CONCURRENCY = 256
MAX_ITEMS = 100_000


async def bounded_map(
    function: Callable[[T], Awaitable[R]],
    values: list[T] | tuple[T, ...],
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
    if type(values) not in (list, tuple):
        raise TypeError("bounded_map requires an exact list or tuple")
    if len(values) > MAX_ITEMS:
        raise ValueError(f"bounded_map accepts at most {MAX_ITEMS} items")
    if not callable(function):
        raise TypeError("function must be callable")
    # Snapshot before starting tasks, so caller list mutation cannot change
    # the work set. Item objects remain shared as in normal Python.
    items = tuple(values)
    if len(items) > MAX_ITEMS:
        raise ValueError(f"bounded_map accepts at most {MAX_ITEMS} items")
    results = [None] * len(items)
    next_index = 0
    completed = 0

    async def worker():
        nonlocal next_index, completed
        while next_index < len(items):
            if asyncio.current_task().cancelling():
                raise asyncio.CancelledError
            index = next_index
            next_index += 1
            try:
                value = await function(items[index])
            except asyncio.CancelledError:
                # TaskGroup deliberately ignores child cancellation. Surface
                # callback-originated cancellation rather than return holes.
                if not asyncio.current_task().cancelling():
                    raise RuntimeError("bounded_map callback was cancelled") from None
                raise
            if asyncio.current_task().cancelling():
                raise asyncio.CancelledError
            results[index] = value
            completed += 1

    async with asyncio.TaskGroup() as group:
        for _ in range(min(limit, len(items))):
            group.create_task(worker())
    if completed != len(items):
        raise RuntimeError("bounded_map worker was cancelled before completing its work")
    return results
