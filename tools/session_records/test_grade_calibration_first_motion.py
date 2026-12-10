import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from grade_calibration_first_motion import grade, grade_calibration


TEMPLATE = Path(__file__).with_name("calibration_first_motion.template.json")


def passing_record():
    record = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    prereq = record["prerequisites"]
    prereq.update(dict.fromkeys(prereq, True), supply_used="PSU|bench\n")
    assembly = record["assembly_verification"]
    assembly.update(dict.fromkeys(assembly, True), unknown_horn_joints=[])
    links = record["link_measurements"]
    links.update(dict.fromkeys(links, 100), shoulder_offset_mm=-1)
    for joint in record["joint_calibration"]:
        joint.update(reference_pose_steps=2048, recheck_deg=0)
        if "sign_flip" in joint:
            joint["sign_flip"] = False
    record["gripper"].update(
        closed_steps=4095, open_steps=0, tracks_fractions_without_stalling=True,
    )
    camera = record["camera_calibration"]
    camera["calibration_file"] = "plane|file\n"
    for marker in camera["markers"][:4]:
        marker.update(world_x_mm=0, world_y_mm=0, pixel_u=0, pixel_v=0, residual_mm=2)
    motion = record["first_motion"]
    motion.update(
        ping_ids=[6, 5, 4, 3, 2, 1], positions_plausible=True, positions_stable=True,
        holds_without_sagging_buzzing_or_drifting=True,
        combined_reference_pose_observation="path|private\n", stop_events=[],
    )
    for joint in motion["joints"]:
        joint.update(goal_deg=10, reached_deg=22, back_ok=True)
    return record


