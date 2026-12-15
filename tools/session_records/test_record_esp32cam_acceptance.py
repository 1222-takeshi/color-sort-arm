import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DIRECTORY = Path(__file__).parent
SCRIPT = DIRECTORY / "record_esp32cam_acceptance.py"
GRADER = DIRECTORY / "grade_esp32cam_acceptance.py"
EXPORTER = DIRECTORY / "export_esp32cam_hsv_ranges.py"
TEMPLATE = DIRECTORY / "esp32cam_acceptance.template.json"

sys.path.insert(0, str(DIRECTORY))
import record_bench_session_1 as bench_recorder  # noqa: E402
import record_esp32cam_acceptance as recorder  # noqa: E402

SESSION = ["2026-12-14", "fw1234", "host567", "専用レギュレータ 5.0V", "5.02", "テスト"]
PRECONDITIONS = ["y"] * 5
A = ["200", "vga", "200", "640", "480", "112.5", "y", "y", "y", "y", "none", ""]
B = ["50", "50", "0", "0", "0", "n", "1.8", "1000", "60000", ""]
C = ["192.168.1.50", "61000", "30", "y", "25", "192.168.1.51", "90000", "y", ""]
D = ["120", "3", "118", "y", "y", ""]
SCENE = ["天井灯のみ", "n"]
MARKS = ["10", "20", "30", "40", "50", "60", "70", "80"]
RUN_PASS = ["10", "10", "9", "10", "0", "0"]
POINTS = ["10", "10", "11", "10", "20", "20", "20", "22", "30", "30", "30", "30", "40", "40", "42", "40"]
F = ["calib.json", "3", "10", "45", "vga", *POINTS, ""]
ATTACHMENTS = ["a.jpg", "d_ref.jpg", "d_cov.jpg", "d_unc.jpg"]
NOTES = ["問題なく完了"]
HSV = [
    "0 90 70 10 255 255; 170 90 70 179 255 255",
    "40 80 60 80 255 255",
    "100 80 60 130 255 255",
    "20 80 60 35 255 255",
]


def e_section(tuned=False):
    if not tuned:
        return SCENE + MARKS + RUN_PASS + ["n", ""]
    return (SCENE + MARKS + ["5", "10", "9", "10", "0", "0"] + ["y"]
            + RUN_PASS + HSV + [""])


def full_answers(tuned=False):
    return (SESSION + PRECONDITIONS + A + B + C + D + e_section(tuned) + F
            + ATTACHMENTS + NOTES)


def joined(answers):
    return "\n".join(answers) + "\n"


