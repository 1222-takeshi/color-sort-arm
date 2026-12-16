from contextlib import redirect_stderr
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_harness

DIRECTORY = Path(__file__).parent
METRICS = {
    "scenes": 20,
    "expected_objects": 80,
    "matched_objects": 80,
    "detection_rate": 1.0,
    "median_error_mm": 1.0,
    "p95_error_mm": 1.0,
}
PASS_REPORT = {"clean": METRICS, "degraded": METRICS, "clean_verdict": "PASS"}
PASS_SUMMARY = run_harness.summarize(PASS_REPORT)


def run(script, *args):
    return subprocess.run(
        [sys.executable, "-I", str(DIRECTORY / script), *map(str, args)],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1"},
    )


class HarnessIoTest(unittest.TestCase):
    def test_failed_run_removes_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenes = Path(tmp)
            (scenes / "report.json").write_text(json.dumps(PASS_REPORT))
            (scenes / "summary.txt").write_text(PASS_SUMMARY)
            result = run("run_harness.py", "/bin/true", scenes)  # no scenes: run error
            self.assertEqual(result.returncode, 2)
            self.assertFalse((scenes / "report.json").exists())
            self.assertFalse((scenes / "summary.txt").exists())

    def test_blocked_report_path_does_not_leave_stale_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenes = Path(tmp)
            blocker = scenes / "report.json"
            blocker.mkdir()
            (scenes / "summary.txt").write_text(PASS_SUMMARY)

            result = run("run_harness.py", "/bin/true", scenes)

            self.assertEqual(result.returncode, 2)
            self.assertIn(str(blocker), result.stderr)
            self.assertTrue(blocker.is_dir())
            self.assertFalse((scenes / "summary.txt").exists())

    def test_unrelated_outputs_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenes = Path(tmp)
            report = scenes / "report.json"
            report.write_text('{"inventory": []}')
            notes = scenes / "notes.txt"
            notes.write_text("meeting notes")
            summary = scenes / "summary.txt"
            summary.symlink_to(notes)

            result = run("run_harness.py", "/bin/true", scenes)

            self.assertEqual(result.returncode, 2)
            self.assertEqual(report.read_text(), '{"inventory": []}')
            self.assertTrue(summary.is_symlink())
            self.assertEqual(notes.read_text(), "meeting notes")

    def test_failed_output_write_removes_new_pass_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenes = Path(tmp)
            summary = scenes / "summary.txt"

            def evaluate_set(binary, directory):
                summary.mkdir(exist_ok=True)
                return METRICS

            stderr = io.StringIO()
            with patch.object(run_harness, "evaluate_set", side_effect=evaluate_set), \
                    patch.object(sys, "argv", ["run_harness.py", "/bin/true", tmp]), \
                    redirect_stderr(stderr):
                self.assertEqual(run_harness.main(), 2)

            self.assertIn(str(summary), stderr.getvalue())
            self.assertTrue(summary.is_dir())
            self.assertFalse((scenes / "report.json").exists())

    def test_generator_reports_unusable_output_path(self):
        try:
            import numpy, PIL  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and Pillow are required")
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "file"
            blocker.write_text("")
            result = run("gen_scenes.py", blocker)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("error", result.stderr)


if __name__ == "__main__":
    unittest.main()
