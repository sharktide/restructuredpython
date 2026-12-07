import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.restructuredpython import _validate_output_path


class ProjectPreflightTests(unittest.TestCase):
    def test_resolves_each_path_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "main.repy"
            source.write_text("value = 1\n", encoding="utf-8")
            resolve = Path.resolve
            resolved = []

            def track(path, *args, **kwargs):
                resolved.append(path)
                return resolve(path, *args, **kwargs)

            with patch.object(Path, "resolve", track):
                target, resolved_target = _validate_output_path(source, resolved_source=source)
            self.assertEqual(target, root / "main.py")
            self.assertEqual(resolved_target, target)
            self.assertEqual(resolved, [target])

    def test_preflight_rejects_hardlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "repyconfig.toml"
            config.write_text('[config]\ncompile="all"\n', encoding="utf-8")
            source = root / "main.repy"
            target = root / "main.py"
            source.write_text("value = 1\n", encoding="utf-8")
            try:
                os.link(source, target)
            except (OSError, NotImplementedError):
                self.skipTest("hardlinks unavailable")
            for check in (True, False):
                with self.assertRaisesRegex(ValueError, "overwrite the source"):
                    repy.compile_project(config, check=check)
            self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\n")
            self.assertTrue(source.samefile(target))

    def test_preflight_rejects_dangling_and_live_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.repy"
            target = root / "main.py"
            source.write_text("value = 1\n", encoding="utf-8")
            try:
                target.symlink_to(root / "missing")
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                _validate_output_path(source)
            target.unlink()
            target.symlink_to(source)
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                _validate_output_path(source)

    def test_regular_and_directory_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.repy"
            target = root / "main.py"
            source.write_text("value = 1\n", encoding="utf-8")
            target.mkdir()
            with self.assertRaisesRegex(ValueError, "regular file"):
                _validate_output_path(source)
            target.rmdir()
            target.write_text("old\n", encoding="utf-8")
            self.assertEqual(_validate_output_path(source), (target, target.resolve()))
            self.assertEqual(repy.compile_file(source), target)
            self.assertEqual(target.read_text(encoding="utf-8"), "value = 1\n")
