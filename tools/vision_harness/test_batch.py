from contextlib import redirect_stderr, redirect_stdout
import io
import subprocess
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_batch
import run_harness
from test_harness_io import METRICS, PASS_REPORT, PASS_SUMMARY

LOW_RATE = dict(METRICS, matched_objects=40, detection_rate=0.5)
BAD_ERRORS = dict(METRICS, median_error_mm=3.0, p95_error_mm=6.0)
NO_MATCH = dict(METRICS, matched_objects=0, detection_rate=0.0,
                median_error_mm=None, p95_error_mm=None)


def run_main(batch, evaluate_set):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(run_batch.run_harness, "evaluate_set", side_effect=evaluate_set), \
            patch.object(sys, "argv", ["run_batch.py", "/bin/true", str(batch)]), \
            redirect_stdout(out), redirect_stderr(err):
        status = run_batch.main()
    return status, out.getvalue(), err.getvalue()


def by_name(results):
    def evaluate_set(binary, directory, scene_results):
        result = results[directory.parent.name][directory.name]
        if isinstance(result, Exception):
            raise result
        return result
    return evaluate_set


def fake_color_sort(command, **kwargs):
    """Every scene detects red only; clean scene_02 crashes."""
    scene = Path(command[2]).parent
    if (scene.parent.name, scene.name) == ("clean", "scene_02"):
        return subprocess.CompletedProcess(command, 1, "", "crashed")
    stdout = "1 object(s) detected\ndetected: red @ px(1, 1) -> mm(0, 1)\n"
    return subprocess.CompletedProcess(command, 0, stdout, "")


