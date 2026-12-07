import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import warnings

from restructuredpython.inspection import inspect_source, inspect_file, main


class InspectionTests(unittest.TestCase):
    def test_actual_pass_counts_and_native_sites(self):
        source = """
<OPTIMIZE native=True>
def weighted(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total
answer = 2 + 3
"""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            report = inspect_source(source, optimization=2)
        self.assertEqual(report["passes"], {"literal_arithmetic": 1})
        self.assertEqual(report["native_sites"], {"sum_integer_expression": 1})
        self.assertTrue(report["syntax_lowering_changed"])
        self.assertTrue(report["ast_optimization_changed"])

    def test_never_executes_input_or_emits_source(self):
        report = inspect_source("raise RuntimeError('secret-value')\n", python_only=True)
        self.assertFalse(report["syntax_lowering_changed"])
        self.assertFalse(report["ast_optimization_changed"])
        self.assertEqual(report["passes"], {})
        self.assertNotIn("secret-value", json.dumps(report))

    def test_config_override_and_encoding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "repyconfig.toml").write_text('[config]\ncompile="all"\noptimization=3\n')
            path = root / "module.repy"
            path.write_text("result = 1 + 2\n")
            self.assertEqual(inspect_file(path)["passes"], {})
            self.assertEqual(inspect_file(path, optimization=2)["passes"], {"literal_arithmetic": 1})
            self.assertFalse(path.with_suffix(".py").exists())
            plain = root / "plain.py"
            plain.write_bytes(b"# coding: latin-1\nname = 'caf\xe9'\n")
            self.assertEqual(inspect_file(plain)["native_sites"], {})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(path), "-O2"]), 0)
            self.assertEqual(json.loads(output.getvalue())["passes"], {"literal_arithmetic": 1})

    def test_reject_invalid_python_without_transpiling(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.py"
            path.write_text("if True {\n    pass\n}\n")
            with self.assertRaises(SyntaxError):
                inspect_file(path)
