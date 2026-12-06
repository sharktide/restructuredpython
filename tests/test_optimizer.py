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
            self.assertEqual(repy.main([str(source), "-O2", "--check"]), 0)
