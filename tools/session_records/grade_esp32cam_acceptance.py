"""Grade a version 1 ESP32-CAM acceptance record without accessing hardware."""

import argparse
from decimal import Decimal, DecimalException
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

try:
    from .grade_bench_session_1 import (
        EXIT_CODES, count, observations, reject_constant, section, unique_object,
    )
except ImportError:
    from grade_bench_session_1 import (
        EXIT_CODES, count, observations, reject_constant, section, unique_object,
    )

LABELS = ("red", "green", "blue", "yellow")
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


def _validate_schema(record):
    if (type(record) is not dict or record.get("schema") != "esp32cam_acceptance"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 1):
        raise ValueError("Expected esp32cam_acceptance schema version 1")


def grade_preconditions(record):
    """Validate schema and return grading rows for the preconditions section."""
    _validate_schema(record)
    rows = []
    read, check = observations(section(record, "preconditions"), "Preconditions", rows)
    for key in PRECONDITIONS:
        check(key)
    _check_vga(read, rows, "Preconditions", "expected_framesize")
    return rows


def grade_a_to_c(record):
    """Validate a version 1 record and return rows for preconditions and A-C."""
    _validate_schema(record)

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

    rows.extend(grade_preconditions(record))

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


def _verdict(rows):
    results = {result for _, result, _ in rows}
    for result in ("FAIL", "INCOMPLETE"):
        if result in results:
            return result
    return "PASS"


def _check_text(read, rows, prefix, key):
    value = read(key, str)
    label = f"{prefix} / {key.replace('_', ' ')}"
    if value is None:
        rows.append((label, "INCOMPLETE", "not recorded"))
    elif value.strip():
        rows.append((label, "PASS", "recorded"))
    else:
        rows.append((label, "FAIL", "blank"))
    return value


def _check_entries(read, rows, prefix, key, identifier, allowed=None):
    entries = read(key, list)
    label = f"{prefix} / {key.replace('_', ' ')}"
    if entries is None:
        rows.append((label, "INCOMPLETE", "not recorded"))
        return []

    seen = set()
    for index, entry in enumerate(entries, 1):
        if type(entry) is not dict:
            raise ValueError(f"{label} entry {index} must be an object")
        read_entry, _ = observations(entry, f"{label} entry {index}", rows)
        name = _check_text(read_entry, rows, f"{label} entry {index}", identifier)
        if name is not None:
            if name in seen or (allowed is not None and name not in allowed):
                raise ValueError(f"{label} has a duplicate or unexpected {identifier}")
            seen.add(name)

    if allowed is not None and seen != set(allowed):
        rows.append((label, "INCOMPLETE", "expected red, green, blue, and yellow"))
    elif allowed is None:
        result = "PASS" if len(entries) >= 4 else "FAIL"
        rows.append((label, result, f"{len(entries)} (expected at least 4)"))
    return entries


def _detection_run(run, prefix):
    rows = []
    read, check = observations(run, prefix, rows)
    counts = read("correct_counts", dict) or {}
    if counts.keys() - set(LABELS):
        raise ValueError(f"{prefix} has an unexpected correct-count label")
    _, check_count = observations(counts, prefix, rows)
    for label in LABELS:
        check_count(label, lambda value: count(value) and value <= 10,
                    lambda value: value >= 9, expected="at least 9 of 10")
    for key in ("false_positive_count", "empty_workspace_object_count"):
        check(key, count, lambda value: value == 0, expected="0")
    read("notes", str)
    return rows


