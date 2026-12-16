import json
import re
import unittest
from pathlib import Path

JOINTS = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper"]
MOTION_ORDER = [5, 6, 4, 3, 2, 1]


def blank(fields, **defaults):
    return {**dict.fromkeys(fields.split()), **defaults}


def keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from keys(child)


class CalibrationFirstMotionTemplateTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("calibration_first_motion.template.json")
        self.record = json.loads(path.read_text(encoding="utf-8"))

    def test_exact_template_fields_and_defaults(self):
        calibration_joints = [
            blank("reference_pose_steps recheck_deg", joint=joint, id=servo_id)
            for servo_id, joint in enumerate(JOINTS, start=1)
        ]
        for joint in calibration_joints[:-1]:
            joint["sign_flip"] = None

        self.assertIs(type(self.record["schema_version"]), int)
        self.assertEqual(self.record, {
            "schema": "calibration_first_motion",
            "schema_version": 1,
            "session": blank("date operator host_software_git_hash", notes=""),
            "prerequisites": blank(
                "bring_up_done power_check_passed tools_ready supply_used"
            ),
            "assembly_verification": blank(
                "frame_screws_snug_and_parts_intact horns_fixed_at_center "
                "horn_and_center_screws_tight_no_play cable_slack_clear "
                "gripper_fingers_mounted_parallel_and_free no_interference_at_extremes "
                "unknown_horn_joints"
            ),
            "link_measurements": blank(
                "link1_mm link2_mm link3_mm shoulder_z_mm shoulder_offset_mm"
            ),
            "joint_calibration": calibration_joints,
            "gripper": blank("closed_steps open_steps tracks_fractions_without_stalling"),
            "camera_calibration": blank(
                "calibration_file",
                markers=[
                    blank("world_x_mm world_y_mm pixel_u pixel_v residual_mm", id=marker_id)
                    for marker_id in range(1, 7)
                ],
            ),
            "first_motion": blank(
                "ping_ids positions_plausible positions_stable "
                "holds_without_sagging_buzzing_or_drifting combined_reference_pose_observation "
                "stop_events",
                joints=[
                    blank("goal_deg reached_deg back_ok", joint=JOINTS[servo_id - 1],
                          id=servo_id, notes="")
                    for servo_id in MOTION_ORDER
                ],
            ),
            "arm_params_update_commit": None,
            "attachments": None,
            "notes": "",
        })
        fixed_rows = (
            self.record["joint_calibration"] + self.record["camera_calibration"]["markers"]
            + self.record["first_motion"]["joints"]
        )
        for row in fixed_rows:
            self.assertIs(type(row["id"]), int)

    def test_no_hand_entered_verdict_keys(self):
        for key in keys(self.record):
            if key != "power_check_passed":
                self.assertIsNone(
                    re.search(r"verdict|pass|fail|grade|result", key, re.IGNORECASE), key
                )
