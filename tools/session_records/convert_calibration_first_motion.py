"""Convert a passing version 1 calibration record into driver calibration JSON."""

import argparse
from decimal import Decimal, DecimalException, InvalidOperation
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

try:
    from .grade_calibration_first_motion import grade, load_record
except ImportError:
    from grade_calibration_first_motion import grade, load_record

PROFILE_VERSION = 1
STEPS_PER_REV = 4096
MAX_STEPS = STEPS_PER_REV - 1
ARM_PARAM_KEYS = ("link1", "link2", "link3", "shoulder_z", "shoulder_offset")


def _parse_angle(value):
    if isinstance(value, str):
        try:
            value = Decimal(value)
        except InvalidOperation as error:
            raise ValueError(f"Invalid wrist_roll pose angle: {value!r}") from error
    if (type(value) is int or (type(value) is float and math.isfinite(value))
            or (type(value) is Decimal and value.is_finite())):
        return value
    raise ValueError(f"Invalid wrist_roll pose angle: {value!r}")


def _round_half_away(value):
    n, d = abs(value.numerator), value.denominator
    return (-1 if value < 0 else 1) * ((2 * n + d) // (2 * d))


def _logical_zero_steps(joint, raw, sign_flip, pose_deg):
    if pose_deg == 0:
        return raw
    if not -360 < pose_deg < 360:
        raise ValueError(f"{joint} logical-zero reference_steps outside 0..{MAX_STEPS}")
    if type(pose_deg) is Decimal and pose_deg.adjusted() < -20:
        steps = raw
    else:
        direction = -1 if sign_flip else 1
        steps = _round_half_away(Fraction(raw) - direction * Fraction(pose_deg) * Fraction(STEPS_PER_REV, 360))
    if not 0 <= steps <= MAX_STEPS:
        raise ValueError(f"{joint} logical-zero reference_steps {steps} outside 0..{MAX_STEPS}")
    return steps


def convert_calibration(record, wrist_roll_pose_deg):
    """Return driver calibration values from a passing calibration record."""
    roll_deg = _parse_angle(wrist_roll_pose_deg)
    _, verdict = grade(record)
    if verdict != "PASS":
        raise ValueError(f"Calibration record verdict is {verdict}; expected PASS")

    pose_angles = {"base": 0, "shoulder": 0, "elbow": 0, "wrist_pitch": -90, "wrist_roll": roll_deg}
    joints = [{
        "id": entry["id"], "joint": entry["joint"],
        "reference_steps": _logical_zero_steps(
            entry["joint"], entry["reference_pose_steps"], entry["sign_flip"], pose_angles[entry["joint"]],
        ),
        "sign_flip": entry["sign_flip"],
    } for entry in record["joint_calibration"][:5]]

    closed_steps, open_steps = record["gripper"]["closed_steps"], record["gripper"]["open_steps"]
    if closed_steps == open_steps:
        raise ValueError(f"Gripper closed_steps and open_steps must differ ({closed_steps})")

    links = record["link_measurements"]
    return {
        "profile_version": PROFILE_VERSION,
        "joints": joints,
        "gripper": {"closed_steps": closed_steps, "open_steps": open_steps},
        "arm_params": {key: links[f"{key}_mm"] for key in ARM_PARAM_KEYS},
    }


def format_json(value, indent=0):
    """Serialize to deterministic JSON, emitting finite Decimals as numbers."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Non-finite number {value}")
        return str(value)
    if isinstance(value, (dict, list)):
        if not value:
            return "{}" if isinstance(value, dict) else "[]"
        pad = " " * (indent + 2)
        if isinstance(value, dict):
            items = [f"{pad}{json.dumps(k)}: {format_json(v, indent + 2)}" for k, v in value.items()]
            return "{\n" + ",\n".join(items) + f"\n{' ' * indent}}}"
        items = [f"{pad}{format_json(v, indent + 2)}" for v in value]
        return "[\n" + ",\n".join(items) + f"\n{' ' * indent}]"
    return json.dumps(value, allow_nan=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--wrist-roll-pose-deg", required=True,
                        help="Required operator-stated wrist_roll angle in degrees during the reference pose.")
    args = parser.parse_args(argv)
    try:
        text = format_json(convert_calibration(load_record(args.record), args.wrist_roll_pose_deg))
    except (OSError, ValueError, DecimalException, RecursionError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