class BatchTest(unittest.TestCase):
    def make_batch(self, tmp, names):
        for name in names:
            (Path(tmp) / name).mkdir()
        return Path(tmp)

    def test_aggregate_report_is_ordered_and_reuses_verdicts(self):
        results = {
            "seed_52": {"clean": METRICS, "degraded": METRICS},
            "seed_50": {"clean": LOW_RATE, "degraded": METRICS},
            "seed_51": {"clean": BAD_ERRORS, "degraded": METRICS},
            "seed_53": {"clean": METRICS, "degraded": ValueError("boom")},
            "seed_54": {"clean": NO_MATCH, "degraded": METRICS},
        }
        with tempfile.TemporaryDirectory() as tmp:
            batch = self.make_batch(tmp, results)
            (batch / "notes.txt").write_text("not an entry")
            status, stdout, _ = run_main(batch, by_name(results))
            report = json.loads((batch / "batch_report.json").read_text())
            self.assertEqual((batch / "batch_summary.txt").read_text(), stdout)

        self.assertEqual(status, 2)
        self.assertEqual([e["name"] for e in report["entries"]],
                         [f"seed_{n}" for n in range(50, 55)])
        self.assertEqual([e["outcome"] for e in report["entries"]],
                         ["FAIL", "FAIL", "PASS", "ERROR", "FAIL"])
        self.assertEqual(report["entries"][0]["failed_criteria"], ["detection_rate"])
        self.assertEqual(report["entries"][1]["failed_criteria"],
                         ["median_error_mm", "p95_error_mm"])
        self.assertEqual(report["entries"][4]["failed_criteria"],
                         ["detection_rate", "median_error_mm", "p95_error_mm"])
        self.assertIn("boom", report["entries"][3]["error"])
        self.assertEqual(report["totals"], {"entries": 5, "pass": 1, "fail": 3, "error": 1})
        self.assertEqual(report["failure_breakdown"],
                         {"detection_rate": 2, "median_error_mm": 2,
                          "p95_error_mm": 2, "error": 1})
        self.assertTrue(stdout.endswith("Batch: 1 PASS, 3 FAIL, 1 ERROR\n"))

    def test_reports_each_scene_and_scene_breakdown(self):
        truth = json.dumps([{"label": label, "x_mm": 0, "y_mm": 0}
                            for label in sorted(run_harness.LABELS)])
        with tempfile.TemporaryDirectory() as tmp:
            batch = self.make_batch(tmp, ["a"])
            for kind in ("clean", "degraded"):
                for number in range(1, 21):
                    scene = batch / "a" / kind / f"scene_{number:02d}"
                    scene.mkdir(parents=True)
                    (scene / "ground_truth.json").write_text(truth)
            with patch.object(run_harness.subprocess, "run", side_effect=fake_color_sort), \
                    patch.object(sys, "argv", ["run_batch.py", "/bin/true", tmp]), \
                    redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run_batch.main(), 2)
            report = json.loads((batch / "batch_report.json").read_text())

        entry = report["entries"][0]
        self.assertEqual(entry["outcome"], "ERROR")
        self.assertIn("scene_02", entry["error"])
        missed = ["blue", "green", "yellow"]
        self.assertEqual(entry["scenes"]["clean"][0], {
            "scene": "scene_01", "expected_objects": 4, "matched_objects": 1,
            "missed_labels": missed, "errors_mm": {"red": 1.0}})
        self.assertIn("crashed", entry["scenes"]["clean"][1]["error"])
        self.assertEqual(len(entry["scenes"]["clean"]), 20)
        self.assertEqual(len(entry["scenes"]["degraded"]), 20)
        self.assertEqual(report["scene_breakdown"]["clean"], {
            "scenes": 20, "with_missed_objects": 19, "errors": 1,
            "missed_by_label": {"blue": 19, "green": 19, "red": 0, "yellow": 19}})
        self.assertEqual(report["scene_breakdown"]["degraded"]["with_missed_objects"], 20)
        self.assertIn("a/clean/scene_01: 1/4 matched, missed blue, green, yellow\n",
                      out.getvalue())
        self.assertIn("a/clean/scene_02: error: ", out.getvalue())
        self.assertNotIn("a/degraded/scene_01:", out.getvalue())

    def test_exit_status(self):
        for clean, expected in ((METRICS, 0), (LOW_RATE, 1)):
            with tempfile.TemporaryDirectory() as tmp:
                batch = self.make_batch(tmp, ["a", "b"])
                status, _, _ = run_main(batch, lambda b, d, s, clean=clean: clean)
                self.assertEqual(status, expected)

    def test_matches_single_scene_runner_verdict(self):
        for clean in (METRICS, LOW_RATE, BAD_ERRORS):
            expected = "PASS" if not run_harness.failed_criteria(clean) else "FAIL"
            with tempfile.TemporaryDirectory() as tmp:
                batch = self.make_batch(tmp, ["a"])
                run_main(batch, lambda b, d, s, clean=clean: clean)
                entry = json.loads((batch / "batch_report.json").read_text())["entries"][0]
            self.assertEqual(entry["outcome"], expected)

    def test_empty_batch_is_an_error_and_removes_stale_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = Path(tmp)
            run_main(self.make_batch(tmp, ["a"]), lambda b, d, s: METRICS)
            (batch / "a").rmdir()
            status, _, stderr = run_main(batch, lambda b, d, s: METRICS)
            self.assertEqual(status, 2)
            self.assertIn("no scene-set", stderr)
            self.assertFalse((batch / "batch_report.json").exists())
            self.assertFalse((batch / "batch_summary.txt").exists())

    def test_missing_batch_directory_is_a_run_error(self):
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).parent / "run_batch.py"),
             "/bin/true", "/nonexistent/batch"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_stale_report_removed_when_run_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = self.make_batch(tmp, ["a"])
            (batch / "batch_report.json").write_text(
                json.dumps({"entries": [], "totals": {}}))
            (batch / "batch_summary.txt").write_text("Batch: 1 PASS, 0 FAIL, 0 ERROR\n")
            blocked = batch / "a"
            with patch.object(run_batch.run_harness, "write_reports",
                              side_effect=OSError("disk full")), \
                    patch.object(run_batch.run_harness, "evaluate_set", return_value=METRICS), \
                    patch.object(sys, "argv", ["run_batch.py", "/bin/true", tmp]), \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(run_batch.main(), 2)
            self.assertTrue(blocked.is_dir())
            self.assertFalse((batch / "batch_report.json").exists())
            self.assertFalse((batch / "batch_summary.txt").exists())

    def test_unrelated_and_single_run_outputs_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = self.make_batch(tmp, ["a"])
            report = batch / "batch_report.json"
            report.write_text('{"inventory": []}')
            notes = batch / "notes.txt"
            notes.write_text("meeting notes")
            summary = batch / "batch_summary.txt"
            summary.symlink_to(notes)

            status, _, stderr = run_main(batch, lambda b, d, s: METRICS)

            self.assertEqual(status, 2)
            self.assertIn(str(report), stderr)
            self.assertEqual(report.read_text(), '{"inventory": []}')
            self.assertTrue(summary.is_symlink())
            self.assertEqual(notes.read_text(), "meeting notes")

            # A single-scene-run report is not a batch report.
            report.write_text(json.dumps(PASS_REPORT))
            summary.unlink()
            summary.write_text(PASS_SUMMARY)
            status, _, _ = run_main(batch, lambda b, d, s: METRICS)
            self.assertEqual(status, 2)
            self.assertTrue(report.exists())
            self.assertTrue(summary.exists())

    def test_previous_batch_report_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = self.make_batch(tmp, ["a"])
            self.assertEqual(run_main(batch, lambda b, d, s: LOW_RATE)[0], 1)
            self.assertEqual(run_main(batch, lambda b, d, s: METRICS)[0], 0)
            report = json.loads((batch / "batch_report.json").read_text())
            self.assertEqual(report["totals"]["pass"], 1)
            self.assertEqual(report["totals"]["fail"], 0)


if __name__ == "__main__":
    unittest.main()
