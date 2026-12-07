"""Differential coverage of structural-token reference scanners."""
import random
import unittest

from restructuredpython import parser


def previous(mask, initial):
    pairs = {"(": ")", "[": "]", "{": "}"}
    depth = initial
    for char in mask:
        if char in pairs:
            depth += 1
        elif char in pairs.values():
            depth = max(0, depth - 1)
    groups, stack = [], []
    for i, char in enumerate(mask):
        if char in pairs:
            stack.append((i, pairs[char]))
        elif stack and char == stack[-1][1]:
            opening, _ = stack.pop()
            if not stack:
                groups.append((opening, i))
    separators, level = [], 0
    for i, char in enumerate(mask):
        if char in pairs:
            level += 1
        elif char in pairs.values():
            level = max(0, level - 1)
        elif level == 0 and char in ",;:":
            if char == ":" and mask[i+1:i+2] == "=":
                continue
            separators.append(i)
    coalesces, level = [], 0
    for i, char in enumerate(mask):
        if char in pairs:
            level += 1
        elif char in pairs.values():
            level -= 1
        elif level == 0 and mask[i:i+2] == "??" and mask[i+2:i+3] != "=":
            coalesces.append(i)
    return depth, groups, separators, coalesces


class ReferenceScannerTests(unittest.TestCase):
    def test_structural_differential(self):
        rng = random.Random(17)
        alphabet = "abc😀é你好\ud800()[]{}?,;:= "
        fixtures = ["", "???", "??=", "([)]", "😀:=", "word" * 10000 + "(a,b)"]
        fixtures.extend("".join(rng.choices(alphabet, k=rng.randrange(250)))
                        for _ in range(1000))
        for mask in fixtures:
            initial = rng.randrange(5)
            expected = previous(mask, initial)
            actual = (parser._depth_after_python(mask, initial),
                      parser._group_bounds_python(mask),
                      parser._expression_separators_python(mask),
                      parser._coalesce_positions_python(mask))
            self.assertEqual(actual, expected, mask)

    def test_formatted_prefix_differential(self):
        rng = random.Random(22)
        parts = ["f'x'", 'rf"x"', "t'x'", 'RT"x"', "你好f'x'", "😀f'x'",
                 "#", " ", "_", "r", "F", "T", "0", "'"]
        for _ in range(1000):
            segment = "".join(rng.choices(parts, k=rng.randrange(40)))
            mask = "".join(c if rng.random() > .15 else " " for c in segment)
            for allow in (False, True):
                matches = list(parser._FSTRING_PREFIX.finditer(segment))
                if allow:
                    matches.extend(parser._TSTRING_PREFIX.finditer(segment))
                expected = next((m.start() for m in sorted(matches, key=lambda m: m.start())
                                 if mask[m.start():m.end()] == m.group()), None)
                self.assertEqual(parser._formatted_start_python(segment, mask, allow), expected)
