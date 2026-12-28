import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import compare_rehearsal_reports
import run_rehearsal


def suite(name, outcome="PASS"):
    return run_rehearsal.suite_result(name, outcome)


OLD = run_rehearsal.aggregate([
    suite("kept"),
    suite("regressed"),
    suite("improved", "ERROR"),
    suite("removed", "SKIP"),
])
NEW = run_rehearsal.aggregate([
    suite("added", "SKIP"),
    suite("kept"),
    suite("regressed", "FAIL"),
    suite("improved"),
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
            [sys.executable, "-B", compare_rehearsal_reports.__file__, *map(str, paths)],
            capture_output=True, text=True)


class CompareTest(unittest.TestCase):
    def test_reports_outcome_changes_and_totals(self):
        result = run_cli(OLD, NEW)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, """\
Suite changes:
  added: added, SKIP
  improved: ERROR -> PASS
  regressed: PASS -> FAIL
  removed: removed, was SKIP
Totals (old -> new):
  suites: 4 -> 4 (+0)
  pass: 2 -> 2 (+0)
  fail: 0 -> 1 (+1)
  error: 1 -> 0 (-1)
  skip: 1 -> 1 (+0)
Summary: 2 changed, 1 added, 1 removed, 1 unchanged; verdict ERROR -> FAIL
""")

    def test_identical_reports(self):
        output = compare_rehearsal_reports.compare(OLD, OLD)
        self.assertIn("Suite changes:\n  none\n", output)
        self.assertIn("0 changed, 0 added, 0 removed, 4 unchanged", output)

    def test_invalid_input_exits_2(self):
        invalid = {
            "missing file": None,
            "not JSON": b"{",
            "not UTF-8": b"\xff",
            "deeply nested": b"[" * 100000,
            "not an object": [],
            "batch report": {"totals": {}, "entries": []},
            "suite not an object": dict(OLD, suites=["kept"]),
            "missing name": dict(OLD, suites=[{"outcome": "PASS"}]),
            "unknown outcome": dict(OLD, suites=[suite("a", "MAYBE")]),
            "wrong totals": dict(OLD, totals=NEW["totals"]),
            "wrong verdict": dict(OLD, verdict="PASS"),
            "duplicate names": run_rehearsal.aggregate([suite("a"), suite("a")]),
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
