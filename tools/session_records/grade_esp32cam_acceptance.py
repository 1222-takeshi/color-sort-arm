"""Validate and grade ESP32-CAM acceptance preconditions and sections A-C.

Grades only session/attachment metadata (report-only), preconditions, and
sections A-C of a version 1 esp32cam_acceptance record into table rows without
accessing hardware. Sections D-F, the overall session verdict, and the CLI are
deferred to Issue #63 so partial A-C results cannot look like a session pass.
"""

from decimal import Decimal
import math

try:
    from .grade_bench_session_1 import count, observations, section
except ImportError:
    from grade_bench_session_1 import count, observations, section

SESSION_TEXT = ("date", "firmware_git_hash", "host_software_git_hash", "supply_used")
ATTACHMENTS = (
    "a_capture_file", "d_reference_frame_file", "d_covered_frame_file", "d_uncovered_frame_file",
)
PRECONDITIONS = (
    "own_regulated_5v_supply", "firmware_flashed", "host_and_camera_same_wifi",
    "board_in_printed_case_on_pan_tilt_holder", "asymmetric_marker_placed",
)
CAPTURE_OBSERVATIONS = (
    "decodes_at_expected_dimensions", "neither_uniformly_dark_nor_blown_out",
    "marker_orientation_correct", "no_gross_color_corruption",
)


def number(value):
    return (type(value) is int
            or (type(value) is float and math.isfinite(value))
            or (type(value) is Decimal and value.is_finite()))


def nonnegative(value):
    return number(value) and value >= 0


def positive_int(value):
    return type(value) is int and value > 0


def problem_steps(value):
    return (type(value) is list
            and all(type(item) is int and item in (1, 2) for item in value)
            and len(set(value)) == len(value))


def present(value):
    return True


def clear(value):
    return value is False


def _check_vga(read, rows, prefix, key):
    value = read(key, str)
    result = "INCOMPLETE" if value is None else "PASS" if value == "VGA" else "FAIL"
    details = "not recorded" if value is None else "VGA" if value == "VGA" else "non-VGA"
    rows.append((f"{prefix} / {key.replace('_', ' ')}", result, f"{details} (expected VGA)"))


def _check_ip(read, rows, key, prior=None):
    value = read(key, str)
    if value is None:
        result, details = "INCOMPLETE", "not recorded"
    elif value.strip():
        result, details = "PASS", "recorded"
        if prior is not None and prior.strip():
            details += " (same as before)" if value == prior else " (changed)"
    else:
        result, details = "FAIL", "blank"
    rows.append((f"C / {key.replace('_', ' ')}", result, details))
    return value


def grade_a_to_c(record):
    """Validate a version 1 record and return rows for preconditions and A-C."""
    if (type(record) is not dict or record.get("schema") != "esp32cam_acceptance"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 1):
        raise ValueError("Expected esp32cam_acceptance schema version 1")

    rows = []

    read, _ = observations(section(record, "session"), "Session", rows)
    recorded = sum(read(field, str) is not None for field in SESSION_TEXT)
    voltage = read("pins_under_load_v", number)
    read("notes", str)
    v_text = (
        f"pins under load {voltage} V" if voltage is not None else "pins under load not recorded"
    )
    rows.append((
        "Session", "REPORT ONLY", f"{recorded}/{len(SESSION_TEXT)} metadata recorded, {v_text}",
    ))

    read, _ = observations(section(record, "attachments"), "Attachments", rows)
    files = [field for field in ATTACHMENTS if read(field, str) is not None]
    file_text = ", ".join(f"{field} recorded" for field in files) or "none recorded"
    rows.append(("Attachments", "REPORT ONLY", file_text))

    read, check = observations(section(record, "preconditions"), "Preconditions", rows)
    for key in PRECONDITIONS:
        check(key)
    _check_vga(read, rows, "Preconditions", "expected_framesize")

    a = section(record, "a_bring_up")
    read, check = observations(section(a, "status"), "A status", rows)
    check("http_status", count, lambda value: value == 200, expected="200")
    _check_vga(read, rows, "A status", "framesize")

    _, check = observations(section(a, "capture"), "A capture", rows)
    check("http_status", count, lambda value: value == 200, expected="200")
    for key in ("width_px", "height_px"):
        check(key, positive_int, present)
    check("mean_brightness", number, present)
    for key in CAPTURE_OBSERVATIONS:
        check(key)

    read, check = observations(a, "A", rows)
    check("problem_step", problem_steps, present)
    read("notes", str)

    b = section(record, "b_reliability")
    read, check = observations(b, "B", rows)
    attempts = check("attempts", count, lambda value: value == 50, expected="50")
    successes = read("successes", count)
    if successes is None:
        result, details = "INCOMPLETE", "not recorded"
    elif successes < 49:
        result, details = "FAIL", str(successes)
    elif attempts is None:
        result, details = "INCOMPLETE", f"{successes} (attempts not recorded)"
    else:
        result, details = ("PASS" if successes <= attempts else "FAIL"), str(successes)
    expected = "49–50" if attempts in (None, 50) else f"at least 49 and at most {attempts}"
    rows.append(("B / successes", result, f"{details} (expected {expected})"))

    _, err_check = observations(section(b, "error_counts"), "B error counts", rows)
    for key in ("http_503", "timeout", "undecodable"):
        err_check(key, count, present)

    check("hang_observed", bool, clear)
    check("longest_response_s", nonnegative, present)
    before = check("uptime_before_ms", nonnegative, present)
    after = check("uptime_after_ms", nonnegative, present)
    if before is not None and after is not None:
        result = "PASS" if after >= before else "FAIL"
        rows.append((
            "B / uptime non-decreasing", result,
            f"{before} -> {after} ms (expected after >= before)",
        ))
    read("notes", str)

    c = section(record, "c_reconnect")
    read, check = observations(c, "C", rows)
    check("drop_duration_s", nonnegative, present)
    recovered = check("recovered_without_power_cycle")
    recovery = read("recovery_s", nonnegative)
    if recovery is not None:
        result = "PASS" if recovery <= 60 else "FAIL"
        details = f"{recovery} s (expected at most 60 s)"
    elif recovered is False:
        result, details = "REPORT ONLY", "not recorded (did not recover)"
    else:
        result, details = "INCOMPLETE", "not recorded (expected at most 60 s)"
    rows.append(("C / recovery s", result, details))

    ip_before = _check_ip(read, rows, "ip_before")
    _check_ip(read, rows, "ip_after", prior=ip_before)
    check("uptime_before_ms", nonnegative, present)
    check("uptime_after_ms", nonnegative, present)
    kept = read("uptime_kept_increasing", bool)
    result = "INCOMPLETE" if kept is None else "PASS"
    details = "not recorded" if kept is None else "true" if kept else "false (reboot finding)"
    rows.append(("C / uptime kept increasing", result, details))
    read("notes", str)

    read, _ = observations(record, "Record", rows)
    read("notes", str)
    return rows