def _hsv_ranges(ranges, rows):
    prefix = "E / final HSV ranges"
    if ranges.keys() - set(LABELS):
        raise ValueError(f"{prefix} has an unexpected label")
    read, _ = observations(ranges, prefix, rows)
    for label in LABELS:
        intervals = read(label, list)
        if intervals is None:
            rows.append((f"{prefix} / {label}", "INCOMPLETE", "not recorded"))
            continue
        if not intervals:
            raise ValueError(f"{prefix} / {label} must contain an interval")
        for index, interval in enumerate(intervals, 1):
            name = f"{prefix} / {label} interval {index}"
            if type(interval) is not dict:
                raise ValueError(f"{name} must be an object")
            _, check = observations(interval, name, rows)

            def triplet(value):
                return type(value) is list and len(value) == 3 and all(
                    type(channel) is int for channel in value
                )

            def in_range(value):
                return all(0 <= channel <= maximum
                           for channel, maximum in zip(value, (179, 255, 255)))

            lower = check("lower", triplet, in_range, expected="H 0–179, S and V 0–255")
            upper = check("upper", triplet, in_range, expected="H 0–179, S and V 0–255")
            if lower is not None and upper is not None:
                ordered = all(low <= high for low, high in zip(lower, upper))
                rows.append((name, "PASS" if ordered else "FAIL", "lower must be at most upper"))


def _grade_detection(detection, rows):
    read, check = observations(detection, "E", rows)
    _check_text(read, rows, "E", "lamps_on")
    check("daylight", bool, present)
    objects = _check_entries(read, rows, "E", "objects", "label", LABELS)
    for index, obj in enumerate(objects, 1):
        _, check_obj = observations(obj, f"E / object {index}", rows)
        for key in ("marked_x_mm", "marked_y_mm"):
            check_obj(key, number, present)

    tuned = check("tuning_performed", bool, present)
    initial = _detection_run(read("initial_run_set", dict) or {}, "E / initial run set")
    for name, result, details in initial:
        if tuned is not False and result != "INCOMPLETE":
            rows.append((name, "REPORT ONLY", f"{result} ({details})"))
        else:
            rows.append((name, result, details))

    frozen = read("frozen_repeat", dict)
    ranges = read("final_hsv_ranges", dict)
    if tuned is True or frozen is not None:
        repeat = _detection_run(frozen or {}, "E / frozen repeat")
        if tuned is True:
            rows.extend(repeat)
    if tuned is True or ranges is not None:
        _hsv_ranges(ranges or {}, rows if tuned is True else [])
    read("notes", str)


def _grade_calibration(calibration, rows):
    read, check = observations(calibration, "F", rows)
    _check_text(read, rows, "F", "calibration_file")
    check("pole_segment_count", count, positive_int, expected="positive")
    check("pan_angle_deg", number, present)
    check("tilt_angle_deg", number, present)
    _check_vga(read, rows, "F", "framesize")
    points = _check_entries(read, rows, "F", "check_points", "id")
    for index, point in enumerate(points, 1):
        name = f"F / check point {index}"
        read_point, check_point = observations(point, name, rows)
        coordinates = [check_point(f"{source}_{axis}_mm", number, present)
                       for source in ("measured", "reported") for axis in ("x", "y")]
        read_point("notes", str)
        if None not in coordinates:
            mx, my, rx, ry = map(Fraction, coordinates)
            squared = (rx - mx) ** 2 + (ry - my) ** 2
            result = "PASS" if squared <= 25 else "FAIL"
            try:
                error = f"{math.sqrt(squared):.6g} mm"
            except OverflowError:
                error = "above display range"
            rows.append((f"{name} / error", result, f"{error} (expected at most 5 mm)"))
    read("notes", str)


def grade(record):
    """Return the Markdown table rows and overall session verdict."""
    rows = grade_a_to_c(record)
    read, _ = observations(record, "Record", rows)
    read_d, check = observations(read("d_stale_frame", dict) or {}, "D", rows)
    for key in ("reference_mean_brightness", "covered_mean_brightness",
                "uncovered_mean_brightness"):
        check(key, number, present)
    check("covered_frame_dark")
    check("uncovered_frame_matches_live_scene")
    read_d("notes", str)

    _grade_detection(read("e_detection", dict) or {}, rows)
    _grade_calibration(read("f_calibration", dict) or {}, rows)
    return rows, _verdict(rows)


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