class RecordEsp32camAcceptanceTest(unittest.TestCase):
    def run_cli(self, args, stdin_text=""):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=stdin_text, capture_output=True, text=True,
        )

    def run_tool(self, script, *args):
        return subprocess.run(
            [sys.executable, str(script), *map(str, args)], capture_output=True, text=True
        )

    def run_inline(self, path, answers, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        code = recorder.run_session(
            path, stdin=io.StringIO(answers if isinstance(answers, str) else joined(answers)),
            stdout=out, stderr=err, **kwargs,
        )
        return code, out.getvalue(), err.getvalue()

    def test_full_pass_flow_japanese_prompts_and_grader_agreement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.json"
            result = self.run_cli([str(path)], joined(full_answers()))
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("ESP32-CAM 受入記録ガイド", result.stdout)
            self.assertIn("**Overall: PASS**", result.stdout)

            data = json.loads(path.read_text(encoding="utf-8"))
            template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
            self.assertEqual(list(data), list(template))
            self.assertEqual(data["schema"], "esp32cam_acceptance")
            self.assertEqual(data["schema_version"], 1)
            self.assertEqual(data["a_bring_up"]["status"]["framesize"], "VGA")
            self.assertEqual(data["a_bring_up"]["problem_step"], [])
            self.assertEqual(data["b_reliability"]["longest_response_s"], 1.8)
            self.assertEqual(data["e_detection"]["lamps_on"], "天井灯のみ")
            self.assertIsNone(data["e_detection"]["frozen_repeat"]["correct_counts"]["red"])
            self.assertIsNone(data["e_detection"]["final_hsv_ranges"])
            self.assertEqual(len(data["f_calibration"]["check_points"]), 4)
            self.assertEqual(data["notes"], "問題なく完了")

            graded = self.run_tool(GRADER, path)
            self.assertEqual(graded.returncode, 0, graded.stderr)
            self.assertIn("**Overall: PASS**", graded.stdout)

    def test_tuned_flow_records_frozen_repeat_and_exportable_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tuned.json"
            result = self.run_cli([str(path)], joined(full_answers(tuned=True)))
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            data = json.loads(path.read_text(encoding="utf-8"))
            e = data["e_detection"]
            self.assertIs(e["tuning_performed"], True)
            self.assertEqual(e["initial_run_set"]["correct_counts"]["red"], 5)
            self.assertEqual(e["frozen_repeat"]["correct_counts"]["red"], 10)
            self.assertEqual(len(e["final_hsv_ranges"]["red"]), 2)
            self.assertEqual(e["final_hsv_ranges"]["blue"],
                             [{"lower": [100, 80, 60], "upper": [130, 255, 255]}])

            exported = self.run_tool(EXPORTER, path)
            self.assertEqual(exported.returncode, 0, exported.stderr)
            self.assertEqual(json.loads(exported.stdout)["yellow"][0]["upper"], [35, 255, 255])

    def test_never_overwrites_silently_and_force_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing.json"
            original = '{"sentinel": true}\n'
            path.write_text(original, encoding="utf-8")

            refused = self.run_cli([str(path)], "\n")
            self.assertEqual(refused.returncode, 2)
            self.assertIn("--resume", refused.stderr)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

            conflict = self.run_cli(["--resume", "--force", str(path)], "")
            self.assertNotEqual(conflict.returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

            forced = self.run_cli(["--force", str(path)], joined(full_answers()))
            self.assertEqual(forced.returncode, 0, forced.stderr + forced.stdout)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["schema"],
                             "esp32cam_acceptance")

    def test_autosave_after_each_answer_and_resume(self):
        answers = full_answers()
        split = len(SESSION) + len(PRECONDITIONS) + 3  # quit inside Section A
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "resume.json"
            snapshots = []
            original_save = bench_recorder.save_record

            def spy_save(save_path, record, *, allow_replace):
                original_save(save_path, record, allow_replace=allow_replace)
                snapshots.append(json.loads(save_path.read_text(encoding="utf-8")))

            with mock.patch.object(bench_recorder, "save_record", side_effect=spy_save):
                code, out, err = self.run_inline(path, answers[:split] + ["q"])
            self.assertEqual(code, 3, err + out)
            self.assertEqual(len(snapshots), split)  # one atomic save per answered field
            self.assertEqual(snapshots[0]["session"]["date"], "2026-12-14")
            self.assertIsNone(snapshots[0]["session"]["firmware_git_hash"])
            self.assertEqual(snapshots[1]["session"]["firmware_git_hash"], "fw1234")
            self.assertEqual(snapshots[-1]["a_bring_up"]["status"]["http_status"], 200)
            self.assertIn("--resume", out)

            resumed = self.run_cli(["--resume", str(path)], joined(answers[split:]))
            self.assertEqual(resumed.returncode, 0, resumed.stderr + resumed.stdout)
            self.assertIn("**Overall: PASS**", resumed.stdout)

            again = self.run_cli(["--resume", str(path)], "")
            self.assertEqual(again.returncode, 0, again.stderr + again.stdout)
            self.assertNotIn("[1/9]", again.stdout)

    def test_invalid_inputs_are_rejected_and_reprompted(self):
        scripted = (
            ["2026-99-99"] + SESSION + PRECONDITIONS
            + ["99", "200", "vga", "200", "0", "640", "480", "-1", "112.5"]
            + A[6:10] + ["3", "1 1", "2", ""]
            + ["50", "x", "50"] + B[2:]
            + ["not-an-ip", "192.168.1.50", "61000", "30", "maybe", "y", "25"] + C[5:]
            + D + SCENE + MARKS + ["11", "-1", "10", "10", "9", "10", "0", "0"]
            + ["n", ""] + ["calib.json", "0", "3", "10", "45", "vga"] + POINTS + [""]
            + ATTACHMENTS + NOTES
        )
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self.run_inline(Path(tmp) / "reprompt.json", scripted)
            self.assertEqual(code, 0, err + out)
            self.assertGreaterEqual(out.count("無効な入力"), 10)
            self.assertIn("**Overall: PASS**", out)

    def test_hsv_input_validation(self):
        parse = recorder._parse_hsv_intervals
        self.assertEqual(parse("0,90,70,10,255,255"), [{"lower": [0, 90, 70], "upper": [10, 255, 255]}])
        for bad in ("", "1 2 3", "0 0 0 180 255 255", "0 0 0 10 256 255", "10 0 0 5 255 255",
                    "0 0 0 1 1 1; 0 0 0 1 1 1", "a b c d e f", "0 0 0 1 1 1;"):
            with self.assertRaises(ValueError, msg=bad):
                parse(bad)

    def test_missing_fields_are_incomplete_and_failures_fail(self):
        answers = full_answers()
        answers[len(SESSION) + 2] = ""  # skip host_and_camera_same_wifi
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_inline(Path(tmp) / "incomplete.json", answers)
            self.assertEqual(code, 3)
            self.assertIn("未記録", out)
            self.assertIn("**Overall: INCOMPLETE**", out)

            failing = full_answers()
            failing[len(SESSION) + len(PRECONDITIONS) + len(A) + 1] = "40"  # successes
            path = Path(tmp) / "fail.json"
            code, out, _ = self.run_inline(path, failing)
            self.assertEqual(code, 1)
            self.assertIn("**Overall: FAIL**", out)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["b_reliability"]["successes"], 40)

    def test_not_recovered_skips_recovery_seconds(self):
        answers = full_answers()
        start = len(SESSION) + len(PRECONDITIONS) + len(A) + len(B)
        answers[start + 3] = "n"  # recovered_without_power_cycle
        del answers[start + 4]  # recovery_s is not asked
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "norecover.json"
            code, out, err = self.run_inline(path, answers)
            self.assertEqual(code, 1, err + out)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIs(data["c_reconnect"]["recovered_without_power_cycle"], False)
            self.assertIsNone(data["c_reconnect"]["recovery_s"])
            self.assertEqual(data["c_reconnect"]["ip_after"], "192.168.1.51")

    def test_resume_rejects_missing_or_malformed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = self.run_cli(["--resume", str(Path(tmp) / "none.json")], "")
            self.assertEqual(missing.returncode, 2)
            self.assertIn("エラー", missing.stderr)

            for name, text in (
                ("wrong_schema.json", '{"schema": "bench_session_1", "schema_version": 2}\n'),
                ("bad_type.json", '{"schema": "esp32cam_acceptance", "schema_version": 1,'
                                  ' "b_reliability": {"successes": "49"}}\n'),
                ("not_json.json", "{oops"),
                ("duplicate.json", '{"schema": "esp32cam_acceptance", "schema": "x"}'),
            ):
                bad = Path(tmp) / name
                bad.write_text(text, encoding="utf-8")
                result = self.run_cli(["--resume", str(bad)], "")
                self.assertEqual(result.returncode, 2, name)
                self.assertIn("エラー", result.stderr)
                self.assertEqual(bad.read_text(encoding="utf-8"), text)

            self.assertEqual(self.run_cli([tmp], "").returncode, 2)
            self.assertEqual(self.run_cli([str(Path(tmp) / "no_dir" / "r.json")], "").returncode, 2)

    def test_resume_preserves_unknown_keys_and_fills_omitted_template_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extra.json"
            first = self.run_cli([str(path)], "-\nfw\nq\n")
            self.assertEqual(first.returncode, 3, first.stderr + first.stdout)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["operator_extra"] = {"tag": "keep-me", "n": [1, 2]}
            data["session"]["operator_field"] = "nested"
            data["f_calibration"]["check_points"].append(
                {"id": "check_5", "measured_x_mm": 1, "extra": "kept"})
            del data["b_reliability"]["error_counts"]
            del data["attachments"]
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            resumed = self.run_cli(["--resume", str(path)], "-\nhost\nsup\n\n\nq\n")
            self.assertEqual(resumed.returncode, 3, resumed.stderr + resumed.stdout)
            after = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(after["operator_extra"], {"tag": "keep-me", "n": [1, 2]})
            self.assertEqual(after["session"]["operator_field"], "nested")
            self.assertEqual(after["session"]["firmware_git_hash"], "fw")
            self.assertEqual(after["session"]["host_software_git_hash"], "host")
            self.assertEqual(after["b_reliability"]["error_counts"],
                             {"http_503": None, "timeout": None, "undecodable": None})
            self.assertIn("a_capture_file", after["attachments"])
            fifth = after["f_calibration"]["check_points"][4]
            self.assertEqual(fifth["extra"], "kept")
            self.assertEqual(fifth["measured_x_mm"], 1)

    def test_resume_asks_only_unrecorded_extra_check_point_fields(self):
        answers = full_answers()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "points.json"
            self.assertEqual(self.run_inline(path, answers)[0], 0)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["f_calibration"]["check_points"].append({"id": "check_5", "measured_x_mm": 5})
            path.write_text(json.dumps(data), encoding="utf-8")
            code, out, _ = self.run_inline(path, ["5", "6", "7", ":q"], resume=True)
            self.assertEqual(code, 3)
            self.assertIn("check_5: 実測 y", out)
            self.assertNotIn("check_5: 実測 x", out)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["f_calibration"]["check_points"][4]["measured_y_mm"], 5)
            self.assertEqual(saved["f_calibration"]["check_points"][4]["reported_x_mm"], 6)

    def test_resume_keeps_partial_named_lists_free_of_duplicates(self):
        template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        template["e_detection"]["objects"] = [
            {"label": "green", "marked_x_mm": 1, "marked_y_mm": 2}]
        template["f_calibration"]["check_points"] = [{"id": "check_3"}, {"id": "mine"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partial.json"
            path.write_text(json.dumps(template), encoding="utf-8")
            code, _, err = self.run_inline(path, ["2026-12-14"], resume=True)
            self.assertEqual(code, 3, err)
            saved = json.loads(path.read_text(encoding="utf-8"))
            objects = saved["e_detection"]["objects"]
            self.assertEqual(sorted(o["label"] for o in objects),
                             ["blue", "green", "red", "yellow"])
            self.assertEqual(next(o for o in objects if o["label"] == "green")["marked_x_mm"], 1)
            ids = [p["id"] for p in saved["f_calibration"]["check_points"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertIn("check_3", ids)
            self.assertIn("mine", ids)
            self.assertEqual(len(ids), 4)
            again = self.run_inline(path, [], resume=True)
            self.assertEqual(again[0], 3, again[2])

    def test_huge_exponent_measurements_are_rejected_instead_of_stalling_grader(self):
        for raw in ("1e999999999", "1e-999999999", "0." + "1" * 200):
            with self.assertRaises(ValueError, msg=raw):
                recorder._nonneg(raw)
        self.assertEqual(str(recorder._nonneg("12.5")), "12.5")
        self.assertEqual(recorder._nonneg("0"), 0)

    def test_first_save_race_and_unicode_error_exit_2_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "race.json"
            original = '{"other": "process"}\n'
            real_validate = recorder._validate_target_path

            def validate_then_create(target, *, resume, force):
                real_validate(target, resume=resume, force=force)
                target.write_text(original, encoding="utf-8")

            with mock.patch.object(recorder, "_validate_target_path", validate_then_create):
                code, out, err = self.run_inline(path, "2026-12-14\n")
            self.assertEqual(code, 2)
            self.assertIn("保存エラー", err)
            self.assertNotIn("Traceback", err)
            self.assertNotIn("保存されています", out)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["race.json"])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unicode.json"
            code, out, err = self.run_inline(path, "2026-12-14\nabc\n\udcff\n")
            self.assertEqual(code, 2)
            self.assertIn("保存エラー", err)
            self.assertNotIn("Traceback", err)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["session"]["firmware_git_hash"], "abc")
            self.assertIsNone(saved["session"]["host_software_git_hash"])
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["unicode.json"])

    def test_force_then_immediate_quit_keeps_old_file_and_does_not_claim_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.json"
            original = '{"sentinel": true}\n'
            path.write_text(original, encoding="utf-8")
            for stdin_text in ("q\n", ""):
                result = self.run_cli(["--force", str(path)], stdin_text)
                self.assertEqual(result.returncode, 3, result.stderr + result.stdout)
                self.assertEqual(path.read_text(encoding="utf-8"), original)
                self.assertNotIn("保存されています", result.stdout)
                self.assertNotIn("再開コマンド", result.stdout)
                self.assertIn("既存のファイルは変更していません", result.stdout)

    def test_new_file_quit_before_first_answer_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "none.json"
            result = self.run_cli([str(path)], "q\n")
            self.assertEqual(result.returncode, 3)
            self.assertFalse(path.exists())
            self.assertIn("ファイルは作成していません", result.stdout)

    def test_keyboard_interrupt_preserves_autosaved_answers(self):
        class Interrupting:
            def __init__(self, lines):
                self._iter = iter(lines)

            def readline(self):
                try:
                    return next(self._iter)
                except StopIteration as exc:
                    raise KeyboardInterrupt from exc

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ctrlc.json"
            out, err = io.StringIO(), io.StringIO()
            code = recorder.run_session(
                path, stdin=Interrupting(["-\n", "abc1234\n"]), stdout=out, stderr=err)
            self.assertEqual(code, 130)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsNone(data["session"]["date"])
            self.assertEqual(data["session"]["firmware_git_hash"], "abc1234")
            self.assertIn("--resume", out.getvalue())


if __name__ == "__main__":
    unittest.main()
