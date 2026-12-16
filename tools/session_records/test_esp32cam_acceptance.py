import json
import re
import unittest
from pathlib import Path

LABELS = ["red", "green", "blue", "yellow"]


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


def run_set():
    return blank(
        "false_positive_count empty_workspace_object_count",
        correct_counts=dict.fromkeys(LABELS), notes="",
    )


class Esp32CamAcceptanceTemplateTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("esp32cam_acceptance.template.json")
        self.record = json.loads(path.read_text(encoding="utf-8"))

    def test_exact_template_fields_and_defaults(self):
        self.assertIs(type(self.record["schema_version"]), int)
        self.assertEqual(self.record, {
            "schema": "esp32cam_acceptance",
            "schema_version": 1,
            "session": blank(
                "date firmware_git_hash host_software_git_hash supply_used pins_under_load_v",
                notes="",
            ),
            "preconditions": blank(
                "own_regulated_5v_supply firmware_flashed host_and_camera_same_wifi "
                "board_in_printed_case_on_pan_tilt_holder asymmetric_marker_placed",
                expected_framesize="VGA",
            ),
            "a_bring_up": {
                "status": blank("http_status framesize"),
                "capture": blank(
                    "http_status width_px height_px mean_brightness decodes_at_expected_dimensions "
                    "neither_uniformly_dark_nor_blown_out marker_orientation_correct "
                    "no_gross_color_corruption"
                ),
                "problem_step": None,
                "notes": "",
            },
            "b_reliability": blank(
                "attempts successes hang_observed longest_response_s uptime_before_ms uptime_after_ms",
                error_counts=blank("http_503 timeout undecodable"), notes="",
            ),
            "c_reconnect": blank(
                "drop_duration_s recovery_s recovered_without_power_cycle ip_before ip_after "
                "uptime_before_ms uptime_after_ms uptime_kept_increasing",
                notes="",
            ),
            "d_stale_frame": blank(
                "reference_mean_brightness covered_mean_brightness uncovered_mean_brightness "
                "covered_frame_dark uncovered_frame_matches_live_scene",
                notes="",
            ),
            "e_detection": {
                "lamps_on": None,
                "daylight": None,
                "objects": [blank("marked_x_mm marked_y_mm", label=label) for label in LABELS],
                "initial_run_set": run_set(),
                "tuning_performed": None,
                "frozen_repeat": run_set(),
                "final_hsv_ranges": None,
                "notes": "",
            },
            "f_calibration": blank(
                "calibration_file pole_segment_count pan_angle_deg tilt_angle_deg framesize",
                check_points=[
                    blank(
                        "measured_x_mm measured_y_mm reported_x_mm reported_y_mm",
                        id=f"check_{number}", notes="",
                    )
                    for number in range(1, 5)
                ],
                notes="",
            ),
            "attachments": blank(
                "a_capture_file d_reference_frame_file d_covered_frame_file d_uncovered_frame_file"
            ),
            "notes": "",
        })

    def test_no_hand_entered_verdict_keys(self):
        for key in keys(self.record):
            self.assertIsNone(re.search(r"verdict|pass|fail|grade|result", key, re.IGNORECASE), key)


if __name__ == "__main__":
    unittest.main()
