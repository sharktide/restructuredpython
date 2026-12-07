import tempfile
import unittest
from pathlib import Path

import restructuredpython as repy


class ParallelProjectTests(unittest.TestCase):
    def test_parallel_matches_sequential_and_preserves_order(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\nworkers = 2\n', encoding="utf-8")
            (root / "common.cdata").write_text("shared = 4\n", encoding="utf-8")
            for name in ("b", "a", "c"):
                (root / f"{name}.repy").write_text(
                    "include 'common.cdata'\nvalue = shared |> str\n", encoding="utf-8")
            outputs = repy.compile_project(config, workers=1)
            originals = {p: p.read_bytes() for p in outputs}
            self.assertEqual(outputs, repy.compile_project(config))
            self.assertEqual(originals, {p: p.read_bytes() for p in outputs})
            self.assertEqual([p.name for p in outputs], ["a.py", "b.py", "c.py"])

    def test_invalid_source_does_not_publish_anything(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\n', encoding="utf-8")
            (root / "a.repy").write_text("value = 2\n", encoding="utf-8")
            (root / "a.py").write_text("value = 1\n", encoding="utf-8")
            (root / "b.repy").write_text("def bad(\n", encoding="utf-8")
            with self.assertRaises(SyntaxError):
                repy.compile_project(config, workers=2)
            self.assertEqual((root / "a.py").read_text(encoding="utf-8"), "value = 1\n")
            self.assertFalse((root / "b.py").exists())
            for invalid in (False, 0, 17, 1.5):
                with self.assertRaises(ValueError):
                    repy.compile_project(config, workers=invalid)
