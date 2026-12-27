import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import compare_batch_reports
import run_batch


def entry(name, outcome="PASS", *failed):
    return {"name": name, "outcome": outcome, "failed_criteria": list(failed)}


OLD = run_batch.aggregate([
    entry("kept"),
    entry("regressed"),
    entry("shifted", "FAIL", "detection_rate"),
    entry("removed", "ERROR"),
])
NEW = run_batch.aggregate([
    entry("added", "FAIL", "p95_error_mm"),
    entry("kept"),
    entry("regressed", "FAIL", "median_error_mm"),
    entry("shifted", "FAIL", "p95_error_mm"),
])


def run_cli(*contents):
    """Run the tool on two files; None leaves that file missing."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / name for name in ("old.json", "new.json")]
        for path, content in zip(paths, contents):
            if content is not None:
                path.write_bytes(content if isinstance(content, bytes)
                                 else json.dumps(content).encode())
        return subprocess.run(
            [sys.executable, "-B", compare_batch_reports.__file__, *map(str, paths)],
            capture_output=True, text=True)


class CompareTest(unittest.TestCase):
    def test_reports_changes_added_and_removed_sets(self):
        result = run_cli(OLD, NEW)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, """\
Set changes:
  added: added, FAIL (p95_error_mm)
  regressed: PASS -> FAIL (median_error_mm)
  removed: removed, was ERROR
  shifted: FAIL (detection_rate) -> FAIL (p95_error_mm)
Failure counts (old -> new):
  detection_rate: 1 -> 0 (-1)
  median_error_mm: 0 -> 1 (+1)
  p95_error_mm: 0 -> 2 (+2)
  error: 1 -> 0 (-1)
Summary: 2 changed, 1 added, 1 removed, 1 unchanged; PASS 2 -> 1, FAIL 1 -> 3, ERROR 1 -> 0
""")

    def test_identical_reports(self):
        output = compare_batch_reports.compare(OLD, OLD)
        self.assertIn("Set changes:\n  none\n", output)
        self.assertIn("0 changed, 0 added, 0 removed, 4 unchanged", output)

    def test_invalid_input_exits_2(self):
        invalid = {
            "missing file": None,
            "not JSON": b"{",
            "not UTF-8": b"\xff",
            "deeply nested": b"[" * 100000,
            "single-run report": {"clean": {}, "degraded": {}},
            "entry not an object": dict(OLD, entries=["kept"]),
            "unknown outcome": dict(OLD, entries=[entry("a", "MAYBE")]),
            "unknown criterion": dict(OLD, entries=[entry("a", "FAIL", "speed")]),
            "missing name": dict(OLD, entries=[{"outcome": "PASS", "failed_criteria": []}]),
            "duplicate names": dict(OLD, entries=[entry("a"), entry("a")]),
        }
        for label, content in invalid.items():
            for position, contents in (("old", (content, NEW)), ("new", (OLD, content))):
                with self.subTest(label, position=position):
                    result = run_cli(*contents)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(f"{position}.json", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
