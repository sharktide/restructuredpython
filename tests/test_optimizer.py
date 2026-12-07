import tempfile
import unittest
from pathlib import Path

import restructuredpython as repy
from restructuredpython.optimizer import optimize_python


class OptimizerTests(unittest.TestCase):
    def test_disabled_and_no_change_preserve_text(self):
        text = "# keep\nx = 1 < 2\n"
        self.assertEqual(optimize_python(text, 0).source, text)
        self.assertEqual(optimize_python("# keep\nx = f()\n", 3).source, "# keep\nx = f()\n")

    def test_passes_and_equivalence(self):
        source = ("def classify(x):\n"
                  "    return (x in ['a', 'b'], 1 < 2, not '', 4 if True else 5)\n")
        optimized = optimize_python(source, 2)
        self.assertEqual(set(optimized.passes), {"literal_comparison", "immutable_membership", "literal_truth", "constant_branch"})
        original, result = {}, {}
        exec(source, original)
        exec(optimized.source, result)
        for value in ("a", "b", "😀", None, 3):
            self.assertEqual(original["classify"](value), result["classify"](value))

    def test_custom_equality_order(self):
        source = "def check(x):\n    return x in ['a', 'b', 'c']\n"
        class Probe:
            def __init__(self):
                self.seen = []
            def __eq__(self, other):
                self.seen.append(other)
                return other == "b"
        for level in (0, 2):
            namespace = {}
            exec(optimize_python(source, level).source, namespace)
            probe = Probe()
            self.assertTrue(namespace["check"](probe))
            self.assertEqual(probe.seen, ["a", "b"])

    def test_discarded_binding_and_yield_preserved(self):
        source = "def f():\n    return 1 if True else (x := 2)\ndef g():\n    return 1 if True else (yield 2)\n"
        self.assertEqual(optimize_python(source, 3).source, source)

    def test_invalid_options_and_source(self):
        for level in (-1, 4, True, "2"):
            with self.assertRaises(ValueError):
                optimize_python("pass", level)
        with self.assertRaises(SyntaxError):
            optimize_python("return 1 if True else 2", 1)

    def test_config_and_cli_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "app.repy"
            source.write_text("value = 1 < 2\n", encoding="utf-8")
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\noptimization = 2\n', encoding="utf-8")
            target = repy.compile_file(source)
            self.assertIn("value = True", target.read_text(encoding="utf-8"))
            repy.compile_project(config, optimization=0)
            self.assertIn("1 < 2", target.read_text(encoding="utf-8"))
            self.assertEqual(repy.main([str(source), "-O0"]), 0)
            self.assertIn("1 < 2", target.read_text(encoding="utf-8"))
            self.assertEqual(repy.main([str(source), "-O2"]), 0)
            self.assertIn("value = True", target.read_text(encoding="utf-8"))

    def test_includes_and_header_api(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            header = root / "shared.cdata"
            header.write_text("shared = 2 + 3\n", encoding="utf-8")
            main = root / "main.repy"
            main.write_text("include 'shared.cdata'\nvalue = 4 + 5\n", encoding="utf-8")
            output = repy.compile_file(main, optimization=2).read_text(encoding="utf-8")
            self.assertIn("shared = 5", output)
            self.assertIn("value = 9", output)
            self.assertIn("shared = 5", repy.compile_header_file(header, optimization=2))

    def test_arithmetic_and_discarded_pass_counts(self):
        result = optimize_python("x = 2 + 3 if True else 4 + 5\n", 2)
        self.assertEqual(result.passes, {"constant_branch": 1, "literal_arithmetic": 1})
        self.assertIn("x = 5", result.source)
        for source in ("x = 1 // 0", "x = 2 ** 1000000", "x = 1 << 1000000"):
            self.assertEqual(optimize_python(source, 2).source, source)

    def test_no_new_docstrings_or_changed_annotations(self):
        source = 'from __future__ import annotations\ndef f(x: 1 + 2) -> 2 + 3:\n    "one" if True else "two"\n    return 4 + 5\n'
        before, after = {}, {}
        exec(source, before)
        exec(optimize_python(source, 2).source, after)
        self.assertIsNone(after["f"].__doc__)
        self.assertEqual(before["f"].__annotations__, after["f"].__annotations__)


    def test_plain_python_compatibility_default(self):
        source = (
            '"""Python source: include and <OPTIMIZE native=True> are text."""\n'
            'from __future__ import annotations\n'
            'include = "ordinary Python"\n'
            'def f(x: 1 + 2):\n'
            '    values = {"emoji": "😀", "pipe": "|>"}\n'
            '    return (x in ["a", "b"], 1 < 2, values)\n'
            'result = f("a")\n'
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ordinary.repy"
            path.write_text(source, encoding="utf-8")
            self.assertEqual(repy.parse(source, filename=path), source)
            target = repy.compile_file(path)
            self.assertEqual(target.read_text(encoding="utf-8"), source)
            original, generated = {}, {}
            exec(source, original)
            exec(target.read_text(encoding="utf-8"), generated)
            self.assertEqual(generated["result"], original["result"])
            self.assertEqual(generated["f"].__annotations__, original["f"].__annotations__)


    def test_o3_local_integer_propagation(self):
        source = (
            "def budget():\n"
            "    units = 25\n"
            "    per_unit = 4\n"
            "    total = units * per_unit\n"
            "    return total + 1\n"
        )
        self.assertEqual(optimize_python(source, 2).source, source)
        result = optimize_python(source, 3)
        self.assertEqual(result.passes, {"local_integer_propagation": 2})
        self.assertIn("total = 100", result.source)
        self.assertIn("return 101", result.source)
        original, optimized = {}, {}
        exec(source, original)
        exec(result.source, optimized)
        self.assertEqual(original["budget"](), optimized["budget"]())

    def test_o3_reassignment_and_negative_integers(self):
        source = "def f():\n    a = 9\n    a = a - 12\n    b = -a\n    return b * a\n"
        original, optimized = {}, {}
        exec(source, original)
        result = optimize_python(source, 3)
        self.assertEqual(result.passes, {"local_integer_propagation": 3})
        exec(result.source, optimized)
        self.assertEqual(original["f"](), -9)
        self.assertEqual(original["f"](), optimized["f"]())

    def test_o3_dynamic_side_effects_not_specialized(self):
        for source in (
            "def f(x):\n    a = 2\n    return a + x\n",
            "def f():\n    a = 2\n    b = dynamic()\n    return a + b\n",
            "def f():\n    global a\n    a = 2\n    return a + 1\n",
            "def f():\n    a = 2\n    return a // 0\n",
            "def f():\n    a = 2\n    return a ** 1000000\n",
            "async def f():\n    a = 2\n    return a + 1\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(optimize_python(source, 3).source, source)


    def test_modern_annotation_subtrees_unchanged(self):
        import ast
        import sys
        if sys.version_info < (3, 12):
            self.skipTest("PEP 695 syntax requires Python 3.12")
        source = (
            "type Alias = tuple[1 + 2, 3 + 4]\n"
            "def generic[T: list[1 + 2]](x: T) -> T:\n"
            "    return x\n"
            "class Example[T: list[4 + 5]]:\n"
            "    pass\n"
            "answer = 6 + 7\n"
        )
        if sys.version_info >= (3, 13):
            source += "type Default[T = list[8 + 9]] = T\n"
        original = ast.parse(source)
        result = optimize_python(source, 3)
        generated = ast.parse(result.source)
        self.assertEqual(result.passes, {"literal_arithmetic": 1})
        for before, after in zip(original.body, generated.body):
            if isinstance(before, ast.TypeAlias):
                self.assertEqual(ast.dump(before), ast.dump(after))
            elif isinstance(before, (ast.FunctionDef, ast.ClassDef)):
                self.assertEqual([ast.dump(p) for p in before.type_params],
                                 [ast.dump(p) for p in after.type_params])

    def test_template_interpolation_expression_preserved(self):
        import ast
        import sys
        if sys.version_info < (3, 14):
            self.skipTest("PEP 750 syntax requires Python 3.14")
        source = 'template = t"sum: {1 + 2}"\nanswer = 4 + 5\n'
        result = optimize_python(source, 3)
        self.assertEqual(result.passes, {"literal_arithmetic": 1})
        self.assertEqual(ast.dump(ast.parse(source).body[0]),
                         ast.dump(ast.parse(result.source).body[0]))
        original, generated = {}, {}
        exec(source, original)
        exec(result.source, generated)
        self.assertEqual(original["template"].interpolations[0].expression,
                         generated["template"].interpolations[0].expression)
        self.assertEqual(original["template"].values, generated["template"].values)


    def test_private_name_mangling_does_not_change_local_propagation(self):
        source = """
class Example:
    def f(self):
        __value = 1
        _Example__value = 2
        return __value + 1
    def g(self):
        _Example__value = 4
        __value = 7
        return _Example__value * 2
answer = 6 + 7
"""
        original, optimized = {}, {}
        exec(source, original)
        result = optimize_python(source, 3)
        exec(result.source, optimized)
        for name in ("f", "g"):
            self.assertEqual(getattr(optimized["Example"](), name)(),
                             getattr(original["Example"](), name)())
        self.assertEqual(optimized["Example"]().f(), 3)
        self.assertEqual(optimized["Example"]().g(), 14)
        self.assertEqual(result.passes, {"literal_arithmetic": 1})
