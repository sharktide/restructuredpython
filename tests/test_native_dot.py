import random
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


class NativeDotTests(unittest.TestCase):
    def setUp(self):
        self.ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), self.ns)
        self.dot = self.ns["dot"]

    def test_parity_mismatches_and_overflow(self):
        rng = random.Random(12)
        pairs = [([], []), ([2**63], [2**100]), ([-2**31]*4, [-2**31]*4),
                 ([1.5, True], [2, 3]), ([1, 2], [])]
        for _ in range(100):
            pairs.append(([rng.randrange(-20000, 20000) for _ in range(rng.randrange(100))],
                          tuple(rng.randrange(-20000, 20000) for _ in range(rng.randrange(100)))))
        for left, right in pairs:
            self.assertEqual(self.dot(left, right), sum(x*y for x,y in zip(left, right)))
        self.assertEqual(self.dot(iter([1,2]), iter([3,4])), 11)

    def test_dynamic_zip_and_custom_objects(self):
        events = []
        def replacement(left, right):
            events.append("zip")
            return [(7, 8)]
        self.ns["zip"] = replacement
        self.assertEqual(self.dot([1], [2]), 56)
        self.assertEqual(events, ["zip"])
        del self.ns["zip"]
        class Custom(int):
            def __mul__(self, other):
                events.append("mul")
                return 10
        self.assertEqual(self.dot([Custom(1)], [2]), 10)
        self.assertEqual(events, ["zip", "mul"])

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_c_guards(self):
        from restructuredpython import _native
        self.assertEqual(self.dot.__repy_native_kernel__, "dot_ints")
        self.assertEqual(_native.dot_ints([1,2,3], [4,5], zip), 14)
        self.assertIs(_native.dot_ints([1], [2], lambda a,b: []), NotImplemented)
        self.assertIs(_native.dot_ints([True], [2], zip), NotImplemented)
        self.assertIs(_native.dot_ints([2**31], [1], zip), NotImplemented)
        self.assertIs(_native.dot_ints([-2**31]*2, [-2**31]*2, zip), NotImplemented)

    def test_reject_strict_or_shadowed_zip(self):
        for source in (SOURCE.replace("zip(left, right)", "zip(left, right, strict=True)"),
                       SOURCE.replace("def dot(left, right)", "def dot(zip, right)").replace("zip(left, right)", "zip(zip, right)")):
            with self.assertRaises(SyntaxError):
                repy.parse(source)
