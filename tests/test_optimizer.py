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
