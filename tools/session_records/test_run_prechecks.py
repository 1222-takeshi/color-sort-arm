import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

DIRECTORY = Path(__file__).parent
SCRIPT = DIRECTORY / "run_prechecks.py"

if str(DIRECTORY) not in sys.path:
    sys.path.insert(0, str(DIRECTORY))

import grade_bench_session_1 as bench_grader  # noqa: E402
import grade_calibration_first_motion as calibration_grader  # noqa: E402
import grade_esp32cam_acceptance as esp32cam_grader  # noqa: E402
import record_bench_session_1 as bench_recorder  # noqa: E402
import record_calibration_first_motion as calibration_recorder  # noqa: E402
import record_esp32cam_acceptance as esp32cam_recorder  # noqa: E402
import run_prechecks  # noqa: E402

BENCH_PASS = ["y", "1", "7.40", "y", "1", "y"]
ESP32CAM_PASS = ["y", "y", "y", "y", "y"]
CALIBRATION_PASS = ["y", "y", "y", "bench PSU 7.4V"]
ALL_PASS = BENCH_PASS + ESP32CAM_PASS + CALIBRATION_PASS


def joined(lines):
    return "".join(f"{line}\n" for line in lines)


def run_inline(lines=(), **kwargs):
    out, err = io.StringIO(), io.StringIO()
    stdin = lines if hasattr(lines, "readline") else io.StringIO(joined(lines))
    code = run_prechecks.run_prechecks(stdin=stdin, stdout=out, stderr=err, **kwargs)
    return code, out.getvalue(), err.getvalue()


