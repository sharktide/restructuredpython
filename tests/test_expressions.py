import unittest
import restructuredpython as repy


class ExpressionTests(unittest.TestCase):
    def run_source(self, source):
        namespace = {}
        exec(repy.parse(source), namespace)
        return namespace

    def test_placeholder_direct_arguments_and_unicode(self):
        ns = self.run_source('''
def combine(a, b, *, tag=""):
    return a + b + tag
value = "😀" |> combine("a", ?, tag="?" )
other = "b" |> combine("a", b=?)
nested = ("x" |> combine(?, "y")) |> str.upper
''')
        self.assertEqual(ns["value"], "a😀?")
        self.assertEqual(ns["other"], "ab")
        self.assertEqual(ns["nested"], "XY")

    def test_placeholder_single_evaluation(self):
        ns = self.run_source('''
events = []
def source():
    events.append("source")
    return "x"
value = source() |> str.replace(?, "x", "y")
''')
        self.assertEqual(ns["events"], ["source"])
        self.assertEqual(ns["value"], "y")

    def test_invalid_placeholders(self):
        for source in ("x |> f(?, ?)", "x |> f(? + 1)", "x |> f(*?)"):
            with self.subTest(source=source), self.assertRaises(SyntaxError):
                repy.parse(source)

    def test_parenthesized_coalesce(self):
        ns = self.run_source('''
events = []
def fallback():
    events.append("fallback")
    return 30
a = None
b = 0
c = False
values = [(a ?? fallback()), (b ?? fallback()), (c ?? fallback())]
''')
        self.assertEqual(ns["values"], [30, 0, False])
        self.assertEqual(ns["events"], ["fallback"])

    def test_no_ordinary_python_changes(self):
        source = 'value = "??"\nother = "?"\n'
        self.assertEqual(repy.parse(source), source)

    def test_coalesce_rejects_complex_left(self):
        with self.assertRaisesRegex(SyntaxError, "simple name"):
            repy.parse("x = (obj.field ?? 0)")


    def test_coalesce_preserves_comma_siblings(self):
        ns = self.run_source('''
a = None
b = 3
result = (a ?? 1, b ?? 2, 5)
other = dict(x=(a ?? 4), y=7)
''')
        self.assertEqual(ns["result"], (1, 3, 5))
        self.assertEqual(ns["other"], {"x": 4, "y": 7})

    def test_await_placeholder(self):
        import asyncio
        ns = self.run_source('''
async def process(x):
    return x + 1
async def main():
    return 3 |> await process(?)
''')
        self.assertEqual(asyncio.run(ns["main"]()), 4)

    def test_multiline_coalesce_explicit_error(self):
        with self.assertRaisesRegex(SyntaxError, "single-line"):
            repy.parse("value = (a ??\n    1)\n")


    def test_linear_pipeline_assembly_matches_iterative_reference(self):
        from restructuredpython import parser
        import random
        rng = random.Random(76)
        stages = ["f", "obj.method", "combine(?, '😀')", "combine('?', b=?)",
                  "await call(?)", "factory('x')", "fn[0]"]
        for _ in range(100):
            parts = ["'你好'"] + rng.choices(stages, k=rng.randrange(1, 100))
            expected = parts[0]
            for stage in parts[1:]:
                expected = parser._apply_pipeline(expected, stage)
            self.assertEqual(parser._render_pipeline(parts), expected)
        # This deliberately exercises source rendering only, not CPython's
        # finite parser nesting limit for the generated expression.
        parts = ["value"] + ["f"] * 5000
        self.assertEqual(parser._render_pipeline(parts), "f(" * 5000 + "value" + ")" * 5000)

    def test_disjoint_nested_expression_rewrites(self):
        source = "a = None\nvalues = [" + ", ".join(
            f'({i} |> str)' if i % 2 else f'(a ?? {i})' for i in range(180)
        ) + "]\n"
        ns = self.run_source(source)
        self.assertEqual(ns["values"], [str(i) if i % 2 else i for i in range(180)])
        # Retain right-to-left error ordering for disjoint nested groups.
        with self.assertRaisesRegex(SyntaxError, "exactly one"):
            self.run_source("result = [(a ??), (x |> f(?, ?))]")
