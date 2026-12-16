import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DIRECTORY = Path(__file__).parent
SCRIPT = DIRECTORY / "record_bench_session_1.py"
GRADER = DIRECTORY / "grade_bench_session_1.py"
TEMPLATE = DIRECTORY / "bench_session_1.template.json"


def _full_pass_answers(source="bench_psu", run_step_3=False):
    answers = [
        # session
        "2026-12-14",
        "abc1234",
        "def5678",
        "テストメモ",
        # prerequisites
        "y",
        "1",       # uart
        "7.40",
        "y",
        "1",
        "y",
    ]
    # servos 1..6
    for servo_id in range(1, 7):
        answers.extend([
            "y",       # c001_7_4v_marking
            "y",       # default_id_ping
            "y",       # hand_turn_readback_smooth
            "y",       # commanded_motion_observed
            "2048",    # goal_position_ticks
            "2050",    # readback_position_ticks
            "y",       # readback_within_few_ticks
            "cw" if servo_id % 2 else "ccw",  # plus_20_deg_direction
            "y",       # assigned_id_ping
        ])
        if servo_id != 1:
            answers.append("y")  # old_id_silent
        answers.extend([
            "y",       # center_marked
            "y",       # labelled
            "" if servo_id != 1 else "ID1のまま",  # notes
        ])
    # full_bus
    answers.extend([
        "1-6",     # ping_ids
        "y",       # sync_read_six_sane
        "0",       # checksum_error_count
        "",        # notes
    ])
    # power
    if source == "bench_psu":
        answers.extend([
            "1",       # bench_psu
            "7.40",    # source_a_no_load_setpoint_v
            "8",       # current_limit_a
            "7.40",    # far_end_b_no_load_v
            "30",      # load_duration_s
            "1-3",     # load_axes -> base, shoulder, elbow
            "6.95",    # far_end_b_min_under_load_v
            "1-6",     # ping_ids_before
            "all",     # ping_ids_after
            "n",       # servo_resets_observed
            "0",       # lost_ping_response_count
            "n",       # voltage_error_bit_seen
            "n",       # constant_current_entered
            "7.40",    # source_a_start_v
            "7.45",    # source_a_end_v
            "y",       # heat_check_clear
            "",        # notes
        ])
    else:
        answers.extend([
            "2",       # buck_chain
            "7.40",    # source_a_no_load_setpoint_v
            "7.38",    # far_end_b_no_load_v
            "35",      # load_duration_s
            "base,shoulder,elbow",  # load_axes
            "6.85",    # far_end_b_min_under_load_v
            "1 2 3 4 5 6",  # ping_ids_before
            "1,2,3,4,5,6",  # ping_ids_after
            "n",       # servo_resets_observed
            "0",       # lost_ping_response_count
            "n",       # voltage_error_bit_seen
            "7.40",    # source_a_start_v
            "7.40",    # source_a_end_v
            "y",       # heat_check_clear
            "降圧チェーン使用",  # notes
        ])
    # step_3
    if run_step_3:
        answers.extend([
            "y",           # run
            "0",           # exit_code
            "18.5",        # wall_time_s
            "step3.log",   # stdout_file
            "2",           # arrival_timeouts -> ["shoulder"]
            "肩が少し遅い",  # settling_notes
        ])
    else:
        answers.append("n")  # run
    # stop_conditions
    answers.extend([
        "n",  # servo_hot_to_touch
        "n",  # psu_current_limiting_without_commanded_load
        "n",  # voltage_error_outside_load_gate
        "n",  # servo_silent_after_id_write
        "",   # notes
    ])
    # attachments + top-level notes
    answers.extend([
        "phase_a.jpg",
        "chain.jpg",
        "問題なく完了",
    ])
    return answers


