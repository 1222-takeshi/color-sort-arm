from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import grade_esp32cam_acceptance as grader

TEMPLATE = Path(__file__).with_name("esp32cam_acceptance.template.json")


class PassingACRecordTestCase(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.record["preconditions"].update(
            own_regulated_5v_supply=True, firmware_flashed=True, host_and_camera_same_wifi=True,
            board_in_printed_case_on_pan_tilt_holder=True, asymmetric_marker_placed=True,
        )
        self.record["a_bring_up"]["status"].update(http_status=200, framesize="VGA")
        self.record["a_bring_up"]["capture"].update(
            http_status=200, width_px=640, height_px=480, mean_brightness=128.5,
            decodes_at_expected_dimensions=True, neither_uniformly_dark_nor_blown_out=True,
            marker_orientation_correct=True, no_gross_color_corruption=True,
        )
        self.record["a_bring_up"]["problem_step"] = []
        self.record["b_reliability"].update(
            attempts=50, successes=50,
            error_counts={"http_503": 0, "timeout": 0, "undecodable": 0},
            hang_observed=False, longest_response_s=0.45,
            uptime_before_ms=10000, uptime_after_ms=61000,
        )
        self.record["c_reconnect"].update(
            drop_duration_s=30, recovery_s=12.5, recovered_without_power_cycle=True,
            ip_before="192.168.1.40", ip_after="192.168.1.40",
            uptime_before_ms=62000, uptime_after_ms=105000, uptime_kept_increasing=True,
        )


class Esp32CamAcceptanceGraderACTest(PassingACRecordTestCase):
    def by_check(self, rows):
        return {check: (result, details) for check, result, details in rows}

    def assert_all_pass(self, rows):
        results = {result for _, result, _ in rows}
        self.assertLessEqual(results, {"PASS", "REPORT ONLY"})
        self.assertIn("PASS", results)

    def test_passing_record_and_report_only_sanitization(self):
        self.record["session"].update(
            date="2026-12-10", supply_used="5V|bench\nsupply",
            pins_under_load_v=None, notes="note|with\npipe",
        )
        self.record["attachments"]["a_capture_file"] = "dir/a|b\nc.jpg"
        self.record["a_bring_up"].update(problem_step=[2], notes="fixed|fpc\nseat")
        self.record["a_bring_up"]["capture"].update(width_px=320, height_px=240, mean_brightness=0)
        self.record["b_reliability"].update(longest_response_s=8.5, notes="slow|frame")
        self.record["c_reconnect"].update(drop_duration_s=15, notes="moved|out")
        self.record["notes"] = "top|level\nnote"

        rows = grader.grade_a_to_c(self.record)
        self.assertIsInstance(rows, list)
        self.assert_all_pass(rows)
        table = self.by_check(rows)
        self.assertEqual(table["Session"][0], "REPORT ONLY")
        self.assertEqual(table["Attachments"][0], "REPORT ONLY")
        self.assertEqual(table["A / problem step"], ("PASS", "[2]"))
        for row in rows:
            for cell in row:
                self.assertNotIn("|", cell)
                self.assertNotIn("\n", cell)
                self.assertNotIn("192.168.1.40", cell)
                self.assertNotIn("note", cell.lower())

    def test_b_and_c_boundaries_and_reboot_pass(self):
        self.record["session"]["pins_under_load_v"] = Decimal("5.01")
        self.record["b_reliability"].update(successes=49, uptime_after_ms=10000)
        self.record["c_reconnect"].update(
            recovery_s=Decimal("60.0"), ip_after="192.168.1.41",
            uptime_before_ms=90000, uptime_after_ms=4000, uptime_kept_increasing=False,
        )
        rows = grader.grade_a_to_c(self.record)
        self.assert_all_pass(rows)
        table = self.by_check(rows)
        self.assertIn("reboot", table["C / uptime kept increasing"][1])
        self.assertNotIn("192.168.1.41", table["C / ip after"][1])

    def test_failures_and_unrecovered_c(self):
        for target, field, bad in (
            (self.record["preconditions"], "own_regulated_5v_supply", False),
            (self.record["preconditions"], "expected_framesize", "QVGA|bad\n"),
            (self.record["a_bring_up"]["status"], "http_status", 503),
            (self.record["a_bring_up"]["status"], "framesize", "SVGA"),
            (self.record["a_bring_up"]["capture"], "http_status", 500),
            (self.record["a_bring_up"]["capture"], "decodes_at_expected_dimensions", False),
            (self.record["a_bring_up"]["capture"], "neither_uniformly_dark_nor_blown_out", False),
            (self.record["a_bring_up"]["capture"], "marker_orientation_correct", False),
            (self.record["a_bring_up"]["capture"], "no_gross_color_corruption", False),
            (self.record["b_reliability"], "attempts", 49),
            (self.record["b_reliability"], "successes", 48),
            (self.record["b_reliability"], "successes", 51),
            (self.record["b_reliability"], "hang_observed", True),
            (self.record["b_reliability"], "uptime_after_ms", 9999),
            (self.record["c_reconnect"], "recovery_s", 60.01),
            (self.record["c_reconnect"], "recovery_s", Decimal("60.000001")),
            (self.record["c_reconnect"], "ip_before", "  "),
        ):
            with self.subTest(field=field, bad=bad):
                original = target[field]
                target[field] = bad
                rows = grader.grade_a_to_c(self.record)
                self.assertIn("FAIL", {result for _, result, _ in rows})
                self.assertTrue(all("|" not in d and "\n" not in d for _, _, d in rows))
                target[field] = original

        self.record["c_reconnect"].update(recovered_without_power_cycle=False, recovery_s=None)
        rows = grader.grade_a_to_c(self.record)
        self.assertEqual(self.by_check(rows)["C / recovered without power cycle"][0], "FAIL")
        self.assertNotIn("INCOMPLETE", {result for _, result, _ in rows})

    def test_incomplete(self):
        blank_results = {r for _, r, _ in grader.grade_a_to_c(json.loads(TEMPLATE.read_text()))}
        self.assertIn("INCOMPLETE", blank_results)
        self.assertNotIn("FAIL", blank_results)
        for target, field in (
            (self.record["a_bring_up"], "problem_step"),
            (self.record["b_reliability"], "attempts"),
            (self.record["c_reconnect"], "recovery_s"),
            (self.record["c_reconnect"], "uptime_kept_increasing"),
        ):
            with self.subTest(field=field):
                original = target[field]
                target[field] = None
                results = {result for _, result, _ in grader.grade_a_to_c(self.record)}
                self.assertIn("INCOMPLETE", results)
                self.assertNotIn("FAIL", results)
                target[field] = original
        del self.record["a_bring_up"]["status"]
        self.assertIn("INCOMPLETE", {r for _, r, _ in grader.grade_a_to_c(self.record)})

    def test_malformed(self):
        for bad_record in ([], {"schema": "other", "schema_version": 1}):
            with self.assertRaises(ValueError):
                grader.grade_a_to_c(bad_record)
        for target, field, bad in (
            (self.record, "schema_version", 2),
            (self.record, "schema_version", True),
            (self.record, "preconditions", []),
            (self.record, "notes", 123),
            (self.record["session"], "pins_under_load_v", True),
            (self.record["session"], "pins_under_load_v", float("nan")),
            (self.record["attachments"], "a_capture_file", 1),
            (self.record["a_bring_up"], "status", None),
            (self.record["a_bring_up"]["status"], "http_status", True),
            (self.record["a_bring_up"]["capture"], "width_px", 0),
            (self.record["a_bring_up"]["capture"], "height_px", 480.0),
            (self.record["a_bring_up"]["capture"], "mean_brightness", float("inf")),
            (self.record["a_bring_up"], "problem_step", [1, 1]),
            (self.record["a_bring_up"], "problem_step", [3]),
            (self.record["a_bring_up"], "problem_step", [True]),
            (self.record["b_reliability"], "attempts", -1),
            (self.record["b_reliability"], "successes", True),
            (self.record["b_reliability"]["error_counts"], "http_503", -1),
            (self.record["b_reliability"], "longest_response_s", -0.1),
            (self.record["b_reliability"], "uptime_before_ms", -1),
            (self.record["c_reconnect"], "drop_duration_s", Decimal("-1")),
            (self.record["c_reconnect"], "recovery_s", Decimal("NaN")),
            (self.record["c_reconnect"], "uptime_after_ms", False),
            (self.record["c_reconnect"], "ip_before", 123),
        ):
            with self.subTest(field=field, bad=bad):
                original = target[field]
                target[field] = bad
                with self.assertRaises(ValueError):
                    grader.grade_a_to_c(self.record)
                target[field] = original


class FullPassingRecordTestCase(PassingACRecordTestCase):
    def setUp(self):
        super().setUp()
        self.stale = self.record["d_stale_frame"]
        self.stale.update(
            reference_mean_brightness=120, covered_mean_brightness=3,
            uncovered_mean_brightness=118, covered_frame_dark=True,
            uncovered_frame_matches_live_scene=True,
        )
        self.detection = self.record["e_detection"]
        self.detection.update(lamps_on="lamp|one\n", daylight=False, tuning_performed=False)
        for obj in self.detection["objects"]:
            obj.update(marked_x_mm=10, marked_y_mm=-20)
        self.initial = self.detection["initial_run_set"]
        self.initial.update(false_positive_count=0, empty_workspace_object_count=0)
        self.counts = self.initial["correct_counts"]
        self.counts.update(dict.fromkeys(self.counts, 9))
        self.calibration = self.record["f_calibration"]
        self.calibration.update(
            calibration_file="pose|one\n.json", pole_segment_count=1,
            pan_angle_deg=0, tilt_angle_deg=-15, framesize="VGA",
        )
        self.points = self.calibration["check_points"]
        for point in self.points:
            point.update(measured_x_mm=0, measured_y_mm=0, reported_x_mm=3, reported_y_mm=4)
        self.points[0]["id"] = "point|one\n"


class Esp32CamAcceptanceGraderTest(FullPassingRecordTestCase):
    def test_full_pass_and_safe_rows(self):
        rows, verdict = grader.grade(self.record)
        self.assertEqual(verdict, "PASS")
        for row in rows:
            for cell in row:
                self.assertNotIn("|", cell)
                self.assertNotIn("\n", cell)

    def test_failed_observations(self):
        for target, key, value in (
            (self.stale, "covered_frame_dark", False),
            (self.stale, "uncovered_frame_matches_live_scene", False),
            (self.detection, "lamps_on", " "),
            (self.counts, "red", 8),
            (self.initial, "false_positive_count", 1),
            (self.initial, "empty_workspace_object_count", 1),
            (self.calibration, "pole_segment_count", 0),
            (self.calibration, "framesize", "QVGA"),
            (self.calibration, "check_points", self.points[:3]),
            (self.points[0], "reported_x_mm", Decimal("3.00000000000000000000000000001")),
        ):
            with self.subTest(key=key):
                original = target[key]
                target[key] = value
                self.assertEqual(grader.grade(self.record)[1], "FAIL")
                target[key] = original

    def test_incomplete_and_precedence(self):
        self.assertEqual(grader.grade(json.loads(TEMPLATE.read_text()))[1], "INCOMPLETE")
        del self.stale["covered_mean_brightness"]
        self.assertEqual(grader.grade(self.record)[1], "INCOMPLETE")
        self.stale["covered_frame_dark"] = False
        rows, verdict = grader.grade(self.record)
        self.assertEqual(verdict, "FAIL")
        self.assertIn("INCOMPLETE", {result for _, result, _ in rows})

    def test_tuned_run_and_hsv_validation(self):
        bounds = dict(lower=[0, 0, 0], upper=[179, 255, 255])
        ranges = {label: [bounds.copy()] for label in self.counts}
        self.detection.update(
            tuning_performed=True, final_hsv_ranges=ranges,
            frozen_repeat=dict(self.initial, correct_counts=self.counts.copy()),
        )
        self.counts["red"] = 8
        rows, verdict = grader.grade(self.record)
        self.assertEqual(verdict, "PASS")
        self.assertTrue(any(result == "REPORT ONLY" and "FAIL" in details
                            for _, result, details in rows))
        self.counts["red"] = None
        self.assertEqual(grader.grade(self.record)[1], "INCOMPLETE")
        self.counts["red"] = 8
        self.detection["frozen_repeat"]["correct_counts"]["blue"] = 8
        self.assertEqual(grader.grade(self.record)[1], "FAIL")
        self.detection["frozen_repeat"]["correct_counts"]["blue"] = 9
        ranges["red"][0]["upper"] = [180, 255, 255]
        self.assertEqual(grader.grade(self.record)[1], "FAIL")
        ranges["red"][0].update(lower=[10, 0, 0], upper=[9, 255, 255])
        self.assertEqual(grader.grade(self.record)[1], "FAIL")
        for upper in ([True, 255, 255], [179, 255], "179,255,255"):
            with self.subTest(upper=upper), self.assertRaises(ValueError):
                ranges["red"][0]["upper"] = upper
                grader.grade(self.record)
        self.detection["final_hsv_ranges"] = None
        self.assertEqual(grader.grade(self.record)[1], "INCOMPLETE")
        self.detection["tuning_performed"] = None
        self.assertEqual(grader.grade(self.record)[1], "INCOMPLETE")

    def test_malformed(self):
        for target, key, value in (
            (self.record, "d_stale_frame", []),
            (self.stale, "covered_mean_brightness", True),
            (self.stale, "uncovered_mean_brightness", Decimal("Infinity")),
            (self.detection, "daylight", "false"),
            (self.detection["objects"][0], "label", "green"),
            (self.counts, "red", 11),
            (self.initial, "false_positive_count", -1),
            (self.points[0], "id", self.points[1]["id"]),
            (self.points[0], "reported_y_mm", False),
        ):
            with self.subTest(key=key):
                original = target[key]
                target[key] = value
                with self.assertRaises(ValueError):
                    grader.grade(self.record)
                target[key] = original

    def test_cli(self):
        success = json.dumps(self.record)
        just_above = success.replace('"reported_x_mm": 3', '"reported_x_mm": 3.00000000000000000000000000001')
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            record_file = Path(directory) / "record.json"
            for source, code, verdict in (
                (success, 0, "PASS"),
                (just_above, 1, "FAIL"),
                (TEMPLATE.read_text(), 3, "INCOMPLETE"),
                ('{"key": NaN}', 2, None),
                ('{"key": 1, "key": 2}', 2, None),
            ):
                with self.subTest(code=code, verdict=verdict):
                    record_file.write_text(source, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, grader.__file__, str(record_file)],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(result.returncode, code, result.stderr)
                    if verdict is None:
                        self.assertIn("Input error", result.stderr)
                        self.assertEqual(result.stdout, "")
                    else:
                        self.assertIn("| Check | Result | Details |", result.stdout)
                        self.assertIn(f"Overall: {verdict}", result.stdout)
                        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
