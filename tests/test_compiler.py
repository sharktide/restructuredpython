"""Regression tests for the compiler, launcher and installed package."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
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

    def test_header_and_nested_pipelines(self):
        source = '''
def identity(x) {
    return x
}
if "😀" |> bool {
    result = identity("hello" |> str.upper)
    values = ["1" |> int, "2" |> int]
    mapping = {"number": "3" |> int}
    keyword = dict(x="4" |> int)
    total = sum([1, 2] |> list)
    nested = identity(identity("5" |> int) |> str)
}
for number in "ab" |> list {
    result += number
}
'''
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertEqual(namespace["result"], "HELLOab")
        self.assertEqual(namespace["values"], [1, 2])
        self.assertEqual(namespace["mapping"], {"number": 3})
        self.assertEqual(namespace["keyword"], {"x": 4})
        self.assertEqual(namespace["total"], 3)
        self.assertEqual(namespace["nested"], "5")

    @unittest.skipUnless(sys.version_info >= (3, 12), "PEP 701 requires Python 3.12")
    def test_nested_same_quote_formatted_strings(self):
        source = (
            'if True {\n'
            '    result = f"{ "literal |> operator" }" |> str.upper\n'
            '    nested = f"{ f"{ "😀 |> literal" }" }"\n'
            '    multi = f"""{\n'
            '        "include \'missing.cdata\' |> literal"\n'
            '    }"""\n'
            '}\n'
        )
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertEqual(namespace["result"], "LITERAL |> OPERATOR")
        self.assertEqual(namespace["nested"], "😀 |> literal")
        self.assertEqual(namespace["multi"], "include 'missing.cdata' |> literal")

    def test_python_set_in_mixed_source(self):
        source = '''
if True {
    if 1 in {
        1, 2,
    }:
        value = "ok"
}
'''
        namespace = {}
        exec(repy.parse(source), namespace)
        self.assertEqual(namespace["value"], "ok")

    def test_unsafe_unroll_rejected_without_expansion(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with self.assertRaisesRegex(SyntaxError, "unrolling"):
                repy.parse("<OPTIMIZE unroll=1000000000>\nfor x in range(3) {\n    pass\n}\n")

    def test_bounded_unroll_preserves_loop_semantics(self):
        code = '''
def collect() {
    result = []
    <OPTIMIZE unroll=4>
    for i in range(9, -2, -2) {
        if i == 7 {
            continue
        }
        result.append((i, "i 😀"))
        if i == 1 {
            break
        }
    }
    else {
        result.append("exhausted")
    }
    <OPTIMIZE unroll=3>
    while len(result) < 7 {
        result.append(len(result))
    }
    else {
        result.append("done")
    }
    return result, i
}
'''
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            namespace = {}
            exec(repy.parse(code), namespace)
        self.assertEqual(namespace["collect"](),
                         ([(9, "i 😀"), (5, "i 😀"), (3, "i 😀"), (1, "i 😀"),
                           4, 5, 6, "done"], 1))

    def test_unroll_exact_iteration_count_and_iterator_order(self):
        code = '''
events = []
def values():
    for item in range(5):
        events.append(("yield", item))
        yield item
<OPTIMIZE unroll=3>
for item in values() {
    events.append(("body", item))
}
else {
    events.append("done")
}
<OPTIMIZE unroll=4>
for never in [] {
    raise AssertionError("empty loop executed")
}
'''
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(code), namespace)
        self.assertEqual(namespace["events"],
                         [entry for i in range(5) for entry in [("yield", i), ("body", i)]] + ["done"])
        self.assertNotIn("never", namespace)

    def test_unroll_limit_override_and_budget(self):
        source = "<OPTIMIZE unroll=256>\nfor i in range(3) {\n    pass\n}\n"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with self.assertRaisesRegex(SyntaxError, "max-unroll"):
                repy.parse(source, max_unroll=128)
            compile(repy.parse(source, max_unroll=256), "<unroll>", "exec")
            with self.assertRaises(ValueError):
                repy.parse(source, max_unroll=4097)
            nested = ("<OPTIMIZE unroll=256>\nfor i in range(2) {\n"
                      "    <OPTIMIZE unroll=256>\n    for j in range(2) {\n"
                      "        pass\n    }\n}\n")
            with self.assertRaisesRegex(SyntaxError, "budget"):
                repy.parse(nested, max_unroll=256)

    def test_nested_unroll_within_budget(self):
        code = ("result = []\n<OPTIMIZE unroll=3>\nfor i in range(4) {\n"
                "    <OPTIMIZE unroll=4>\n    for j in range(5) {\n"
                "        result.append((i, j))\n    }\n}\n")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            namespace = {}
            exec(repy.parse(code), namespace)
        self.assertEqual(namespace["result"], [(i, j) for i in range(4) for j in range(5)])

    def test_unroll_profile_gc_and_parallel_rejection(self):
        source = "<OPTIMIZE unroll=3, gct=True, profile=True>\nfor i in range(2) {\n    pass\n}\n"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                exec(repy.parse(source), {})
            self.assertIn("[PROFILE]", out.getvalue())
            with self.assertRaisesRegex(SyntaxError, "parallel"):
                repy.parse(source.replace("gct=True", "parallel=True"))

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

    def test_include_root_and_header_types(self):
        root = self.directory / "project"
        root.mkdir()
        source = root / "main.repy"
        outside = self.directory / "outside.cdata"
        outside.write_text("secret = 'outside'", encoding="utf-8")
        for name in ("../outside.cdata", outside.as_posix()):
            with self.subTest(name=name):
                source.write_text(f"include '{name}'\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "escapes"):
                    repy.compile_file(source)
                self.assertFalse(source.with_suffix(".py").exists())
        (root / "secret.txt").write_text("secret", encoding="utf-8")
        source.write_text("include 'secret.txt'\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported header"):
            repy.compile_file(source)
        link = root / "linked.cdata"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            return  # Windows runners may not permit creating symlinks.
        source.write_text("include 'linked.cdata'\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "escapes"):
            repy.compile_file(source)

    def test_output_cannot_destroy_other_source_or_follow_symlink(self):
        first = self.directory / "a.repy"
        second = self.directory / "b.repy"
        first.write_text("x = 1", encoding="utf-8")
        second.write_text("x = 2", encoding="utf-8")
        with self.assertRaises(ValueError):
            repy.compile_file(first, output=second)
        self.assertEqual(second.read_text(encoding="utf-8"), "x = 2")
        link = self.directory / "link.py"
        try:
            link.symlink_to(second)
        except (OSError, NotImplementedError):
            return
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            repy.compile_file(first, output=link)
        self.assertEqual(second.read_text(encoding="utf-8"), "x = 2")

    def test_project_collision_and_rollback(self):
        config = self.directory / "repyconfig.toml"
        config.write_text('[config]\ncompile = "all"\n', encoding="utf-8")
        old = Path.cwd()
        try:
            os.chdir(self.directory)
            Path("a.repy").write_text("x = 1", encoding="utf-8")
            Path("b.repy").write_text("x = 2", encoding="utf-8")
            Path("a.py").write_text("original a", encoding="utf-8")
            Path("b.py").write_text("original b", encoding="utf-8")
            replace = os.replace
            failed = False

            def fail_second_once(source, target):
                nonlocal failed
                if Path(target).name == "b.py" and not failed:
                    failed = True
                    raise OSError("simulated replacement failure")
                return replace(source, target)

            with patch("restructuredpython.restructuredpython.os.replace", side_effect=fail_second_once):
                with self.assertRaisesRegex(OSError, "simulated"):
                    repy.compile_project(config)
            self.assertEqual(Path("a.py").read_text(encoding="utf-8"), "original a")
            self.assertEqual(Path("b.py").read_text(encoding="utf-8"), "original b")
            self.assertEqual(list(Path(".").glob(".repy-*.tmp")), [])
            if not Path("a.REPY").exists():
                Path("a.REPY").write_text("x = 3", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "collision"):
                    repy.compile_project(config, check=True)
        finally:
            os.chdir(old)

    def test_project_can_share_headers_within_root(self):
        config = self.directory / "repyconfig.toml"
        config.write_text('[config]\ncompile = "all"\n', encoding="utf-8")
        (self.directory / "shared.cdata").write_text("value = 7\n", encoding="utf-8")
        folder = self.directory / "sub"
        folder.mkdir()
        (folder / "app.repy").write_text("include '../shared.cdata'\nresult = value\n", encoding="utf-8")
        old = Path.cwd()
        try:
            os.chdir(self.directory)
            self.assertEqual(repy.compile_project(config), [Path("sub/app.py")])
            self.assertIn("value = 7", Path("sub/app.py").read_text(encoding="utf-8"))
        finally:
            os.chdir(old)

    def test_config_directory_is_project_root_and_limit_applies(self):
        root = self.directory / "project"
        root.mkdir()
        config = root / "repyconfig.toml"
        config.write_text('[config]\ncompile = "all"\nmax_unroll = 256\n', encoding="utf-8")
        (root / "shared.cdata").write_text("value = 7\n", encoding="utf-8")
        sub = root / "sub"
        sub.mkdir()
        source = sub / "app.repy"
        source.write_text("include '../shared.cdata'\n<OPTIMIZE unroll=256>\n"
                          "for i in range(2) {\n    result = value + i\n}\n", encoding="utf-8")
        old = Path.cwd()
        try:
            os.chdir(self.directory)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.assertEqual(repy.compile_project(config, check=True), [Path("project/sub/app.py")])
                self.assertTrue(repy.compile_file(source, check=True).name == "app.py")
                with self.assertRaises(SyntaxError):
                    repy.compile_project(config, check=True, max_unroll=64)
            self.assertEqual(repy.main([str(config), "--check", "--max-unroll", "64"]), 1)
        finally:
            os.chdir(old)

    def test_launcher_restores_path_and_preserves_runtime_errors(self):
        source = self.directory / "main.repy"
        source.write_text("import sys\nsys.path = None\nraise OSError('script error')\n", encoding="utf-8")
        original = sys.path
        with self.assertRaisesRegex(OSError, "script error"):
            repy.launch([str(source)])
        self.assertIs(sys.path, original)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(repy.launch([str(source.with_suffix(".py"))]), 1)
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_concurrent_launches_are_serialized(self):
        source = self.directory / "main.repy"
        source.write_text("import sys, time\nvalue = sys.argv[1]\ntime.sleep(0.02)\n"
                          "assert sys.argv[1] == value\n", encoding="utf-8")
        original = sys.argv
        path = sys.path
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda value: repy.run_file(source, [str(value)]), range(8)))
        self.assertIs(sys.argv, original)
        self.assertIs(sys.path, path)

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
