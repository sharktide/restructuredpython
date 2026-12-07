import unittest
from unittest.mock import patch
import warnings

from restructuredpython import parser


class FrontEndFastPathTests(unittest.TestCase):
    def test_no_marker_preparation_without_directive(self):
        source = "if True {\n    text = '你好 👋' |> str.upper\n}\n"
        with patch.object(parser, "marker_name", side_effect=AssertionError("unroll marker allocated")), \
             patch.object(parser, "native_marker", side_effect=AssertionError("native marker allocated")):
            self.assertEqual(parser.parse_repython(source), "if True :\n    text = str.upper('你好 👋')\n\n")

    def test_markers_allocated_only_for_corresponding_directive(self):
        native = "<OPTIMIZE native=True>\ndef f(values):\n    total = 0\n    for x in values:\n        total += x\n    return total\n"
        with warnings.catch_warnings(), \
             patch.object(parser, "marker_name", side_effect=AssertionError("unroll marker allocated")), \
             patch.object(parser, "native_marker", wraps=parser.native_marker) as marker:
            warnings.simplefilter("ignore")
            result = parser.parse_repython(native)
            self.assertEqual(marker.call_count, 1)
            compile(result, "<native>", "exec")
        unroll = "<OPTIMIZE unroll=2>\nfor x in range(4):\n    print(x)\n"
        with warnings.catch_warnings(), \
             patch.object(parser, "native_marker", side_effect=AssertionError("native marker allocated")), \
             patch.object(parser, "marker_name", wraps=parser.marker_name) as marker:
            warnings.simplefilter("ignore")
            result = parser.parse_repython(unroll)
            self.assertEqual(marker.call_count, 1)
            compile(result, "<unroll>", "exec")

    def test_plain_line_shortcut_preserves_lexical_state(self):
        code = 'if True {\n    x = 1\n    s = """text\nraw } |> x\n    """\n    y = x |> str # text\n}\n'
        lines = list(parser._source_lines(code))
        self.assertEqual(lines[1], ("    x = 1", "    x = 1", 9, False))
        self.assertTrue(lines[3][3])
        self.assertEqual(lines[3][1], " " * len(lines[3][0]))
        result = parser.parse_repython(code)
        ns = {}
        exec(result, ns)
        self.assertIn("raw } |> x", ns["s"])
        self.assertEqual(ns["y"], "1")

    def test_special_diagnostics_remain_enabled(self):
        for token, diagnostic in (("} else", "REPY-0001"), ("} except", "REPY-0002"),
                                  ("} def", "REPY-0003"), ("} class", "REPY-0004"),
                                  ("} case", "REPY-0005")):
            with self.subTest(token=token), self.assertRaisesRegex(SyntaxError, diagnostic):
                parser.parse_repython("if True {\n    pass\n" + token + "\n")
        with self.assertRaisesRegex(SyntaxError, "Unexpected closing brace"):
            parser.parse_repython("}\n")

    def test_source_map_line_count_preserved(self):
        for source in ("x=1", "x=1\n", "if True {\n    x=1\n}\n"):
            origins = []
            result = parser.parse_repython(source, _line_origins=origins)
            self.assertEqual(origins, list(range(1, result.count("\n") + 2)))
