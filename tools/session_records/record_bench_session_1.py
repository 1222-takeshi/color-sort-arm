"""Interactive Japanese guide to record and grade bench session 1 without touching hardware."""

import argparse
from datetime import date
from decimal import Decimal, DecimalException, InvalidOperation
import json
from pathlib import Path
import re
import sys

try:
    from .export_esp32cam_hsv_ranges import write_atomic
    from .grade_bench_session_1 import (
        EXIT_CODES,
        JOINTS,
        grade,
        reject_constant,
        unique_object,
    )
except ImportError:
    from export_esp32cam_hsv_ranges import write_atomic
    from grade_bench_session_1 import (
        EXIT_CODES,
        JOINTS,
        grade,
        reject_constant,
        unique_object,
    )

TEMPLATE_PATH = Path(__file__).with_name("bench_session_1.template.json")
JOINT_JA = {
    "base": "ベース",
    "shoulder": "肩",
    "elbow": "肘",
    "wrist_pitch": "手首ピッチ",
    "wrist_roll": "手首ロール",
    "gripper": "グリッパー",
}
INT_RE = re.compile(r"^[+-]?\d+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TRUE_TOKENS = {"y", "yes", "1", "t", "true", "はい"}
FALSE_TOKENS = {"n", "no", "0", "f", "false", "いいえ"}
QUIT_TOKENS = {"q", "quit", ":q"}


class _StopSession(Exception):
    def __init__(self, *, eof=False):
        super().__init__()
        self.eof = eof


def format_json(value, indent=0):
    """Serialize record to deterministic UTF-8 JSON, emitting finite Decimals as numbers."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Non-finite number {value}")
        return str(value)
    if isinstance(value, dict):
        if not value:
            return "{}"
        pad = " " * (indent + 2)
        items = [
            f"{pad}{json.dumps(k, ensure_ascii=False)}: {format_json(v, indent + 2)}"
            for k, v in value.items()
        ]
        return "{\n" + ",\n".join(items) + f"\n{' ' * indent}}}"
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(item, (dict, list)) for item in value):
            return "[" + ", ".join(format_json(item, indent) for item in value) + "]"
        pad = " " * (indent + 2)
        items = [f"{pad}{format_json(item, indent + 2)}" for item in value]
        return "[\n" + ",\n".join(items) + f"\n{' ' * indent}]"
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def load_template():
    with TEMPLATE_PATH.open(encoding="utf-8") as stream:
        return json.load(
            stream,
            parse_float=Decimal,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )


def load_record_strict(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(
            stream,
            parse_float=Decimal,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )


def merge_with_template(loaded):
    """Validate loaded record with the grader and fill any omitted template keys."""
    grade(loaded)
    merged = load_template()
    for section_key in (
        "session",
        "prerequisites",
        "full_bus",
        "power",
        "step_3",
        "stop_conditions",
        "attachments",
    ):
        if section_key in loaded:
            merged[section_key].update(loaded[section_key])
    for merged_servo, loaded_servo in zip(merged["servos"], loaded["servos"]):
        merged_servo.update(loaded_servo)
    if "notes" in loaded:
        merged["notes"] = loaded["notes"]
    for key, value in loaded.items():
        if key not in merged:
            merged[key] = value
    return merged


def save_record(path, record, *, allow_replace):
    write_atomic(path, format_json(record) + "\n", force=allow_replace)


def _parse_bool(raw):
    token = raw.lower()
    if token in TRUE_TOKENS:
        return True
    if token in FALSE_TOKENS:
        return False
    raise ValueError("y (はい) または n (いいえ) を入力してください。")


def _parse_enum(mapping, hint):
    def parser(raw):
        token = raw.lower()
        if token in mapping:
            return mapping[token]
        raise ValueError(f"{hint} のいずれかを入力してください。")

    return parser


def _parse_int(raw, *, min_value=None):
    if not INT_RE.match(raw):
        raise ValueError("整数を入力してください。")
    value = int(raw)
    if min_value is not None and value < min_value:
        raise ValueError(f"{min_value} 以上の整数を入力してください。")
    return value


def _parse_number(raw, *, min_value=None):
    if "_" in raw:
        raise ValueError("数値を入力してください。")
    if INT_RE.match(raw):
        value = int(raw)
    else:
        try:
            value = Decimal(raw)
        except InvalidOperation as error:
            raise ValueError("数値を入力してください。") from error
        if not value.is_finite():
            raise ValueError("有限の数値を入力してください。")
    if min_value is not None and value < min_value:
        raise ValueError(f"{min_value} 以上の数値を入力してください。")
    return value


def _parse_date(raw):
    if not DATE_RE.match(raw):
        raise ValueError("YYYY-MM-DD 形式で入力してください。")
    try:
        date.fromisoformat(raw)
    except ValueError as error:
        raise ValueError("存在する日付を YYYY-MM-DD 形式で入力してください。") from error
    return raw


def _parse_ping_ids(raw):
    token = raw.lower()
    if token in ("none", "[]"):
        return []
    if token == "all":
        return list(range(1, 7))
    ids = []
    seen = set()
    for part in re.split(r"[\s,]+", raw):
        if not part:
            continue
        if "-" in part and not part.startswith("-"):
            pieces = part.split("-")
            if len(pieces) != 2 or not (INT_RE.match(pieces[0]) and INT_RE.match(pieces[1])):
                raise ValueError("ID 範囲は 1-6 の形式で入力してください。")
            start, end = int(pieces[0]), int(pieces[1])
            if start < 0 or end < start or end - start > 255:
                raise ValueError("ID 範囲は 0 以上かつ 開始<=終了 (幅255以内) で入力してください。")
            chunk = list(range(start, end + 1))
        else:
            if not INT_RE.match(part):
                raise ValueError("ID は 0 以上の整数（または 1-6 / none）で入力してください。")
            item = int(part)
            if item < 0:
                raise ValueError("ID は 0 以上の整数で入力してください。")
            chunk = [item]
        for item in chunk:
            if item in seen:
                raise ValueError(f"ID {item} が重複しています。")
            seen.add(item)
            ids.append(item)
    if not ids:
        raise ValueError("ID 一覧または none を入力してください。")
    return ids


def _parse_joint_list(raw, *, allow_duplicates=False):
    token = raw.lower()
    if token in ("none", "[]"):
        return []
    if any(not part.strip() for part in raw.split(",")):
        raise ValueError("空の関節項目があります。関節一覧または none を入力してください。")
    joints = []
    seen = set()
    for part in raw.replace(",", " ").split():
        if "-" in part and not part.startswith("-"):
            pieces = part.split("-")
            if len(pieces) != 2 or not (INT_RE.match(pieces[0]) and INT_RE.match(pieces[1])):
                raise ValueError("関節番号の範囲は 1-3 の形式で入力してください。")
            start, end = int(pieces[0]), int(pieces[1])
            if not (1 <= start <= end <= len(JOINTS)):
                raise ValueError("関節番号は 1〜6 の範囲で入力してください。")
            chunk = [JOINTS[i - 1] for i in range(start, end + 1)]
        elif INT_RE.match(part):
            idx = int(part)
            if not (1 <= idx <= len(JOINTS)):
                raise ValueError("関節番号は 1〜6 の範囲で入力してください。")
            chunk = [JOINTS[idx - 1]]
        else:
            name = part.lower()
            if name not in JOINTS:
                valid = ", ".join(f"{i}:{j}" for i, j in enumerate(JOINTS, 1))
                raise ValueError(f"関節名が不正です ({valid})。")
            chunk = [name]
        for joint in chunk:
            if not allow_duplicates and joint in seen:
                raise ValueError(f"関節 {joint} が重複しています。")
            seen.add(joint)
            joints.append(joint)
    return joints


def _parse_string(raw):
    return raw


def _validate_target_path(path, *, resume, force):
    if path.is_dir():
        raise ValueError(f"出力先がディレクトリです: {path}")
    if not path.parent.exists() or not path.parent.is_dir():
        raise ValueError(f"出力先ディレクトリが存在しません: {path.parent}")
    if resume:
        if not path.exists():
            raise ValueError(f"再開対象のファイルが見つかりません: {path}")
    else:
        if path.exists() and not force:
            raise ValueError(
                f"出力ファイルが既に存在します: {path}\n"
                f"再開するには --resume、上書きして新規作成するには --force を指定してください。"
            )


class _SessionPrompter:
    def __init__(self, path, record, *, allow_replace, resume=False, needs_save=False, stdin, stdout):
        self.path = path
        self.record = record
        self.allow_replace = allow_replace
        # Only a resumed record is already on disk; --force leaves the old file untouched until
        # the first autosave replaces it.
        self.saved = resume and path.exists()
        self.needs_save = needs_save
        self.any_prompted = False
        self.stdin = stdin
        self.stdout = stdout

    def say(self, text=""):
        self.stdout.write(text + "\n")
        self.stdout.flush()

    def _autosave(self):
        save_record(self.path, self.record, allow_replace=self.allow_replace)
        self.allow_replace = True
        self.saved = True
        self.needs_save = False

    def ensure_saved(self):
        if not self.saved or self.needs_save:
            self._autosave()

    def ask_field(
        self,
        container,
        key,
        label,
        parser,
        *,
        hint="",
        empty_value=None,
        skip_token=None,
        is_note=False,
        only_if_none=True,
    ):
        if only_if_none and container.get(key) is not None:
            return False
        value = self.ask(label, parser, hint=hint, empty_value=empty_value,
                         skip_token=skip_token, is_note=is_note)
        if value is not None:
            container[key] = value
            self._autosave()
        return True

    def ask(self, label, parser, *, hint="", empty_value=None, skip_token=None, is_note=False):
        """Read and validate one answer, returning None for a skipped prompt."""
        self.any_prompted = True
        suffix = f" {hint}" if hint else ""
        prompt = f"{label}{suffix}: "
        while True:
            self.stdout.write(prompt)
            self.stdout.flush()
            line = self.stdin.readline()
            if line == "":
                raise _StopSession(eof=True)
            raw = line.strip()
            if raw == ":q" or (not is_note and raw.lower() in QUIT_TOKENS):
                raise _StopSession(eof=False)
            if skip_token is not None and raw == skip_token:
                return None
            if raw == "":
                return empty_value
            try:
                return parser(raw)
            except ValueError as error:
                self.say(f"  無効な入力です: {error}")


def prompt_prerequisites(
    prompter,
    record,
    *,
    heading="\n[2/8] 事前準備 (docs/wiring.md / docs/bench_session_1.md)",
):
    prereq = record["prerequisites"]
    prereq_keys = (
        "adapter_3v3_confirmed",
        "adapter_mode",
        "psu_unloaded_v",
        "polarity_confirmed",
        "single_servo_current_limit_a",
        "bridge_pico_flashed_and_labelled",
    )
    if any(prereq[k] is None for k in prereq_keys):
        prompter.say(heading)
    prompter.ask_field(
        prereq,
        "adapter_3v3_confirmed",
        "バスアダプタの UART 側が 3.3V ロジックであることを確認済みか",
        _parse_bool,
        hint="[y/n]",
    )
    prompter.ask_field(
        prereq,
        "adapter_mode",
        "バスアダプタのモードジャンパ設定",
        _parse_enum(
            {"1": "uart", "u": "uart", "uart": "uart", "2": "not_present", "n": "not_present", "not_present": "not_present"},
            "1(uart) / 2(not_present)",
        ),
        hint="[1:uart / 2:not_present]",
    )
    prompter.ask_field(
        prereq,
        "psu_unloaded_v",
        "無負荷時の安定化電源 (PSU) 端子電圧 [V] (手順目安: 7.40)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    prompter.ask_field(
        prereq, "polarity_confirmed", "電源極性 (+/-) を確認済みか", _parse_bool, hint="[y/n]"
    )
    prompter.ask_field(
        prereq,
        "single_servo_current_limit_a",
        "単体確認用の電流制限設定 [A] (手順目安: 1)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    prompter.ask_field(
        prereq,
        "bridge_pico_flashed_and_labelled",
        "ブリッジ用 Pico にファーム書き込み済み＆BRIDGEラベル貼り済みか",
        _parse_bool,
        hint="[y/n]",
    )


def _run_prompts(prompter, record, *, today_str):
    # 1. Session metadata
    session = record["session"]
    section_prompted = False
    if any(session[k] is None for k in ("date", "host_software_git_hash", "bridge_firmware_git_hash", "notes")):
        prompter.say("\n[1/8] セッション情報")
    section_prompted |= prompter.ask_field(
        session,
        "date",
        "実施日 (YYYY-MM-DD)",
        _parse_date,
        hint=f"[Enter={today_str}, -=スキップ]",
        empty_value=today_str,
        skip_token="-",
    )
    section_prompted |= prompter.ask_field(
        session, "host_software_git_hash", "ホスト側ソフトウェアの Git ハッシュ (任意)", _parse_string, empty_value=""
    )
    section_prompted |= prompter.ask_field(
        session, "bridge_firmware_git_hash", "ブリッジファームウェアの Git ハッシュ (任意)", _parse_string, empty_value=""
    )
    if session["notes"] is None or (section_prompted and session["notes"] == ""):
        prompter.ask_field(
            session, "notes", "セッション情報のメモ (任意)", _parse_string,
            empty_value="", is_note=True, only_if_none=False,
        )

    # 2. Prerequisites
    prompt_prerequisites(prompter, record)

    # 3. Servos (Step 1)
    servo_header_printed = False
    for servo in record["servos"]:
        servo_id = servo["id"]
        joint = servo["joint"]
        required_keys = [
            "c001_7_4v_marking",
            "default_id_ping",
            "hand_turn_readback_smooth",
            "commanded_motion_observed",
            "goal_position_ticks",
            "readback_position_ticks",
            "readback_within_few_ticks",
            "plus_20_deg_direction",
            "assigned_id_ping",
            "center_marked",
            "labelled",
        ]
        if servo_id != 1:
            required_keys.append("old_id_silent")
        if all(servo[k] is not None for k in required_keys):
            continue
        if not servo_header_printed:
            prompter.say("\n[3/8] Step 1: サーボ単体確認・ID割り当て (1台ずつ接続)")
            servo_header_printed = True
        prompter.say(f"\n--- サーボ ID {servo_id} ({joint} / {JOINT_JA[joint]}) ---")
        servo_prompted = False
        if prompter.ask_field(
            servo,
            "c001_7_4v_marking",
            "本体表記が STS3215-C001 / 7.4V であることを確認したか",
            _parse_bool,
            hint="[y/n]",
        ):
            servo_prompted = True
            if servo["c001_7_4v_marking"] is False:
                prompter.say("  注意: C001 (7.4V) 以外の個体は別保管し、ID を割り当てないでください。")
        servo_prompted |= prompter.ask_field(
            servo, "default_id_ping", "初期 ID (1) の PING に応答したか", _parse_bool, hint="[y/n]"
        )
        servo_prompted |= prompter.ask_field(
            servo,
            "hand_turn_readback_smooth",
            "手回し時に現在位置リードバックが滑らかに変化したか",
            _parse_bool,
            hint="[y/n]",
        )
        servo_prompted |= prompter.ask_field(
            servo,
            "commanded_motion_observed",
            "目標位置コマンドで実際に動作したか",
            _parse_bool,
            hint="[y/n]",
        )
        servo_prompted |= prompter.ask_field(
            servo, "goal_position_ticks", "指令した目標位置 [ticks, 整数]", _parse_int
        )
        servo_prompted |= prompter.ask_field(
            servo, "readback_position_ticks", "リードバック位置 [ticks, 整数]", _parse_int
        )
        if (
            servo["readback_within_few_ticks"] is None
            and servo["goal_position_ticks"] is not None
            and servo["readback_position_ticks"] is not None
        ):
            delta = abs(servo["readback_position_ticks"] - servo["goal_position_ticks"])
            prompter.say(f"  (参考: 目標との差 = {delta} ticks)")
        servo_prompted |= prompter.ask_field(
            servo,
            "readback_within_few_ticks",
            "リードバック位置が目標の数 ticks 以内だったか",
            _parse_bool,
            hint="[y/n]",
        )
        servo_prompted |= prompter.ask_field(
            servo,
            "plus_20_deg_direction",
            "+20度指令時の回転方向 (軸正面から見て)",
            _parse_enum({"1": "CW", "cw": "CW", "2": "CCW", "ccw": "CCW"}, "1(CW) / 2(CCW)"),
            hint="[1:CW / 2:CCW]",
        )
        servo_prompted |= prompter.ask_field(
            servo,
            "assigned_id_ping",
            f"割り当て ID ({servo_id}) の PING に応答したか",
            _parse_bool,
            hint="[y/n]",
        )
        if servo_id == 1:
            prompter.say("  ※ ID 1 (base) は旧 ID と同一のため old_id_silent は null のままにします。")
        else:
            servo_prompted |= prompter.ask_field(
                servo, "old_id_silent", "旧 ID (1) が無応答になったか", _parse_bool, hint="[y/n]"
            )
        servo_prompted |= prompter.ask_field(
            servo,
            "center_marked",
            "中央 (2048) で出力軸とホーンにペイントマーク済みか",
            _parse_bool,
            hint="[y/n]",
        )
        servo_prompted |= prompter.ask_field(
            servo, "labelled", "本体に ID と関節名のラベルを貼ったか", _parse_bool, hint="[y/n]"
        )
        if servo_prompted and servo["notes"] == "":
            prompter.ask_field(
                servo,
                "notes",
                f"サーボ {servo_id} ({joint}) のメモ (任意)",
                _parse_string,
                is_note=True,
                only_if_none=False,
            )

    # 4. Full bus
    full_bus = record["full_bus"]
    bus_prompted = False
    if any(full_bus[k] is None for k in ("ping_ids", "sync_read_six_sane", "checksum_error_count")):
        prompter.say("\n[4/8] 全6軸バス確認 (docs/servo_bringup.md Step 6)")
    bus_prompted |= prompter.ask_field(
        full_bus,
        "ping_ids",
        "PING に応答した ID 一覧",
        _parse_ping_ids,
        hint="[例: 1-6 / 1,2,3 / none]",
    )
    bus_prompted |= prompter.ask_field(
        full_bus,
        "sync_read_six_sane",
        "6軸まとめての SYNC_READ がすべて正常値で返ったか",
        _parse_bool,
        hint="[y/n]",
    )
    bus_prompted |= prompter.ask_field(
        full_bus,
        "checksum_error_count",
        "チェックサムエラー回数 (0以上の整数)",
        lambda raw: _parse_int(raw, min_value=0),
    )
    if bus_prompted and full_bus["notes"] == "":
        prompter.ask_field(
            full_bus, "notes", "全6軸バス確認のメモ (任意)", _parse_string, is_note=True, only_if_none=False
        )

    # 5. Power check (Step 2)
    power = record["power"]
    power_check_keys = [
        "source",
        "source_a_no_load_setpoint_v",
        "far_end_b_no_load_v",
        "load_duration_s",
        "load_axes",
        "far_end_b_min_under_load_v",
        "ping_ids_before",
        "ping_ids_after",
        "servo_resets_observed",
        "lost_ping_response_count",
        "voltage_error_bit_seen",
        "source_a_start_v",
        "source_a_end_v",
        "heat_check_clear",
    ]
    if power["source"] == "bench_psu":
        power_check_keys.extend(("current_limit_a", "constant_current_entered"))
    power_prompted = False
    if any(power[k] is None for k in power_check_keys):
        prompter.say("\n[5/8] Step 2: 電源・負荷ゲート確認 (docs/power_check.md)")
    power_prompted |= prompter.ask_field(
        power,
        "source",
        "使用した電源",
        _parse_enum(
            {
                "1": "bench_psu",
                "psu": "bench_psu",
                "bench_psu": "bench_psu",
                "2": "buck_chain",
                "buck": "buck_chain",
                "buck_chain": "buck_chain",
            },
            "1(bench_psu) / 2(buck_chain)",
        ),
        hint="[1:bench_psu / 2:buck_chain]",
    )
    power_prompted |= prompter.ask_field(
        power,
        "source_a_no_load_setpoint_v",
        "無負荷時の電源端 A の設定電圧 [V]",
        lambda raw: _parse_number(raw, min_value=0),
    )
    if power["source"] == "bench_psu":
        power_prompted |= prompter.ask_field(
            power,
            "current_limit_a",
            "負荷試験時の電流制限設定 [A] (手順目安: 8)",
            lambda raw: _parse_number(raw, min_value=0),
        )
    power_prompted |= prompter.ask_field(
        power,
        "far_end_b_no_load_v",
        "無負荷時のバス末端 B の実測電圧 [V] (基準: 7.35〜7.45)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "load_duration_s",
        "負荷試験の実測継続時間 [秒] (基準: 30以上)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "load_axes",
        "負荷試験で動かした関節 (基準: base, shoulder, elbow)",
        lambda raw: _parse_joint_list(raw, allow_duplicates=False),
        hint="[例: 1-3 / base,shoulder,elbow / none]",
    )
    power_prompted |= prompter.ask_field(
        power,
        "far_end_b_min_under_load_v",
        "負荷試験中のバス末端 B 最小電圧 [V] (基準: 6.8以上)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "ping_ids_before",
        "負荷試験前の PING 応答 ID 一覧",
        _parse_ping_ids,
        hint="[例: 1-6 / none]",
    )
    power_prompted |= prompter.ask_field(
        power,
        "ping_ids_after",
        "負荷試験後の PING 応答 ID 一覧",
        _parse_ping_ids,
        hint="[例: 1-6 / none]",
    )
    power_prompted |= prompter.ask_field(
        power,
        "servo_resets_observed",
        "負荷試験中にサーボのリセットが発生したか (発生なし=n)",
        _parse_bool,
        hint="[y/n]",
    )
    power_prompted |= prompter.ask_field(
        power,
        "lost_ping_response_count",
        "PING 応答欠落回数 (0以上の整数, 基準: 0)",
        lambda raw: _parse_int(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "voltage_error_bit_seen",
        "試験後リードで電圧エラービットが立っていたか (なし=n)",
        _parse_bool,
        hint="[y/n]",
    )
    if power["source"] == "bench_psu":
        power_prompted |= prompter.ask_field(
            power,
            "constant_current_entered",
            "負荷試験中に PSU が定電流 (CC) モードに入ったか (入らず=n)",
            _parse_bool,
            hint="[y/n]",
        )
    power_prompted |= prompter.ask_field(
        power,
        "source_a_start_v",
        "負荷試験開始時の電源端 A 電圧 [V]",
        lambda raw: _parse_number(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "source_a_end_v",
        "負荷試験終了時の電源端 A 電圧 [V] (開始との差 0.1V 以内)",
        lambda raw: _parse_number(raw, min_value=0),
    )
    power_prompted |= prompter.ask_field(
        power,
        "heat_check_clear",
        "試験後の手触り確認でコネクタ・ケーブルに異常な発熱がなかったか (問題なし=y)",
        _parse_bool,
        hint="[y/n]",
    )
    if power_prompted and power["notes"] == "":
        prompter.ask_field(
            power, "notes", "電源・負荷確認のメモ (任意)", _parse_string, is_note=True, only_if_none=False
        )

    # 6. Step 3 (optional, report-only)
    step_3 = record["step_3"]
    step3_needs = step_3["run"] is None or (
        step_3["run"] is True
        and any(step_3[k] is None for k in (
            "exit_code", "wall_time_s", "stdout_file", "arrival_timeouts", "settling_notes",
        ))
    )
    if step3_needs:
        prompter.say("\n[6/8] Step 3: 実機バスでの初回動作 (任意・レポート専用)")
    if prompter.ask_field(
        step_3,
        "run",
        "Step 3 (color_sort --synthetic --port ...) を実行したか",
        _parse_bool,
        hint="[y/n]",
    ):
        if step_3["run"] is False:
            prompter.say("  ※ Step 3 は未実行のため、詳細項目は既定値のままにします。")
    if step_3["run"] is True:
        prompter.ask_field(
            step_3, "exit_code", "コマンドの終了コード (整数)", _parse_int
        )
        prompter.ask_field(
            step_3,
            "wall_time_s",
            "実行にかかった合計時間 [秒]",
            lambda raw: _parse_number(raw, min_value=0),
        )
        if step_3["stdout_file"] is None:
            step_3["stdout_file"] = prompter.ask(
                "標準出力ログのファイル名/相対パス (任意)", _parse_string, empty_value=""
            )
            # Save pending follow-ups together with the log answer so resume can find them.
            step_3["arrival_timeouts"] = step_3["arrival_timeouts"] or None
            step_3["settling_notes"] = step_3["settling_notes"] or None
            prompter._autosave()
        prompter.ask_field(
            step_3,
            "arrival_timeouts",
            "到達タイムアウトした関節 (なし=Enter または none)",
            lambda raw: _parse_joint_list(raw, allow_duplicates=True),
            hint="[例: shoulder / 2 / none]",
            empty_value=[],
        )
        prompter.ask_field(
            step_3,
            "settling_notes",
            "収束・整定の様子に関するメモ (任意)",
            _parse_string,
            empty_value="",
            is_note=True,
        )

    # 7. Stop conditions
    stops = record["stop_conditions"]
    stop_items = (
        ("servo_hot_to_touch", "触れないほど熱いサーボがあったか (異常なし=n)"),
        (
            "psu_current_limiting_without_commanded_load",
            "無負荷時に PSU が電流制限に入ったか (異常なし=n)",
        ),
        ("voltage_error_outside_load_gate", "負荷ゲート以外で電圧エラーが出たか (異常なし=n)"),
        ("servo_silent_after_id_write", "ID 書き込み後にサーボが応答しなくなったか (異常なし=n)"),
    )
    stop_prompted = False
    if any(stops[k] is None for k, _ in stop_items):
        prompter.say("\n[7/8] 停止条件の確認 (docs/bench_session_1.md)")
    for key, label in stop_items:
        if prompter.ask_field(stops, key, label, _parse_bool, hint="[y/n]"):
            stop_prompted = True
            if stops[key] is True:
                prompter.say("  注意: 停止条件が記録されました。電源を切り、状況をメモに記録してください。")
    if stop_prompted and stops["notes"] == "":
        prompter.ask_field(
            stops, "notes", "停止条件・異常発生時のメモ (任意)", _parse_string, is_note=True, only_if_none=False
        )

    # 8. Attachments & overall notes
    attachments = record["attachments"]
    att_needs = any(
        attachments[k] is None for k in ("phase_a_photo_file", "chain_layout_photo_file")
    )
    notes_needs = record["notes"] is None or (record["notes"] == "" and (att_needs or prompter.any_prompted))
    if att_needs or notes_needs:
        prompter.say("\n[8/8] 添付ファイル・全体メモ")
    prompter.ask_field(
        attachments, "phase_a_photo_file", "Phase A 記録表の写真ファイル名/相対パス (任意)", _parse_string, empty_value=""
    )
    prompter.ask_field(
        attachments,
        "chain_layout_photo_file",
        "ラベル済みチェーン配置の写真ファイル名/相対パス (任意)",
        _parse_string,
        empty_value="",
    )
    if notes_needs:
        prompter.ask_field(
            record, "notes", "セッション全体のメモ (任意)", _parse_string,
            empty_value="", is_note=True, only_if_none=False,
        )


def _print_grade_report(path, stdout):
    loaded = load_record_strict(path)
    rows, verdict = grade(loaded)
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
            f"  python3 tools/session_records/record_bench_session_1.py --resume {path}\n"
        )

    stdout.write("\n| Check | Result | Details |\n| --- | --- | --- |\n")
    for check, result, details in rows:
        stdout.write(f"| {check} | {result} | {details} |\n")
    stdout.write(f"\n**Overall: {verdict}**\n")
    stdout.flush()
    return EXIT_CODES[verdict]


def _report_save_failure(stderr, path, error):
    stderr.write(
        f"保存エラー: 記録を保存できませんでした ({path})。"
        "既存のファイルおよび保存済みの回答は変更していません。\n"
        f"詳細: {type(error).__name__}: {error}\n"
    )
    return 2


def run_session(
    path,
    *,
    resume=False,
    force=False,
    stdin=None,
    stdout=None,
    stderr=None,
    today=None,
):
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    today_str = (date.today() if today is None else today).isoformat()

    try:
        _validate_target_path(path, resume=resume, force=force)
        record = merge_with_template(load_record_strict(path)) if resume else load_template()
        if not resume:
            record["session"]["notes"] = record["notes"] = None
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        stderr.write(f"エラー: {error}\n")
        return 2

    prompter = _SessionPrompter(
        path, record, allow_replace=resume or force, resume=resume, stdin=stdin, stdout=stdout
    )
    mode_label = "再開" if resume else "新規"
    prompter.say(f"=== ベンチセッション1 記録ガイド ({mode_label} / bench_session_1 v2) ===")
    prompter.say(f"出力先: {path}")
    prompter.say("入力方法: はい/いいえ=[y/n], スキップ=Enter, 中断=q (メモ欄では :q)")
    prompter.say("各回答のたびに自動保存されます。ハードウェア操作コマンドは実行しません。")

    try:
        _run_prompts(prompter, record, today_str=today_str)
    except _StopSession as stop:
        reason = "入力終端 (EOF)" if stop.eof else "ユーザー中断"
        prompter.say(f"\n{reason}のため記録を一時停止しました。")
        if prompter.saved:
            prompter.say(
                f"ここまでの回答は {path} に保存されています。\n"
                f"再開コマンド: python3 tools/session_records/record_bench_session_1.py --resume {path}"
            )
        else:
            if force and path.exists():
                prompter.say("まだ回答が記録されていないため、既存のファイルは変更していません。")
            else:
                prompter.say("まだ回答が記録されていないため、ファイルは作成していません。")
        return EXIT_CODES["INCOMPLETE"]
    except KeyboardInterrupt:
        prompter.say("\n割り込み (Ctrl+C) により記録を一時停止しました。")
        if prompter.saved:
            prompter.say(
                f"ここまでの回答は {path} に保存されています。\n"
                f"再開コマンド: python3 tools/session_records/record_bench_session_1.py --resume {path}"
            )
        return 130
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        return _report_save_failure(stderr, path, error)

    try:
        prompter.ensure_saved()
        return _print_grade_report(path, stdout)
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        stderr.write(f"エラー: {error}\n")
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="Path to the bench session 1 JSON record.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--resume",
        action="store_true",
        help="Resume an existing bench session 1 JSON record, prompting only unrecorded fields.",
    )
    mode.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing file and start a fresh record from the template.",
    )
    args = parser.parse_args(argv)
    return run_session(args.record, resume=args.resume, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
