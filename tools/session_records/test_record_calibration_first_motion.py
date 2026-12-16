from datetime import date
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import record_calibration_first_motion as recorder
from test_grade_calibration_first_motion import passing_record


def answers():
    return (
        ["", "作業者", "abc123", "", "y", "y", "y", "安定化電源"]
        + ["y", "n", "y", "y", "y", "y", "3"]
        + ["115.25", "115", "90", "95", "-0.3"]
        + ["2048", "n", "0"] * 5 + ["2048", "0"]
        + ["1800", "2600", "y", "平面.txt"]
        + ["0 0 10 10 0", "100 0 110 10 0", "0 100 10 110 0", "100 100 110 110 0", "", ""]
        + ["1-6", "y", "y", "y"] + ["10", "10.5", "y", ""] * 6
        + ["none", "経路全体を確認", "def456", "写真 1.jpg,画像.png", "完了"]
    )


class CalibrationRecorderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "記録.json"

    def run_session(self, lines=(), **mode):
        source = io.StringIO("".join(line + "\n" for line in lines))
        out, err = io.StringIO(), io.StringIO()
        code = recorder.run_session(self.path, stdin=source, stdout=out, stderr=err,
                                    today=date(2026, 12, 15), **mode)
        return code, out.getvalue(), err.getvalue()

    def test_pass_with_existing_tools(self):
        code, out, err = self.run_session(answers())
        self.assertEqual(code, 0, err + out)
        self.assertIn("校正", out)
        self.assertIn(
            "カメラ平面校正 (完了したマーカーは4点以上、残差は各2 mm以下が基準)\n"
            "【注意】平面校正エクスポーターを使うには、測定値がそろったマーカーがちょうど4点必要です。\n"
            "保存した平面校正ファイルのパス", out,
        )
        self.assertEqual(out.count("\n関節オフセット校正\n"), 1)
        self.assertRegex(out, r"\n関節オフセット校正\n[^\n]* \(ID 1\) の基準姿勢")
        self.assertIn("**Overall: PASS**", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["session"]["date"], "2026-12-15")
        self.assertEqual(saved["session"]["operator"], "作業者")
        self.assertEqual(saved["assembly_verification"]["unknown_horn_joints"], ["elbow"])
        self.assertNotIn("sign_flip", saved["joint_calibration"][-1])
        self.assertEqual(saved["first_motion"]["stop_events"], [])
        self.assertEqual(saved["attachments"], ["写真 1.jpg", "画像.png"])
        before = self.path.read_bytes()
        resumed = self.run_session(resume=True)
        self.assertEqual(resumed[0], 0, resumed[1] + resumed[2])
        self.assertNotIn("関節オフセット校正", resumed[1])
        self.assertNotIn("平面校正エクスポーター", resumed[1])
        self.assertNotIn("マーカー 5 [", resumed[1])
        self.assertEqual(self.path.read_bytes(), before)

        def run_tool(name, *args):
            return subprocess.run([sys.executable, Path(__file__).with_name(name), self.path, *args],
                                  capture_output=True, text=True, encoding="utf-8")

        graded = run_tool("grade_calibration_first_motion.py")
        self.assertEqual(graded.returncode, 0, graded.stderr)
        self.assertIn(graded.stdout, out)
        converted = run_tool("convert_calibration_first_motion.py", "--wrist-roll-pose-deg", "0")
        self.assertEqual(converted.returncode, 0, converted.stderr)
        self.assertEqual(json.loads(converted.stdout)["joints"][3]["reference_steps"], 3072)
        exported = run_tool("export_plane_calibration.py")
        self.assertEqual(exported.returncode, 0, exported.stderr)
        self.assertIn("pixel_points 4", exported.stdout)

        five_markers = answers()
        five_markers[five_markers.index("100 100 110 110 0") + 1] = "50 50 60 60 0"
        self.assertEqual(self.run_session(five_markers, force=True)[0], 0)
        rejected = run_tool("export_plane_calibration.py")
        self.assertEqual((rejected.returncode, rejected.stdout), (2, ""))
        self.assertIn("5 complete markers", rejected.stderr)

    def test_enter_on_optional_strings_records_empty_and_resume_does_not_reprompt(self):
        lines = answers()
        lines[1] = lines[2] = ""
        lines[lines.index("def456")] = ""
        code, out, err = self.run_session(lines[:3])
        self.assertEqual(code, 3, err + out)
        self.assertIn("作業者 (任意)", out)
        code, out, err = self.run_session(lines[3:-1], resume=True)
        self.assertEqual(code, 3, err + out)
        self.assertNotIn("作業者 (任意)", out)
        self.assertIn("セッション情報のメモ", out)
        code, out, err = self.run_session(lines[-1:], resume=True)
        self.assertEqual(code, 0, err + out)
        self.assertIn("全体メモ (任意)", out)
        self.assertIn("| Session | REPORT ONLY | 1/4 fields recorded |", out)
        self.assertIn("| ArmParams commit | REPORT ONLY | not recorded |", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["session"]["operator"], "")
        self.assertEqual(saved["session"]["host_software_git_hash"], "")
        self.assertEqual(saved["arm_params_update_commit"], "")
        self.assertEqual(saved["notes"], "完了")
        before = self.path.read_bytes()
        code, out, err = self.run_session(resume=True)
        self.assertEqual(code, 0, err + out)
        self.assertNotIn("(任意)", out)
        self.assertNotIn("セッション情報", out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("**Overall: PASS**", out)

        exported = subprocess.run(
            [sys.executable, Path(__file__).with_name("export_plane_calibration.py"), self.path],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(exported.returncode, 0, exported.stderr)
        self.assertIn("pixel_points 4", exported.stdout)

    def test_resume_shows_joint_heading_before_first_pending_prompt(self):
        record = passing_record()
        record["session"].update(date="2026-12-14", operator="作業者", host_software_git_hash="abc")
        record["joint_calibration"][-1]["recheck_deg"] = None
        self.path.write_text(json.dumps(record), encoding="utf-8")

        code, out, err = self.run_session(["q"], resume=True)
        self.assertEqual(code, 3, err + out)
        self.assertIn("\n関節オフセット校正\nグリッパー (ID 6) の再確認時の基準角からの差", out)

    def test_invalid_input_retries_and_grader_reports_missing_and_failed(self):
        scripted = answers()
        scripted[scripted.index("115.25"):scripted.index("115.25") + 1] = [
            "NaN", "1e999999", "1e-999999", "0e999999", "9" * 101, "",
        ]
        scripted[scripted.index("1800"):scripted.index("1800")] = ["4096"]
        marker_index = scripted.index("0 0 10 10 0")
        scripted[marker_index:marker_index] = ["1 2", "1 2 3 4 1e999999"]
        scripted.insert(scripted.index("1-6"), "9" * 101)
        code, out, err = self.run_session(scripted)
        self.assertEqual(code, 3, err + out)
        self.assertEqual(out.count("無効な入力"), 9)
        self.assertIn("**Overall: INCOMPLETE**", out)
        scripted[4] = "n"
        code, out, err = self.run_session(scripted, force=True)
        self.assertEqual(code, 1, err + out)
        self.assertIn("**Overall: FAIL**", out)
        self.assertIn("未記録", out)

    def test_unknown_horn_joints_reprompt_before_explicit_empty_list(self):
        for empty in ("NoNe", "[]"):
            with self.subTest(empty=empty):
                scripted = answers()
                scripted[scripted.index("n")] = "y"  # horns_fixed_at_center
                joints = scripted.index("3")
                scripted[joints:joints + 1] = [",", "3,", empty]
                code, out, err = self.run_session(scripted, force=True)
                self.assertEqual(code, 0, err + out)
                self.assertEqual(out.count("ホーン取付位置が不明な関節"), 3)
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                self.assertEqual(saved["assembly_verification"]["unknown_horn_joints"], [])

    def test_resume_preserves_named_rows_and_unknown_keys(self):
        record = passing_record()
        record["session"].update(date="2026-12-14", operator="作業者", host_software_git_hash="abc")
        record["joint_calibration"] = [record["joint_calibration"][2]]
        record["joint_calibration"][0]["extra"] = "肘"
        record["extra"] = {"nested": [1, {"id": "keep"}]}
        record["camera_calibration"]["markers"] = [
            {"id": 5, "extra": "keep", "world_x_mm": 2}, {"id": 9, "label": "custom"},
        ]
        motion = record["first_motion"]
        motion["stop_events"] = [{"joint": "elbow", "observation": "振動", "extra": 1}]
        self.path.write_text(json.dumps(record), encoding="utf-8")

        values = ["2048", "n", "0"] * 4 + ["2048", "0"]
        code, out, err = self.run_session(values + ["3", "4", "5", "2"] + [""] * 5 + ["固定を確認", "q"],
                                          resume=True)
        self.assertEqual(code, 3, err + out)
        self.assertNotIn("実施日", out)
        self.assertNotIn("肘 (ID 3) の基準姿勢", out)
        self.assertNotIn("マーカー 5 の実測 x", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["extra"], record["extra"])
        self.assertEqual(saved["joint_calibration"][2]["extra"], "肘")
        markers = saved["camera_calibration"]["markers"]
        self.assertEqual([row["id"] for row in markers], [5, 9, 1, 2, 3, 4])
        self.assertEqual(markers[0]["world_x_mm"], 2)
        self.assertEqual(markers[0]["residual_mm"], 2)
        self.assertEqual(markers[1]["label"], "custom")
        self.assertEqual(saved["first_motion"]["stop_events"], [
            {"joint": "elbow", "observation": "振動", "extra": 1, "resolution": "固定を確認"},
        ])

    def test_stop_events_autosave_and_resume(self):
        scripted = answers()
        scripted[scripted.index("none"):] = ["3, | 誤入力", "3 | 振動", "- | 異音 | 固定を確認", "q"]
        code, out, err = self.run_session(scripted)
        self.assertEqual(code, 3, err + out)
        self.assertEqual(out.count("無効な入力"), 1)
        self.assertIn("保存されています", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["first_motion"]["stop_events"], [
            {"joint": "elbow", "observation": "振動", "resolution": None},
            {"joint": None, "observation": "異音", "resolution": "固定を確認"},
        ])
        code, out, err = self.run_session(["再固定", "1 | ずれ | 再確認", "", "経路全体を確認", "", "none", ""],
                                          resume=True)
        self.assertEqual(code, 0, err + out)
        self.assertIn("停止事象 1", out)
        self.assertNotIn("停止事象 2", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["first_motion"]["stop_events"][2]["joint"], "base")

    def test_quit_at_pending_resolution_keeps_event_unresolved(self):
        scripted = answers()
        scripted[scripted.index("none"):scripted.index("none") + 1] = ["3 | 振動", ""]
        self.assertEqual(self.run_session(scripted)[0], 1)
        code, out, err = self.run_session(["q"], resume=True)
        self.assertEqual(code, 3, err + out)
        self.assertIn("ユーザー中断", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertIsNone(saved["first_motion"]["stop_events"][0]["resolution"])

    def test_resume_additional_markers(self):
        scripted = answers()
        end = scripted.index("1-6")
        scripted[end - 2:end] = ["20 20 30 30 0", "30 30 40 40 0"]
        self.assertEqual(self.run_session(scripted[:end] + ["40 40 50 50 0", "q"])[0], 3)
        code, out, err = self.run_session(["50 50 60 60 0", "", *scripted[end:]], resume=True)
        self.assertEqual(code, 0, err + out)
        self.assertIn("ちょうど4点必要です。\n追加マーカー 8", out)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual([row["id"] for row in saved["camera_calibration"]["markers"]], list(range(1, 9)))

    def test_interrupt_after_first_save(self):
        source = mock.Mock()
        source.readline.side_effect = ["2026-12-15\n", KeyboardInterrupt]
        out, err = io.StringIO(), io.StringIO()
        code = recorder.run_session(self.path, stdin=source, stdout=out, stderr=err)
        self.assertEqual(code, 130, err.getvalue())
        self.assertIn("再開コマンド", out.getvalue())
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["session"]["date"], "2026-12-15")

    def test_bad_resume_files_are_untouched(self):
        self.assertEqual(self.run_session(resume=True)[0], 2)
        malformed = (
            b"\xff", b"{", b'{"schema":1,"schema":2}', b'{"schema_version":1}',
            br'{"schema":"calibration_first_motion","schema_version":1,"extra":"\udcff"}',
            b'{"schema":"calibration_first_motion","schema_version":1,"camera_calibration":[]}',
            b'{"schema":"calibration_first_motion","schema_version":1,"joint_calibration":[{"id":6,"sign_flip":null}]}',
            b'{"schema":"calibration_first_motion","schema_version":1,"camera_calibration":{"markers":[{"id":1},{"id":1}]}}',
        )
        for data in malformed:
            with self.subTest(data=data):
                self.path.write_bytes(data)
                code, out, err = self.run_session(resume=True)
                self.assertEqual(code, 2)
                self.assertIn("エラー", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(self.path.read_bytes(), data)

    def test_overwrite_and_unicode_save_failure(self):
        real_link = os.link

        def competing_create(source, target):
            self.path.write_text("competing write", encoding="utf-8")
            return real_link(source, target)

        with mock.patch("os.link", side_effect=competing_create):
            code, _, err = self.run_session([""])
        self.assertEqual(code, 2)
        self.assertIn("保存エラー", err)
        for lines in (("q",), ()):
            code, out, err = self.run_session(lines, force=True)
            self.assertEqual(code, 3, err + out)
            self.assertIn("既存のファイルは変更していません", out)
            self.assertNotIn("再開コマンド", out)
            self.assertEqual(self.path.read_text(encoding="utf-8"), "competing write")
        self.assertEqual(self.run_session(answers())[0], 2)

        code, out, err = self.run_session(["", "\udcff"], force=True)
        self.assertEqual(code, 2, err + out)
        self.assertIn("保存エラー", err)
        self.assertNotIn("Traceback", err)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["session"]["date"], "2026-12-15")
        self.assertIsNone(saved["session"]["operator"])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
