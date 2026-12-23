"""Interactive Japanese guide to record and grade an ESP32-CAM acceptance session without hardware."""

import argparse
from datetime import date
from decimal import Decimal, DecimalException
import ipaddress
import json
from pathlib import Path
import re
import sys

try:
    from .grade_bench_session_1 import EXIT_CODES, reject_constant, unique_object
    from .grade_esp32cam_acceptance import LABELS, grade
    from .record_bench_session_1 import (
        INT_RE,
        _SessionPrompter,
        _StopSession,
        _parse_bool,
        _parse_date,
        _parse_int,
        _parse_number as _parse_bench_number,
        _parse_string,
        _report_save_failure,
        _validate_target_path,
        format_json,
        load_record_strict,
    )
except ImportError:
    from grade_bench_session_1 import EXIT_CODES, reject_constant, unique_object
    from grade_esp32cam_acceptance import LABELS, grade
    from record_bench_session_1 import (
        INT_RE,
        _SessionPrompter,
        _StopSession,
        _parse_bool,
        _parse_date,
        _parse_int,
        _parse_number as _parse_bench_number,
        _parse_string,
        _report_save_failure,
        _validate_target_path,
        format_json,
        load_record_strict,
    )

TEMPLATE_PATH = Path(__file__).with_name("esp32cam_acceptance.template.json")
SCRIPT_HINT = "python3 tools/session_records/record_esp32cam_acceptance.py"
LABEL_JA = {"red": "赤", "green": "緑", "blue": "青", "yellow": "黄"}
HSV_MAXIMA = (179, 255, 255)
MAX_EXPONENT = 300
MAX_DIGITS = 100
ERRORS = (OSError, ValueError, DecimalException, RecursionError)


def load_template():
    with TEMPLATE_PATH.open(encoding="utf-8") as stream:
        return json.load(
            stream,
            parse_float=Decimal,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )


def _identifier(template):
    """Return the key that names entries of a template list of objects, if any."""
    if template and all(isinstance(item, dict) for item in template):
        for key in ("label", "id"):
            if all(isinstance(item.get(key), str) for item in template):
                return key
    return None


def _merge_entries(template, loaded, identifier):
    """Merge named entries by identifier so a partial list never gains duplicates."""
    by_name = {item[identifier]: item for item in template}
    used = {item.get(identifier) for item in loaded if isinstance(item, dict)} & by_name.keys()
    merged = []
    for index, item in enumerate(loaded):
        base = None
        if isinstance(item, dict):
            name = item.get(identifier)
            if isinstance(name, str) and name in by_name:
                base = by_name[name]
            elif index < len(template) and template[index][identifier] not in used:
                base = template[index]
                used.add(base[identifier])
        merged.append(_merge(base, item) if base is not None else item)
    for item in template:
        if len(merged) >= len(template):
            break
        if item[identifier] not in used:
            merged.append(item)
            used.add(item[identifier])
    return merged


def _merge(template, loaded):
    """Fill keys omitted from loaded using the template; keep every loaded value and unknown key."""
    if isinstance(template, dict) and isinstance(loaded, dict):
        merged = {key: _merge(value, loaded[key]) if key in loaded else value
                  for key, value in template.items()}
        merged.update({key: value for key, value in loaded.items() if key not in template})
        return merged
    if isinstance(template, list) and isinstance(loaded, list):
        identifier = _identifier(template)
        if identifier is not None:
            return _merge_entries(template, loaded, identifier)
        merged = [_merge(template[i], item) if i < len(template) else item
                  for i, item in enumerate(loaded)]
        merged.extend(template[len(loaded):])
        return merged
    if loaded is None and isinstance(template, (dict, list)):
        return template
    return loaded


def merge_with_template(loaded):
    """Validate a loaded record with the grader, then fill omitted template keys."""
    grade(loaded)
    return _merge(load_template(), loaded)


def _parse_number(raw, *, min_value=None):
    """Parse a measurement, refusing magnitudes that would stall exact grading."""
    value = _parse_bench_number(raw, min_value=min_value)
    if isinstance(value, Decimal) and value and (
        abs(value.adjusted()) > MAX_EXPONENT or len(value.as_tuple().digits) > MAX_DIGITS
    ):
        raise ValueError("桁数または指数が大きすぎます。")
    return value


