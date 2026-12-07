"""Reproducible differential coverage of arithmetic IR and invalid programs."""
import random
import unittest
import warnings

import restructuredpython as repy
from restructuredpython.native_compiler import valid_integer_program
from restructuredpython.parser import NATIVE_AVAILABLE


def expression(rng, depth):
    if depth == 0 or rng.randrange(4) == 0:
        return rng.choice(("x", "x", "0", "1", "17", "2147483647"))
    if rng.randrange(5) == 0:
        return "-(" + expression(rng, depth-1) + ")"
    left, right = expression(rng, depth-1), expression(rng, depth-1)
    return "(" + left + rng.choice(("+", "-", "*")) + right + ")"


class NativeIRDifferentialTests(unittest.TestCase):
    def test_generated_expression_programs(self):
        rng = random.Random(41093)
        for _ in range(120):
            expr = "(x + " + expression(rng, 3) + ")"
            body = ("def calculate(values):\n    total = 0\n    for x in values:\n"
                    "        total += " + expr + "\n    return total\n")
            expected, actual = {}, {}
            exec(compile(body, "<generated baseline>", "exec"), expected)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                exec(repy.parse("<OPTIMIZE native=True>\n" + body), actual)
            original, optimized = expected["calculate"], actual["calculate"]
            for values in ([], [0, 1, -1], [2**31-1, -2**31],
                           [2**63-1, -2**63], [2**100, -(2**100)],
                           [True, False], [1.5, -2.5],
                           [rng.randrange(-5000, 5000) for _ in range(30)]):
                self.assertEqual(optimized(values), original(values), (expr, values))
            self.assertEqual(optimized(iter([1, 2])), original(iter([1, 2])))

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_random_malformed_programs(self):
        from restructuredpython import _native
        rng = random.Random(7221)
        # Generate malformed IR independently of the source compiler. Assert
        # rejection without interpreting arbitrary data as code.
        rejected = 0
        for _ in range(3000):
            program = tuple(rng.choice((0, 1, 2, 3, 4, 5, -1, 2**80, True))
                            for _ in range(rng.randrange(1, 72)))
            if valid_integer_program(program):
                continue
            self.assertIs(_native.sum_integer_expression([0, 1, -1], program), NotImplemented)
            rejected += 1
        self.assertGreater(rejected, 2900)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_program_validation_never_coerces_objects(self):
        from restructuredpython import _native
        events = []
        class Coercion:
            def __index__(self):
                events.append("index")
                return 0
        for invalid in ((Coercion(), 0), (0, Coercion()), [0, 0]):
            self.assertIs(_native.sum_integer_expression([1], invalid), NotImplemented)
        self.assertEqual(events, [])
