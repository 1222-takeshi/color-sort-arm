"""Export final_hsv_ranges from an overall-PASS ESP32-CAM acceptance record."""

import argparse
from decimal import DecimalException
import json
import os
from pathlib import Path
import sys
import tempfile

try:
    from .grade_esp32cam_acceptance import LABELS, grade
    from .grade_calibration_first_motion import load_record
except ImportError:
    from grade_esp32cam_acceptance import LABELS, grade
    from grade_calibration_first_motion import load_record

PROFILE_VERSION = 1
MAXIMA = (179, 255, 255)


def export_hsv_ranges(record):
    """Return exported HSV ranges with profile_version from a PASS record."""
    _, verdict = grade(record)
    if verdict != "PASS":
        raise ValueError(f"Record grades {verdict}; only an overall PASS can be exported")
    detection = record["e_detection"]
    ranges = detection.get("final_hsv_ranges")
    if detection.get("tuning_performed") is not True or type(ranges) is not dict:
        raise ValueError("No tuned final_hsv_ranges to export (tuning_performed must be true)")
    if set(ranges) != set(LABELS):
        raise ValueError("final_hsv_ranges must cover exactly red, green, blue, and yellow")

    exported = {"profile_version": PROFILE_VERSION}
    for label in LABELS:
        intervals = ranges[label]
        if type(intervals) is not list or not intervals:
            raise ValueError(f"{label}: expected a non-empty list of intervals")
        seen, items = set(), []
        for interval in intervals:
            if type(interval) is not dict or set(interval) != {"lower", "upper"}:
                raise ValueError(f"{label}: interval must have exactly lower and upper")
            lower, upper = interval["lower"], interval["upper"]
            for bound in (lower, upper):
                if (type(bound) is not list or len(bound) != 3
                        or any(type(c) is not int or not 0 <= c <= m
                               for c, m in zip(bound, MAXIMA))):
                    raise ValueError(f"{label}: bounds must be [H 0-179, S 0-255, V 0-255] integers")
            if any(low > high for low, high in zip(lower, upper)):
                raise ValueError(f"{label}: lower exceeds upper")
            key = (tuple(lower), tuple(upper))
            if key in seen:
                raise ValueError(f"{label}: duplicate HSV interval")
            seen.add(key)
            items.append({"lower": list(lower), "upper": list(upper)})
        exported[label] = items
    return exported


def format_json(ranges):
    """Serialize in label order with one interval per line and a final newline."""
    lines = []
    if "profile_version" in ranges:
        lines.append(f'  "profile_version": {json.dumps(ranges["profile_version"])}')
    for label in LABELS:
        items = ",\n".join(
            f'    {{"lower": {json.dumps(i["lower"])}, "upper": {json.dumps(i["upper"])}}}'
            for i in ranges[label])
        lines.append(f'  "{label}": [\n{items}\n  ]')
    return "{\n" + ",\n".join(lines) + "\n}\n"


def write_atomic(path, text, force):
    """Write text via a same-directory temp file; leave no partial output."""
    if path.is_dir() or (path.exists() and not force):
        raise ValueError(f"Refusing to overwrite {path} (use --force to replace a file)")
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.chmod(temporary, 0o644)
        if force:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)  # fails if the path appeared meanwhile
            os.unlink(temporary)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--output", type=Path,
                        help="Write here instead of stdout; refuses to overwrite without --force.")
    parser.add_argument("--force", action="store_true", help="Replace an existing --output file.")
    args = parser.parse_args(argv)
    if args.force and args.output is None:
        parser.error("--force requires --output")
    try:
        text = format_json(export_hsv_ranges(load_record(args.record)))
        if args.output is None:
            sys.stdout.write(text)
        else:
            write_atomic(args.output, text, args.force)
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
