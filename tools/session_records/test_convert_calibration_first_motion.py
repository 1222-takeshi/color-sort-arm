from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from convert_calibration_first_motion import PROFILE_VERSION, convert_calibration, format_json
from test_grade_calibration_first_motion import TEMPLATE, passing_record

CLI = [sys.executable, str(Path(__file__).with_name("convert_calibration_first_motion.py"))]


class CalibrationConversionTest(unittest.TestCase):
    def setUp(self):
        self.record = passing_record()

    def test_passing_record_and_decimal_serialization(self):
        self.record["joint_calibration"][0].update(reference_pose_steps=2000, sign_flip=True)
        self.record["joint_calibration"][5]["reference_pose_steps"] = 1234
        self.record["gripper"].update(closed_steps=1800, open_steps=2600)
        self.record["link_measurements"].update(
            link1_mm=Decimal("115.25"), link2_mm=Decimal("115.10000000000000000001"),
            link3_mm=90, shoulder_z_mm=Decimal("95.5"), shoulder_offset_mm=Decimal("-0.3"),
        )
        converted = convert_calibration(self.record, 0)
        self.assertEqual(converted, {
            "profile_version": PROFILE_VERSION,
            "joints": [
                {"id": 1, "joint": "base", "reference_steps": 2000, "sign_flip": True},
                {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": False},
                {"id": 3, "joint": "elbow", "reference_steps": 2048, "sign_flip": False},
                {"id": 4, "joint": "wrist_pitch", "reference_steps": 3072, "sign_flip": False},
                {"id": 5, "joint": "wrist_roll", "reference_steps": 2048, "sign_flip": False},
            ],
            "gripper": {"closed_steps": 1800, "open_steps": 2600},
            "arm_params": {
                "link1": Decimal("115.25"), "link2": Decimal("115.10000000000000000001"),
                "link3": 90, "shoulder_z": Decimal("95.5"), "shoulder_offset": Decimal("-0.3"),
            },
        })
        text = format_json(converted)
        self.assertIn('"profile_version": 1', text)
        self.assertIn('"link2": 115.10000000000000000001', text)
        self.assertIn('"shoulder_offset": -0.3', text)
        self.assertEqual(json.loads(text, parse_float=Decimal), converted)

    def test_wrist_pitch_unflipped_flipped_and_out_of_range(self):
        wrist = self.record["joint_calibration"][3]
        for raw, flip, expected in (
            (2048, False, 3072), (3071, False, 4095), (0, False, 1024),
            (2048, True, 1024), (1024, True, 0), (4095, True, 3071),
        ):
            with self.subTest(raw=raw, flip=flip):
                wrist.update(reference_pose_steps=raw, sign_flip=flip)
                self.assertEqual(convert_calibration(self.record, 0)["joints"][3]["reference_steps"], expected)

        for raw, flip in ((3072, False), (4095, False), (1023, True), (0, True)):
            with self.subTest(bad=(raw, flip)), self.assertRaises(ValueError):
                wrist.update(reference_pose_steps=raw, sign_flip=flip)
                convert_calibration(self.record, 0)

    def test_wrist_roll_explicit_angles_rounding_and_bounds(self):
        roll = self.record["joint_calibration"][4]
        for raw, flip, angle, expected in (
            (2048, False, 90, 1024), (2048, True, 90, 3072), (2048, False, -90, 3072),
            (2048, False, Decimal("22.5"), 1792), (2048, False, 10, 1934), (2048, True, 10, 2162),
            (2048, True, Decimal("0.0439453125"), 2049), (2048, False, 180, 0),
            (2047, False, -180, 4095),
        ):
            with self.subTest(raw=raw, flip=flip, angle=angle):
                roll.update(reference_pose_steps=raw, sign_flip=flip)
                self.assertEqual(convert_calibration(self.record, angle)["joints"][4]["reference_steps"], expected)

        for raw, flip, angle in (
            (2047, False, 180), (2048, False, -180), (0, False, Decimal("0.0439453125")),
            (2048, False, 360), (2048, False, Decimal("1e1000000")),
            (2048, False, Decimal("NaN")), (2048, False, True),
        ):
            with self.subTest(bad=(raw, flip, angle)), self.assertRaises(ValueError):
                roll.update(reference_pose_steps=raw, sign_flip=flip)
                convert_calibration(self.record, angle)

    def test_refuses_non_pass_and_equal_gripper_endpoints(self):
        self.record["gripper"].update(closed_steps=2048, open_steps=2048)
        with self.assertRaises(ValueError):
            convert_calibration(self.record, 0)
        self.record["gripper"].update(closed_steps=4095, open_steps=0)
        self.record["first_motion"]["ping_ids"] = [1, 2, 3]
        with self.assertRaises(ValueError):
            convert_calibration(self.record, 0)
        with self.assertRaises(ValueError):
            convert_calibration(json.loads(TEMPLATE.read_text(encoding="utf-8")), 0)

    def test_cli_success_and_error_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            path.write_text(format_json(self.record), encoding="utf-8")
            ok1 = subprocess.run([*CLI, str(path), "--wrist-roll-pose-deg", "-90"], capture_output=True, text=True)
            ok2 = subprocess.run([*CLI, "--wrist-roll-pose-deg=-90", str(path)], capture_output=True, text=True)
            self.assertEqual((ok1.returncode, ok1.stderr, ok1.stdout), (0, "", ok2.stdout))
            self.assertEqual(json.loads(ok1.stdout, parse_float=Decimal)["joints"][4]["reference_steps"], 3072)

            bad_wrist = passing_record()
            bad_wrist["joint_calibration"][3]["reference_pose_steps"] = 3072
            cases = (
                ("missing_arg", format_json(self.record), []),
                ("missing_file", Path(directory) / "nope.json", ["--wrist-roll-pose-deg", "0"]),
                ("malformed_json", "{", ["--wrist-roll-pose-deg", "0"]),
                ("duplicate_key", '{"a": 1, "a": 2}', ["--wrist-roll-pose-deg", "0"]),
                ("bad_angle", format_json(self.record), ["--wrist-roll-pose-deg", "nan"]),
                ("wrist_range", format_json(bad_wrist), ["--wrist-roll-pose-deg", "0"]),
                ("fail", format_json({**self.record, "first_motion": {**self.record["first_motion"], "ping_ids": []}}),
                 ["--wrist-roll-pose-deg", "0"]),
                ("incomplete", TEMPLATE.read_text(encoding="utf-8"), ["--wrist-roll-pose-deg", "0"]),
                ("equal_gripper", format_json({**self.record, "gripper": {**self.record["gripper"], "open_steps": 4095}}),
                 ["--wrist-roll-pose-deg", "0"]),
            )
            for name, payload, extra in cases:
                with self.subTest(case=name):
                    target = payload if isinstance(payload, Path) else path
                    if isinstance(payload, str):
                        path.write_text(payload, encoding="utf-8")
                    res = subprocess.run([*CLI, str(target), *extra], capture_output=True, text=True)
                    self.assertEqual((res.returncode, res.stdout), (2, ""))
                    self.assertTrue(res.stderr.strip())

    @unittest.skipUnless(os.environ.get("DRIVER_CALIBRATION_TESTS"),
                         "C++ driver calibration loader binary not provided")
    def test_cpp_loader_accepts_export_and_legacy(self):
        with tempfile.TemporaryDirectory() as directory:
            converted = convert_calibration(self.record, 0)
            versioned = Path(directory) / "arm_v1.json"
            versioned.write_text(format_json(converted), encoding="utf-8")
            res = subprocess.run([os.environ["DRIVER_CALIBRATION_TESTS"], str(versioned)],
                                 capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stderr), (0, ""))

            legacy_data = {k: v for k, v in converted.items() if k != "profile_version"}
            legacy = Path(directory) / "arm_legacy.json"
            legacy.write_text(format_json(legacy_data), encoding="utf-8")
            res = subprocess.run(
                [os.environ["DRIVER_CALIBRATION_TESTS"], str(legacy), "--unversioned"],
                capture_output=True, text=True,
            )
            self.assertEqual((res.returncode, res.stderr), (0, ""))
