"""Differential tests between the C scanner and the reference implementation."""
import os
import random
import unittest
from unittest.mock import patch

from restructuredpython import parser


class BackendSelectionTests(unittest.TestCase):
    def test_backend_configuration(self):
        if os.environ.get("REPY_PURE_PYTHON") == "1":
            self.assertFalse(parser.NATIVE_AVAILABLE)
        if os.environ.get("REPY_REQUIRE_NATIVE") == "1":
            self.assertTrue(parser.NATIVE_AVAILABLE, "native accelerator is missing")


@unittest.skipUnless(parser.NATIVE_AVAILABLE, "native accelerator not installed")
class NativeParityTests(unittest.TestCase):
    def test_lexical_scanner(self):
        fixtures = [
            "", "plain text", "x = '😀' # 🐍", "变量 = '你好'",
            'f"Hello {name} 👋" |> str.upper', "a = '''abc", "a = 'x\\",
            "''", "'''", '"""', "a # text", "a = 'é'", "a = '\0'",
            "é # 😃", "π = 'a'", "a = '𐐷'", "\ud800 # text",
        ]
        rng = random.Random(42)
        alphabet = list("abc []{}()|>=#'\"\\\t") + ["😀", "é", "中", "\u2028", "\0"]
        fixtures.extend("".join(rng.choices(alphabet, k=rng.randrange(100)))
                        for _ in range(1000))
        for quote in (None, "'", '"', "'''", '"""'):
            for line in fixtures:
                with self.subTest(line=repr(line), quote=quote):
                    expected = parser._lex_line_python(line, quote)
                    actual = parser._native.lex_line(line, quote)
                    self.assertEqual(actual, expected)
                    self.assertEqual(hash(actual[0]), hash(expected[0]))

    def test_structural_scans(self):
        rng = random.Random(56)
        fixtures = [
            "变量 = input() |> str.strip |> str.upper", "x == y |> bool",
            "x = dict(a=1) |> str", "x = y |> f", "x |= y",
            "é=你好 |> fn", "a = (x |> y)", "", "}", "{", "x = a",
        ]
        alphabet = list("ab []{}()|>=!+-*/%&@^:~") + ["😀", "é", "中", "\0"]
        fixtures.extend("".join(rng.choices(alphabet, k=rng.randrange(100)))
                        for _ in range(1000))
        for mask in fixtures:
            with self.subTest(mask=repr(mask)):
                self.assertEqual(parser._native.pipeline_positions(mask),
                                 parser._pipeline_positions_python(mask))
                for depth in (0, 1, 3):
                    self.assertEqual(parser._native.depth_after(mask, depth),
                                     parser._depth_after_python(mask, depth))

    def test_formatted_prefix_scanner(self):
        rng = random.Random(826)
        fixtures = ["", "f'x'", "FR\"x\"", "rf'x'", "t'x'", "tr'x'", "Rt'x'",
                    "éfr'x'", "中f'x'", "😀f'x'", "_f'x'", "½f'x'",
                    "a = 'f\"not a string\"'", "# f'comment'", "f'x' + t'y'",
                    "rff'x'", "rrf'x'", "\ud800f'x'"]
        alphabet = list("fFrRtT_'\"# abc\\") + ["😀", "é", "中", "½", "\0"]
        fixtures.extend("".join(rng.choices(alphabet, k=rng.randrange(150)))
                        for _ in range(3000))
        for segment in fixtures:
            for quote in (None, "'", '"""'):
                mask, _, _ = parser._lex_line_python(segment, quote)
                for allow_template in (False, True):
                    expected = parser._formatted_start_python(segment, mask, allow_template)
                    self.assertEqual(parser._native.formatted_start(segment, mask, allow_template),
                                     expected, (repr(segment), quote, allow_template))
        with self.assertRaises(ValueError):
            parser._native.formatted_start("f'x'", "", True)
        with self.assertRaises(TypeError):
            parser._native.formatted_start(42, "", True)

    def test_native_expression_scans(self):
        rng = random.Random(625)
        fixtures = ["", "x??=y", "x ??? y", "x := 1", "x, y in data |> f",
                    "(a, [b, c]), {x:y}", "([)]", "]??x", "😀(变量),é",
                    "(" * 4096 + ")" * 4096, "\ud800??x", "\0:=x"]
        alphabet = list("abc[]{}()|>=?:;,") + ["😀", "é", "中", "\0"]
        fixtures.extend("".join(rng.choices(alphabet, k=rng.randrange(500)))
                        for _ in range(2000))
        for native, reference in (
            (parser._native.group_bounds, parser._group_bounds_python),
            (parser._native.expression_separators, parser._expression_separators_python),
            (parser._native.coalesce_positions, parser._coalesce_positions_python),
        ):
            for value in fixtures:
                self.assertEqual(native(value), reference(value), (native, repr(value)))
            with self.assertRaises(TypeError):
                native(42)

    def test_simple_formatted_literal_end(self):
        native = parser._native.simple_literal_end
        rng = random.Random(47)
        for prefix in ("f", "F", "fr", "RF", "t", "Tr", "rT"):
            for quote in ("'", '"'):
                for _ in range(100):
                    content = "".join(rng.choices(
                        ["plain ", "{name}", "{_x2}", "123", "!", ":", ""], k=12))
                    literal = prefix + quote + content + quote
                    line = "value = " + literal + " |> str"
                    end = native(line, 8, True)
                    self.assertEqual(end, 8 + len(literal))
                    if parser._FSTRING_START is not None and (
                            prefix.lower().find("t") < 0 or parser._TSTRING_START is not None):
                        self.assertEqual(parser._literal_end([line], 0, 8), (0, end))
        for value in ("f'{x+1}'", "f'{x!r}'", "f'{x:03}'", "f'{x=}'",
                      "f'{{x}}'", "f'{}'", "f'{x'", "f'}'", "f'\\n'", "f'😀'",
                      "f'''abc'''", "f'abc", "f'\x00'", "f'{é}'", "f'{ x }'"):
            self.assertIsNone(native(value, 0, True), value)
        self.assertIsNone(native("t'{name}'", 0, False))
        with self.assertRaises(ValueError):
            native("f'x'", -1, False)

    def test_formatted_fast_path_matches_stateful_tokenizer(self):
        source = 'if True {\n    x = 3\n    a = f"hello {x}" |> str.upper\n    b = f"{x+1:03}" |> str\n    c = f"{{hello}}" |> str\n}\n'
        expected = parser.parse_repython(source)
        with patch.object(parser, "_simple_literal_end", None):
            self.assertEqual(parser.parse_repython(source), expected)
        compile(expected, "<formatted parity>", "exec")

    def test_batch_stops_at_stateful_lines(self):
        from unittest.mock import patch
        fixtures = [
            "if True {\n    x = '你好' |> str\n    y = 4\n}\n" * 200,
            "x = '''literal\n/* not a comment */\n} |> f\n'''\n/* comment\nhello */\nx |> f\n",
            "x = f'{value}'\n" + "y = '😀'\n" * 140,
            "x = 'a\\\ncontinued'\n# comment\n",
            "x = 1\n\u2003/* comment */\nx |> f\n",
        ]
        rng = random.Random(918)
        for _ in range(50):
            fixtures.append("\n".join(rng.choices(
                ["x = 3", "x = '😀'", "# comment", "x |> str", "变量 = 3", ""], k=300)))
        for code in fixtures:
            actual = list(parser._source_lines(code))
            with patch.object(parser, "_lex_batch", None):
                expected = list(parser._source_lines(code))
            self.assertEqual(actual, expected)
        native = parser._native
        self.assertEqual(len(native.lex_batch(["x"] * 200, 0, True, True)), 128)
        self.assertEqual(native.lex_batch(["x", "f'{x+1}'", "y"], 0, True, True),
                         [("x", "x", 1, False)])
        self.assertEqual(native.lex_batch(["x", "'''a", "y"], 0, True, True),
                         [("x", "x", 1, False)])
        with self.assertRaises(ValueError):
            native.lex_batch([], -1, False, False)

    def test_batch_owns_line_references_during_gc_callbacks(self):
        import gc

        # Create independent input objects, including non-ASCII and
        # embedded-NUL masks. A collection may clear the caller's list
        # while native output tuples are being allocated.
        source = [("value_" + str(i) + " = '😀\0' # comment") for i in range(128)]
        expected = list(source)
        changed = []

        def callback(phase, info):
            if phase == "start" and not changed:
                changed.append(True)
                source.clear()

        old_threshold = gc.get_threshold()
        enabled = gc.isenabled()
        try:
            gc.collect()
            gc.callbacks.append(callback)
            gc.set_threshold(1, 1, 1)
            gc.enable()
            result = parser._native.lex_batch(source, 0, True, True)
        finally:
            gc.callbacks.remove(callback)
            gc.set_threshold(*old_threshold)
            if not enabled:
                gc.disable()
        # If GC ran before the snapshot, an empty or shorter batch is
        # allowed. Every returned line must still be valid and owned.
        for line, mask, comment, continued in result:
            self.assertIn(line, expected)
            reference, state, offset = parser._lex_line_python(line)
            self.assertEqual((mask, comment, continued), (reference, offset, False))
            self.assertIsNone(state)

    def test_batch_mixed_unicode_masks_and_comments(self):
        values = ["a = 1", "b = 'latin é'", "变量 = '你好'",
                  "emoji = '👋'", "null = '\0'", "a # comment",
                  "\u2003x = 3", "x = '\\\\'", ""] * 20
        for start in (0, 1, 127, len(values)):
            result = parser._native.lex_batch(values, start, True, True)
            expected = []
            for line in values[start:start+128]:
                mask, quote, offset = parser._lex_line_python(line)
                self.assertIsNone(quote)
                expected.append((line, mask, offset, False))
            self.assertEqual(result, expected)

    def test_batch_simple_formatted_literals(self):
        native = parser._native
        line = "f'x' + RF\"{name}\" + t'hello'"
        self.assertEqual(native.lex_batch([line], 0, True, True),
                         [(line, " "*4 + " + " + " "*10 + " + " + " "*8, len(line), False)])
        self.assertEqual(native.lex_batch(["f'x'", "f'{x+1}'", "y"], 0, True, True),
                         [("f'x'", "    ", 4, False)])
        self.assertEqual(native.lex_batch(["f'x'", "t'{x}'"], 0, True, False),
                         [("f'x'", "    ", 4, False), ("t'{x}'", "t     ", 6, False)])
        if parser._FSTRING_START is None:
            return
        rng = random.Random(584)
        fixtures = ["f'abc' + f'{name}' # comment", "变量 = rf'{name}' + '😀'",
                    "x = f'abc' + f'{x+1}'", "x = f'{{text}}' + f'plain'",
                    "x = f'abc' + f'''multiline\nhello'''\n"]
        if parser._TSTRING_START is not None:
            fixtures += ["x = t'{name}' + tr'plain'", "x = t'{name!r}'"]
        for _ in range(200):
            stages = [rng.choice(("f'plain'", "rf'{name}'", 'F"hello {x}"',
                                  "'😀'", "f'{x+1}'", "f'{{x}}'")) for _ in range(12)]
            fixtures.append("value = " + " + ".join(stages) + " # comment")
        for source in fixtures:
            actual = list(parser._source_lines(source))
            with patch.multiple(parser, _lex_batch=None, _simple_literal_end=None):
                self.assertEqual(actual, list(parser._source_lines(source)), source)

    def test_complete_transpilation(self):
        code = '''if True {
    name = "你好 👋" |> str.strip
    x = {"emoji": name}
    result = f"{x}" |> str.upper
    # |> not a pipeline
}
'''
        actual = parser.parse_repython(code)
        with patch.multiple(parser, _lex_line=parser._lex_line_python,
                            _depth_after=parser._depth_after_python,
                            _pipeline_positions=parser._pipeline_positions_python,
                            _group_bounds=parser._group_bounds_python,
                            _expression_separators=parser._expression_separators_python,
                            _coalesce_positions=parser._coalesce_positions_python,
                            _formatted_start=parser._formatted_start_python,
                            _lex_batch=None, _simple_literal_end=None):
            expected = parser.parse_repython(code)
        self.assertEqual(actual, expected)
        compile(actual, "<native-parity>", "exec")

    def test_reject_invalid_input(self):
        for args in ((42,), ("text", 42), ("text", "ab")):
            with self.assertRaises((TypeError, ValueError)):
                parser._native.lex_line(*args)
        with self.assertRaises(TypeError):
            parser._native.pipeline_positions(42)


if __name__ == "__main__":
    unittest.main()
