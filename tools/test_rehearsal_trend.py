import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import rehearsal_trend
import run_rehearsal


def report(**outcomes):
    return run_rehearsal.aggregate(
        [run_rehearsal.suite_result(name, outcome) for name, outcome in outcomes.items()])


def run_cli(files):
    """Run the tool on a directory holding these files (bytes or a report)."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, content in files.items():
            (Path(tmp) / name).write_bytes(
                content if isinstance(content, bytes) else json.dumps(content).encode())
        return subprocess.run(
            [sys.executable, "-B", rehearsal_trend.__file__, tmp],
            capture_output=True, text=True)


class TrendTest(unittest.TestCase):
    def test_counts_and_trend_in_natural_name_order(self):
        result = run_cli({
            "run_10.json": report(bus="PASS", vision="SKIP"),
            "run_2.json": report(bus="FAIL"),
            "run_9.json": report(bus="ERROR", vision="PASS"),
            "notes.txt": b"ignored",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, """\
Reports: 3 valid, 0 invalid (skipped)
Run order:
  1. run_2.json: FAIL
  2. run_9.json: ERROR
  3. run_10.json: PASS
Suites (trend follows run order, - = not in report):
  bus: 1 PASS, 1 FAIL, 1 ERROR, 0 SKIP; passed 1 of 3
    trend: FAIL ERROR PASS
  vision: 1 PASS, 0 FAIL, 0 ERROR, 1 SKIP; passed 1 of 2
    trend: - PASS SKIP
""")

    def test_invalid_files_are_reported_and_skipped(self):
        result = run_cli({
            "a.json": b"{",
            "b.json": report(bus="PASS"),
            "c.json": {"totals": {}, "entries": []},
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Reports: 1 valid, 2 invalid (skipped)\n", result.stdout)
        self.assertIn("a.json", result.stdout)
        self.assertIn("c.json: not a rehearsal report", result.stdout)
        self.assertIn("bus: 1 PASS, 0 FAIL, 0 ERROR, 0 SKIP; passed 1 of 1", result.stdout)

    def test_no_valid_report_exits_2(self):
        for files, count in (({}, 0), ({"a.json": b"\xff"}, 1)):
            with self.subTest(count=count):
                result = run_cli(files)
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"0 valid, {count} invalid", result.stdout)
                self.assertNotIn("Traceback", result.stderr)

    def test_non_regular_entry_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "dir.json").mkdir()
            reports, errors = rehearsal_trend.load_directory(Path(tmp))
        self.assertEqual(reports, [])
        self.assertIn("not a regular file", errors[0])

    def test_missing_directory_exits_2(self):
        result = subprocess.run(
            [sys.executable, "-B", rehearsal_trend.__file__, "/nonexistent/reports"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Trend error:", result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
