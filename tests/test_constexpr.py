import unittest
import restructuredpython as repy


class CompileTimeTests(unittest.TestCase):
    def execute(self, source):
        code = repy.parse(source)
        namespace = {}
        exec(code, namespace)
        return code, namespace

    def test_compile_time_values_and_pure_calls(self):
        code, ns = self.execute('''
constexpr units_per_batch(n, size) = n * size + 1
const CAPACITY = units_per_batch(4, 128)
const DEFAULTS = ("😀", CAPACITY, (True, None))
result = units_per_batch(2, 3)
''')
        self.assertIn("CAPACITY = 513", code)
        self.assertEqual(ns["CAPACITY"], 513)
        self.assertEqual(ns["DEFAULTS"], ("😀", 513, (True, None)))
        self.assertEqual(ns["result"], 7)
        self.assertNotIn("restructuredpython", code)

    def test_build_time_snapshot_and_lazy_conditional(self):
        _, ns = self.execute('''
const BASE = 10
BASE = 20
const NEXT = BASE + 1
constexpr pick(x) = 0 if x == 0 else 10 // x
const ZERO = pick(0)
''')
        self.assertEqual((ns["BASE"], ns["NEXT"], ns["ZERO"]), (20, 11, 0))

    def test_no_user_code_executed_and_limits(self):
        for source in (
            "const X = arbitrary()",
            "const X = __import__('os')",
            "const X = [1, 2]",
            "const X = 2 ** 1000000",
            "const X = 1 << 1000000",
            "const X = 1 // 0",
            "constexpr bad(x) = x.attribute",
            "constexpr bad(x) = other(x)",
            "const X = 1\nconst X = 2",
            "if True {\n    const X = 2\n}\n",
        ):
            with self.subTest(source=source), self.assertRaises(SyntaxError):
                repy.parse(source)

    def test_normal_python_and_unicode_names(self):
        text = 'const = "const X = 1"\nconstexpr = {"key": "value"}\n'
        self.assertEqual(repy.parse(text), text)
        _, ns = self.execute('const 变量 = 5\nconstexpr 倍数(x) = x * 2\nconst 答案 = 倍数(变量)\n')
        self.assertEqual(ns["答案"], 10)


    def test_reused_tuple_expansion_is_bounded_before_rendering(self):
        expression = "1"
        for _ in range(12):
            expression = "duplicate(" + expression + ")"
        source = "constexpr duplicate(x) = (x, x, x, x)\nconst VALUE = " + expression
        with self.assertRaisesRegex(SyntaxError, "budget"):
            repy.parse(source)
