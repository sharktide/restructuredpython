import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython import parser


class PythonSyntaxReuseTests(unittest.TestCase):
    def test_valid_python_with_include_is_parsed_once(self):
        source = 'include = "literal"\nvalue = include.upper()\n'
        with patch.object(parser, "_is_python", wraps=parser._is_python) as check:
            self.assertEqual(repy.parse(source, optimization=0), source)
            self.assertEqual(check.call_count, 1)
        with patch.object(parser, "_is_python", wraps=parser._is_python) as check:
            mapped = repy.parse_with_source_map(source, optimization=0)
            self.assertEqual(mapped.source, source)
            self.assertEqual(mapped.lookup(2).line, 2)
            self.assertEqual(check.call_count, 1)

    def test_include_contract_and_root_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "header.cdata").write_text("include = 4\n", encoding="utf-8")
            path = root / "main.repy"
            source = "include 'header.cdata'\nresult = include |> str\n"
            headers, body = repy.process_includes(source, path)
            self.assertEqual(headers, "include = 4\n\n")
            self.assertIn("result = include", body)
            generated = repy.parse(source, filename=path)
            ns = {}
            exec(generated, ns)
            self.assertEqual(ns["result"], "4")
            outside = root / "nested"
            outside.mkdir()
            with self.assertRaises(ValueError):
                repy.parse("include = 1", filename=path, include_root=outside)

    def test_invalid_mode_and_unroll_are_not_bypassed(self):
        for options in ({"mode": "invalid"}, {"max_unroll": 0}):
            with self.assertRaises(ValueError):
                repy.parse("include = 1", **options)

    def test_public_include_split_unchanged(self):
        self.assertEqual(parser.split_includes("include = 1"), ([], "include = 1"))
        self.assertEqual(parser.split_includes("include 'x'\npass"), (["x"], "\npass"))