def _parse_http_status(raw):
    value = _parse_int(raw)
    if not 100 <= value <= 599:
        raise ValueError("100〜599 の HTTP ステータスを入力してください。")
    return value


def _parse_framesize(raw):
    return raw.upper()


def _parse_ip(raw):
    try:
        ipaddress.ip_address(raw)
    except ValueError as error:
        raise ValueError("IP アドレス (例: 192.168.1.50) を入力してください。") from error
    return raw


def _parse_steps(raw):
    if raw.lower() in ("none", "[]"):
        return []
    steps = []
    for part in re.split(r"[\s,]+", raw):
        if part not in ("1", "2"):
            raise ValueError("手順番号は 1 と 2 のみ (例: 2 / 1,2 / none) です。")
        if int(part) in steps:
            raise ValueError(f"手順 {part} が重複しています。")
        steps.append(int(part))
    return steps


def _parse_run_count(raw):
    value = _parse_int(raw, min_value=0)
    if value > 10:
        raise ValueError("0〜10 の整数を入力してください。")
    return value


def _parse_hsv_intervals(raw):
    intervals, seen = [], set()
    for chunk in raw.split(";"):
        parts = [part for part in re.split(r"[\s,]+", chunk.strip()) if part]
        if len(parts) != 6 or not all(INT_RE.match(part) for part in parts):
            raise ValueError("H S V 下限と H S V 上限の整数6個を入力してください (複数は ; 区切り)。")
        values = [int(part) for part in parts]
        lower, upper = values[:3], values[3:]
        if any(not 0 <= value <= maximum for value, maximum in zip(lower + upper, HSV_MAXIMA * 2)):
            raise ValueError("範囲外です (H 0〜179, S/V 0〜255)。")
        if any(low > high for low, high in zip(lower, upper)):
            raise ValueError("下限は上限以下にしてください。")
        if (tuple(lower), tuple(upper)) in seen:
            raise ValueError("同じ範囲が重複しています。")
        seen.add((tuple(lower), tuple(upper)))
        intervals.append({"lower": lower, "upper": upper})
    return intervals


def _nonneg(raw):
    return _parse_number(raw, min_value=0)


def _count(raw):
    return _parse_int(raw, min_value=0)


def _positive(raw):
    return _parse_int(raw, min_value=1)


def _ask_group(prompter, container, specs):
    """Ask every unrecorded field in specs; return whether anything was prompted."""
    prompted = False
    for key, label, parser, hint in specs:
        prompted |= prompter.ask_field(container, key, label, parser, hint=hint)
    return prompted


def _needs(container, specs):
    return any(container.get(spec[0]) is None for spec in specs)


def _ask_notes(prompter, container, label, prompted):
    if prompted and container.get("notes") == "":
        prompter.ask_field(
            container, "notes", label, _parse_string, is_note=True, only_if_none=False
        )


YN = "[y/n]"
FRAMESIZE_HINT = "[例: VGA]"


def _run_session_a(prompter, record):
    a = record["a_bring_up"]
    status, capture = a["status"], a["capture"]
    status_specs = (
        ("http_status", "GET /status の HTTP ステータス (基準: 200)", _parse_http_status, ""),
        ("framesize", "GET /status が報告した framesize (基準: VGA)", _parse_framesize, FRAMESIZE_HINT),
    )
    capture_specs = (
        ("http_status", "GET /capture の HTTP ステータス (基準: 200)", _parse_http_status, ""),
        ("width_px", "デコードした画像の幅 [px]", _positive, ""),
        ("height_px", "デコードした画像の高さ [px]", _positive, ""),
        ("mean_brightness", "平均輝度 (尺度と測り方は後でメモに記載)", _nonneg, ""),
        ("decodes_at_expected_dimensions", "期待サイズ (VGA) で JPEG としてデコードできたか", _parse_bool, YN),
        ("neither_uniformly_dark_nor_blown_out", "全体が暗すぎず白飛びもしていないか", _parse_bool, YN),
        ("marker_orientation_correct", "非対称マーカーが想定した隅に写っていたか (向きが正しい)", _parse_bool, YN),
        ("no_gross_color_corruption", "色の異常 (全面緑/紫かぶり・画面の裂け) がなかったか", _parse_bool, YN),
    )
    step_specs = (
        ("problem_step", "問題があった手順番号 (なし=none)", _parse_steps, "[例: 2 / 1,2 / none]"),
    )
    if (_needs(status, status_specs) or _needs(capture, capture_specs)
            or _needs(a, step_specs)):
        prompter.say("\n[3/9] A: ピンマップ・立ち上げ確認 (docs/esp32cam_acceptance.md Section A)")
    prompted = _ask_group(prompter, status, status_specs)
    prompted |= _ask_group(prompter, capture, capture_specs)
    prompted |= _ask_group(prompter, a, step_specs)
    _ask_notes(prompter, a, "A の問題点と対処のメモ (任意)", prompted)


