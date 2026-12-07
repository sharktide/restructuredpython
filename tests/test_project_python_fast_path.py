import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from restructuredpython import restructuredpython as compiler


class ProjectPythonFastPathTests(unittest.TestCase):
    def test_valid_python_uses_one_compilation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "ordinary.repy"
            text = "from __future__ import annotations\nx = {'a': 1}\ndef f(a: int):\n    return a + x['a']\n"
            source.write_text(text, encoding="utf-8")
            with patch.object(compiler, "parse", side_effect=AssertionError("redundant lowering")):
                generated, compiled = compiler._generate(source, include_root=root,
                                                         max_unroll=128, optimization=0)
            self.assertEqual(generated, text)
            ns = {}
            exec(compiled, ns)
            self.assertEqual(ns["f"](4), 5)

    def test_mixed_source_and_optimization_use_normal_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "mixed.repy"
            for text, optimization in (
                    ("if True {\n    result = 1 |> str\n}\n", 0),
                    ("if True {\n    result = 1\n}\n", 0),
                    ("result = 1 + 2\n", 1),
                    ("include = 'valid Python'\n", 0)):
                with self.subTest(text=text):
                    source.write_text(text, encoding="utf-8")
                    with patch.object(compiler, "parse", wraps=compiler.parse) as parse:
                        generated, _ = compiler._generate(source, include_root=root,
                                                          max_unroll=128, optimization=optimization)
                        self.assertEqual(parse.call_count, 1)
                    self.assertEqual(generated, compiler.parse(text, filename=source,
                                     include_root=root, max_unroll=128, optimization=optimization))

    def test_scope_errors_and_root_validation_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "bad.repy"
            source.write_text("return 1\n", encoding="utf-8")
            with self.assertRaises(SyntaxError):
                compiler._generate(source, include_root=root, max_unroll=128, optimization=0)
            source.write_text("x = 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                compiler._generate(source, include_root=root / "outside", max_unroll=128, optimization=0)
            with self.assertRaises(ValueError):
                compiler._generate(source, include_root=root, max_unroll=0, optimization=0)
