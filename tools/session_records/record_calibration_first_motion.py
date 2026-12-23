"""Record and grade calibration and first-motion observations offline."""

import argparse
from datetime import date
from decimal import DecimalException
from pathlib import Path
import re
import shlex
import sys

try:
    from . import record_bench_session_1 as common
    from .grade_calibration_first_motion import EXIT_CODES, MARKER_FIELDS, grade, load_record, raw_steps
except ImportError:
    import record_bench_session_1 as common
    from grade_calibration_first_motion import EXIT_CODES, MARKER_FIELDS, grade, load_record, raw_steps

TEMPLATE_PATH = Path(__file__).with_name("calibration_first_motion.template.json")
SCRIPT_HINT = "python3 tools/session_records/record_calibration_first_motion.py"
ERRORS = (OSError, ValueError, DecimalException, RecursionError)
EMPTY_LIST = ("none", "[]")
MARKER_LABELS = ("実測 x [mm]", "実測 y [mm]", "画像 u [px]", "画像 v [px]", "残差 [mm]")
MAX_DIGITS = 100
MAX_EXPONENT = 300
INT_LIMIT = 10 ** MAX_DIGITS


def _object(defaults, loaded):
    if loaded is None:
        return defaults
    if not isinstance(loaded, dict):
        raise ValueError("記録のセクションには JSON オブジェクトが必要です。")
    return {**defaults, **loaded}


def _rows(defaults, loaded, *, fixed_order=False):
    if loaded is None:
        return defaults
    if not isinstance(loaded, list):
        raise ValueError("関節とマーカーの記録には JSON 配列が必要です。")
    by_id = {row["id"]: row for row in defaults}
    recorded = {}
    for row in loaded:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] in recorded:
            raise ValueError("関節またはマーカーの ID が不正または重複しています。")
        row_id = row["id"]
        base = by_id.get(row_id, dict.fromkeys(MARKER_FIELDS))
        recorded[row_id] = _object(base, row)
    if fixed_order:
        if list(recorded) != [row_id for row_id in by_id if row_id in recorded]:
            raise ValueError("関節の ID と順序はテンプレートに従ってください。")
        return [recorded.get(row_id, row) for row_id, row in by_id.items()]

    # Marker IDs and order matter to the exporter. Fill only vacant template slots.
    blanks = [row for row in defaults if row["id"] not in recorded]
    return list(recorded.values()) + blanks[:max(0, len(defaults) - len(recorded))]


def load_template():
    return load_record(TEMPLATE_PATH)


def merge_with_template(loaded):
    return _merge(load_template(), loaded)


def _merge(template, loaded):
    if (not isinstance(loaded, dict) or loaded.get("schema") != template["schema"]
            or type(loaded.get("schema_version")) is not int
            or loaded["schema_version"] != template["schema_version"]):
        raise ValueError("calibration_first_motion v1 の記録が必要です。")
    record = _object(template, loaded)
    for key, defaults in template.items():
        if isinstance(defaults, dict):
            record[key] = _object(defaults, record[key])
    record["joint_calibration"] = _rows(template["joint_calibration"], record["joint_calibration"], fixed_order=True)
    for section, key in (("camera_calibration", "markers"), ("first_motion", "joints")):
        record[section][key] = _rows(template[section][key], record[section][key], fixed_order=key == "joints")
    common.format_json(record).encode("utf-8")  # Reject escaped lone surrogates before resuming.
    grade(record)
    return record


def _parse_number(raw):
    value = common._parse_number(raw)
    if isinstance(value, int):
        too_large = abs(value) >= INT_LIMIT
    else:
        too_large = abs(value.adjusted()) > MAX_EXPONENT or len(value.as_tuple().digits) > MAX_DIGITS
    if too_large:
        raise ValueError("桁数または指数が大きすぎます。")
    return value


def _parse_ping_ids(raw):
    ids = common._parse_ping_ids(raw)
    if any(servo_id >= INT_LIMIT for servo_id in ids):
        raise ValueError("ID の桁数が大きすぎます。")
    return ids


def _parse_steps(raw):
    value = common._parse_int(raw)
    if not raw_steps(value):
        raise ValueError("生ステップ値は 0〜4095 の整数を入力してください。")
    return value


