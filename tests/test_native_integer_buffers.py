import random
import struct
import unittest
import warnings

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE

SOURCE = """
<OPTIMIZE native=True>
def total(values):
    result = 0
    for item in values:
        result += item
    return result
"""


class NativeIntegerBufferTests(unittest.TestCase):
    def setUp(self):
        ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), ns)
        self.total = ns["total"]

    def test_signed_buffers_and_alignment(self):
        rng = random.Random(902)
        for fmt, bits in (("i", 32), ("q", 64)):
            if struct.calcsize(fmt) != bits // 8:
                continue
            low, high = -(2**(bits-1)), 2**(bits-1)-1
            for values in ([], [low, high], [low, low, high],
                           [high, high, low], [rng.randint(low, high) for _ in range(4096)]):
                packed = struct.pack(fmt * len(values), *values)
                for view in (memoryview(packed).cast(fmt),
                             memoryview(b"x" + packed)[1:].cast(fmt),
                             memoryview(packed).cast(fmt)[::-1],
                             memoryview(bytearray(packed)).cast(fmt)):
                    self.assertEqual(self.total(view), sum(view))

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_guards_and_native_dispatch(self):
        from restructuredpython import _native
        packed = struct.pack("qq", 2**63-1, 1)
        self.assertIs(_native.sum_ints(memoryview(packed).cast("q")), NotImplemented)
        self.assertEqual(self.total(memoryview(packed).cast("q")), 2**63)
        data = struct.pack("iiii", -2, 3, -4, 5)
        view = memoryview(b"x" + data)[1:].cast("i")
        self.assertEqual(_native.sum_ints(view), 2)
        self.assertIs(_native.sum_ints(view[::-1]), NotImplemented)
        self.assertIs(_native.sum_ints(memoryview(bytearray(data)).cast("i").toreadonly()), NotImplemented)
        self.assertIs(_native.sum_ints(view.cast("B").cast("i", shape=(2, 2))), NotImplemented)
        self.assertIs(_native.sum_ints(memoryview(data).cast("I")), NotImplemented)
        released = memoryview(data).cast("i")
        released.release()
        self.assertIs(_native.sum_ints(released), NotImplemented)
        with self.assertRaises(ValueError):
            self.total(released)

    def test_maximum_int32_length_and_bounds(self):
        for n in (32768, 32769):
            packed = struct.pack("i", 2**31-1) * n
            self.assertEqual(self.total(memoryview(packed).cast("i")), (2**31-1)*n)
