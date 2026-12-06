import os
from pathlib import Path
import tempfile
import unittest

import restructuredpython as repy


class IncrementalOutputTests(unittest.TestCase):
    def test_identical_output_preserved_but_edited_output_repaired(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "module.repy"
            source.write_text("value = 1\n", encoding="utf-8")
            target = repy.compile_file(source)
            os.utime(target, (1000000000, 1000000000))
            before = target.stat().st_mtime_ns
            repy.compile_file(source, incremental=True)
            self.assertEqual(target.stat().st_mtime_ns, before)
            target.write_text("value = 2\n", encoding="utf-8")
            repy.compile_file(source, incremental=True)
            self.assertEqual(target.read_text(encoding="utf-8"), "value = 1\n")

    def test_header_changes_propagate_and_check_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile = "all"\nincremental = true\n', encoding="utf-8")
            header = root / "data.cdata"
            header.write_text("value = 1\n", encoding="utf-8")
            source = root / "module.repy"
            source.write_text("include 'data.cdata'\nresult = value\n", encoding="utf-8")
            target = source.with_suffix(".py")
            repy.compile_project(config)
            os.utime(target, (1000000000, 1000000000))
            before = target.stat().st_mtime_ns
            repy.compile_project(config)
            self.assertEqual(target.stat().st_mtime_ns, before)
            header.write_text("value = 2\n", encoding="utf-8")
            repy.compile_project(config, check=True)
            self.assertEqual(target.stat().st_mtime_ns, before)
            repy.compile_project(config)
            self.assertIn("value = 2", target.read_text(encoding="utf-8"))

    def test_invalid_flag_and_cli_override(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "module.repy"
            source.write_text("value = 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                repy.compile_file(source, incremental=1)
            self.assertEqual(repy.main([str(source), "--incremental"]), 0)
            target = source.with_suffix(".py")
            os.utime(target, (1000000000, 1000000000))
            before = target.stat().st_mtime_ns
            self.assertEqual(repy.main([str(source), "--incremental"]), 0)
            self.assertEqual(target.stat().st_mtime_ns, before)
            self.assertEqual(repy.main([str(source), "--no-incremental"]), 0)
            self.assertNotEqual(target.stat().st_mtime_ns, before)


    def test_hardlinked_output_is_detached(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "module.repy"
            source.write_text("value = 1\n", encoding="utf-8")
            target = repy.compile_file(source)
            other = root / "other.py"
            try:
                os.link(target, other)
            except OSError:
                self.skipTest("hard links unavailable")
            repy.compile_file(source, incremental=True)
            self.assertFalse(target.samefile(other))
            other.write_text("value = 2\n", encoding="utf-8")
            self.assertEqual(target.read_text(encoding="utf-8"), "value = 1\n")
