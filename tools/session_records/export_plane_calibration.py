"""Export PlaneCalibration text from an overall-PASS calibration/first-motion record."""

import argparse
from decimal import DecimalException
import math
from pathlib import Path
import sys

try:
    from .export_esp32cam_hsv_ranges import write_atomic
    from .grade_calibration_first_motion import MARKER_FIELDS, grade, load_record
except ImportError:
    from export_esp32cam_hsv_ranges import write_atomic
    from grade_calibration_first_motion import MARKER_FIELDS, grade, load_record


PROFILE_VERSION = 1


def _solve_homography(pixels, worlds):
    # Match PlaneCalibration::compute: fix h22 to 1 and use partial pivoting.
    rows = []
    for (u, v), (x, y) in zip(pixels, worlds):
        rows.extend((
            [u, v, 1.0, 0.0, 0.0, 0.0, -u * x, -v * x, x],
            [0.0, 0.0, 0.0, u, v, 1.0, -u * y, -v * y, y],
        ))
    for col in range(8):
        pivot = max(range(col, 8), key=lambda row: abs(rows[row][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        divisor = rows[col][col]
        if not math.isfinite(divisor) or abs(divisor) < 1e-12:
            raise ValueError("Singular or non-finite system while computing homography")
        for row in rows[col + 1:]:
            factor = row[col] / divisor
            if factor:
                for k in range(col, 9):
                    row[k] -= factor * rows[col][k]

    coefficients = [0.0] * 8 + [1.0]
    for i in range(7, -1, -1):
        value = rows[i][8]
        for k in range(i + 1, 8):
            value -= rows[i][k] * coefficients[k]
        coefficients[i] = value / rows[i][i]
    if not all(map(math.isfinite, coefficients)):
        raise ValueError("Homography coefficients are non-finite")

    # Use the same determinant and inverse checks as PlaneCalibration::load.
    a, b, c, d, e, f, g, h, i = coefficients
    cofactors = (
        e * i - f * h, f * g - d * i, d * h - e * g,
        c * h - b * i, a * i - c * g, b * g - a * h,
        b * f - c * e, c * d - a * f, a * e - b * d,
    )
    determinant = a * cofactors[0] + b * cofactors[1] + c * cofactors[2]
    if not math.isfinite(determinant) or abs(determinant) < 1e-15:
        raise ValueError("Homography determinant is singular or non-finite")
    inverse_scale = 1.0 / determinant
    if not all(math.isfinite(value * inverse_scale) for value in cofactors):
        raise ValueError("Homography inverse is non-finite")
    for u, v in pixels:
        w = g * u + h * v + i
        if (not math.isfinite(w) or abs(w) < 1e-15
                or not math.isfinite((a * u + b * v + c) / w)
                or not math.isfinite((d * u + e * v + f) / w)):
            raise ValueError("Homography cannot project a recorded marker")
    return coefficients


def export_plane_calibration(record):
    """Compute and serialize the four measured correspondences in record order."""
    _, verdict = grade(record)
    if verdict != "PASS":
        raise ValueError(f"Record grades {verdict}; only an overall PASS can be exported")

    markers = [
        marker for marker in record["camera_calibration"]["markers"]
        if all(marker.get(field) is not None for field in MARKER_FIELDS)
    ]
    if len(markers) != 4:
        raise ValueError(
            f"Found {len(markers)} complete markers; export requires exactly four "
            "(more than four makes the original fit ambiguous)"
        )

    def points(first, second):
        values = [(float(marker[first]), float(marker[second])) for marker in markers]
        if not all(math.isfinite(x) and math.isfinite(y) for x, y in values):
            raise ValueError("Marker coordinates must be finite as C++ doubles")
        return values

    pixels = points("pixel_u", "pixel_v")
    worlds = points("world_x_mm", "world_y_mm")
    coefficients = _solve_homography(pixels, worlds)

    def line(values):
        return " ".join(format(value, ".17g") for value in values)

    lines = ["# color-sort-arm plane calibration", f"profile_version {PROFILE_VERSION}",
             "homography", line(coefficients),
             "pixel_points 4", *map(line, pixels), "world_points 4", *map(line, worlds)]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--output", type=Path, help="Write here instead of stdout.")
    parser.add_argument("--force", action="store_true", help="Replace an existing output file.")
    args = parser.parse_args(argv)
    if args.force and args.output is None:
        parser.error("--force requires --output")
    try:
        result = export_plane_calibration(load_record(args.record))
        if args.output is None:
            sys.stdout.write(result)
        else:
            if args.output.resolve() == args.record.resolve():
                raise ValueError("Output must be separate from the input record")
            write_atomic(args.output, result, args.force)
    except (OSError, ValueError, OverflowError, DecimalException, RecursionError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
