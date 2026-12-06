import tempfile
import unittest
import warnings
from pathlib import Path

import restructuredpython as repy


class SourceMapTests(unittest.TestCase):
    def test_ordinary_python_and_syntax_only(self):
        source = 'if True {\n    result = "😀" |> str.upper\n}\n'
        mapped = repy.parse_with_source_map(source, optimization=0)
        self.assertEqual(mapped.source, repy.parse(source, optimization=0))
        self.assertEqual(len(mapped.lines), len(mapped.source.split("\n")))
        self.assertEqual(mapped.lookup(2).file, "<input>")
        self.assertEqual(mapped.lookup(2).line, 2)
        self.assertEqual(mapped.to_dict()["lines"][1], {"file": "<input>", "line": 2})
        with self.assertRaises(IndexError):
            mapped.lookup(0)
        self.assertEqual(repy.parse_with_source_map("x = 1\n").lookup(1).line, 1)

    def test_flattened_header_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "repyconfig.toml").write_text('[config]\ncompile = "all"\n', encoding="utf-8")
            (root / "shared.cdata").write_text("shared = 2\n", encoding="utf-8")
            source = "include 'shared.cdata'\nresult = shared\n"
            filename = root / "main.repy"
            mapped = repy.parse_with_source_map(source, filename=filename)
            self.assertEqual(mapped.source, repy.parse(source, filename=filename))
            self.assertEqual(mapped.lookup(1).file, "shared.cdata")
            for index, line in enumerate(mapped.source.split("\n"), 1):
                if line.startswith("result"):
                    self.assertEqual(mapped.lookup(index).file, "main.repy")
                    self.assertEqual(mapped.lookup(index).line, 2)
            self.assertNotIn(directory, str(mapped.to_dict()))

    def test_ast_rewrites_have_unknown_provenance(self):
        mapped = repy.parse_with_source_map("x = 1 < 2\n", optimization=1)
        self.assertTrue(all(origin is None for origin in mapped.lines))
        source = "<OPTIMIZE unroll=2>\nfor i in range(3) {\n    pass\n}\n"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            mapped = repy.parse_with_source_map(source)
        self.assertEqual(len(mapped.lines), len(mapped.source.split("\n")))
        self.assertTrue(all(origin is None for origin in mapped.lines))
