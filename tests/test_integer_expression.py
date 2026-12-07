import random
import unittest
import warnings
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


SOURCE = """
<OPTIMIZE native=True>
def weighted(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total
"""


class IntegerExpressionTests(unittest.TestCase):
    def function(self):
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), namespace)
        return namespace["weighted"]

    def test_random_parity(self):
        fn = self.function()
        rng = random.Random(17)
        for _ in range(150):
            data = [rng.randint(-100000, 100000) for _ in range(rng.randrange(150))]
            self.assertEqual(fn(data), sum(x*x + 3*x - 7 for x in data))
        for data in ([2**63], [-(2**63)], [2**31], [True, 3], [1.5], []):
            self.assertEqual(fn(data), sum(x*x + 3*x - 7 for x in data))
        self.assertEqual(fn(iter([1, 2])), 0)
        self.assertEqual(fn(values=[1, 2]), 0)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_native_dispatch_and_invalid_ir(self):
        from restructuredpython import _native
        with patch.object(_native, "sum_integer_expression", wraps=_native.sum_integer_expression) as native:
            fn = self.function()
            self.assertEqual(fn([1, 2]), 0)
            native.assert_called_once()
        for program in ((), (2, 0), (0, 0, 0, 0), (1, 2), (0, 1),
                        (True, 0), (0, 0, 1, 2**70, 2, 0), (0, 0)*33):
            self.assertIs(_native.sum_integer_expression([1], program), NotImplemented)

    def test_unsupported_grammar(self):
        for expression in ("x ** 2", "x / 2", "x // 2", "f(x)", "x + offset"):
            with self.subTest(expression=expression), self.assertRaises(SyntaxError):
                repy.parse(SOURCE.replace("x*x + 3*x - 7", expression))
