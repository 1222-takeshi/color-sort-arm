"""Grade a version 1 calibration and first-motion record offline."""

import argparse
from decimal import Decimal, DecimalException, MAX_EMAX, MIN_EMIN, localcontext
import json
from pathlib import Path
import sys

try:
    from .grade_bench_session_1 import (
        EXIT_CODES, IDS, JOINTS, joint_list, observations, reject_constant, unique_object,
    )
    from .grade_esp32cam_acceptance import _verdict, number, present
except ImportError:
    from grade_bench_session_1 import (
        EXIT_CODES, IDS, JOINTS, joint_list, observations, reject_constant, unique_object,
    )
    from grade_esp32cam_acceptance import _verdict, number, present

MOTION_ORDER = (5, 6, 4, 3, 2, 1)
MARKER_FIELDS = ("world_x_mm", "world_y_mm", "pixel_u", "pixel_v", "residual_mm")


def raw_steps(value):
    return type(value) is int and 0 <= value <= 4095


def _report_metadata(record, session, rows):
    fields = ("date", "operator", "host_software_git_hash", "notes")
    recorded = sum(bool(session(key, str)) for key in fields)
    rows.append(("Session", "REPORT ONLY", f"{recorded}/{len(fields)} fields recorded"))
    read, _ = observations(record, "Record", rows)
    for label, key in (("ArmParams commit", "arm_params_update_commit"), ("Notes", "notes")):
        value = read(key, str)
        rows.append((label, "REPORT ONLY", "recorded" if value else "not recorded"))
    files = read("attachments", lambda value: type(value) is list
                 and all(type(path) is str for path in value))
    details = "not recorded" if files is None else f"{len(files)} paths recorded"
    rows.append(("Attachments", "REPORT ONLY", details))


def _grade_horns(read, rows):
    centered = read("horns_fixed_at_center", bool)
    unknown = read("unknown_horn_joints", lambda value: joint_list(value)
                   and len(set(value)) == len(value))
    if centered is None or unknown is None:
        result, details = "INCOMPLETE", "center status or unknown horn list unrecorded"
    elif centered == bool(unknown):
        result, details = "FAIL", "center status conflicts with unknown horn list"
    elif unknown:
        result, details = "PASS", "offset calibration absorbs: " + ", ".join(unknown)
    else:
        result, details = "PASS", "all horns fixed at center"
    rows.append(("Assembly / horn centering", result, details))


def _grade_joints(entries, rows):
    if entries is not None and len(entries) != len(JOINTS):
        raise ValueError("Expected six joint calibration entries")
    for servo_id, joint in enumerate(JOINTS, 1):
        label = f"Joint / {servo_id} {joint}"
        entry = {} if entries is None else entries[servo_id - 1]
        if entries is not None and (
            type(entry) is not dict or type(entry.get("id")) is not int
            or entry["id"] != servo_id or entry.get("joint") != joint
        ):
            raise ValueError(f"Expected joint calibration entry {servo_id} to be {joint}")
        read, _ = observations(entry, label, rows)
        steps = read("reference_pose_steps", raw_steps)
        angle = read("recheck_deg", number)
        fields = {"reference steps": steps, "recheck degrees": angle}
        if joint != "gripper":
            fields["sign flip"] = read("sign_flip", bool)
        elif "sign_flip" in entry:
            raise ValueError("Gripper joint calibration has no sign flip")
        details = [f"{name}: {value}" if value is not None else f"{name} unrecorded"
                   for name, value in fields.items()]
        if steps is not None:
            details.append(f"offset {steps - 2048} steps")
        if angle is not None and not -2 <= angle <= 2:
            result = "FAIL"
            details.append("expected recheck within +/-2 degrees")
        else:
            result = "INCOMPLETE" if None in fields.values() else "PASS"
        rows.append((label, result, ", ".join(details)))


def _validate_schema(record):
    if (type(record) is not dict or record.get("schema") != "calibration_first_motion"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 1):
        raise ValueError("Expected calibration_first_motion schema version 1")


def grade_prerequisites(record):
    """Validate schema and return grading rows for the prerequisites section."""
    _validate_schema(record)
    rows = []
    read_record, _ = observations(record, "Record", rows)
    read_prereq, check = observations(read_record("prerequisites", dict) or {}, "Prerequisites", rows)
    for key in ("bring_up_done", "power_check_passed", "tools_ready"):
        check(key)
    supply = read_prereq("supply_used", str)
    if supply is None:
        result, details = "INCOMPLETE", "not recorded"
    elif supply.strip():
        result, details = "PASS", "recorded"
    else:
        result, details = "FAIL", "blank"
    rows.append(("Prerequisites / supply used", result, details))
    return rows


