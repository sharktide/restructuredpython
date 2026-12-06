import tempfile
import os
import sys
from unittest.mock import patch
import unittest
from pathlib import Path

from restructuredpython.profiling import record_profile, select_hotspots, write_profile, read_profile, main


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


    def test_profile_reservation_and_script_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "example.REPY"
            output = root / "profile.json"
            marker = root / "ran"
            source.write_text(
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('ran')\n"
                "def hot():\n    return 1\nhot()\nraise SystemExit(3)\n",
                encoding="utf-8",
            )
            output.write_text("reserved", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                main(["record", "--output", str(output), str(source)])
            self.assertFalse(marker.exists())
            output.unlink()
            with self.assertRaises(SystemExit) as error:
                main(["record", "--output", str(output), str(source)])
            self.assertEqual(error.exception.code, 3)
            self.assertTrue(marker.exists())
            report = read_profile(output)
            self.assertEqual(report["scope"], "calling_thread")
            self.assertTrue(any(r["function"] == "hot" for r in report["functions"]))
            if os.name != "nt":
                self.assertEqual(output.stat().st_mode & 0o077, 0)

    def test_failed_execution_cleans_claim_and_preserves_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "bad.repy"
            output = Path(directory) / "profile.json"
            source.write_text("raise ValueError('script failure')\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "script failure"):
                main(["record", "--output", str(output), str(source)])
            self.assertFalse(output.exists())

    def test_existing_profile_hook_is_not_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "script.repy"
            source.write_text("pass", encoding="utf-8")
            def hook(*args):
                pass
            sys.setprofile(hook)
            try:
                with self.assertRaisesRegex(RuntimeError, "another profiler"):
                    record_profile(source)
                self.assertIs(sys.getprofile(), hook)
            finally:
                sys.setprofile(None)

    def test_failed_publication_removes_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            with patch("restructuredpython.profiling.os.replace", side_effect=OSError("failed")):
                with self.assertRaises(OSError):
                    write_profile(path, {"schema_version": 1})
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(directory).iterdir()), [])
