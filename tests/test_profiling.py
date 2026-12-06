import tempfile
import unittest
from pathlib import Path

from restructuredpython.profiling import record_profile, select_hotspots, write_profile, read_profile


class ProfilingTests(unittest.TestCase):
    def test_local_profile_and_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "example.repy"
            source.write_text(
                "def hot() {\n    total = 0\n    for i in range(100) {\n        total += i\n    }\n    return total\n}\n"
                "for i in range(5) {\n    hot()\n}\n", encoding="utf-8")
            report = record_profile(source)
            rows = select_hotspots(report, min_calls=5)
            self.assertTrue(any(row["function"] == "hot" and row["calls"] == 5 for row in rows))
            self.assertTrue(all(row["file"] == "example.repy" for row in rows))
            path = root / "profile.json"
            write_profile(path, report)
            self.assertEqual(read_profile(path), report)
            self.assertNotIn(directory, path.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                write_profile(path, report)

    def test_report_validation(self):
        for bad in ({}, {"schema_version": 1, "functions": [{}]},
                    {"schema_version": 1, "functions": [
                        {"file": "../outside.py", "function": "f", "line": 1, "calls": 3, "self_seconds": 1.0}]}):
            with self.assertRaises(ValueError):
                select_hotspots(bad)

    def test_deterministic_sorting(self):
        rows = [{"file": "b.py", "function": "f", "line": 1, "calls": 3, "self_seconds": 1.0},
                {"file": "a.py", "function": "g", "line": 2, "calls": 3, "self_seconds": 1.0}]
        self.assertEqual(select_hotspots({"schema_version": 1, "functions": rows}, limit=1)[0]["file"], "a.py")
