import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from importlib import import_module

import restructuredpython as repy

compiler = import_module("restructuredpython.restructuredpython")


class HeaderCacheTests(unittest.TestCase):
    def test_shared_headers_are_reused_and_changes_are_not_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\ncache_headers = true\n', encoding="utf-8")
            header = root / "shared.cdata"
            header.write_text("shared = 2\n", encoding="utf-8")
            for name in ("a", "b", "c"):
                (root / f"{name}.repy").write_text(
                    "include 'shared.cdata'\nvalue = shared |> str\n", encoding="utf-8")
            outputs = repy.compile_project(config, cache_headers=False)
            baseline = {p: p.read_bytes() for p in outputs}
            with patch.object(compiler, "parse_repython", wraps=compiler.parse_repython) as parse:
                repy.compile_project(config)
                calls = [c for c in parse.call_args_list if "shared = 2" in c.args[0]]
                self.assertEqual(len(calls), 1)
            self.assertEqual(baseline, {p: p.read_bytes() for p in outputs})
            repy.compile_project(config, workers=2)
            self.assertEqual(baseline, {p: p.read_bytes() for p in outputs})
            header.write_text("shared = 3\n", encoding="utf-8")
            repy.compile_project(config)
            self.assertTrue(all("shared = 3" in p.read_text(encoding="utf-8") for p in outputs))

    def test_include_resolution_and_cycle_checks_are_not_cached(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\n', encoding="utf-8")
            for name, value in (("a", 1), ("b", 2)):
                folder = root / name
                folder.mkdir()
                (folder / "outer.cdata").write_text("include 'inner.cdata'\npass\n", encoding="utf-8")
                (folder / "inner.cdata").write_text(f"value = {value}\n", encoding="utf-8")
                (folder / "main.repy").write_text("include 'outer.cdata'\nresult = value\n", encoding="utf-8")
            repy.compile_project(config, cache_headers=True)
            self.assertIn("value = 1", (root / "a/main.py").read_text(encoding="utf-8"))
            self.assertIn("value = 2", (root / "b/main.py").read_text(encoding="utf-8"))
            (root / "b/inner.cdata").write_text("include 'outer.cdata'\n", encoding="utf-8")
            with self.assertRaisesRegex(SyntaxError, "Circular include"):
                repy.compile_project(config, cache_headers=True)

    def test_budget_and_eviction(self):
        cache = compiler._HeaderCache()
        cache.MAX_CHARS = 64
        cache.MAX_ENTRIES = 2
        for index in range(10):
            cache.transpile(f"x = {index}\n", "classic", 128)
        self.assertLessEqual(len(cache.entries), 2)
        self.assertLessEqual(cache.chars, 64)
        self.assertEqual(cache.transpile("#" + "x"*100, "classic", 128), "#" + "x"*100)
        self.assertLessEqual(cache.chars, 64)


    def test_include_scans_are_cached_by_exact_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\ncache_headers = true\n', encoding="utf-8")
            outer = "include 'inner.cdata'\nvalue = base |> str\n"
            (root / "outer.cdata").write_text(outer, encoding="utf-8")
            inner = root / "inner.cdata"
            inner.write_text("base = 2\n", encoding="utf-8")
            for name in ("a", "b", "c"):
                (root / f"{name}.repy").write_text("include 'outer.cdata'\nresult = value\n", encoding="utf-8")
            with patch.object(compiler, "_split_includes_details", wraps=compiler._split_includes_details) as scan:
                outputs = repy.compile_project(config)
                self.assertEqual(sum(c.args[0] == outer for c in scan.call_args_list), 1)
            self.assertTrue(all("base = 2" in p.read_text(encoding="utf-8") for p in outputs))
            inner.write_text("base = 3\n", encoding="utf-8")
            repy.compile_project(config)
            self.assertTrue(all("base = 3" in p.read_text(encoding="utf-8") for p in outputs))

    def test_split_cache_budget_and_failures(self):
        cache = compiler._HeaderCache()
        cache.MAX_CHARS = 128
        cache.MAX_ENTRIES = 2
        for i in range(10):
            source = f"include 'header{i}.cdata'\n"
            self.assertEqual(cache.split(source)[0], (f"header{i}.cdata",))
        self.assertLessEqual(len(cache.split_entries), 2)
        self.assertLessEqual(cache.split_chars, 128)
        oversized = "include = " + repr("x" * 200)
        self.assertTrue(cache.split(oversized)[2])
        self.assertNotIn(oversized, cache.split_entries)
        invalid = "if True {\n    include 'header.cdata'\n}\n"
        with self.assertRaises(SyntaxError):
            cache.split(invalid)
        self.assertNotIn(invalid, cache.split_entries)
