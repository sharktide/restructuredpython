import random
import unittest
import warnings
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE


def compile_reduction(expression, conditional=False):
    update = ("        if x > 0:\n            total += " if conditional else "        total += ") + expression
    source = "<OPTIMIZE native=True>\ndef f(values):\n    total = 0\n    for x in values:\n" + update + "\n    return total\n"
    namespace = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(repy.parse(source), namespace)
    return namespace["f"]


class NativeConditionalTests(unittest.TestCase):
    def test_conditional_and_floor_arithmetic(self):
        rng = random.Random(913)
        cases = [
            ("x if x > 0 else -x", lambda x: abs(x)),
            ("x//-7 + x%5", lambda x: x//-7 + x%5),
            ("(x*2 if x <= 5 else x-3) + (x != 0)", lambda x: (x*2 if x <= 5 else x-3) + (x != 0)),
            ("x == 1", lambda x: x == 1),
        ]
        for expression, expected in cases:
            fn = compile_reduction(expression)
            for _ in range(100):
                data = [rng.randrange(-10000, 10000) for _ in range(rng.randrange(100))]
                self.assertEqual(fn(data), sum(map(expected, data)))
            for data in ([2**100], [-(2**63)], [True, False], []):
                self.assertEqual(fn(data), sum(map(expected, data)))

    def test_lazy_branch_errors_fall_back(self):
        fn = compile_reduction("10//x if x != 0 else 0")
        self.assertEqual(fn([0, 2, -3]), 1)
        fn = compile_reduction("10//x")
        with self.assertRaises(ZeroDivisionError):
            fn([0])
        fn = compile_reduction("10//x", conditional=True)
        self.assertEqual(fn([0, -1, 2]), 5)
        self.assertEqual(fn([2, 5]), 7)

    def test_custom_types_use_original_evaluation_order(self):
        events = []
        class Custom(int):
            def __gt__(self, other):
                events.append("compare")
                return True
            def __radd__(self, other):
                events.append("add")
                return 42
        self.assertEqual(compile_reduction("x", conditional=True)([Custom(1)]), 42)
        self.assertEqual(events, ["compare", "add"])

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_actual_dispatch_and_malformed_ir(self):
        from restructuredpython import _native
        with patch.object(_native, "sum_integer_expression", wraps=_native.sum_integer_expression) as kernel:
            fn = compile_reduction("x", conditional=True)
            self.assertEqual(fn([-1, 3, 5]), 8)
            kernel.assert_called_once()
        for program in ((14, 0), (0, 0, 14, 0), (0, 0, 6, 0), (0, 0, 1, 0, 6, 0),
                        (0, 0, 15, 0), (0, 0, 1, 1, 14, 0)):
            self.assertIs(_native.sum_integer_expression([1], program), NotImplemented)
        self.assertIs(_native.sum_integer_expression([-(2**63)], (0, 0, 1, -1, 6, 0)), NotImplemented)
