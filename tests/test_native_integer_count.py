"""Native equality counts preserve exact Python fallback semantics."""
import random
import unittest
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE

SOURCE = """<OPTIMIZE native=True>
def count(values, target):
    total = 0
    for value in values:
        if value == target:
            total += 1
    return total
"""


class NativeIntegerCountTests(unittest.TestCase):
    def test_equivalence_and_callback_order(self):
        ns = {}
        exec(repy.parse(SOURCE), ns)
        fn = ns["count"]
        rng = random.Random(38)
        for _ in range(100):
            values = [rng.randrange(-10, 10) for _ in range(rng.randrange(500))]
            target = rng.randrange(-10, 10)
            for container in (values, tuple(values), iter(values)):
                self.assertEqual(fn(container, target), values.count(target))
        self.assertEqual(fn([True, 1.0, 1], 1), 3)
        self.assertEqual(fn([2**100, 2**100], 2**100), 2)
        self.assertEqual(fn([-(2**63), 2**63-1], -(2**63)), 1)
        events = []
        class Custom(int):
            def __eq__(self, other):
                events.append(int(self))
                return True
        self.assertEqual(fn([Custom(3), Custom(5)], 1), 2)
        self.assertEqual(events, [3, 5])
        self.assertEqual(fn(values=[1, 2, 1], target=1), 2)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_direct_kernel_and_guarded_dispatch(self):
        from restructuredpython import _native
        for values in ([1, 2, 1], (1, 2, 1)):
            self.assertEqual(_native.count_byte(values, 1), 2)
        self.assertEqual(_native.count_byte([], 1), 0)
        self.assertEqual(_native.count_byte(bytes([1, 2, 1]), 1), 2)
        for values, target in (([True], 1), ([1.0], 1), ([1], True),
                               ([2**100], 1), ([1], 2**100),
                               ([1]*32769, 1), (iter([1]), 1)):
            self.assertIs(_native.count_byte(values, target), NotImplemented)
        with patch.object(_native, "count_byte", wraps=_native.count_byte) as kernel:
            ns = {}
            exec(repy.parse(SOURCE), ns)
            self.assertEqual(ns["count"]([1, 2, 1], 1), 2)
            kernel.assert_called_once_with([1, 2, 1], 1)
