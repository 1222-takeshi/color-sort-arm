import json
import unittest
from decimal import Decimal
from pathlib import Path

from grade_calibration_first_motion import grade_calibration


TEMPLATE = Path(__file__).with_name("calibration_first_motion.template.json")


class CalibrationGraderTest(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.prereq = self.record["prerequisites"]
        self.prereq.update(dict.fromkeys(self.prereq, True), supply_used="PSU|bench\n")
        self.assembly = self.record["assembly_verification"]
        self.assembly.update(dict.fromkeys(self.assembly, True), unknown_horn_joints=[])
        self.links = self.record["link_measurements"]
        self.links.update(dict.fromkeys(self.links, 100), shoulder_offset_mm=-1)
        self.joints = self.record["joint_calibration"]
        for joint in self.joints:
            joint.update(reference_pose_steps=2048, recheck_deg=0)
            if "sign_flip" in joint:
                joint["sign_flip"] = False
        self.gripper = self.record["gripper"]
        self.gripper.update(closed_steps=4095, open_steps=0, tracks_fractions_without_stalling=True)

    def test_pass_and_inclusive_boundaries(self):
        self.joints[0].update(reference_pose_steps=0, sign_flip=True, recheck_deg=-2)
        self.joints[5].update(reference_pose_steps=4095, recheck_deg=2)
        self.record.update(notes="note|\n", attachments=["photo|\n"], arm_params_update_commit="a|\n")
        self.record["session"]["operator"] = "operator|\n"
        rows = grade_calibration(self.record)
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
