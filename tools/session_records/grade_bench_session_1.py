"""Grade one version 2 bench session record without accessing hardware."""

import argparse
from decimal import Decimal, DecimalException, Overflow, ROUND_UP, localcontext
import json
from pathlib import Path
import sys


JOINTS = ("base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper")
IDS = set(range(1, 7))
EXIT_CODES = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 3}


def section(record, key):
    value = record.get(key, {})
    if type(value) is not dict:
        raise ValueError(f"{key} must be an object")
    return value


def enum(*choices):
    return lambda value: type(value) is str and value in choices


def number(value):
    return type(value) in (int, Decimal)


def count(value):
    return type(value) is int and value >= 0


def ping_ids(value):
    return (type(value) is list and all(type(item) is int for item in value)
            and len(set(value)) == len(value))


def joint_list(value):
    return type(value) is list and all(type(item) is str and item in JOINTS for item in value)


def exact_items(value, expected):
    return len(value) == len(expected) and set(value) == expected


def observations(record, prefix, rows):
    def read(key, kind):
        value = record.get(key)
        if value is not None:
            valid = type(value) is kind if isinstance(kind, type) else kind(value)
            if not valid:
                raise ValueError(f"Invalid value for {prefix} / {key}")
        return value

    def check(key, kind=bool, meets=lambda value: value is True, *, expected=""):
        value = read(key, kind)
        result = "INCOMPLETE" if value is None else "PASS" if meets(value) else "FAIL"
        details = "not recorded" if value is None else json.dumps(value) if kind is bool else str(value)
        if expected:
            details += f" (expected {expected})"
        rows.append((f"{prefix} / {key.replace('_', ' ')}", result, details))
        return value

    return read, check


def _validate_schema(record):
    if (type(record) is not dict or record.get("schema") != "bench_session_1"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 2):
        raise ValueError("Expected bench_session_1 schema version 2")


def grade_prerequisites(record):
    _validate_schema(record)
    rows = []
    _, check = observations(section(record, "prerequisites"), "Prerequisites", rows)
    for key in ("adapter_3v3_confirmed", "polarity_confirmed", "bridge_pico_flashed_and_labelled"):
        check(key)
    check("adapter_mode", enum("uart", "not_present"), lambda value: True)
    for key in ("psu_unloaded_v", "single_servo_current_limit_a"):
        check(key, number, lambda value: value >= 0, expected="nonnegative")
    return rows