class CalibrationGraderTest(unittest.TestCase):
    def setUp(self):
        self.record = passing_record()
        self.prereq = self.record["prerequisites"]
        self.assembly = self.record["assembly_verification"]
        self.links = self.record["link_measurements"]
        self.joints = self.record["joint_calibration"]
        self.gripper = self.record["gripper"]
        self.camera = self.record["camera_calibration"]
        self.markers = self.camera["markers"]
        self.motion = self.record["first_motion"]

    def test_pass_and_inclusive_boundaries(self):
        self.joints[0].update(reference_pose_steps=0, sign_flip=True, recheck_deg=-2)
        self.joints[5].update(reference_pose_steps=4095, recheck_deg=2)
        self.record.update(notes="note|\n", attachments=["photo|\n"], arm_params_update_commit="a|\n")
        self.record["session"]["operator"] = "operator|\n"
        rows, verdict = grade(self.record)
        self.assertEqual(verdict, "PASS")
        self.assertTrue(any("12" in details for label, _, details in rows if "wrist_roll" in label))
        self.assertEqual({result for _, result, _ in rows}, {"PASS", "REPORT ONLY"})
        joints = [row for row in rows if row[0].startswith("Joint /")]
        self.assertEqual([label for label, _, _ in joints],
                         [f"Joint / {j['id']} {j['joint']}" for j in self.joints])
        self.assertIn("offset -2048", joints[0][2])
        self.assertIn("offset 2047", joints[-1][2])
        self.assertTrue(all("|" not in cell and "\n" not in cell for row in rows for cell in row))

    def test_horn_consistency(self):
        for centered, unknown, result in (
            (False, ["elbow"], "PASS"), (True, ["elbow"], "FAIL"), (False, [], "FAIL"),
            (None, [], "INCOMPLETE"), (False, None, "INCOMPLETE"),
        ):
            with self.subTest(centered=centered, unknown=unknown):
                self.assembly.update(horns_fixed_at_center=centered, unknown_horn_joints=unknown)
                rows = grade_calibration(self.record)
                self.assertIn(result, {status for _, status, _ in rows})
                self.assertEqual(any(status == "FAIL" for _, status, _ in rows), result == "FAIL")

    def test_explicit_failures(self):
        for target, key, bad in (
            (self.prereq, "power_check_passed", False), (self.prereq, "supply_used", " \t"),
            (self.assembly, "cable_slack_clear", False), (self.links, "link1_mm", 0),
            (self.joints[0], "recheck_deg", Decimal("-2.00000000000000000000000000001")),
            (self.gripper, "tracks_fractions_without_stalling", False),
        ):
            with self.subTest(key=key):
                original = target[key]
                target[key] = bad
                self.assertIn("FAIL", {result for _, result, _ in grade_calibration(self.record)})
                target[key] = original

    def test_incomplete(self):
        del self.prereq["supply_used"]
        self.joints[0]["sign_flip"] = None
        self.record["gripper"] = None
        rows = grade_calibration(self.record)
        self.assertEqual(sum(status == "INCOMPLETE" for _, status, _ in rows), 5)
        self.assertIn("offset 0", next(d for label, _, d in rows if label == "Joint / 1 base"))
        del self.record["joint_calibration"]
        self.assertEqual(sum(label.startswith("Joint /") and status == "INCOMPLETE"
                             for label, status, _ in grade_calibration(self.record)), 6)

    def test_malformed(self):
        for target, key, bad in (
            (self.record, "schema_version", True), (self.record, "schema_version", 2),
            (self.record, "session", []), (self.record["session"], "date", 1),
            (self.record, "attachments", [None]), (self.record, "notes", []),
            (self.record, "arm_params_update_commit", False),
            (self.record, "joint_calibration", self.joints[::-1]),
            (self.record, "joint_calibration", self.joints[:-1]),
            (self.joints[0], "joint", "elbow"), (self.joints[0], "joint", "bad|\n"),
            (self.joints[0], "id", True), (self.joints[0], "reference_pose_steps", 4096),
            (self.joints[0], "reference_pose_steps", 2.0), (self.joints[-1], "sign_flip", None),
            (self.assembly, "unknown_horn_joints", ["base", "base"]),
            (self.assembly, "unknown_horn_joints", ["unknown"]),
            (self.links, "link2_mm", True), (self.links, "link3_mm", float("inf")),
            (self.joints[0], "recheck_deg", Decimal("NaN")), (self.gripper, "open_steps", -1),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                original = target.get(key)
                existed = key in target
                target[key] = bad
                try:
                    grade_calibration(self.record)
                finally:
                    if existed:
                        target[key] = original
                    else:
                        del target[key]

    def test_camera_marker_count_partial_and_residual(self):
        marker = self.markers[3]
        marker.update(dict.fromkeys(marker.keys() - {"id"}))
        self.assertEqual(grade(self.record)[1], "INCOMPLETE")
        marker.update(world_x_mm=0, world_y_mm=0, pixel_u=0, pixel_v=0, residual_mm=2)
        self.markers[4]["pixel_v"] = 10
        self.assertEqual(grade(self.record)[1], "INCOMPLETE")
        for residual in (-1, Decimal("2.000000000000000001")):
            marker["residual_mm"] = residual
            self.assertEqual(grade(self.record)[1], "FAIL")

    def test_missing_ping_response(self):
        for ids in ([1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6, 6]):
            with self.subTest(ids=ids):
                self.motion["ping_ids"] = ids
                self.assertEqual(grade(self.record)[1], "FAIL")

    def test_stop_events_and_precedence(self):
        self.motion["stop_events"] = None
        self.assertEqual(grade(self.record)[1], "INCOMPLETE")
        event = {"joint": None, "observation": "private|event", "resolution": " "}
        self.motion["combined_reference_pose_observation"] = " "
        self.motion["stop_events"] = [event]
        self.assertEqual(grade(self.record)[1], "FAIL")
        event["resolution"] = "private|resolution"
        self.assertEqual(grade(self.record)[1], "INCOMPLETE")
        self.motion["combined_reference_pose_observation"] = "recorded"
        rows, verdict = grade(self.record)
        self.assertEqual(verdict, "PASS")
        self.assertTrue(any("1" in details for label, _, details in rows if "stop events" in label))
        self.assertNotIn("private|", str(rows))

    def test_malformed_camera_and_motion(self):
        for target, key, bad in (
            (self.camera, "markers", [None]),
            (self.markers[1], "id", self.markers[0]["id"]),
            (self.markers[4], "pixel_v", True),
            (self.markers[0], "residual_mm", float("inf")),
            (self.motion, "ping_ids", [True]),
            (self.motion, "joints", self.motion["joints"][::-1]),
            (self.motion, "stop_events", [{"joint": "unknown", "observation": "stop"}]),
            (self.motion, "stop_events", [{"joint": None, "observation": " "}]),
        ):
            with self.subTest(key=key):
                original = target[key]
                target[key] = bad
                try:
                    with self.assertRaises(ValueError):
                        grade(self.record)
                finally:
                    target[key] = original

    def test_cli_exit_codes(self):
        cli = [sys.executable, TEMPLATE.with_name("grade_calibration_first_motion.py")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            for code, verdict, record in (
                (0, "PASS", self.record),
                (1, "FAIL", {**self.record, "first_motion": {**self.motion, "ping_ids": []}}),
                (2, None, {}),
                (3, "INCOMPLETE", json.loads(TEMPLATE.read_text(encoding="utf-8"))),
            ):
                with self.subTest(code=code):
                    path.write_text(json.dumps(record), encoding="utf-8")
                    result = subprocess.run([*cli, path], capture_output=True, text=True)
                    self.assertEqual(result.returncode, code)
                    if verdict:
                        self.assertIn(f"**Overall: {verdict}**", result.stdout)
                        self.assertIn("| Check | Result | Details |", result.stdout)
                    else:
                        self.assertIn("Input error:", result.stderr)
