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