def _run_session_b(prompter, record):
    b = record["b_reliability"]
    counts = b["error_counts"]
    count_specs = (
        ("http_503", "HTTP 503 の回数 (なし=0)", _count, ""),
        ("timeout", "タイムアウトの回数 (なし=0)", _count, ""),
        ("undecodable", "JPEG としてデコードできなかった回数 (なし=0)", _count, ""),
    )
    head = (
        ("attempts", "実施した /capture 要求の回数 (基準: 50)", _count, ""),
        ("successes", "成功した回数 (基準: 49以上)", _count, ""),
    )
    tail = (
        ("hang_observed", "タイムアウトを超えて固まった要求があったか (なし=n)", _parse_bool, YN),
        ("longest_response_s", "最長の応答時間 [秒]", _nonneg, ""),
        ("uptime_before_ms", "開始時の uptime_ms", _nonneg, ""),
        ("uptime_after_ms", "終了時の uptime_ms (開始以上が基準)", _nonneg, ""),
    )
    if _needs(b, head + tail) or _needs(counts, count_specs):
        prompter.say("\n[4/9] B: 取得の信頼性 (1秒間隔で連続50回)")
    prompted = _ask_group(prompter, b, head)
    prompted |= _ask_group(prompter, counts, count_specs)
    prompted |= _ask_group(prompter, b, tail)
    _ask_notes(prompter, b, "B のメモ (任意)", prompted)


def _run_session_c(prompter, record):
    c = record["c_reconnect"]
    before = (
        ("ip_before", "切断前のボード IP アドレス", _parse_ip, ""),
        ("uptime_before_ms", "切断前の uptime_ms", _nonneg, ""),
        ("drop_duration_s", "Wi-Fi を切っていた時間 [秒] (目安: 約30)", _nonneg, ""),
        ("recovered_without_power_cycle", "電源の入れ直しなしで復帰したか", _parse_bool, YN),
    )
    recovery = (
        ("recovery_s", "ホストが AP に再接続してから /capture 成功までの時間 [秒] (基準: 60以下)",
         _nonneg, ""),
    )
    after = (
        ("ip_after", "復帰後のボード IP アドレス", _parse_ip, ""),
        ("uptime_after_ms", "復帰後の uptime_ms", _nonneg, ""),
        ("uptime_kept_increasing", "切断をまたいで uptime が増え続けたか (n=再起動した)", _parse_bool, YN),
    )
    ask_recovery = c.get("recovered_without_power_cycle") is not False
    if (_needs(c, before + after) or (ask_recovery and _needs(c, recovery))):
        prompter.say("\n[5/9] C: Wi-Fi 切断後の再接続")
    prompted = _ask_group(prompter, c, before)
    if c["recovered_without_power_cycle"] is False:
        if prompted:
            prompter.say("  ※ 復帰しなかったため recovery_s は空のままにします。状況はメモに記録してください。")
    else:
        prompted |= _ask_group(prompter, c, recovery)
    prompted |= _ask_group(prompter, c, after)
    _ask_notes(prompter, c, "C のメモ (再起動などの所見, 任意)", prompted)


