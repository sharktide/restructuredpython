"""Guarded seeded extrema: equivalence, object identity and fallback."""
import random
import unittest
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE

SOURCE = """<OPTIMIZE native=True>
def maximum(values, initial):
    best = initial
    for value in values:
        if value > best:
            best = value
    return best
<OPTIMIZE native=True>
def minimum(values, initial):
    best = initial
    for value in values:
        if value < best:
            best = value
    return best
"""


class NativeExtremaTests(unittest.TestCase):
    def setUp(self):
        self.ns = {}
        exec(repy.parse(SOURCE), self.ns)

    def test_differential_and_identity(self):
        rng = random.Random(51)
        for _ in range(200):
            values = [rng.randint(-10**12, 10**12) for _ in range(rng.randrange(100))]
            initial = rng.randint(-10**12, 10**12)
            for container in (values, tuple(values), iter(values)):
                self.assertEqual(self.ns["maximum"](container, initial), max([initial, *values]))
            self.assertEqual(self.ns["minimum"](values, initial), min([initial, *values]))
        first, second = int("90000"), int("90000")
        self.assertIsNot(first, second)
        self.assertIs(self.ns["maximum"]([first, second], 0), first)
        self.assertIs(self.ns["maximum"]([second], first), first)
        self.assertIs(self.ns["minimum"]([], first), first)
        self.assertEqual(self.ns["maximum"]([2**100], 0), 2**100)
        self.assertEqual(self.ns["minimum"]([False, 1], 2), False)
        self.assertEqual(self.ns["maximum"](values=[1, 2], initial=0), 2)

    def test_fallback_callbacks(self):
        events = []
        class Custom(int):
            def __gt__(self, other):
                events.append(int(self))
                return True
        values = [Custom(1), Custom(2)]
        self.assertIs(self.ns["maximum"](values, 0), values[-1])
        self.assertEqual(events, [1, 2])

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_native_kernel(self):
        from restructuredpython import _native
        seed = int("50000")
        value = int("60000")
        self.assertIs(_native.max_ints([value], seed), value)
        self.assertIs(_native.min_ints([value], seed), seed)
        self.assertIs(_native.max_ints([], seed), seed)
        for values, initial in (([True], 0), ([1.0], 0), ([2**100], 0),
                                ([1], 2**100), ([1]*32769, 0), (iter([1]), 0)):
            self.assertIs(_native.max_ints(values, initial), NotImplemented)
            self.assertIs(_native.min_ints(values, initial), NotImplemented)
        with patch.object(_native, "max_ints", wraps=_native.max_ints) as kernel:
            ns = {}
            exec(repy.parse(SOURCE), ns)
            self.assertIs(ns["maximum"]([value], seed), value)
            kernel.assert_called_once_with([value], seed)
