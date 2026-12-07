import math
import random
import struct
import unittest
import warnings

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


SOURCE = """
<OPTIMIZE native=True>
def total(values):
    result = 0.0
    for item in values:
        result += item
    return result
"""


def baseline(values):
    result = 0.0
    for item in values:
        result += item
    return result


class NativeFloatTests(unittest.TestCase):
    def setUp(self):
        ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), ns)
        self.total = ns["total"]

    def test_float_bits_and_order(self):
        rng = random.Random(1749)
        cases = [[], [-0.0], [1e16, 1.0, -1e16], [5e-324, -5e-324],
                 [1e308, 1e308], [float("inf"), -float("inf")],
                 [float("nan")], [1, 2.0]]
        for _ in range(100):
            cases.append([rng.uniform(-1e12, 1e12) for _ in range(rng.randrange(100))])
        for values in cases:
            expected, actual = baseline(values), self.total(values)
            self.assertEqual(type(actual), float)
            if math.isnan(expected):
                self.assertTrue(math.isnan(actual))
            else:
                self.assertEqual(struct.pack("d", actual), struct.pack("d", expected))

    def test_memoryviews_and_fallback(self):
        for fmt in ("d", "f"):
            values = [1.25, -3.5, 4.125, -0.0]
            data = struct.pack(fmt * len(values), *values)
            for view in (memoryview(data).cast(fmt), memoryview(b"x" + data)[1:].cast(fmt),
                         memoryview(data).cast(fmt)[::2],
                         memoryview(bytearray(data)).cast(fmt)):
                self.assertEqual(struct.pack("d", self.total(view)), struct.pack("d", baseline(view)))
        released = memoryview(b"").cast("d")
        released.release()
        with self.assertRaises(ValueError):
            self.total(released)

    def test_custom_float_callbacks_run_once(self):
        events = []
        class Custom(float):
            def __radd__(self, other):
                events.append(other)
                return 7.0
        self.assertEqual(self.total([1.0, Custom(2.0)]), 7.0)
        self.assertEqual(events, [1.0])

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_direct_kernel_guards(self):
        from restructuredpython import _native
        self.assertEqual(self.total.__repy_native_kernel__, "sum_floats")
        self.assertEqual(_native.sum_floats([1.25, 2.0]), 3.25)
        packed = struct.pack("dd", 1.25, 2.0)
        self.assertEqual(_native.sum_floats(memoryview(packed).cast("d")), 3.25)
        for value in ([1, 2], [float("inf")], [1e308, 1e308],
                      memoryview(bytearray(packed)).cast("d"),
                      memoryview(packed).cast("d")[::-1], memoryview(packed)):
            self.assertIs(_native.sum_floats(value), NotImplemented)
        released = memoryview(packed)
        released.release()
        self.assertIs(_native.sum_floats(released), NotImplemented)
