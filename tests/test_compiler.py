"""Regression tests for the compiler, launcher and installed package."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.api import libio

FIXTURES = Path(__file__).resolve().parent / ".repy"


class ParserTests(unittest.TestCase):
    def test_unicode_and_literal_preservation(self):
        source = '''
message = "😀 café 日本語 👩‍💻"
if message == "😀 café 日本語 👩‍💻" {
    result = f"{message} |> {{braces}} # include 'missing.cdata'"
    literal = "line\u2028separator"
}
'''
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertEqual(namespace["result"],
                         "😀 café 日本語 👩‍💻 |> {braces} # include 'missing.cdata'")
        self.assertEqual(namespace["literal"], "line\u2028separator")

    def test_python_is_unchanged(self):
        source = '''
case = {
    "x": "😀 |> foo",
}
match = {
    "include 'nothing'": 1
}
match case:
    case {"x": value}:
        pass
'''
        self.assertEqual(repy.parse(source), source)

    def test_mixed_braces_and_python_containers(self):
        code = '''
if True {
    case = {
        "a": 1,
    }
    if case == {"a": 1} {
        result = f"{case}"  # |> not_a_pipeline
    }
}
'''
        namespace = {}
        exec(repy.parse(code), namespace)
        self.assertEqual(namespace["result"], "{'a': 1}")

    def test_pipeline_preserves_indentation_and_comments(self):
        source = '''
def compute() {
    value = dict(x=3) |> str |> len  # pipeline
    return "😀" |> str
}
result = compute()
'''
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertEqual(namespace["result"], "😀")

    def test_comments_and_multiline_strings(self):
        source = """
if True {
    /* comment containing |> and }
       include 'not-real.cdata' */
    text = '''😀
    } |> literal
    include 'not-real.cdata'
    '''
}
"""
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertIn("} |> literal", namespace["text"])

    def test_diagnostics(self):
        for source in ("if True {\n    pass", "}", "/* unclosed", "x = 1 |>"):
            with self.subTest(source=source), self.assertRaises(SyntaxError):
                repy.parse(source)

    def test_existing_examples_compile(self):
        self.assertTrue(FIXTURES.is_dir())
        for path in sorted(FIXTURES.glob("*.repy")):
            with self.subTest(path=path.name), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                repy.compile_file(path, check=True)

    def test_optimizer_import_follows_future_import(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result = repy.parse(
                '"""doc"""\nfrom __future__ import annotations\n'
                '<OPTIMIZE cache=True>\ndef square(x) {\n    return x*x\n}\n'
            )
        namespace = {}
        exec(result, namespace)
        self.assertEqual(namespace["square"](4), 16)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_utf8_bom_crlf_and_unicode_paths(self):
        source = self.directory / "你好😀.repy"
        source.write_bytes('\ufeffif True {\r\n    print("😀 café")\r\n}\r\n'.encode("utf-8"))
        output = repy.compile_file(source)
        self.assertEqual(output.name, "你好😀.py")
        self.assertIn("😀 café", output.read_text(encoding="utf-8"))
        self.assertNotIn(b"\r", output.read_bytes())
        self.assertEqual(libio.read_file(source), 'if True {\n    print("😀 café")\n}\n')
        self.assertEqual(libio.read_binary_file(source), source.read_bytes())
        self.assertEqual(libio.write_file(output, "a\0😀"), 1)
        self.assertEqual(libio.read_file(output), "a\0😀")

    def test_missing_and_invalid_files_do_not_overwrite(self):
        source = self.directory / "main.repy"
        output = source.with_suffix(".py")
        output.write_text("existing", encoding="utf-8")
        source.write_text("if True {", encoding="utf-8")
        with self.assertRaises(SyntaxError):
            repy.compile_file(source)
        self.assertEqual(output.read_text(encoding="utf-8"), "existing")
        with self.assertRaises(ValueError):
            repy.compile_file(source, source)
        self.assertIsNone(libio.read_file(self.directory / "missing"))
        source.write_bytes(b"\xff")
        with self.assertRaises(UnicodeError):
            repy.compile_file(source)

    def test_nested_includes_and_duplicates(self):
        child = self.directory / "nested"
        child.mkdir()
        (child / "greeting.cdata").write_text('message = "你好😀"\n', encoding="utf-8")
        (child / "outer.cdata").write_text("include 'greeting.cdata'\n", encoding="utf-8")
        source = self.directory / "main.repy"
        source.write_text("include 'nested/outer.cdata'\ninclude 'nested/greeting.cdata'\nprint(message)\n",
                          encoding="utf-8")
        result = repy.compile_file(source).read_text(encoding="utf-8")
        self.assertEqual(result.count('message = "你好😀"'), 1)
        (child / "greeting.cdata").write_text("include 'outer.cdata'\n", encoding="utf-8")
        with self.assertRaisesRegex(SyntaxError, "Circular include"):
            repy.compile_file(source)
        source.write_text("include 'missing.cdata'\n", encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            repy.compile_file(source)

    def test_builtin_headers(self):
        result = repy.parse("include 'decorators.timer'\n")
        self.assertIn("def timer", result)
        exec(result, {})

    def test_project_modes_check_and_exclusions(self):
        config = self.directory / "repyconfig.toml"
        config.write_text('[config]\ncompile = "all"\nexclude = ["./skip/*"]\n'
                          '[modes.full]\nexclude = []\n', encoding="utf-8")
        (self.directory / "a.repy").write_text("x = 1", encoding="utf-8")
        (self.directory / "skip").mkdir()
        (self.directory / "skip" / "b.repy").write_text("x = 2", encoding="utf-8")
        old = Path.cwd()
        try:
            os.chdir(self.directory)
            self.assertEqual(repy.compile_project(config, check=True), [Path("a.py")])
            self.assertFalse(Path("a.py").exists())
            self.assertEqual(repy.compile_project(config, mode="full"),
                             [Path("a.py"), Path("skip/b.py")])
        finally:
            os.chdir(old)

    def test_launcher_unicode_input_arguments_and_isolation(self):
        source = self.directory / "emoji.repy"
        source.write_text(
            'import sys\nassert "previous" not in globals()\n'
            'previous = True\nprint(input("😀: "), sys.argv[1], __file__)\n',
            encoding="utf-8",
        )
        output = io.StringIO()
        argv, path = sys.argv, sys.path[:]
        for _ in range(2):
            with patch("sys.stdin", io.StringIO("你好👩‍💻\n")), contextlib.redirect_stdout(output):
                repy.run_file(source, ["café"])
        self.assertIn("你好👩‍💻 café", output.getvalue())
        self.assertIs(sys.argv, argv)
        self.assertEqual(sys.path, path)
        source.write_text("raise RuntimeError('failure')", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "failure"):
            repy.run_file(source)
        self.assertIs(sys.argv, argv)

    def test_module_cli_and_errors(self):
        env = dict(os.environ, PYTHONUTF8="1")
        version = subprocess.run([sys.executable, "-m", "restructuredpython", "--version"],
                                 capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn("reStructuredPython", version.stdout)
        source = self.directory / "emoji.repy"
        source.write_text('print(input("😀: "))\n', encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "restructuredpython", "--launch", str(source)],
                                input="你好👩‍💻\n", capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "😀: 你好👩‍💻")
        missing = subprocess.run([sys.executable, "-m", "restructuredpython", str(source) + ".repy"],
                                 capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertNotEqual(missing.returncode, 0)


if __name__ == "__main__":
    unittest.main()
