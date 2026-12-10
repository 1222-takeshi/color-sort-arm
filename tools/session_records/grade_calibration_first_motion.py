"""Grade version 1 calibration observations through gripper range finding.

Issue #69 covers camera calibration, first motion, the overall verdict, and CLI.
"""

try:
    from .grade_bench_session_1 import JOINTS, joint_list, observations
    from .grade_esp32cam_acceptance import number, present
except ImportError:
    from grade_bench_session_1 import JOINTS, joint_list, observations
    from grade_esp32cam_acceptance import number, present


def raw_steps(value):
    return type(value) is int and 0 <= value <= 4095


def _report_metadata(record, session, rows):
    fields = ("date", "operator", "host_software_git_hash", "notes")
    recorded = sum(session(key, str) is not None for key in fields)
    rows.append(("Session", "REPORT ONLY", f"{recorded}/{len(fields)} fields recorded"))
    read, _ = observations(record, "Record", rows)
    for label, key in (("ArmParams commit", "arm_params_update_commit"), ("Notes", "notes")):
        value = read(key, str)
        rows.append((label, "REPORT ONLY", "recorded" if value is not None else "not recorded"))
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


def grade_calibration(record):
    """Return (check, result, details) rows for the Issue #68 sections."""
    if (type(record) is not dict or record.get("schema") != "calibration_first_motion"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 1):
        raise ValueError("Expected calibration_first_motion schema version 1")

    rows = []
    read, _ = observations(record, "Record", rows)

    def section(key, label):
        return observations(read(key, dict) or {}, label, rows)

    session, _ = section("session", "Session")
    _report_metadata(record, session, rows)

    read_prereq, check = section("prerequisites", "Prerequisites")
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
    return rows
