import asyncio
import unittest

from restructuredpython.concurrency import bounded_map


class BoundedMapTests(unittest.IsolatedAsyncioTestCase):
    async def test_order_and_concurrency_limit(self):
        active = 0
        peak = 0
        async def work(value):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep((10-value) / 1000)
                return value * 2
            finally:
                active -= 1
        result = await bounded_map(work, list(range(10)), limit=3)
        self.assertEqual(result, list(range(0, 20, 2)))
        self.assertEqual(peak, 3)
        self.assertEqual(active, 0)

    async def test_failure_cancels_and_waits_for_siblings(self):
        ready = asyncio.Event()
        cleaned = asyncio.Event()
        async def work(value):
            if value == 0:
                try:
                    ready.set()
                    await asyncio.Event().wait()
                finally:
                    cleaned.set()
            await ready.wait()
            raise ValueError("failure")
        with self.assertRaises(ExceptionGroup) as error:
            await bounded_map(work, [0, 1], limit=2)
        self.assertTrue(cleaned.is_set())
        self.assertTrue(any(isinstance(e, ValueError) for e in error.exception.exceptions))

    async def test_parent_cancel_waits_for_cleanup(self):
        ready = asyncio.Event()
        cleaned = asyncio.Event()
        async def work(value):
            try:
                ready.set()
                await asyncio.Event().wait()
            finally:
                cleaned.set()
        task = asyncio.create_task(bounded_map(work, [1], limit=1))
        await ready.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(cleaned.is_set())

    async def test_invalid_and_empty(self):
        async def work(value):
            return value
        self.assertEqual(await bounded_map(work, []), [])
        for limit in (False, 0, 257):
            with self.assertRaises(ValueError):
                await bounded_map(work, [1], limit=limit)
        with self.assertRaises(TypeError):
            await bounded_map(work, iter([1]))
        with self.assertRaises(ValueError):
            await bounded_map(work, [None] * 100001)
