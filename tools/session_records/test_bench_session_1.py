import json
import re
import unittest
from pathlib import Path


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


class BenchSessionTemplateTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("bench_session_1.template.json")
        self.record = json.loads(path.read_text(encoding="utf-8"))

    def test_exact_template_fields_and_defaults(self):
        joints = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper"]
        self.assertIs(type(self.record["schema_version"]), int)
        self.assertEqual(self.record, {
            "schema": "bench_session_1",
            "schema_version": 2,
            "session": blank("date host_software_git_hash bridge_firmware_git_hash", notes=""),
            "prerequisites": blank(
                "adapter_3v3_confirmed adapter_mode psu_unloaded_v polarity_confirmed "
                "single_servo_current_limit_a bridge_pico_flashed_and_labelled"
            ),
            "servos": [
                blank(
                    "c001_7_4v_marking default_id_ping hand_turn_readback_smooth "
                    "commanded_motion_observed goal_position_ticks readback_position_ticks "
                    "readback_within_few_ticks "
                    "plus_20_deg_direction assigned_id_ping old_id_silent center_marked labelled",
                    id=servo_id, joint=joint, notes="",
                )
                for servo_id, joint in enumerate(joints, 1)
            ],
            "full_bus": blank("ping_ids sync_read_six_sane checksum_error_count", notes=""),
            "power": blank(
                "source source_a_no_load_setpoint_v current_limit_a far_end_b_no_load_v "
                "load_duration_s load_axes far_end_b_min_under_load_v ping_ids_before "
                "ping_ids_after servo_resets_observed lost_ping_response_count voltage_error_bit_seen "
                "constant_current_entered source_a_start_v source_a_end_v heat_check_clear",
                notes="",
            ),
            "step_3": blank("run exit_code wall_time_s stdout_file", arrival_timeouts=[], settling_notes=""),
            "stop_conditions": blank(
                "servo_hot_to_touch psu_current_limiting_without_commanded_load "
                "voltage_error_outside_load_gate servo_silent_after_id_write", notes="",
            ),
            "attachments": blank("phase_a_photo_file chain_layout_photo_file"),
            "notes": "",
        })
        for servo in self.record["servos"]:
            self.assertIs(type(servo["id"]), int)

    def test_no_hand_entered_verdict_keys(self):
        for key in keys(self.record):
            self.assertIsNone(re.search(r"verdict|pass|fail|grade", key, re.IGNORECASE), key)