def _run_session_d(prompter, record):
    d = record["d_stale_frame"]
    specs = (
        ("reference_mean_brightness", "基準フレーム (覆いなし) の平均輝度", _nonneg, ""),
        ("covered_mean_brightness", "レンズを10秒覆った後のフレームの平均輝度", _nonneg, ""),
        ("uncovered_mean_brightness", "覆いを外した後のフレームの平均輝度", _nonneg, ""),
        ("covered_frame_dark", "覆ったフレームはほぼ黒だったか", _parse_bool, YN),
        ("uncovered_frame_matches_live_scene", "外した後のフレームは現在の景色 (マーカー可視) と一致したか",
         _parse_bool, YN),
    )
    if _needs(d, specs):
        prompter.say("\n[6/9] D: 古いフレームの検出")
    prompted = _ask_group(prompter, d, specs)
    _ask_notes(prompter, d, "D のメモ (輝度の尺度・測り方, 任意)", prompted)


def _run_set_specs(run_set):
    counts = run_set["correct_counts"]
    count_specs = tuple(
        (label, f"{LABEL_JA[label]} ({label}) が正しく検出された回数 (10回中, 基準: 9以上)",
         _parse_run_count, "[0-10]")
        for label in LABELS
    )
    extra = (
        ("false_positive_count", "シーンにない色ラベルが報告された回数 (基準: 0)", _count, ""),
        ("empty_workspace_object_count", "空のワークスペースで報告された物体数 (基準: 0)", _count, ""),
    )
    return counts, count_specs, extra


def _run_set_needed(run_set):
    counts, count_specs, extra = _run_set_specs(run_set)
    return _needs(counts, count_specs) or _needs(run_set, extra)


def _ask_run_set(prompter, run_set, heading):
    counts, count_specs, extra = _run_set_specs(run_set)
    if _run_set_needed(run_set):
        prompter.say(f"  --- {heading} ---")
    prompted = _ask_group(prompter, counts, count_specs)
    return _ask_group(prompter, run_set, extra) | prompted


def _run_session_e(prompter, record):
    e = record["e_detection"]
    scene = (
        ("lamps_on", "点灯していた照明 (全消灯なら none)", _parse_string, ""),
        ("daylight", "自然光があったか", _parse_bool, YN),
    )
    tuning = (("tuning_performed", "HSV 範囲を調整したか (調整前の採点が不合格だった場合のみ)", _parse_bool, YN),)
    positions = [
        (obj, key, f"{LABEL_JA.get(obj.get('label'), obj.get('label'))} ({obj.get('label')}) の目印位置 {axis} [mm]")
        for obj in e["objects"]
        for key, axis in (("marked_x_mm", "x"), ("marked_y_mm", "y"))
    ]
    if (_needs(e, scene + tuning) or any(obj[key] is None for obj, key, _ in positions)
            or _run_set_needed(e["initial_run_set"])):
        prompter.say("\n[7/9] E: 実物体の検出 (--camera-url で10回実行)")
    prompted = _ask_group(prompter, e, scene)
    for obj, key, label in positions:
        prompted |= prompter.ask_field(obj, key, label, _parse_number)
    prompted |= _ask_run_set(prompter, e["initial_run_set"], "最初の10回セット (調整前)")
    prompted |= _ask_group(prompter, e, tuning)
    if e["tuning_performed"] is True:
        prompted |= _ask_run_set(prompter, e["frozen_repeat"], "範囲を固定してやり直した10回セット")
        if e["final_hsv_ranges"] is None:
            e["final_hsv_ranges"] = {}
        for label in LABELS:
            prompted |= prompter.ask_field(
                e["final_hsv_ranges"], label, f"最終 HSV 範囲 {LABEL_JA[label]} ({label})",
                _parse_hsv_intervals,
                hint="[H S V 下限 + H S V 上限, 複数は ; 区切り 例: 0 90 70 10 255 255; 170 90 70 179 255 255]",
            )
    _ask_notes(prompter, e, "E のメモ (調整内容など, 任意)", prompted)


