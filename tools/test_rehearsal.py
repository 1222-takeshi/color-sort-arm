import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_rehearsal


class RehearsalTest(unittest.TestCase):
    def run_rehearsal(self, responses, *, missing_vision=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / "color_sort"
            binary.touch(mode=0o755)
            output = root / "report.json"
            args = ["--bin", str(binary), "--output", str(output)]
            if missing_vision:
                args += ["--vision-bin", str(root / "missing")]
            results = [subprocess.CompletedProcess([], code, stdout=log)
                       for code, log in responses]
            with patch.object(subprocess, "run", side_effect=results) as run, \
                    redirect_stdout(io.StringIO()) as console:
                status = run_rehearsal.main(args)
            report = json.loads(output.read_text(encoding="utf-8"))
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(len(commands), len(responses))
        self.assertEqual(Path(commands[0][2]).name, "rehearsal.py")
        self.assertEqual(commands[0][-1], "--synthetic")
        self.assertEqual(Path(commands[1][2]).name, "fault_check.py")
        self.assertEqual([row["name"] for row in report["suites"]],
                         ["synthetic_sorting", "bus_fault_injection", "vision_batch"])
        return status, report, commands, console.getvalue()

    def test_failure_and_missing_vision_are_aggregated(self):
        status, report, _, console = self.run_rehearsal(
            [(1, "synthetic failed"), (0, "fault check passed")], missing_vision=True)
        self.assertEqual(status, 1)
        self.assertEqual(report["totals"], {"suites": 3, "pass": 1, "fail": 1,
                                            "error": 0, "skip": 1})
        failed, passed, skipped = report["suites"]
        self.assertEqual((failed["outcome"], failed["exit_code"], failed["output"]),
                         ("FAIL", 1, "synthetic failed"))
        self.assertEqual((passed["outcome"], passed["exit_code"]), ("PASS", 0))
        self.assertEqual((skipped["outcome"], skipped["exit_code"]), ("SKIP", None))
        self.assertIn("missing", skipped["note"])
        self.assertIn(skipped["note"], console)

    def test_build_without_opencv_skips_vision_without_failing(self):
        status, report, commands, _ = self.run_rehearsal([
            (0, ""), (0, ""),
            (1, "this build has no OpenCV support; --image is unavailable (use --synthetic)"),
        ])
        self.assertEqual(status, 0)
        self.assertIn("--image", commands[2])
        self.assertEqual(report["totals"]["skip"], 1)
        self.assertIn("OpenCV", report["suites"][2]["note"])

    def test_vision_runs_after_failure_and_preserves_batch_error_status(self):
        for vision_code, status, outcome in [(0, 1, "PASS"), (2, 2, "ERROR")]:
            with self.subTest(vision_code=vision_code):
                actual, report, commands, _ = self.run_rehearsal([
                    (0, ""), (1, ""), (1, "error: could not load image"),
                    (0, ""), (0, ""), (0, ""), (vision_code, "batch output"),
                ])
                self.assertEqual(actual, status)
                self.assertEqual([cmd[-2] for cmd in commands[3:6]], ["50", "51", "52"])
                self.assertEqual(Path(commands[-1][2]).name, "run_batch.py")
                self.assertEqual(report["suites"][2]["outcome"], outcome)
                self.assertEqual(report["totals"][outcome.lower()], 2 if vision_code == 0 else 1)

    def test_missing_vision_python_deps_skips_with_note(self):
        status, report, _, console = self.run_rehearsal([
            (0, ""), (0, ""), (1, "error: could not read image: probe.png"),
            (1, "ModuleNotFoundError: No module named 'numpy'"),
        ])
        self.assertEqual(status, 0)
        skipped = report["suites"][2]
        self.assertEqual((skipped["outcome"], skipped["exit_code"]), ("SKIP", None))
        self.assertIn("NumPy", skipped["note"])
        self.assertIn(skipped["note"], console)

    def test_unexpected_probe_and_missing_binary_return_error(self):
        status, report, _, _ = self.run_rehearsal([
            (0, ""), (0, ""), (127, "error while loading shared libraries"),
        ])
        self.assertEqual(status, 2)
        self.assertEqual(report["suites"][2]["outcome"], "ERROR")
        with tempfile.TemporaryDirectory() as directory:
            err = io.StringIO()
            with redirect_stderr(err):
                code = run_rehearsal.main([
                    "--bin", str(Path(directory) / "missing"),
                    "--output", str(Path(directory) / "report.json"),
                ])
        self.assertEqual(code, 2)
        self.assertIn("not an executable", err.getvalue())
