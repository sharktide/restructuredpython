import random
import unicodedata
import unittest

from restructuredpython.generated_names import numbered_marker, occupied_numbers
from restructuredpython.unroll import marker_name
from restructuredpython.native_compiler import native_marker


def reference(source, prefix):
    normalized = unicodedata.normalize("NFKC", source)
    i = 0
    while prefix + str(i) in normalized:
        i += 1
    return prefix + str(i)


class GeneratedNameTests(unittest.TestCase):
    def test_unicode_and_substring_collisions(self):
        rng = random.Random(43)
        for prefix, function in (("_repy_unroll_marker_", marker_name),
                                 ("_repy_native_marker_", native_marker)):
            fixtures = ["", prefix+"012", prefix+"10", prefix+"０",
                        prefix+"0 "+prefix+"123", prefix+"0 "+prefix+"9"*20000,
                        prefix+"0 "+prefix+"1 "+prefix+"2"]
            for _ in range(150):
                fixtures.append(" ".join(prefix+rng.choice(
                    [str(rng.randrange(400)), "0", "００", "１", "01", "123", "12x"])
                    for _ in range(200)))
            for source in fixtures:
                self.assertEqual(function(source), reference(source, prefix))
                self.assertNotIn(function(source), unicodedata.normalize("NFKC", source))

    def test_many_occupied_names(self):
        prefix = "_repy_unroll_marker_"
        source = " ".join(prefix+str(i) for i in range(5000))
        self.assertEqual(numbered_marker(source, prefix), prefix+"5000")
        self.assertEqual(occupied_numbers("m_0 m_123 m_045 m_42", "m_"),
                         {0,1,12,4})
        # Only the bounded candidates are needed. In this source 123 and
        # 42 exceed len(source), but their canonical prefixes still collide.

    def test_first_free_marker_prefix(self):
        prefix = "_repy_native_marker_"
        source = prefix+"0 "+prefix+"100 "+prefix+"2"
        self.assertEqual(numbered_marker(source,prefix),prefix+"3")
