import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DIRECTORY = Path(__file__).parent


def run(script, *args):
    return subprocess.run(
        [sys.executable, "-I", str(DIRECTORY / script), *map(str, args)],
        capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1"},
    )


class HarnessIoTest(unittest.TestCase):
    def test_failed_run_removes_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenes = Path(tmp)
            (scenes / "report.json").write_text('{"clean_verdict": "PASS"}')
            (scenes / "summary.txt").write_text("Clean verdict: PASS\n")
            result = run("run_harness.py", "/bin/true", scenes)  # no scenes: run error
            self.assertEqual(result.returncode, 2)
            self.assertFalse((scenes / "report.json").exists())
            self.assertFalse((scenes / "summary.txt").exists())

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