def grade(record):
    rows = grade_prerequisites(record)

    def present(value):
        return True

    def clear(value):
        return value is False

    def all_ids(value):
        return set(value) == IDS

    servos = record.get("servos")
    if type(servos) is not list or len(servos) != len(JOINTS):
        raise ValueError("Expected six servo entries")
    for servo_id, (joint, servo) in enumerate(zip(JOINTS, servos), 1):
        if (type(servo) is not dict or type(servo.get("id")) is not int
                or servo["id"] != servo_id or servo.get("joint") != joint):
            raise ValueError(f"Expected servo {servo_id} to be {joint}")
        label = f"Servo {servo_id} ({joint})"
        read, check = observations(servo, label, rows)
        for key in (
            "c001_7_4v_marking", "default_id_ping", "hand_turn_readback_smooth",
            "commanded_motion_observed", "readback_within_few_ticks", "assigned_id_ping",
            "center_marked", "labelled",
        ):
            check(key)
        if servo_id == 1:
            read("old_id_silent", bool)
        else:
            check("old_id_silent")
        check("plus_20_deg_direction", enum("CW", "CCW"), present)
        goal = check("goal_position_ticks", int, present)
        actual = check("readback_position_ticks", int, present)
        if goal is not None and actual is not None:
            rows.append((f"{label} / position", "REPORT ONLY", f"delta {abs(actual - goal)} ticks"))
        read("notes", str)

    read, check = observations(section(record, "full_bus"), "Full bus", rows)
    check("ping_ids", ping_ids, all_ids, expected="IDs 1–6")
    check("sync_read_six_sane")
    check("checksum_error_count", count, lambda value: value == 0, expected="0")
    read("notes", str)

    read, check = observations(section(record, "power"), "Power", rows)
    source = check("source", enum("bench_psu", "buck_chain"), present)
    check("source_a_no_load_setpoint_v", number, present)
    if source == "bench_psu":
        check("current_limit_a", number, present)
        check("constant_current_entered", bool, clear)
    else:
        read("current_limit_a", number)
        read("constant_current_entered", bool)
    check("far_end_b_no_load_v", number,
          lambda value: Decimal("7.35") <= value <= Decimal("7.45"), expected="7.35–7.45 V")
    check("load_duration_s", number, lambda value: value >= 30, expected="at least 30 s")
    check("load_axes", joint_list, lambda value: exact_items(value, {"base", "shoulder", "elbow"}),
          expected="base, shoulder, elbow")
    check("far_end_b_min_under_load_v", number, lambda value: value >= Decimal("6.8"),
          expected="at least 6.8 V")
    for key in ("ping_ids_before", "ping_ids_after"):
        check(key, ping_ids, all_ids, expected="IDs 1–6")
    check("servo_resets_observed", bool, clear)
    check("lost_ping_response_count", count, lambda value: value == 0, expected="0")
    check("voltage_error_bit_seen", bool, clear)
    check("heat_check_clear")
    start = check("source_a_start_v", number, present)
    end = check("source_a_end_v", number, present)
    if start is not None and end is not None:
        # Round away from zero so a drift just above the boundary still fails.
        with localcontext() as context:
            context.rounding = ROUND_UP
            context.traps[Overflow] = False
            drift = (Decimal(end) - Decimal(start)).copy_abs()
        result = "PASS" if drift <= Decimal("0.1") else "FAIL"
        rows.append(("Power / source A drift", result, f"{drift} V (expected at most 0.1 V)"))
    read("notes", str)

    read, check = observations(section(record, "stop_conditions"), "Stop conditions", rows)
    for key in (
        "servo_hot_to_touch", "psu_current_limiting_without_commanded_load",
        "voltage_error_outside_load_gate", "servo_silent_after_id_write",
    ):
        check(key, bool, clear)
    read("notes", str)

    read, _ = observations(section(record, "step_3"), "Step 3", rows)
    run = read("run", bool)
    exit_code = read("exit_code", int)
    wall_time = read("wall_time_s", number)
    timeouts = read("arrival_timeouts", joint_list)
    stdout_file = read("stdout_file", str)
    read("settling_notes", str)
    details = {True: ["ran"], False: ["skipped"], None: ["run status unrecorded"]}[run]
    if exit_code is not None:
        details.append(f"exit code {exit_code}")
    if wall_time is not None:
        details.append(f"wall time {wall_time} s")
    if timeouts is not None:
        details.append("arrival timeouts " + (", ".join(timeouts) or "none listed"))
    if stdout_file:
        details.append("stdout file recorded")
    rows.append(("Step 3", "REPORT ONLY", ", ".join(details)))

    for key, fields in (
        ("session", ("date", "host_software_git_hash", "bridge_firmware_git_hash", "notes")),
        ("attachments", ("phase_a_photo_file", "chain_layout_photo_file")),
    ):
        read, _ = observations(section(record, key), key, rows)
        for field in fields:
            read(field, str)
    read, _ = observations(record, "Record", rows)
    read("notes", str)

    results = {row[1] for row in rows}
    verdict = next(result for result in ("FAIL", "INCOMPLETE", "PASS")
                   if result == "PASS" or result in results)
    return rows, verdict


def reject_constant(value):
    raise ValueError(f"Non-finite number {value}")


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object key")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    try:
        with args.record.open(encoding="utf-8") as stream:
            record = json.load(stream, parse_float=Decimal, parse_constant=reject_constant,
                               object_pairs_hook=unique_object)
        rows, verdict = grade(record)
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2

    print("| Check | Result | Details |\n| --- | --- | --- |")
    for check, result, details in rows:
        print(f"| {check} | {result} | {details} |")
    print(f"\n**Overall: {verdict}**")
    return EXIT_CODES[verdict]


if __name__ == "__main__":
    sys.exit(main())
