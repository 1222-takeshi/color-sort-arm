"""Grade the C++ aiming solver against the preregistered geometric checks."""

import argparse
import math
from pathlib import Path
import subprocess

MOUNT_X, MOUNT_Y = 100, 0
FORWARD_DEG = 15
PAN_MIN, PAN_MAX = -85, 85
TILT_MIN, TILT_MAX = -75, 35
ERROR_LIMIT_MM = 0.5


def within_sector(dx, dy, height):
    """Test containment using the sector boundaries in mount coordinates."""
    heading = math.radians(FORWARD_DEG)
    forward = dx * math.cos(heading) + dy * math.sin(heading)
    left = -dx * math.sin(heading) + dy * math.cos(heading)
    return (
        forward > 0
        and abs(left) <= forward * math.tan(math.radians(PAN_MAX))
        and height <= math.hypot(dx, dy) * math.tan(math.radians(-TILT_MIN))
    )


def aim_error(dx, dy, height, pan, tilt):
    if not (PAN_MIN <= pan <= PAN_MAX and TILT_MIN <= tilt <= TILT_MAX):
        return math.inf
    azimuth = math.radians(FORWARD_DEG + pan)
    elevation = math.radians(tilt)
    ray_z = math.sin(elevation)
    if ray_z >= 0:
        return math.inf
    distance = -height / ray_z
    return math.hypot(
        distance * math.cos(elevation) * math.cos(azimuth) - dx,
        distance * math.cos(elevation) * math.sin(azimuth) - dy,
    )


def grade(binary):
    targets = [
        (x, y, height)
        for height in (150, 200, 250)
        for x in range(80, 281, 20)
        for y in range(-100, 101, 20)
    ]
    rows = subprocess.run(
        [str(binary.resolve())],
        input="".join(
            f"{MOUNT_X} {MOUNT_Y} {height} {FORWARD_DEG} {x} {y}\n"
            for x, y, height in targets
        ),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    if len(rows) != len(targets):
        raise ValueError(f"Expected {len(targets)} solver rows, got {len(rows)}")

    errors = []
    out_of_range = rejected = 0
    for (x, y, height), row in zip(targets, rows):
        reachable, pan, tilt = row.split()
        if reachable not in ("0", "1"):
            raise ValueError(f"Invalid reachability flag: {reachable!r}")
        pan, tilt = float(pan), float(tilt)
        dx, dy = x - MOUNT_X, y - MOUNT_Y
        if within_sector(dx, dy, height):
            error = aim_error(dx, dy, height, pan, tilt) if reachable == "1" else math.inf
            errors.append(error)
            if error > ERROR_LIMIT_MM:
                print(f"In-range failure at ({x}, {y}), height {height}: {error:g} mm")
        else:
            out_of_range += 1
            if reachable == "0":
                rejected += 1
            else:
                print(f"Out-of-range failure at ({x}, {y}), height {height}: reachable")

    on_target = sum(error <= ERROR_LIMIT_MM for error in errors)
    print(f"In range: {on_target}/{len(errors)} within {ERROR_LIMIT_MM} mm")
    if errors:
        print(f"Maximum aim error: {max(errors):.6g} mm")
    percent = 100 * rejected / out_of_range if out_of_range else 0
    print(f"Out of range: {rejected}/{out_of_range} flagged unreachable ({percent:g}%)")
    passed = bool(errors and out_of_range) and on_target == len(errors) and rejected == out_of_range
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="path to the built aim_demo")
    raise SystemExit(grade(parser.parse_args().binary))
