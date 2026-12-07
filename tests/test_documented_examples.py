"""Executable examples referenced by the public documentation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import restructuredpython as repy
from restructuredpython.inspection import inspect_direct_c

ROOT = Path(__file__).resolve().parents[1] / "examples" / "modern"


class DocumentedExamplesTests(unittest.TestCase):
    def test_runnable_examples(self):
        for name in ("syntax.repy", "native.repy", "unroll.repy",
                     "concurrency.repy", "optimizer.repy"):
            for pure in ("0", "1"):
                with self.subTest(name=name, pure=pure):
                    env = {**os.environ, "REPY_PURE_PYTHON": pure}
                    script = ("from restructuredpython import run_file;"
                              "import sys;run_file(sys.argv[1], optimization=0)")
                    result = subprocess.run([sys.executable, "-c", script, str(ROOT / name)],
                                            env=env, capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_optimization_levels(self):
        source = ROOT / "optimizer.repy"
        for level in range(4):
            with self.subTest(level=level):
                code = repy.parse(source.read_text(encoding="utf-8"),
                                  filename=source, optimization=level)
                exec(compile(code, str(source), "exec"), {})

    def test_project_and_direct_c_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "project"
            shutil.copytree(ROOT / "project", target)
            config = target / "repyconfig.toml"
            expected = repy.compile_project(config, check=True, workers=1)
            self.assertEqual(len(expected), 2)
            self.assertFalse(list(target.glob("*.py")))
            self.assertEqual(repy.compile_project(config, mode="optimized", workers=1), expected)
            for path in target.glob("*.py"):
                exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), {})
        report = inspect_direct_c(ROOT / "direct_c.py")
        self.assertIsInstance(report, dict)