def _group(prompter, container, fields, *, heading=None, optional=()):
    prompted = False
    for key, label, parser in fields:
        if container.get(key) is not None:
            continue
        if heading and not prompted:
            prompter.say(f"\n{heading}")
        prompted = prompter.ask_field(container, key, label, parser,
                                      hint="[y/n]" if parser is common._parse_bool else "",
                                      empty_value="" if key in optional else None)
    return prompted


def _notes(prompter, container, label):
    if not container.get("notes"):
        prompter.ask_field(container, "notes", label, common._parse_string,
                           is_note=True, only_if_none=False)


def _marker_values(raw):
    fields = re.split(r"[\s,]+", raw)
    if len(fields) != len(MARKER_FIELDS):
        raise ValueError("x y u v 残差の数値5個を入力してください。")
    return dict(zip(MARKER_FIELDS, map(_parse_number, fields)))


def _camera(prompter, camera, *, before_motion):
    markers = camera["markers"]
    recorded_counts = [sum(row.get(key) is not None for key in MARKER_FIELDS) for row in markers]
    ask_unused = before_motion or recorded_counts.count(len(MARKER_FIELDS)) < 4
    needs_measurements = any(count < len(MARKER_FIELDS) for count in recorded_counts if count or ask_unused)
    if camera["calibration_file"] is None or needs_measurements or before_motion:
        prompter.say("\nカメラ平面校正 (完了したマーカーは4点以上、残差は各2 mm以下が基準)")
        prompter.say("【注意】平面校正エクスポーターを使うには、測定値がそろったマーカーがちょうど4点必要です。")
    prompter.ask_field(camera, "calibration_file", "保存した平面校正ファイルのパス", common._parse_string)
    for row, count in zip(markers, recorded_counts):
        label = f"マーカー {row['id']}"
        if count == 0 and ask_unused:
            values = prompter.ask(label, _marker_values, hint="[x y u v 残差 / Enter=未使用]")
            if values is not None:
                row.update(values)
                prompter._autosave()
        elif count:
            _group(prompter, row, [(key, f"{label} の{unit}", _parse_number)
                                   for key, unit in zip(MARKER_FIELDS, MARKER_LABELS)])

    if (needs_measurements or before_motion) and all(
        row.get(key) is not None for row in markers for key in MARKER_FIELDS
    ):
        row_id = max(row["id"] for row in markers) + 1
        while True:
            values = prompter.ask(f"追加マーカー {row_id}", _marker_values, hint="[x y u v 残差 / Enter=終了]")
            if values is None:
                break
            markers.append({"id": row_id, **values})
            prompter._autosave()
            row_id += 1


def _parse_stop_events(raw):
    if raw.lower() in EMPTY_LIST:
        return []
    parts = [part.strip() for part in raw.split("|", 2)]
    if len(parts) < 2 or not parts[1]:
        raise ValueError("「関節 | 状況 | 対処」の形式で、状況を入力してください。")
    joint = None
    if parts[0] not in ("", "-"):
        names = common._parse_joint_list(parts[0])
        if len(names) != 1:
            raise ValueError("関節を1つ指定するか、特定できなければ - を入力してください。")
        joint = names[0]
    resolution = parts[2] if len(parts) == 3 else ""
    return [{"joint": joint, "observation": parts[1], "resolution": resolution or None}]


def _stop_events(prompter, motion):
    events = motion["stop_events"]
    if events is None:
        events = prompter.ask("停止事象", _parse_stop_events, hint="[関節番号/名前/- | 状況 | 対処 / none=なし]")
        if events is None:
            return
        motion["stop_events"] = events
        prompter._autosave()
    else:
        for index, event in enumerate(events, 1):
            if not (event.get("resolution") or "").strip():
                # Not a note: a bare q must pause instead of resolving the event.
                prompter.ask_field(event, "resolution", f"停止事象 {index} の対処 ({event['observation']})",
                                   common._parse_string, only_if_none=False)
        if motion["combined_reference_pose_observation"]:
            return
    while events:
        additional = prompter.ask("追加の停止事象", _parse_stop_events, hint="[関節 | 状況 | 対処 / Enter=終了]")
        if not additional:
            break
        events.extend(additional)
        prompter._autosave()


def _parse_attachments(raw):
    if raw.lower() in EMPTY_LIST:
        return []
    paths = [part.strip() for part in raw.split(",")]
    if not all(paths):
        raise ValueError("ファイルのパスをコンマで区切って入力してください。")
    return paths


