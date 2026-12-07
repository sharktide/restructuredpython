import random
import unittest

from restructuredpython.parser import NATIVE_AVAILABLE


@unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
class FullWidthProductTests(unittest.TestCase):
    def test_dot_product_all_signs_and_bounds(self):
        from restructuredpython import _native
        low, high = -(2**63), 2**63-1
        values = [low, low+1, -(2**62), -(2**32), -(2**31), -3, -2, -1,
                  0, 1, 2, 3, 2**31-1, 2**31, 2**32, 2**62, high-1, high]
        rng = random.Random(130)
        pairs = [(a,b) for a in values for b in values]
        pairs += [(rng.randint(low, high), rng.choice(values)) for _ in range(1000)]
        for a,b in pairs:
            expected = a*b
            result = _native.dot_ints([a], [b], zip)
            if low <= expected <= high:
                self.assertEqual(result, expected, (a,b))
            else:
                self.assertIs(result, NotImplemented, (a,b))
        self.assertIs(_native.dot_ints([high,1],[1,1],zip), NotImplemented)

    def test_ir_full_width_products_and_mapping(self):
        from restructuredpython import _native
        # x * 2 and x * -1; native operand constants still use 32-bit encoding.
        for factor in (-1, 0, 1, 2, 3):
            program = (0,0,1,factor,4,0)
            for x in (-(2**63), -(2**62), -(2**31), 0, 2**31, 2**62, 2**63-1):
                expected = x*factor
                result = _native.sum_integer_expression([x], program)
                mapped = _native.map_integer_expression([x], program)
                if -(2**63) <= expected < 2**63:
                    self.assertEqual(result, expected)
                    self.assertEqual(mapped, [expected])
                else:
                    self.assertIs(result, NotImplemented)
                    self.assertIs(mapped, NotImplemented)
