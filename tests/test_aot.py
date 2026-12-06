import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from restructuredpython.aot import build_module

SOURCE = """
def count(values) {
    total = 0
    for value in values {
        total += len(value)
    }
    return total
}
"""


class AOTTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "demo.repy"
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_module(self, path):
        program = (
            "import demo, json; "
            "print(json.dumps([demo.count(['😀','你好']), demo.count([b'abc']), demo.__file__]))"
        )
        result = subprocess.run([sys.executable, "-c", program], cwd=path,
                                capture_output=True, text=True, encoding="utf-8",
                                env={**os.environ, "PYTHONUTF8": "1"}, check=True)
        import json
        return json.loads(result.stdout)

    def test_python_only_and_no_clobber(self):
        dest = self.root / "out"
        self.assertEqual(build_module(self.source, dest, python_only=True), [dest / "demo.py"])
        self.assertEqual(self.run_module(dest)[:2], [3, 3])
        with self.assertRaises(FileExistsError):
            build_module(self.source, dest, python_only=True)
        for name in ("../bad", "a/b", "class", "pkg.__init__", "a..b", "con", "pkg.NUL", "COM1"):
            with self.assertRaises(ValueError):
                build_module(self.source, self.root / "bad", module=name, python_only=True)

    def test_invalid_source_leaves_no_output(self):
        self.source.write_text("if True {", encoding="utf-8")
        with self.assertRaises(SyntaxError):
            build_module(self.source, self.root / "out", python_only=True)
        self.assertFalse((self.root / "out").exists())

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_native_and_fallback_import(self):
        dest = self.root / "native"
        paths = build_module(self.source, dest)
        self.assertEqual(len(paths), 2)
        native = self.run_module(dest)
        self.assertEqual(native[:2], [3, 3])
        self.assertNotEqual(Path(native[2]).suffix, ".py")
        paths[1].unlink()
        fallback = self.run_module(dest)
        self.assertEqual(fallback[:2], native[:2])
        self.assertEqual(Path(fallback[2]).suffix, ".py")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_typed_numeric_module(self):
        self.source.write_text(
            "import cython\n"
            "def sum_squares(n: cython.int) -> cython.longlong {\n"
            "    i: cython.int = 0\n"
            "    total: cython.longlong = 0\n"
            "    for i in range(n) {\n"
            "        total += i * i\n"
            "    }\n"
            "    return total\n"
            "}\n", encoding="utf-8")
        dest = self.root / "typed"
        artifacts = build_module(self.source, dest, typed=True)
        result = subprocess.run([sys.executable, "-c",
            "import demo; assert demo.sum_squares(1000) == sum(i*i for i in range(1000))"],
            cwd=dest, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(artifacts), 2)

    def test_dotted_artifact_tree(self):
        dest = self.root / "dotted"
        with self.assertRaisesRegex(ValueError, "overlay"):
            build_module(self.source, dest, module="pkg.demo", python_only=True)
        paths = build_module(self.source, dest, module="pkg.demo", python_only=True, overlay=True)
        self.assertEqual(paths, [dest / "pkg" / "demo.py"])
        self.assertFalse((dest / "pkg" / "__init__.py").exists())