def prompt_prerequisites(prompter, record, *, heading="事前条件"):
    return _group(prompter, record["prerequisites"], (
        ("bring_up_done", "サーボの立ち上げ確認は済んだか", common._parse_bool),
        ("power_check_passed", "電源チェックに合格したか", common._parse_bool),
        ("tools_ready", "測定工具と PC の準備ができたか", common._parse_bool),
        ("supply_used", "使用した電源", common._parse_string),
    ), heading=heading)


def _run_prompts(prompter, record, today):
    boolean = common._parse_bool
    string = common._parse_string
    session = record["session"]
    if any(session[key] is None for key in ("date", "operator", "host_software_git_hash", "notes")):
        prompter.say("\nセッション情報")
        prompter.ask_field(session, "date", "実施日 (YYYY-MM-DD)", common._parse_date,
                           hint=f"[Enter={today}, -=スキップ]", empty_value=today, skip_token="-")
        _group(prompter, session, (("operator", "作業者 (任意)", string),
                                  ("host_software_git_hash", "ホスト側ソフトウェアの Git ハッシュ (任意)", string)),
               optional=("operator", "host_software_git_hash"))
        if not session["notes"]:
            prompter.ask_field(session, "notes", "セッション情報のメモ (任意)", string,
                               empty_value="", is_note=True, only_if_none=False)

    prompt_prerequisites(prompter, record)
    _group(prompter, record["assembly_verification"], (
        ("frame_screws_snug_and_parts_intact", "フレームのねじは締まり、部品に割れはないか", boolean),
        ("horns_fixed_at_center", "全ホーンを中央 (2048) で固定したか", boolean),
        ("horn_and_center_screws_tight_no_play", "ホーンと中央のねじは締まり、がたつきはないか", boolean),
        ("cable_slack_clear", "全可動域でケーブルにゆとりがあるか", boolean),
        ("gripper_fingers_mounted_parallel_and_free", "指は平行に取り付けられ、自由に動くか", boolean),
        ("no_interference_at_extremes", "可動限界でリンク・配線・カメラ台に干渉がないか", boolean),
        ("unknown_horn_joints", "ホーン取付位置が不明な関節 [例: 3 / elbow / none=なし]", common._parse_joint_list),
    ), heading="組み立て確認")
    _group(prompter, record["link_measurements"], (
        ("link1_mm", "肩軸から肘軸 [mm]", _parse_number),
        ("link2_mm", "肘軸から手首軸 [mm]", _parse_number),
        ("link3_mm", "手首軸から閉じた指先の中心 [mm]", _parse_number),
        ("shoulder_z_mm", "作業面から肩軸までの高さ [mm]", _parse_number),
        ("shoulder_offset_mm", "ベース軸から肩軸までの水平オフセット [mm]", _parse_number),
    ), heading="リンク寸法 (2回目の測定値)")
    joint_heading = "関節オフセット校正"
    for row in record["joint_calibration"]:
        label = f"{common.JOINT_JA[row['joint']]} (ID {row['id']})"
        fields = [("reference_pose_steps", f"{label} の基準姿勢の生ステップ値", _parse_steps)]
        if "sign_flip" in row:
            fields.append(("sign_flip", f"{label} は IK の符号規約と逆か", boolean))
        fields.append(("recheck_deg", f"{label} の再確認時の基準角からの差 [度]", _parse_number))
        if _group(prompter, row, fields, heading=joint_heading):
            joint_heading = None
    _group(prompter, record["gripper"], (
        ("closed_steps", "閉じたときの生ステップ値", _parse_steps),
        ("open_steps", "開いたときの生ステップ値", _parse_steps),
        ("tracks_fractions_without_stalling", "開度 0.0 / 0.5 / 1.0 に失速せず追従したか", boolean),
    ), heading="グリッパーの可動範囲")
    motion = record["first_motion"]
    _camera(prompter, record["camera_calibration"], before_motion=motion["ping_ids"] is None)
    _group(prompter, motion, (
        ("ping_ids", "PING 応答 ID [例: 1-6 / 1,3 / none=応答なし]", _parse_ping_ids),
        ("positions_plausible", "全軸の位置の読み値は妥当な範囲か", boolean),
        ("positions_stable", "位置は2回の読み取りで安定していたか", boolean),
        ("holds_without_sagging_buzzing_or_drifting", "垂れ・うなり・ずれなしで姿勢を保持したか", boolean),
    ), heading="初動確認")
    for row in motion["joints"]:
        label = f"{common.JOINT_JA[row['joint']]} (ID {row['id']})"
        if _group(prompter, row, (("goal_deg", f"{label} の目標角 [度]", _parse_number),
                                  ("reached_deg", f"{label} の整定後の角度 [度]", _parse_number),
                                  ("back_ok", f"{label} は元の姿勢に戻ったか", boolean))):
            _notes(prompter, row, f"{label} のメモ (任意)")
    _stop_events(prompter, motion)
    prompter.ask_field(motion, "combined_reference_pose_observation", "全軸で基準姿勢に戻したときの経路全体の所見",
                       string, is_note=True)
    _group(prompter, record, (
        ("arm_params_update_commit", "ArmParams を更新した Git ハッシュ (任意)", string),
        ("attachments", "添付ファイルの相対パス [コンマ区切り / none=なし]", _parse_attachments),
    ), optional=("arm_params_update_commit",))
    if record["notes"] is None or (record["notes"] == "" and prompter.any_prompted):
        prompter.ask_field(record, "notes", "全体メモ (任意)", string,
                           empty_value="", is_note=True, only_if_none=False)