def _run_session_f(prompter, record):
    f = record["f_calibration"]
    head = (
        ("calibration_file", "校正ファイル名", _parse_string, ""),
        ("pole_segment_count", "ポールのセグメント数", _positive, ""),
        ("pan_angle_deg", "パン角度 [度]", _parse_number, ""),
        ("tilt_angle_deg", "チルト角度 [度]", _parse_number, ""),
        ("framesize", "校正時の framesize (基準: VGA)", _parse_framesize, FRAMESIZE_HINT),
    )
    points = f["check_points"]
    coords = (
        ("measured_x_mm", "実測 x [mm]"),
        ("measured_y_mm", "実測 y [mm]"),
        ("reported_x_mm", "アプリ報告 x [mm]"),
        ("reported_y_mm", "アプリ報告 y [mm]"),
    )
    if _needs(f, head) or any(p.get(key) is None for p in points for key, _ in coords):
        prompter.say("\n[8/9] F: 実ワークスペースの平面校正 (フィット未使用の確認点で採点)")
    prompted = _ask_group(prompter, f, head)
    for index, point in enumerate(points, 1):
        name = point.get("id", f"check_{index}")
        for key, label in coords:
            prompted |= prompter.ask_field(
                point, key, f"{name}: {label}", _parse_number, hint=""
            )
    _ask_notes(prompter, f, "F のメモ (任意)", prompted)


def prompt_preconditions(
    prompter,
    record,
    *,
    heading="\n[2/9] 事前条件 (docs/esp32cam_acceptance.md Preconditions)",
):
    pre = record["preconditions"]
    pre_specs = (
        ("own_regulated_5v_supply", "カメラ専用の安定化 5.0V 電源で給電しているか (サーボ電源は不可)", _parse_bool, YN),
        ("firmware_flashed", "firmware/esp32cam/ を書き込み済みか", _parse_bool, YN),
        ("host_and_camera_same_wifi", "ホストとカメラが同じ Wi-Fi にいるか", _parse_bool, YN),
        ("board_in_printed_case_on_pan_tilt_holder", "ボードを印刷ケースに入れパンチルトホルダーに載せたか", _parse_bool, YN),
        ("asymmetric_marker_placed", "非対称マーカー (角を欠いたカード等) をシーンに置いたか", _parse_bool, YN),
        ("expected_framesize", "想定フレームサイズ", _parse_framesize, FRAMESIZE_HINT),
    )
    if _needs(pre, pre_specs):
        prompter.say(heading)
    return _ask_group(prompter, pre, pre_specs)


def _run_prompts(prompter, record, *, resume, today_str):
    session = record["session"]
    session_specs = (
        ("firmware_git_hash", "ファームウェアの Git ハッシュ (任意)", _parse_string, ""),
        ("host_software_git_hash", "ホスト側ソフトウェアの Git ハッシュ (任意)", _parse_string, ""),
        ("supply_used", "使用した電源の説明 (任意)", _parse_string, ""),
        ("pins_under_load_v", "負荷時の 5V ピン電圧 [V] (測れなければ Enter)", _nonneg, ""),
    )
    if session["date"] is None or _needs(session, session_specs):
        prompter.say("\n[1/9] セッション情報")
    prompted = prompter.ask_field(
        session, "date", "実施日 (YYYY-MM-DD)", _parse_date,
        hint=f"[Enter={today_str}, -=スキップ]", empty_value=today_str, skip_token="-",
    )
    prompted |= _ask_group(prompter, session, session_specs)
    _ask_notes(prompter, session, "セッション情報のメモ (任意)", prompted)

    prompt_preconditions(prompter, record)

    _run_session_a(prompter, record)
    _run_session_b(prompter, record)
    _run_session_c(prompter, record)
    _run_session_d(prompter, record)
    _run_session_e(prompter, record)
    _run_session_f(prompter, record)

    attachments = record["attachments"]
    att_specs = (
        ("a_capture_file", "Section A の取得画像ファイル名/相対パス (任意)", _parse_string, ""),
        ("d_reference_frame_file", "D 基準フレームのファイル名/相対パス (任意)", _parse_string, ""),
        ("d_covered_frame_file", "D 覆いありフレームのファイル名/相対パス (任意)", _parse_string, ""),
        ("d_uncovered_frame_file", "D 覆いなしフレームのファイル名/相対パス (任意)", _parse_string, ""),
    )
    notes_needed = record["notes"] == "" and (not resume or prompter.any_prompted)
    if _needs(attachments, att_specs) or notes_needed:
        prompter.say("\n[9/9] 添付ファイル・全体メモ")
    _ask_group(prompter, attachments, att_specs)
    if notes_needed:
        prompter.ask_field(
            record, "notes", "セッション全体のメモ (任意)", _parse_string, is_note=True, only_if_none=False
        )


