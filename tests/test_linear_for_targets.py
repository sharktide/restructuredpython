import random
import re
import unittest

from restructuredpython import parser


class LinearForTargetTests(unittest.TestCase):
    def test_separator_filter_matches_prefix_reference(self):
        rng = random.Random(249)
        fixtures = ["for x,y in iterable, other", "for x,y,z", "for inx, x in, y",
                    "for 变量,in,foo", "for éin, x, in y", "for a; b: c, in stuff"]
        for _ in range(1000):
            fixtures.append("for " + "".join(rng.choices(
                ["in", "x", "é", "😀", " ", ",", ":", ";", "_", "变量"], k=80)))
        for mask in fixtures:
            positions = [i for i, ch in enumerate(mask) if ch in ",:;"]
            expected = [i for i in positions if mask[i] != "," or re.search(r"\bin\b", mask[:i])]
            self.assertEqual(parser._filter_for_separators(mask, positions), expected, mask)

    def test_large_unpacking_target_and_pipeline(self):
        target = ",".join(f"x{i}" for i in range(2000))
        generated = parser.parse_repython(f"for {target} in values |> tuple {{\n    pass\n}}\n")
        self.assertIn(f"for {target} in tuple(values)", generated)
        compile(generated, "<large target>", "exec")

    def test_nested_only_pipeline_preserves_outer_whitespace(self):
        source = "result = [(1 |> str), (2 |> str)]  # comment\n"
        self.assertEqual(parser.parse_repython(source), "result = [(str(1)), (str(2))]  # comment\n")
