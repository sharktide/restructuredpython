import random
import struct
import unittest
import warnings

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


SOURCE = """
<OPTIMIZE native=True>
def dot(left, right):
    total = 0
    for x, y in zip(left, right):
        total += x*y
    return total
"""


def packed(values, offset=False):
    data = struct.pack("i"*len(values), *values)
    return (memoryview(b"x"+data)[1:] if offset else memoryview(data)).cast("i")


class NativePackedDotTests(unittest.TestCase):
    def setUp(self):
        ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), ns)
        self.dot = ns["dot"]

    def test_alignment_truncation_and_overflow(self):
        rng = random.Random(63)
        cases = [([], []), ([1,2,3], [4,5]), ([-2**31]*3, [-2**31]*3),
                 ([2**31-1, -2**31], [2**31-1, 1])]
        for _ in range(100):
            cases.append(([rng.randrange(-10000,10000) for _ in range(rng.randrange(100))],
                          [rng.randrange(-10000,10000) for _ in range(rng.randrange(100))]))
        for a,b in cases:
            for x,y in ((packed(a),packed(b,True)),(packed(a,True),packed(b)),
                        (packed(a)[::-1],packed(b)),(packed(a),b)):
                self.assertEqual(self.dot(x,y),sum(i*j for i,j in zip(x,y)))

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_direct_buffer_guards(self):
        from restructuredpython import _native
        a,b=packed([1,-2,3],True),packed([4,5,6])
        self.assertEqual(_native.dot_ints(a,b,zip),12)
        self.assertEqual(_native.dot_ints(packed([]),b,zip),0)
        self.assertEqual(_native.dot_ints(a,packed([4]),zip),4)
        self.assertIs(_native.dot_ints(packed([-2**31]*2),packed([-2**31]*2),zip),NotImplemented)
        self.assertIs(_native.dot_ints(a[::-1],b,zip),NotImplemented)
        self.assertIs(_native.dot_ints(memoryview(bytearray(a.tobytes())).cast("i").toreadonly(),b,zip),NotImplemented)
        self.assertIs(_native.dot_ints(a,b.cast("B").cast("I"),zip),NotImplemented)
        self.assertIs(_native.dot_ints(a,b,lambda *args: []),NotImplemented)
        released=packed([1])
        released.release()
        self.assertIs(_native.dot_ints(a,released,zip),NotImplemented)
        # CPython releases differ in how zip propagates a released-view
        # iterator error. Match the unoptimized loop on this interpreter.
        def baseline(left, right):
            total = 0
            for x, y in zip(left, right):
                total += x*y
            return total
        try:
            baseline(a, released)
        except (ValueError, SystemError) as expected:
            with self.assertRaises(type(expected)) as actual:
                self.dot(a, released)
            self.assertEqual(str(actual.exception), str(expected))
        else:
            self.fail('Python baseline unexpectedly accepted released view')

    def test_maximum_native_length(self):
        n=32768
        a,b=packed([3]*(n+1)),packed([4]*n)
        self.assertEqual(self.dot(a,b),12*n)
        self.assertEqual(self.dot(a,packed([4]*(n+1))),12*(n+1))
