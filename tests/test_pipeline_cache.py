"""Build-local pipeline validation cache parity and lifetime."""
import unittest
from unittest.mock import patch

from restructuredpython import parser


class PipelineCacheTests(unittest.TestCase):
    def test_repeated_placeholder_validation_is_reused_only_within_parse(self):
        source = "def combine(x,y): return x+y\n" + "".join(
            f"v{i} = {i} |> combine(?, 2)\n" for i in range(300))
        with patch.object(parser, "_pipeline_parts", wraps=parser._pipeline_parts) as validate:
            generated = parser.parse_repython(source)
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(parser.parse_repython(source), generated)
            self.assertEqual(validate.call_count, 2)
        with patch.object(parser, "_new_pipeline_cache", return_value=None):
            self.assertEqual(parser.parse_repython(source), generated)
        ns = {}
        exec(generated, ns)
        self.assertEqual(ns["v299"], 301)

    def test_nested_unless_and_null_assignment_parity(self):
        source = """
def combine(x,y): return x+y
def identity(x): return x
a = None
a ??= 2 |> combine(?, 3)
unless 0 |> identity(?) {
    b = [(2 |> combine(?, 3)), (a |> combine(?, 3))]
}
"""
        result = parser.parse_repython(source)
        with patch.object(parser, "_new_pipeline_cache", return_value=None):
            self.assertEqual(parser.parse_repython(source), result)
        ns = {}
        exec(result, ns)
        self.assertEqual(ns["b"], [5, 8])

    def test_bounds_and_invalid_stages(self):
        cache = {}
        for i in range(300):
            stage = f"combine(?, {i})"
            self.assertEqual(parser._cached_pipeline_parts(stage, cache), parser._pipeline_parts(stage))
        self.assertEqual(len(cache), 256)
        long_stage = "combine(?, '" + "x"*2048 + "')"
        self.assertEqual(parser._cached_pipeline_parts(long_stage, cache), parser._pipeline_parts(long_stage))
        self.assertNotIn(long_stage, cache)
        for invalid in ("combine(?, ?)", "combine(?+1)", "combine(*?)"):
            with self.assertRaises(SyntaxError):
                parser._cached_pipeline_parts(invalid, cache)
            self.assertNotIn(invalid, cache)

    def test_plain_pipeline_stages_are_not_cached(self):
        cache = {}
        for stage in ("str", "str.upper", "factory()", "fn[0]"):
            self.assertEqual(parser._cached_pipeline_parts(stage, cache), parser._pipeline_parts(stage))
        self.assertEqual(cache, {})
