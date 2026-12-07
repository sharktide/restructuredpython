import concurrent.futures
import random
import unittest
import warnings
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


SOURCE = """
<OPTIMIZE native=True>
def total(data):
    result = 0
    for item in data:
        result += item
    return result

<OPTIMIZE native=True>
def count(data, target):
    result = 0
    for item in data:
        if item == target:
            result += 1
    return result
"""


class NativeBytesTests(unittest.TestCase):
    def setUp(self):
        ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), ns)
        self.total, self.count = ns["total"], ns["count"]

    def test_bytes_parity_and_chunk_boundaries(self):
        rng = random.Random(174)
        for n in (0, 1, 257, 65535, 65536, 262143, 262144, 262145, 1048576):
            data = rng.randbytes(n)
            self.assertEqual(self.total(data), sum(data))
            for target in (0, 127, 255, -1, 256, 2**100):
                self.assertEqual(self.count(data, target), sum(x == target for x in data))

    def test_fallback_for_other_objects(self):
        for data in (bytearray(b"abc"), memoryview(b"abc"), [1, 2, 3], (1, 2, 3)):
            self.assertEqual(self.total(data), sum(data))
            self.assertEqual(self.count(data, 2), sum(x == 2 for x in data))
        class Custom(bytes):
            def __iter__(self):
                return iter([4, 4])
        self.assertEqual(self.total(Custom(b"abc")), 8)
        self.assertEqual(self.count(Custom(b"abc"), 4), 2)
        class Needle(int):
            def __eq__(self, other):
                return True
        self.assertEqual(self.count(b"abc", Needle(0)), 3)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_direct_dispatch_and_threaded_calls(self):
        from restructuredpython import _native
        data = bytes(range(256)) * 8192
        self.assertEqual(_native.sum_ints(data), sum(data))
        self.assertEqual(_native.count_byte(data, 7), 8192)
        self.assertIs(_native.count_byte(bytearray(data), 7), NotImplemented)
        self.assertIs(_native.count_byte(data, True), NotImplemented)
        self.assertEqual(self.count.__repy_native_kernel__, "count_byte")
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(self.total, [data]*8)), [sum(data)]*8)
            self.assertEqual(list(pool.map(lambda _: self.count(data, 7), range(8))), [8192]*8)


class ByteVectorBoundaryTests(unittest.TestCase):
    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_every_byte_value_and_vector_tails(self):
        from restructuredpython import _native
        self.assertIn(_native.byte_kernel_backend(), ("sse2", "neon", "scalar"))
        for length in tuple(range(34)) + (63, 64, 65, 65535, 65536, 65537, 262143, 262144, 262145):
            data = (bytes(range(256)) * ((length + 255) // 256))[:length]
            self.assertEqual(_native.sum_ints(data), sum(data), length)
            for target in (0, 1, 127, 128, 254, 255):
                self.assertEqual(_native.count_byte(data, target), data.count(bytes([target])), (length, target))
        for target in range(256):
            data = bytes([target]) * 257
            self.assertEqual(_native.sum_ints(data), target * 257)
            self.assertEqual(_native.count_byte(data, target), 257)
            self.assertEqual(_native.count_byte(data, (target + 1) % 256), 0)
