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


    def test_batched_worker_tasks_keep_order_and_parity(self):
        from restructuredpython.restructuredpython import _project_chunksize
        self.assertEqual(_project_chunksize(3, 2), 1)
        self.assertEqual(_project_chunksize(128, 2), 8)
        self.assertEqual(_project_chunksize(10000, 2), 16)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\n', encoding="utf-8")
            for index in reversed(range(48)):
                (root / f"module_{index:03}.repy").write_text(
                    f'if True {{\n    value = {index} |> str\n}}\n', encoding="utf-8")
            (root / "irrelevant.txt").write_text("not Python", encoding="utf-8")
            outputs = repy.compile_project(config, workers=1)
            expected = [p.read_bytes() for p in outputs]
            self.assertEqual(repy.compile_project(config, workers=2), outputs)
            self.assertEqual([p.read_bytes() for p in outputs], expected)
            self.assertEqual([p.name for p in outputs],
                             [f"module_{i:03}.py" for i in range(48)])


    def test_check_only_discards_source_without_skipping_validation(self):
        from restructuredpython.restructuredpython import _compile_project_source
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile="all"\n', encoding="utf-8")
            a = root / "a.repy"
            b = root / "b.repy"
            a.write_text("if True {\n    result = 1 |> str\n}\n", encoding="utf-8")
            b.write_text("result = 2\n", encoding="utf-8")
            self.assertIsNone(_compile_project_source((a, root, 128, 0, True)))
            self.assertIn("str(1)", _compile_project_source((a, root, 128, 0, False)))
            self.assertEqual(repy.compile_project(config, check=True, workers=2),
                             [root.resolve() / "a.py", root.resolve() / "b.py"])
            self.assertFalse((root / "a.py").exists())
            self.assertFalse((root / "b.py").exists())
            # ast.parse accepts this; complete Python compilation must reject it.
            b.write_text("return 1\n", encoding="utf-8")
            for workers in (1, 2):
                with self.assertRaises(SyntaxError):
                    repy.compile_project(config, check=True, workers=workers)
            self.assertFalse((root / "a.py").exists())