def _print_grade_report(path, stdout):
    rows, verdict = grade(load_record_strict(path))
    incomplete_count = sum(1 for _, result, _ in rows if result == "INCOMPLETE")
    fail_count = sum(1 for _, result, _ in rows if result == "FAIL")

    stdout.write(f"\n=== 採点結果 ({path}) ===\n")
    if verdict == "PASS":
        stdout.write("すべての必須チェックが基準を満たしています (PASS)。\n")
    elif verdict == "FAIL":
        stdout.write(f"不合格項目が {fail_count} 件あります (FAIL)。")
        if incomplete_count:
            stdout.write(f" 未記録の必須項目も {incomplete_count} 件あります。")
        stdout.write("\n")
    else:
        stdout.write(
            f"未記録の必須項目が {incomplete_count} 件あります (INCOMPLETE)。\n"
            f"続きを記録するには次を実行してください:\n"
            f"  {SCRIPT_HINT} --resume {path}\n"
        )
    stdout.write("\n| Check | Result | Details |\n| --- | --- | --- |\n")
    for check, result, details in rows:
        stdout.write(f"| {check} | {result} | {details} |\n")
    stdout.write(f"\n**Overall: {verdict}**\n")
    stdout.flush()
    return EXIT_CODES[verdict]


def run_session(path, *, resume=False, force=False, stdin=None, stdout=None, stderr=None, today=None):
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    today_str = (date.today() if today is None else today).isoformat()

    try:
        _validate_target_path(path, resume=resume, force=force)
        record = merge_with_template(load_record_strict(path)) if resume else load_template()
    except ERRORS as error:
        stderr.write(f"エラー: {error}\n")
        return 2

    prompter = _SessionPrompter(
        path, record, allow_replace=resume or force, resume=resume, stdin=stdin, stdout=stdout
    )
    mode_label = "再開" if resume else "新規"
    prompter.say(f"=== ESP32-CAM 受入記録ガイド ({mode_label} / esp32cam_acceptance v1) ===")
    prompter.say(f"出力先: {path}")
    prompter.say("入力方法: はい/いいえ=[y/n], スキップ=Enter, 中断=q (メモ欄では :q)")
    prompter.say("各回答のたびに自動保存されます。カメラやネットワークへのアクセスは行いません。")

    resume_command = f"{SCRIPT_HINT} --resume {path}"
    try:
        _run_prompts(prompter, record, resume=resume, today_str=today_str)
    except _StopSession as stop:
        reason = "入力終端 (EOF)" if stop.eof else "ユーザー中断"
        prompter.say(f"\n{reason}のため記録を一時停止しました。")
        if prompter.saved:
            prompter.say(
                f"ここまでの回答は {path} に保存されています。\n再開コマンド: {resume_command}"
            )
        elif force and path.exists():
            prompter.say("まだ回答が記録されていないため、既存のファイルは変更していません。")
        else:
            prompter.say("まだ回答が記録されていないため、ファイルは作成していません。")
        return EXIT_CODES["INCOMPLETE"]
    except KeyboardInterrupt:
        prompter.say("\n割り込み (Ctrl+C) により記録を一時停止しました。")
        if prompter.saved:
            prompter.say(
                f"ここまでの回答は {path} に保存されています。\n再開コマンド: {resume_command}"
            )
        return 130
    except ERRORS as error:
        return _report_save_failure(stderr, path, error)

    try:
        prompter.ensure_saved()
        return _print_grade_report(path, stdout)
    except ERRORS as error:
        stderr.write(f"エラー: {error}\n")
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="Path to the ESP32-CAM acceptance JSON record.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--resume", action="store_true",
        help="Resume an existing record, prompting only unrecorded fields.",
    )
    mode.add_argument(
        "--force", action="store_true",
        help="Overwrite an existing file and start a fresh record from the template.",
    )
    args = parser.parse_args(argv)
    return run_session(args.record, resume=args.resume, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
