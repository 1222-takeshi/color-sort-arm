import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


DIRECTORY = Path(__file__).parent
IDS = list(range(1, 7))


class BenchSessionGraderTest(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((DIRECTORY / "bench_session_1.template.json").read_text())
        self.record["prerequisites"].update(
            adapter_3v3_confirmed=True, adapter_mode="uart", psu_unloaded_v=7.4,
            polarity_confirmed=True, single_servo_current_limit_a=1,
            bridge_pico_flashed_and_labelled=True,
        )
        for servo in self.record["servos"]:
            servo.update(
                c001_7_4v_marking=True, default_id_ping=True, hand_turn_readback_smooth=True,
                commanded_motion_observed=True, readback_within_few_ticks=True,
                goal_position_ticks=2048, readback_position_ticks=2050,
                plus_20_deg_direction="CW", assigned_id_ping=True, center_marked=True,
                labelled=True, old_id_silent=True if servo["id"] != 1 else None,
            )
        self.record["full_bus"].update(
            ping_ids=IDS, sync_read_six_sane=True, checksum_error_count=0,
        )
        self.record["power"].update(
            source="bench_psu", source_a_no_load_setpoint_v=7.4, current_limit_a=8,
            far_end_b_no_load_v=7.35, load_duration_s=30, load_axes=["elbow", "base", "shoulder"],
            far_end_b_min_under_load_v=6.8, ping_ids_before=IDS[::-1], ping_ids_after=IDS,
            servo_resets_observed=False, lost_ping_response_count=0, voltage_error_bit_seen=False,
            constant_current_entered=False, source_a_start_v=7.4, source_a_end_v=7.5,
            heat_check_clear=True,
        )
        for key in self.record["stop_conditions"].keys() - {"notes"}:
            self.record["stop_conditions"][key] = False

    def grade(self, code, verdict=None, raw=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            path.write_text(json.dumps(self.record) if raw is None else raw, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(DIRECTORY / "grade_bench_session_1.py"), str(path)],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, code, result.stderr)
        if verdict:
            self.assertIn("| Check | Result | Details |", result.stdout)
            self.assertTrue(result.stdout.rstrip().endswith(f"**Overall: {verdict}**"))
        else:
            self.assertEqual(result.stdout, "")
            self.assertIn("Input error", result.stderr)
        return result.stdout

    def test_inclusive_boundaries(self):
        self.assertIn("delta 2 ticks", self.grade(0, "PASS"))
        self.record["power"]["far_end_b_no_load_v"] = 7.45
        self.record["power"].update(source_a_start_v=7.5, source_a_end_v=7.4)
        self.grade(0, "PASS")
        self.record["servos"][0]["readback_position_ticks"] = 2000
        self.assertIn("delta 48 ticks", self.grade(0, "PASS"))

    def test_drift_just_above_boundary(self):
        raw = json.dumps(self.record).replace(
            '"source_a_end_v": 7.5', '"source_a_end_v": 7.50000000000000000000000000001',
        )
        self.grade(1, "FAIL", raw=raw)

    def test_failures(self):
        for section, field, bad in (
            ("full_bus", "sync_read_six_sane", False),
            ("full_bus", "ping_ids", [1, 2, 3, 4, 5, 7]),
            ("power", "constant_current_entered", True),
            ("power", "far_end_b_no_load_v", 7.46),
            ("power", "far_end_b_min_under_load_v", 6.79),
            ("power", "load_duration_s", 29.99),
            ("power", "load_axes", ["base", "shoulder", "wrist_roll"]),
            ("power", "source_a_end_v", 7.51),
            ("power", "lost_ping_response_count", 1),
        ):
            with self.subTest(field=field):
                original = self.record[section][field]
                self.record[section][field] = bad
                self.assertIn("| FAIL |", self.grade(1, "FAIL"))
                self.record[section][field] = original
        self.record["servos"][0]["readback_position_ticks"] = 2048
        self.record["servos"][0]["readback_within_few_ticks"] = False
        self.grade(1, "FAIL")

    def test_buck_chain_and_report_only_step(self):
        self.record["power"].update(
            source="buck_chain", current_limit_a=None, constant_current_entered=None,
        )
        self.record["step_3"].update(
            run=True, exit_code=1, arrival_timeouts=["shoulder"], stdout_file="a|b\nc",
        )
        output = self.grade(0, "PASS")
        self.assertIn("| Step 3 | REPORT ONLY |", output)
        self.assertIn("exit code 1", output)
        self.assertTrue(all(line.count("|") == 4 for line in output.splitlines()
                            if line.startswith("|")))

    def test_stop_overrides_incomplete(self):
        del self.record["prerequisites"]["adapter_mode"]
        self.record["servos"][2]["old_id_silent"] = None
        self.record["power"]["current_limit_a"] = None
        self.assertIn("| INCOMPLETE |", self.grade(3, "INCOMPLETE"))
        self.record["stop_conditions"]["servo_hot_to_touch"] = True
        output = self.grade(1, "FAIL")
        self.assertIn("| INCOMPLETE |", output)
        self.assertIn("| Stop conditions / servo hot to touch | FAIL | true |", output)

    def test_malformed(self):
        self.grade(2, raw="{")
        for section, field, bad in (
            (self.record, "schema_version", 1),
            (self.record, "full_bus", []),
            (self.record["servos"][0], "joint", "elbow"),
            (self.record["servos"][0], "goal_position_ticks", True),
            (self.record["servos"][0], "plus_20_deg_direction", "left"),
            (self.record["full_bus"], "ping_ids", [1, 1]),
            (self.record["full_bus"], "checksum_error_count", -1),
            (self.record["power"], "far_end_b_no_load_v", float("nan")),
            (self.record["step_3"], "exit_code", "1"),
        ):
            with self.subTest(field=field, bad=bad):
                original = section[field]
                section[field] = bad
                self.grade(2)
                section[field] = original
