"""Differential tests for sparse expression lowering."""
import random
import unittest
from unittest.mock import patch

from restructuredpython import parser


def all_segments(mask, separators):
    start = 0
    for stop in [*separators, len(mask)]:
        yield start, stop
        start = stop + 1


class SparseExpressionTests(unittest.TestCase):
    def test_segment_discovery_matches_reference(self):
        rng = random.Random(38)
        fixtures = ["", "a|>f", "a??b, c??=d", "???,,|>", ",a |> f,"]
        fixtures.extend("".join(rng.choices(
            ["a", "变量", "😀", ",", ":", ";", " ", "|>", "??", "??=", "(", ")", "[", "]"],
            k=rng.randrange(200))) for _ in range(1000))
        for mask in fixtures:
            separators = parser._expression_separators_python(mask)
            expected = [(a,b) for a,b in all_segments(mask, separators)
                        if "|>" in mask[a:b] or "??" in mask[a:b]]
            self.assertEqual(list(parser._affected_segments(mask, separators)), expected, mask)

    def test_large_sparse_list_keeps_untouched_text(self):
        values = [str(i) for i in range(5000)]
        values[101] = "101 |> str"
        values[4998] = "4998 |> str"
        source = "values = [" + ", ".join(values) + "] # comment\n"
        generated = parser.parse_repython(source)
        with patch.object(parser, "_affected_segments", all_segments):
            self.assertEqual(parser.parse_repython(source), generated)
        values[101] = "str(101)"
        values[4998] = "str(4998)"
        self.assertEqual(generated, "values = [" + ", ".join(values) + "] # comment\n")
        ns = {}
        exec(generated, ns)
        self.assertEqual(ns["values"][101], "101")
        self.assertEqual(ns["values"][4998], "4998")

    def test_mixed_segments_and_diagnostic_order(self):
        fixture = ", ".join(["0"]*20 + ["a ?? 1", "2 |> str", "b ?? 3"] + ["4"]*20)
        generated = parser._lower_group(fixture, fixture, coalesce=True)
        with patch.object(parser, "_affected_segments", all_segments):
            self.assertEqual(parser._lower_group(fixture, fixture, coalesce=True), generated)
        invalid = ", ".join(["0"]*20 + ["x |> f(?, ?)", "a ??"] + ["4"]*20)
        messages = []
        for reference in (False, True):
            if reference:
                with patch.object(parser, "_affected_segments", all_segments):
                    with self.assertRaises(SyntaxError) as error:
                        parser._lower_group(invalid, invalid)
            else:
                with self.assertRaises(SyntaxError) as error:
                    parser._lower_group(invalid, invalid)
            messages.append(str(error.exception))
        self.assertEqual(messages[0], messages[1])