def _error(stderr, message):
    try:
        stderr.write(message + "\n")
    except UnicodeError:
        stderr.write(message.encode("ascii", "backslashreplace").decode("ascii") + "\n")
    return 2


def run_session(path, *, resume=False, force=False, stdin=None, stdout=None, stderr=None, today=None):
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    resume_command = f"{SCRIPT_HINT} --resume {shlex.quote(str(path))}"
    try:
        common._validate_target_path(path, resume=resume, force=force)
        template = load_record(TEMPLATE_PATH)
        loaded = load_record(path) if resume else template
        record = _merge(template, loaded) if resume else template
        if not resume:
            record["session"]["notes"] = record["notes"] = None
        prompter = common._SessionPrompter(path, record, allow_replace=resume or force, resume=resume,
                                          needs_save=record != loaded, stdin=stdin, stdout=stdout)
        prompter.say("=== 校正・初動確認の記録ガイド ===")
        prompter.say(f"出力先: {path}")
        prompter.say("手順: docs/calibration_first_motion.md。機器の操作は手順書に従って行ってください。")
        prompter.say("回答ごとに自動保存。はい/いいえ=y/n、スキップ=Enter、中断=q (メモ・所見欄では :q)。")
    except ERRORS as error:
        return _error(stderr, f"エラー: {error}")

    try:
        _run_prompts(prompter, record, (today or date.today()).isoformat())
        prompter.ensure_saved()
    except (common._StopSession, KeyboardInterrupt) as stop:
        if isinstance(stop, KeyboardInterrupt):
            reason, code = "割り込み (Ctrl+C)", 130
        else:
            reason = "入力終端 (EOF)" if stop.eof else "ユーザー中断"
            code = EXIT_CODES["INCOMPLETE"]
        prompter.say(f"\n{reason}のため記録を一時停止しました。")
        if prompter.saved:
            prompter.say(f"記録は {path} に保存されています。\n再開コマンド: {resume_command}")
        elif force and path.exists():
            prompter.say("まだ回答が記録されていないため、既存のファイルは変更していません。")
        else:
            prompter.say("まだ回答が記録されていないため、ファイルは作成していません。")
        return code
    except ERRORS as error:
        return _error(stderr, f"保存エラー ({path}): {error}")

    try:
        rows, verdict = grade(load_record(path))
        missing = sum(result == "INCOMPLETE" for _, result, _ in rows)
        if missing:
            prompter.say(f"\n未記録の必須チェック: {missing} 件\n再開コマンド: {resume_command}")
        prompter.say("| Check | Result | Details |\n| --- | --- | --- |")
        for check, result, details in rows:
            prompter.say(f"| {check} | {result} | {details} |")
        prompter.say(f"\n**Overall: {verdict}**")
        return EXIT_CODES[verdict]
    except ERRORS as error:
        return _error(stderr, f"エラー: {error}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="校正・初動確認の記録ガイド (機器制御なし)")
    parser.add_argument("record", type=Path, help="記録する JSON ファイル")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true", help="既存の記録の続きを入力")
    mode.add_argument("--force", action="store_true", help="既存の記録を上書きして新規作成")
    args = parser.parse_args(argv)
    return run_session(args.record, resume=args.resume, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
