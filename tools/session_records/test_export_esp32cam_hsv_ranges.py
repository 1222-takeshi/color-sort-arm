import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from export_esp32cam_hsv_ranges import export_hsv_ranges, format_json
from test_grade_esp32cam_acceptance import FullPassingRecordTestCase, TEMPLATE

CLI = [sys.executable, str(Path(__file__).with_name("export_esp32cam_hsv_ranges.py"))]
RANGES = {
    "yellow": [{"lower": [20, 90, 80], "upper": [35, 255, 255]}],
    "blue": [{"lower": [95, 90, 60], "upper": [130, 255, 255]}],
    "red": [{"lower": [170, 90, 70], "upper": [179, 255, 255]},
            {"lower": [0, 0, 0], "upper": [0, 0, 0]}],
    "green": [{"lower": [40, 70, 60], "upper": [85, 255, 255]}],
}
EXPECTED = """{
  "profile_version": 1,
  "red": [
    {"lower": [170, 90, 70], "upper": [179, 255, 255]},
    {"lower": [0, 0, 0], "upper": [0, 0, 0]}
  ],
  "green": [
    {"lower": [40, 70, 60], "upper": [85, 255, 255]}
  ],
  "blue": [
    {"lower": [95, 90, 60], "upper": [130, 255, 255]}
  ],
  "yellow": [
    {"lower": [20, 90, 80], "upper": [35, 255, 255]}
  ]
}
"""


class ExportHsvRangesTest(FullPassingRecordTestCase):
    def setUp(self):
        super().setUp()
        self.detection.update(
            tuning_performed=True, final_hsv_ranges=json.loads(json.dumps(RANGES)),
            frozen_repeat=dict(self.initial, correct_counts=self.counts.copy()))
        self.counts["red"] = 8  # initial run may fail; the frozen repeat decides

    def test_pass_export_exact_text_and_order(self):
        text = format_json(export_hsv_ranges(self.record))
        self.assertEqual(text, EXPECTED)
        self.assertEqual(json.loads(text), {"profile_version": 1, **RANGES})

    def test_refuses_non_pass_and_unusable_ranges(self):
        with self.assertRaises(ValueError):  # INCOMPLETE
            export_hsv_ranges(json.loads(TEMPLATE.read_text(encoding="utf-8")))
        self.detection["frozen_repeat"]["correct_counts"]["blue"] = 8
        with self.assertRaises(ValueError):  # FAIL
            export_hsv_ranges(self.record)
        self.detection["frozen_repeat"]["correct_counts"]["blue"] = 9
        ranges = self.detection["final_hsv_ranges"]
        for mutate in (
            lambda: ranges["red"].append(dict(ranges["red"][0])),
            lambda: ranges.pop("green"),
            lambda: ranges.update(purple=[]),
            lambda: ranges["red"][0].update(extra=1),
            lambda: ranges["red"][0].update(upper=[180, 255, 255]),
            lambda: ranges["red"][0].update(lower=[171, 0, 0], upper=[170, 255, 255]),
        ):
            with self.subTest(), self.assertRaises(ValueError):
                saved = json.loads(json.dumps(ranges))
                try:
                    mutate()
                    export_hsv_ranges(self.record)
                finally:
                    ranges.clear()
                    ranges.update(saved)
        self.detection["tuning_performed"] = False
        with self.assertRaises(ValueError):
            export_hsv_ranges(self.record)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record = root / "record.json"
            record.write_text(json.dumps(self.record), encoding="utf-8")
            res = subprocess.run([*CLI, str(record)], capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stdout, res.stderr), (0, EXPECTED, ""))

            out = root / "ranges.json"
            res = subprocess.run([*CLI, str(record), "--output", str(out)],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stdout), (0, ""))
            self.assertEqual(out.read_bytes(), EXPECTED.encode())

            out.write_text("keep", encoding="utf-8")
            res = subprocess.run([*CLI, str(record), "--output", str(out)],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stdout, out.read_text()), (2, "", "keep"))
            res = subprocess.run([*CLI, str(record), "--output", str(out), "--force"],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, out.read_text()), (0, EXPECTED))

            bad = root / "bad.json"
            template = TEMPLATE.read_text(encoding="utf-8")
            target = root / "never.json"
            for name, payload in (("incomplete", template), ("malformed", "{"),
                                  ("duplicate_key", '{"a": 1, "a": 2}')):
                with self.subTest(case=name):
                    bad.write_text(payload, encoding="utf-8")
                    res = subprocess.run([*CLI, str(bad), "--output", str(target)],
                                         capture_output=True, text=True)
                    self.assertEqual((res.returncode, res.stdout), (2, ""))
                    self.assertTrue(res.stderr.strip())
                    self.assertFalse(target.exists())
                    res = subprocess.run([*CLI, str(bad)], capture_output=True, text=True)
                    self.assertEqual((res.returncode, res.stdout), (2, ""))
            res = subprocess.run([*CLI, str(root / "missing.json")], capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stdout), (2, ""))
            self.assertEqual(sorted(p.name for p in root.iterdir()),
                             ["bad.json", "ranges.json", "record.json"])

    @unittest.skipUnless(os.environ.get("HSV_RANGES_TESTS"), "C++ loader binary not provided")
    def test_cpp_loader_accepts_export(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "ranges.json"
            out.write_text(format_json(export_hsv_ranges(self.record)), encoding="utf-8")
            res = subprocess.run([os.environ["HSV_RANGES_TESTS"], str(out)],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stderr), (0, ""))

            legacy = Path(directory) / "ranges_legacy.json"
            legacy.write_text(format_json(RANGES), encoding="utf-8")
            res = subprocess.run([os.environ["HSV_RANGES_TESTS"], str(legacy), "--unversioned"],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