class RecordBenchSessionTest(unittest.TestCase):
    def run_cli(self, args, stdin_text=""):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=stdin_text,
            capture_output=True,
            text=True,
        )

    def run_grader(self, path):
        return subprocess.run(
            [sys.executable, str(GRADER), str(path)],
            capture_output=True,
            text=True,
        )

    def test_full_pass_flow_japanese_prompts_and_grader_agreement(self):
        answers = _full_pass_answers(source="bench_psu", run_step_3=False)
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "session1.json"
            result = self.run_cli([str(record_path)], "\n".join(answers) + "\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("ベンチセッション1", result.stdout)
            self.assertIn("| Check | Result | Details |", result.stdout)
            self.assertIn("**Overall: PASS**", result.stdout)

            data = json.loads(record_path.read_text(encoding="utf-8"))
            template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
            self.assertEqual(set(data.keys()), set(template.keys()))
            self.assertEqual(data["schema"], "bench_session_1")
            self.assertEqual(data["schema_version"], 2)
            self.assertIsNone(data["servos"][0]["old_id_silent"])
            self.assertIs(data["servos"][1]["old_id_silent"], True)
            self.assertEqual(data["full_bus"]["ping_ids"], [1, 2, 3, 4, 5, 6])
            self.assertEqual(data["power"]["load_axes"], ["base", "shoulder", "elbow"])
            self.assertIs(data["step_3"]["run"], False)
            self.assertIsNone(data["step_3"]["exit_code"])
            self.assertEqual(data["step_3"]["arrival_timeouts"], [])
            self.assertEqual(data["notes"], "問題なく完了")

            graded = self.run_grader(record_path)
            self.assertEqual(graded.returncode, 0, graded.stderr)
            self.assertIn("**Overall: PASS**", graded.stdout)

    def test_buck_chain_and_step_3_run(self):
        answers = _full_pass_answers(source="buck_chain", run_step_3=True)
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "buck.json"
            result = self.run_cli([str(record_path)], "\n".join(answers) + "\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["power"]["source"], "buck_chain")
            self.assertIsNone(data["power"]["current_limit_a"])
            self.assertIsNone(data["power"]["constant_current_entered"])
            self.assertIs(data["step_3"]["run"], True)
            self.assertEqual(data["step_3"]["exit_code"], 0)
            self.assertEqual(data["step_3"]["arrival_timeouts"], ["shoulder"])
            self.assertEqual(data["step_3"]["stdout_file"], "step3.log")
            self.assertEqual(data["step_3"]["settling_notes"], "肩が少し遅い")

            graded = self.run_grader(record_path)
            self.assertEqual(graded.returncode, 0, graded.stderr)
            self.assertIn("| Step 3 | REPORT ONLY |", graded.stdout)

    def test_empty_joint_elements_reprompt_for_load_axes_and_timeouts(self):
        answers = _full_pass_answers(run_step_3=True)
        load_axes = answers.index("1-3")
        invalid = [",", " , , ", ",base", "base,", "base,,elbow", "base, \t ,elbow"]
        answers[load_axes:load_axes + 1] = [*invalid, "1-2 , ELBOW"]
        timeouts = answers.index("step3.log") + 1
        answers[timeouts:timeouts + 1] = ["2,,shoulder", "2 \t shoulder"]

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "joints.json"
            result = self.run_cli([str(record_path)], "\n".join(answers) + "\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(result.stdout.count("無効な入力"), len(invalid) + 1)
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["power"]["load_axes"], ["base", "shoulder", "elbow"])
            self.assertEqual(data["step_3"]["arrival_timeouts"], ["shoulder", "shoulder"])

    def test_never_overwrites_silently_and_force_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "existing.json"
            original = '{"sentinel": true}\n'
            record_path.write_text(original, encoding="utf-8")

            refused = self.run_cli([str(record_path)], "\n")
            self.assertEqual(refused.returncode, 2)
            self.assertIn("--resume", refused.stderr)
            self.assertEqual(record_path.read_text(encoding="utf-8"), original)

            # --resume and --force together are rejected
            conflict = self.run_cli(["--resume", "--force", str(record_path)], "")
            self.assertNotEqual(conflict.returncode, 0)
            self.assertEqual(record_path.read_text(encoding="utf-8"), original)

            # --force replaces existing file
            answers = _full_pass_answers()
            forced = self.run_cli(["--force", str(record_path)], "\n".join(answers) + "\n")
            self.assertEqual(forced.returncode, 0, forced.stderr + forced.stdout)
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "bench_session_1")

    def test_autosave_after_each_answer_and_resume(self):
        if str(DIRECTORY) not in sys.path:
            sys.path.insert(0, str(DIRECTORY))
        import record_bench_session_1 as recorder

        answers = _full_pass_answers()
        # Split after prerequisites (4 session + 6 prerequisites = 10 answers)
        first_part = answers[:10] + ["q"]
        second_part = answers[10:]

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "resume.json"
            save_snapshots = []
            original_save = recorder.save_record

            def spy_save(path, record, *, allow_replace):
                original_save(path, record, allow_replace=allow_replace)
                save_snapshots.append(json.loads(path.read_text(encoding="utf-8")))

            with mock.patch.object(recorder, "save_record", side_effect=spy_save):
                out1 = io.StringIO()
                err1 = io.StringIO()
                code1 = recorder.run_session(
                    record_path,
                    resume=False,
                    force=False,
                    stdin=io.StringIO("\n".join(first_part) + "\n"),
                    stdout=out1,
                    stderr=err1,
                )
            self.assertEqual(code1, 3, err1.getvalue() + out1.getvalue())
            # 10 answers answered -> 10 autosaves before quitting
            self.assertEqual(len(save_snapshots), 10)
            self.assertEqual(save_snapshots[0]["session"]["date"], "2026-12-14")
            self.assertIsNone(save_snapshots[0]["prerequisites"]["adapter_3v3_confirmed"])
            self.assertIs(save_snapshots[4]["prerequisites"]["adapter_3v3_confirmed"], True)
            self.assertIsNone(save_snapshots[4]["prerequisites"]["adapter_mode"])
            self.assertIs(save_snapshots[-1]["prerequisites"]["bridge_pico_flashed_and_labelled"], True)
            self.assertIn("--resume", out1.getvalue())

            # Resume from disk and complete the rest via CLI
            resumed = self.run_cli(["--resume", str(record_path)], "\n".join(second_part) + "\n")
            self.assertEqual(resumed.returncode, 0, resumed.stderr + resumed.stdout)
            self.assertIn("**Overall: PASS**", resumed.stdout)

            # Resuming an already-complete record prompts nothing and grades PASS
            again = self.run_cli(["--resume", str(record_path)], "")
            self.assertEqual(again.returncode, 0, again.stderr + again.stdout)
            self.assertIn("**Overall: PASS**", again.stdout)

    def test_enter_on_optional_strings_records_empty_and_resume_does_not_reprompt(self):
        answers = _full_pass_answers(source="bench_psu", run_step_3=True)
        after_log = answers.index("step3.log") + 1
        answers[1] = answers[2] = ""
        answers[after_log - 1] = ""
        answers[answers.index("phase_a.jpg")] = answers[answers.index("chain.jpg")] = ""
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "optional.json"
            paused = self.run_cli([str(record_path)], "\n".join(answers[:3]) + "\n")
            self.assertEqual(paused.returncode, 3, paused.stderr + paused.stdout)
            self.assertIn("Git ハッシュ (任意)", paused.stdout)
            paused = self.run_cli(["--resume", str(record_path)], "\n".join(answers[3:after_log]) + "\n")
            self.assertEqual(paused.returncode, 3, paused.stderr + paused.stdout)
            self.assertNotIn("Git ハッシュ (任意)", paused.stdout)
            self.assertIn("セッション情報のメモ", paused.stdout)
            paused = self.run_cli(["--resume", str(record_path)], "\n".join(answers[after_log:-1]) + "\n")
            self.assertEqual(paused.returncode, 3, paused.stderr + paused.stdout)
            self.assertIn("到達タイムアウトした関節", paused.stdout)
            self.assertNotIn("標準出力ログ", paused.stdout)
            result = self.run_cli(["--resume", str(record_path)], answers[-1] + "\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("セッション全体のメモ", result.stdout)
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["session"]["host_software_git_hash"], "")
            self.assertEqual(data["session"]["bridge_firmware_git_hash"], "")
            self.assertEqual(data["session"]["notes"], "テストメモ")
            self.assertEqual(data["step_3"]["stdout_file"], "")
            self.assertEqual(data["step_3"]["arrival_timeouts"], ["shoulder"])
            self.assertEqual(data["step_3"]["settling_notes"], "肩が少し遅い")
            self.assertEqual(data["attachments"], {"phase_a_photo_file": "", "chain_layout_photo_file": ""})
            self.assertEqual(data["notes"], "問題なく完了")
            before = record_path.read_bytes()

            resumed = self.run_cli(["--resume", str(record_path)], "")
            self.assertEqual(resumed.returncode, 0, resumed.stderr + resumed.stdout)
            self.assertNotIn("(任意)", resumed.stdout)
            self.assertNotIn("[1/8]", resumed.stdout)
            self.assertNotIn("[8/8]", resumed.stdout)
            self.assertEqual(record_path.read_bytes(), before)
            graded = self.run_grader(record_path)
            self.assertEqual(graded.returncode, 0, graded.stderr)
            self.assertIn("**Overall: PASS**", graded.stdout)
            self.assertNotIn("stdout file recorded", graded.stdout)

    def test_invalid_inputs_are_rejected_and_reprompted(self):
        answers = _full_pass_answers()
        # Inject invalid inputs before valid ones at several field types:
        # 0: date, 4: bool, 5: enum, 6: number, 14: int ticks, 59+ (ping_ids, count, load_axes)
        scripted = [
            "2026-99-99", "not-a-date", answers[0],   # date
            answers[1], answers[2], answers[3],
            "maybe", answers[4],                      # bool
            "usb", "9", answers[5],                   # adapter_mode enum
            "nan", "abc", "-1", answers[6],           # number
            answers[7],
            "-2", answers[8],                         # current limit >= 0
            answers[9],
            # servo 1: inject bad int & bad direction
            answers[10], answers[11], answers[12], answers[13],
            "2048.5", "xyz", answers[14],             # goal_position_ticks int
            answers[15], answers[16],
            "left", answers[17],                      # plus_20_deg_direction
            answers[18], answers[19], answers[20], answers[21],
        ]
        # Rest of servos 2..6
        rest_start = 22
        # Locate full_bus index: 10 + 12 (servo 1) + 5 * 13 (servos 2..6) = 87
        full_bus_idx = 10 + 12 + 5 * 13
        scripted.extend(answers[rest_start:full_bus_idx])
        # full_bus: inject duplicate ping_ids, reversed range, negative count
        scripted.extend([
            "1 1", "6-1", "abc", answers[full_bus_idx],      # ping_ids
            answers[full_bus_idx + 1],                        # sync_read_six_sane
            "-1", "1.5", answers[full_bus_idx + 2],           # checksum_error_count
            answers[full_bus_idx + 3],                        # notes
        ])
        # power: inject invalid source and invalid load_axes
        power_idx = full_bus_idx + 4
        scripted.extend([
            "battery", answers[power_idx],                    # source
            answers[power_idx + 1],
            answers[power_idx + 2],
            answers[power_idx + 3],
            answers[power_idx + 4],
            "base,unknown", "9", answers[power_idx + 5],      # load_axes
        ])
        scripted.extend(answers[power_idx + 6:])

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "reprompt.json"
            result = self.run_cli([str(record_path)], "\n".join(scripted) + "\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("無効な入力", result.stdout)
            self.assertIn("**Overall: PASS**", result.stdout)

    def test_missing_fields_report_incomplete_and_fail_records_fail(self):
        # 1) Missing fields -> INCOMPLETE (exit 3)
        answers = _full_pass_answers()
        answers[4] = ""  # skip adapter_3v3_confirmed
        with tempfile.TemporaryDirectory() as tmp:
            incomplete_path = Path(tmp) / "incomplete.json"
            result = self.run_cli([str(incomplete_path)], "\n".join(answers) + "\n")
            self.assertEqual(result.returncode, 3, result.stderr + result.stdout)
            self.assertIn("未記録", result.stdout)
            self.assertIn("**Overall: INCOMPLETE**", result.stdout)

            # 2) Explicit failing measurement + stop condition -> FAIL (exit 1)
            fail_answers = _full_pass_answers()
            # Set servo_hot_to_touch to "y" (index -7 in bench_psu, no step_3)
            fail_answers[-8] = "y"
            fail_path = Path(tmp) / "fail.json"
            fail_result = self.run_cli([str(fail_path)], "\n".join(fail_answers) + "\n")
            self.assertEqual(fail_result.returncode, 1, fail_result.stderr + fail_result.stdout)
            self.assertIn("**Overall: FAIL**", fail_result.stdout)
            self.assertIn("停止条件", fail_result.stdout)
            data = json.loads(fail_path.read_text(encoding="utf-8"))
            self.assertIs(data["stop_conditions"]["servo_hot_to_touch"], True)

    def test_resume_rejects_missing_or_malformed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does_not_exist.json"
            res_missing = self.run_cli(["--resume", str(missing)], "")
            self.assertEqual(res_missing.returncode, 2)
            self.assertIn("エラー", res_missing.stderr)

            bad = Path(tmp) / "bad.json"
            bad.write_text('{"schema": "bench_session_1", "schema_version": 1}\n', encoding="utf-8")
            res_bad = self.run_cli(["--resume", str(bad)], "")
            self.assertEqual(res_bad.returncode, 2)
            self.assertIn("エラー", res_bad.stderr)
            # Must not modify malformed file
            self.assertIn('"schema_version": 1', bad.read_text(encoding="utf-8"))

            # Directory target and missing parent directory are rejected before prompting
            res_dir = self.run_cli([tmp], "")
            self.assertEqual(res_dir.returncode, 2)
            self.assertIn("エラー", res_dir.stderr)

            res_no_parent = self.run_cli([str(Path(tmp) / "no_such_dir" / "rec.json")], "")
            self.assertEqual(res_no_parent.returncode, 2)
            self.assertIn("エラー", res_no_parent.stderr)

    def test_date_default_empty_ping_list_and_decimal_precision(self):
        if str(DIRECTORY) not in sys.path:
            sys.path.insert(0, str(DIRECTORY))
        from datetime import date
        import record_bench_session_1 as recorder

        answers = _full_pass_answers()
        answers[0] = ""  # accept today's date default
        full_bus_idx = 10 + 12 + 5 * 13
        answers[full_bus_idx] = "none"  # explicit empty ping list []
        # Drift just above 0.1 V boundary (source_a_start_v=7.40, source_a_end_v=7.500...01)
        power_idx = full_bus_idx + 4
        answers[power_idx + 14] = "7.50000000000000000000000000001"

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "precision.json"
            out = io.StringIO()
            err = io.StringIO()
            code = recorder.run_session(
                record_path,
                stdin=io.StringIO("\n".join(answers) + "\n"),
                stdout=out,
                stderr=err,
                today=date(2026, 12, 14),
            )
            self.assertEqual(code, 1, err.getvalue() + out.getvalue())
            self.assertIn("**Overall: FAIL**", out.getvalue())
            self.assertIn("| Power / source A drift | FAIL |", out.getvalue())
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["session"]["date"], "2026-12-14")
            self.assertEqual(data["full_bus"]["ping_ids"], [])
            self.assertIn("7.50000000000000000000000000001", record_path.read_text(encoding="utf-8"))

            graded = self.run_grader(record_path)
            self.assertEqual(graded.returncode, 1, graded.stderr)
            self.assertIn("| Power / source A drift | FAIL |", graded.stdout)

    def test_keyboard_interrupt_preserves_autosaved_answers(self):
        if str(DIRECTORY) not in sys.path:
            sys.path.insert(0, str(DIRECTORY))
        import record_bench_session_1 as recorder

        class _InterruptingInput:
            def __init__(self, lines):
                self._iter = iter(lines)

            def readline(self):
                try:
                    return next(self._iter)
                except StopIteration as exc:
                    raise KeyboardInterrupt from exc

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "ctrlc.json"
            out = io.StringIO()
            err = io.StringIO()
            code = recorder.run_session(
                record_path,
                stdin=_InterruptingInput(["-\n", "abc1234\n"]),
                stdout=out,
                stderr=err,
            )
            self.assertEqual(code, 130)
            self.assertTrue(record_path.exists())
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertIsNone(data["session"]["date"])
            self.assertEqual(data["session"]["host_software_git_hash"], "abc1234")
            self.assertIn("--resume", out.getvalue())

    def test_eof_mid_session_saves_progress_cleanly(self):
        answers = _full_pass_answers()[:6]  # EOF immediately after 6 answers
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "eof.json"
            result = self.run_cli([str(record_path)], "\n".join(answers) + "\n")
            self.assertEqual(result.returncode, 3, result.stderr + result.stdout)
            self.assertTrue(record_path.exists())
            data = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(data["prerequisites"]["adapter_mode"], "uart")
            self.assertIsNone(data["prerequisites"]["psu_unloaded_v"])
            self.assertIn("--resume", result.stdout)


    def _import_recorder(self):
        if str(DIRECTORY) not in sys.path:
            sys.path.insert(0, str(DIRECTORY))
        import record_bench_session_1 as recorder

        return recorder

    def test_resume_preserves_unknown_top_level_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "extra.json"
            first = self.run_cli([str(record_path)], "-\nabc\ndef\n\n" + "q\n")
            self.assertEqual(first.returncode, 3, first.stderr + first.stdout)
            data = json.loads(record_path.read_text(encoding="utf-8"))
            data["operator_extra"] = {"tag": "keep-me", "n": [1, 2]}
            record_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            resumed = self.run_cli(["--resume", str(record_path)], "-\n\ny\nq\n")
            self.assertEqual(resumed.returncode, 3, resumed.stderr + resumed.stdout)
            after = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(after["operator_extra"], {"tag": "keep-me", "n": [1, 2]})
            self.assertIs(after["prerequisites"]["adapter_3v3_confirmed"], True)

    def test_first_save_race_and_unicode_error_exit_2_without_traceback(self):
        recorder = self._import_recorder()
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "race.json"
            original = '{"other": "process"}\n'
            real_validate = recorder._validate_target_path

            def validate_then_create(path, *, resume, force):
                real_validate(path, resume=resume, force=force)
                path.write_text(original, encoding="utf-8")  # appears before first save

            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(recorder, "_validate_target_path", validate_then_create):
                code = recorder.run_session(
                    record_path, stdin=io.StringIO("2026-12-14\n"), stdout=out, stderr=err
                )
            self.assertEqual(code, 2)
            self.assertIn("保存エラー", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            self.assertNotIn("保存されています", out.getvalue())
            self.assertEqual(record_path.read_text(encoding="utf-8"), original)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["race.json"])

        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "unicode.json"
            out, err = io.StringIO(), io.StringIO()
            code = recorder.run_session(
                record_path,
                stdin=io.StringIO("2026-12-14\nabc\n\udcff\n"),
                stdout=out,
                stderr=err,
            )
            self.assertEqual(code, 2)
            self.assertIn("保存エラー", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            saved = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["session"]["host_software_git_hash"], "abc")
            self.assertIsNone(saved["session"]["bridge_firmware_git_hash"])
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["unicode.json"])

    def test_force_then_immediate_quit_keeps_old_file_and_does_not_claim_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / "old.json"
            original = '{"sentinel": true}\n'
            record_path.write_text(original, encoding="utf-8")
            result = self.run_cli(["--force", str(record_path)], "q\n")
            self.assertEqual(result.returncode, 3, result.stderr + result.stdout)
            self.assertEqual(record_path.read_text(encoding="utf-8"), original)
            self.assertNotIn("--resume", result.stdout.split("一時停止しました")[-1])
            self.assertNotIn("保存されています", result.stdout)
            self.assertIn("既存のファイルは変更していません", result.stdout)

            eof = self.run_cli(["--force", str(record_path)], "")
            self.assertEqual(eof.returncode, 3)
            self.assertEqual(record_path.read_text(encoding="utf-8"), original)
            self.assertNotIn("保存されています", eof.stdout)


if __name__ == "__main__":
    unittest.main()
