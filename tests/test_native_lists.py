import random
import unittest
import warnings

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


SOURCE = """
<OPTIMIZE native=True>
def mapped(values):
    out = []
    for x in values:
        out.append(x*x + 3*x - 7)
    return out

<OPTIMIZE native=True>
def filtered(values):
    out = []
    for x in values:
        if x % 3 == 0:
            out.append(x)
    return out
"""


class NativeListTests(unittest.TestCase):
    def setUp(self):
        ns = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), ns)
        self.mapped, self.filtered = ns["mapped"], ns["filtered"]

    def test_random_and_fallback_parity(self):
        rng = random.Random(947)
        cases = [[], [2**100, -(2**63)], [1.5, -3.0], [True, False]]
        cases += [[rng.randrange(-100000, 100000) for _ in range(rng.randrange(100))]
                  for _ in range(100)]
        for values in cases:
            self.assertEqual(self.mapped(values), [x*x+3*x-7 for x in values])
            self.assertEqual(self.filtered(values), [x for x in values if x % 3 == 0])
        self.assertEqual(self.mapped(iter([1, 2])), [-3, 3])

    def test_filter_preserves_references(self):
        values = [int("1000000002"), int("1000000003"), int("1000000005")]
        result = self.filtered(values)
        self.assertIs(result[0], values[0])
        self.assertIs(result[1], values[2])

    def test_custom_objects_run_once_in_original_order(self):
        events = []
        class Custom(int):
            def __mod__(self, other):
                events.append(int(self))
                return 0
        values = [3, Custom(1), Custom(2)]
        result = self.filtered(values)
        self.assertEqual(events, [1, 2])
        self.assertIs(result[1], values[1])

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_native_kernels_and_invalid_programs(self):
        from restructuredpython import _native
        self.assertEqual(self.mapped.__repy_native_kernel__, "map_integer_expression")
        self.assertEqual(self.filtered.__repy_native_kernel__, "filter_integer_expression")
        self.assertEqual(_native.map_integer_expression([1, 2], (0, 0, 1, 2, 4, 0)), [2, 4])
        self.assertEqual(_native.filter_integer_expression([-1, 2], (0, 0, 1, 0, 12, 0)), [2])
        self.assertIs(_native.map_integer_expression([1], (0, 0, 1, 0, 12, 0)), NotImplemented)
        self.assertIs(_native.map_integer_expression([2**63], (0, 0, 1, 1, 2, 0)), NotImplemented)
        self.assertIs(_native.filter_integer_expression([1], (14, 0)), NotImplemented)