def grade_calibration(record):
    """Return (check, result, details) rows for the session."""
    _validate_schema(record)

    rows = []
    read, _ = observations(record, "Record", rows)

    def section(key, label):
        return observations(read(key, dict) or {}, label, rows)

    session, _ = section("session", "Session")
    _report_metadata(record, session, rows)

    rows.extend(grade_prerequisites(record))

    read_assembly, check = section("assembly_verification", "Assembly")
    for key in (
        "frame_screws_snug_and_parts_intact", "horn_and_center_screws_tight_no_play",
        "cable_slack_clear", "gripper_fingers_mounted_parallel_and_free", "no_interference_at_extremes",
    ):
        check(key)
    _grade_horns(read_assembly, rows)

    _, check = section("link_measurements", "Links")
    for key in ("link1_mm", "link2_mm", "link3_mm", "shoulder_z_mm"):
        check(key, number, lambda value: value > 0, expected="positive")
    check("shoulder_offset_mm", number, present)

    _grade_joints(read("joint_calibration", list), rows)

    _, check = section("gripper", "Gripper")
    for key in ("closed_steps", "open_steps"):
        check(key, raw_steps, present)
    check("tracks_fractions_without_stalling")
    _grade_camera(read("camera_calibration", dict) or {}, rows)
    _grade_motion(*section("first_motion", "First motion"), rows)
    return rows


def _grade_camera(camera, rows):
    read, _ = observations(camera, "Camera", rows)
    path = read("calibration_file", str)
    result = "INCOMPLETE" if path is None else "PASS" if path.strip() else "FAIL"
    details = "recorded" if result == "PASS" else "non-blank path required"
    rows.append(("Camera / calibration file", result, details))
    seen = set()
    complete = 0
    for entry in read("markers", list) or []:
        if type(entry) is not dict or type(entry.get("id")) is not int or entry["id"] in seen:
            raise ValueError("Expected unique integer camera marker IDs")
        marker_id = entry["id"]
        seen.add(marker_id)
        label = f"Camera / marker {marker_id}"
        field, _ = observations(entry, label, rows)
        values = [field(key, number) for key in MARKER_FIELDS]
        if all(value is None for value in values):
            continue
        if None in values:
            rows.append((label, "INCOMPLETE", "partial measurements"))
            continue
        complete += 1
        residual = values[-1]
        result = "PASS" if 0 <= residual <= 2 else "FAIL"
        rows.append((label, result, f"{residual} mm residual (expected 0–2 mm)"))
    rows.append(("Camera / marker count", "PASS" if complete >= 4 else "INCOMPLETE",
                 f"{complete} complete markers (expected at least 4)"))


def _grade_motion_joints(entries, rows):
    if entries is not None and len(entries) != len(MOTION_ORDER):
        raise ValueError("Expected six first-motion joint entries")
    for index, servo_id in enumerate(MOTION_ORDER):
        joint = JOINTS[servo_id - 1]
        label = f"First motion / {joint}"
        entry = {} if entries is None else entries[index]
        if entries is not None and (
            type(entry) is not dict or type(entry.get("id")) is not int
            or entry["id"] != servo_id or entry.get("joint") != joint
        ):
            raise ValueError(f"Expected first-motion entry {index + 1} to be {joint} (ID {servo_id})")
        read, _ = observations(entry, label, rows)
        goal, reached = (read(key, number) for key in ("goal_deg", "reached_deg"))
        back = read("back_ok", bool)
        read("notes", str)
        details = "goal or reached angle unrecorded"
        if goal is not None and reached is not None:
            with localcontext() as context:
                context.Emax, context.Emin = MAX_EMAX, MIN_EMIN
                delta = Decimal(str(reached)) - Decimal(str(goal))
            details = f"reached minus goal: {delta} degrees"
        return_status = {None: "unrecorded", False: "failed", True: "OK"}[back]
        result = "FAIL" if back is False else "INCOMPLETE" if None in (goal, reached, back) else "PASS"
        rows.append((label, result, f"{details}, return {return_status}"))


def _grade_stops(events, rows):
    label = "First motion / stop events"
    if events is None:
        rows.append((label, "INCOMPLETE", "not recorded"))
        return
    unresolved = 0
    for event in events:
        if type(event) is not dict:
            raise ValueError("Expected stop event object")
        read, _ = observations(event, label, rows)
        read("joint", lambda value: value in JOINTS)
        if not (read("observation", str) or "").strip():
            raise ValueError("Expected non-blank stop event observation")
        unresolved += not (read("resolution", str) or "").strip()
    rows.append((label, "FAIL" if unresolved else "PASS",
                 f"{len(events)} recorded, {unresolved} unresolved"))


def _grade_motion(read, check, rows):
    check("ping_ids", lambda value: type(value) is list and all(type(i) is int for i in value),
          lambda ids: len(ids) == len(IDS) and set(ids) == IDS, expected="IDs 1–6 once each")
    for key in ("positions_plausible", "positions_stable", "holds_without_sagging_buzzing_or_drifting"):
        check(key)
    _grade_motion_joints(read("joints", list), rows)
    recorded = (read("combined_reference_pose_observation", str) or "").strip()
    rows.append(("First motion / combined reference pose", "REPORT ONLY" if recorded else "INCOMPLETE",
                 "recorded" if recorded else "not recorded"))
    _grade_stops(read("stop_events", list), rows)


def grade(record):
    """Return the report rows and overall verdict."""
    rows = grade_calibration(record)
    return rows, _verdict(rows)


def load_record(path):
    """Load one calibration JSON record strictly, preserving decimal numbers."""
    with path.open(encoding="utf-8") as stream:
        return json.load(stream, parse_float=Decimal, parse_constant=reject_constant,
                         object_pairs_hook=unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    try:
        record = load_record(args.record)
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