class RunPrechecksTest(unittest.TestCase):
    def test_all_ready_in_order_and_never_writes_files(self):
        with mock.patch.object(bench_recorder, "save_record", side_effect=AssertionError("must not write")), \
                mock.patch.object(bench_recorder, "write_atomic", side_effect=AssertionError("must not write")):
            code, out, err = run_inline(ALL_PASS)

        self.assertEqual(code, 0, err + out)
        self.assertEqual(err, "")
        bench_pos = out.index("[1/3] bench:")
        esp_pos = out.index("[2/3] esp32cam:")
        cal_pos = out.index("[3/3] calibration:")
        self.assertLess(bench_pos, esp_pos)
        self.assertLess(esp_pos, cal_pos)

        self.assertIn("| bench | READY | PASS | 6 | 0 | 0 |", out)
        self.assertIn("| esp32cam | READY | PASS | 6 | 0 | 0 |", out)
        self.assertIn("| calibration | READY | PASS | 4 | 0 | 0 |", out)
        self.assertIn("**Overall: READY (PASS)**", out)

    def test_not_ready_fail_continues_all_stages_and_overrides_incomplete(self):
        answers = (
            ["n", "1", "7.40", "y", "1", "y"]  # bench: adapter_3v3_confirmed fails
            + ESP32CAM_PASS
            + ["", "", "", ""]  # calibration: all skipped (incomplete)
        )
        code, out, err = run_inline(answers)

        self.assertEqual(code, 1, err + out)
        self.assertIn("[1/3] bench:", out)
        self.assertIn("[2/3] esp32cam:", out)
        self.assertIn("[3/3] calibration:", out)
        self.assertIn("| bench | NOT READY | FAIL | 5 | 1 | 0 |", out)
        self.assertIn("| esp32cam | READY | PASS | 6 | 0 | 0 |", out)
        self.assertIn("| calibration | NOT READY | INCOMPLETE | 0 | 0 | 4 |", out)
        self.assertIn("**Overall: NOT READY (FAIL)**", out)

    def test_incomplete_on_skipped_fields_and_early_quit_or_eof(self):
        with self.subTest("all skipped"):
            code, out, err = run_inline([""] * len(ALL_PASS))
            self.assertEqual(code, 3, err + out)
            self.assertIn("| bench | NOT READY | INCOMPLETE | 0 | 0 | 6 |", out)
            self.assertIn("| esp32cam | NOT READY | INCOMPLETE | 1 | 0 | 5 |", out)
            self.assertIn("| calibration | NOT READY | INCOMPLETE | 0 | 0 | 4 |", out)
            self.assertIn("**Overall: NOT READY (INCOMPLETE)**", out)

        with self.subTest("quit mid esp32cam"):
            code, out, err = run_inline(BENCH_PASS + ["y", "q"])
            self.assertEqual(code, 3, err + out)
            self.assertNotIn("[3/3] calibration:", out)
            self.assertIn("| bench | READY | PASS | 6 | 0 | 0 |", out)
            self.assertIn("| esp32cam | NOT READY | INCOMPLETE | 2 | 0 | 4 |", out)
            self.assertIn("| calibration | NOT READY | INCOMPLETE | 0 | 0 | 4 |", out)
            self.assertIn("**Overall: NOT READY (INCOMPLETE)**", out)

        with self.subTest("eof after bench failure preserves fail precedence"):
            code, out, err = run_inline(["n", "1", "7.40", "y", "1", "y"])
            self.assertEqual(code, 1, err + out)
            self.assertIn("| bench | NOT READY | FAIL | 5 | 1 | 0 |", out)
            self.assertIn("| esp32cam | NOT READY | INCOMPLETE | 1 | 0 | 5 |", out)
            self.assertIn("**Overall: NOT READY (FAIL)**", out)

    def test_keyboard_interrupt_returns_130_without_traceback(self):
        fake_in = mock.Mock()
        fake_in.readline.side_effect = ["y\n", KeyboardInterrupt]
        code, out, err = run_inline(fake_in)
        self.assertEqual(code, 130, err + out)
        self.assertIn("Ctrl+C", out)
        self.assertNotIn("Traceback", err + out)

    def test_invalid_inputs_reuse_recorder_validation_and_reprompt(self):
        answers = (
            ["maybe", "y", "9", "1", "-1", "7.40", "y", "1", "y"]
            + ["bad", "y", "y", "y", "y", "y"]
            + ["nope", "y", "y", "y", "bench PSU 7.4V"]
        )
        code, out, err = run_inline(answers)
        self.assertEqual(code, 0, err + out)
        self.assertEqual(out.count("無効な入力"), 5)
        self.assertIn("**Overall: READY (PASS)**", out)

    def test_delegates_to_existing_recorders_and_graders_in_order(self):
        self.assertEqual([s.name for s in run_prechecks.STAGES], ["bench", "esp32cam", "calibration"])
        self.assertIs(run_prechecks.STAGES[0].prompt, bench_recorder.prompt_prerequisites)
        self.assertIs(run_prechecks.STAGES[0].grade, bench_grader.grade_prerequisites)
        self.assertIs(run_prechecks.STAGES[1].prompt, esp32cam_recorder.prompt_preconditions)
        self.assertIs(run_prechecks.STAGES[1].grade, esp32cam_grader.grade_preconditions)
        self.assertIs(run_prechecks.STAGES[2].prompt, calibration_recorder.prompt_prerequisites)
        self.assertIs(run_prechecks.STAGES[2].grade, calibration_grader.grade_prerequisites)

        calls = []

        def spy(name, fn):
            def wrapper(*args, **kwargs):
                calls.append(name)
                return fn(*args, **kwargs)
            return wrapper

        stages = (
            run_prechecks.PrecheckStage(
                "bench",
                run_prechecks.STAGES[0].heading,
                bench_recorder.load_template,
                bench_recorder.load_record_strict,
                bench_recorder.merge_with_template,
                spy("prompt:bench", bench_recorder.prompt_prerequisites),
                spy("grade:bench", bench_grader.grade_prerequisites),
            ),
            run_prechecks.PrecheckStage(
                "esp32cam",
                run_prechecks.STAGES[1].heading,
                esp32cam_recorder.load_template,
                esp32cam_recorder.load_record_strict,
                esp32cam_recorder.merge_with_template,
                spy("prompt:esp32cam", esp32cam_recorder.prompt_preconditions),
                spy("grade:esp32cam", esp32cam_grader.grade_preconditions),
            ),
            run_prechecks.PrecheckStage(
                "calibration",
                run_prechecks.STAGES[2].heading,
                calibration_recorder.load_template,
                calibration_recorder.load_record,
                calibration_recorder.merge_with_template,
                spy("prompt:calibration", calibration_recorder.prompt_prerequisites),
                spy("grade:calibration", calibration_grader.grade_prerequisites),
            ),
        )
        code, out, err = run_inline(ALL_PASS, stages=stages)
        self.assertEqual(code, 0, err + out)
        self.assertEqual(calls, [
            "prompt:bench", "prompt:esp32cam", "prompt:calibration",
            "grade:bench", "grade:esp32cam", "grade:calibration",
        ])

    def test_fake_stage_criteria_directly_drive_readiness_verdict(self):
        order = []

        def make_stage(name, rows):
            def prompt(prompter, record, *, heading):
                order.append(("prompt", name))
                record["prompted"] = True

            def grade(record):
                order.append(("grade", name))
                return list(rows)

            return run_prechecks.PrecheckStage(
                name, name, dict, lambda p: {}, lambda r: r, prompt, grade,
            )

        stages = (
            make_stage("bench", [("Prerequisites / fake", "PASS", "ok")]),
            make_stage("esp32cam", [("Preconditions / fake", "FAIL", "injected failure")]),
            make_stage("calibration", [("Prerequisites / fake", "PASS", "ok")]),
        )
        code, out, err = run_inline((), stages=stages)
        self.assertEqual(code, 1, err + out)
        self.assertEqual(order, [
            ("prompt", "bench"), ("prompt", "esp32cam"), ("prompt", "calibration"),
            ("grade", "bench"), ("grade", "esp32cam"), ("grade", "calibration"),
        ])
        self.assertIn("| esp32cam | NOT READY | FAIL | 0 | 1 | 0 |", out)
        self.assertIn("injected failure", out)
        self.assertIn("**Overall: NOT READY (FAIL)**", out)

    def test_preloaded_records_are_read_only_and_support_no_prompt_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bench = bench_recorder.load_template()
            bench["prerequisites"].update(
                adapter_3v3_confirmed=True,
                adapter_mode="uart",
                psu_unloaded_v=7.4,
                polarity_confirmed=True,
                single_servo_current_limit_a=1,
                bridge_pico_flashed_and_labelled=None,  # one missing field
            )
            esp = esp32cam_recorder.load_template()
            esp["preconditions"].update(
                own_regulated_5v_supply=True,
                firmware_flashed=True,
                host_and_camera_same_wifi=True,
                board_in_printed_case_on_pan_tilt_holder=True,
                asymmetric_marker_placed=True,
            )
            cal = calibration_recorder.load_template()
            cal["prerequisites"].update(
                bring_up_done=True,
                power_check_passed=True,
                tools_ready=True,
                supply_used="bench PSU 7.4V",
            )

            bench_path = root / "bench.json"
            esp_path = root / "esp.json"
            cal_path = root / "cal.json"
            for path, data in ((bench_path, bench), (esp_path, esp), (cal_path, cal)):
                path.write_text(json.dumps(data), encoding="utf-8")
            before = {p: p.read_bytes() for p in (bench_path, esp_path, cal_path)}
            records = {"bench": bench_path, "esp32cam": esp_path, "calibration": cal_path}

            # --no-prompt evaluates without reading stdin.
            code, out, err = run_inline((), records=records, no_prompt=True)
            self.assertEqual(code, 3, err + out)
            self.assertIn("| bench | NOT READY | INCOMPLETE | 5 | 0 | 1 |", out)
            self.assertIn("| esp32cam | READY | PASS | 6 | 0 | 0 |", out)
            self.assertIn("| calibration | READY | PASS | 4 | 0 | 0 |", out)
            self.assertIn("**Overall: NOT READY (INCOMPLETE)**", out)

            # Interactive dry completion prompts only the 1 missing field and never mutates disk.
            code, out, err = run_inline(["y"], records=records)
            self.assertEqual(code, 0, err + out)
            self.assertIn("**Overall: READY (PASS)**", out)
            for path, raw in before.items():
                self.assertEqual(path.read_bytes(), raw)

            # Non-VGA precondition in esp32cam record is caught by existing grader.
            esp["preconditions"]["expected_framesize"] = "QVGA"
            esp_path.write_text(json.dumps(esp), encoding="utf-8")
            code, out, err = run_inline((), records=records, no_prompt=True)
            self.assertEqual(code, 1, err + out)
            self.assertIn("| esp32cam | NOT READY | FAIL | 5 | 1 | 0 |", out)
            self.assertIn("**Overall: NOT READY (FAIL)**", out)

            # A missing frame size can be supplied without changing the source record.
            esp["preconditions"]["expected_framesize"] = None
            esp_path.write_text(json.dumps(esp), encoding="utf-8")
            before = esp_path.read_bytes()
            code, out, err = run_inline(["y", "vga"], records=records)
            self.assertEqual(code, 0, err + out)
            self.assertIn("| esp32cam | READY | PASS | 6 | 0 | 0 |", out)
            self.assertEqual(esp_path.read_bytes(), before)

            # Recorded values rejected by the bench prompts cannot pass dry grading.
            bench["prerequisites"].update(psu_unloaded_v=-7.4, single_servo_current_limit_a=-1)
            bench_path.write_text(json.dumps(bench), encoding="utf-8")
            code, out, err = run_inline((), records=records, no_prompt=True)
            self.assertEqual(code, 1, err + out)
            self.assertIn("| bench | NOT READY | FAIL | 3 | 2 | 1 |", out)
            self.assertIn("**Overall: NOT READY (FAIL)**", out)

            # Wrong schema file fails before prompting with exit code 2.
            bad_records = {"bench": esp_path}
            code, out, err = run_inline(ALL_PASS, records=bad_records)
            self.assertEqual(code, 2, err + out)
            self.assertEqual(out, "")
            self.assertIn("bench", err)
            self.assertNotIn("Traceback", err)

            # Missing file fails cleanly with exit code 2.
            code, out, err = run_inline((), records={"calibration": root / "missing.json"})
            self.assertEqual(code, 2)
            self.assertIn("calibration", err)
            self.assertNotIn("Traceback", err)

    def test_rejects_device_paths_before_loading_records(self):
        for stage in run_prechecks.STAGES:
            with self.subTest(stage=stage.name):
                code, out, err = run_inline(records={stage.name: Path(os.devnull)}, no_prompt=True)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn(f"({stage.name}): Expected a regular JSON record file", err)

    def test_cli_isolated_start_and_no_files_created(self):
        help_res = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "--help"],
            capture_output=True, text=True,
        )
        self.assertEqual(help_res.returncode, 0, help_res.stderr)

        no_prompt_res = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "--no-prompt"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(no_prompt_res.returncode, 3, no_prompt_res.stderr + no_prompt_res.stdout)
        self.assertIn("**Overall: NOT READY (INCOMPLETE)**", no_prompt_res.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(
                [sys.executable, "-I", "-B", str(SCRIPT)],
                input=joined(ALL_PASS),
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("**Overall: READY (PASS)**", res.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
