#!/usr/bin/env python3
"""Grade a built color_sort binary against generated work-plane scenes."""

import argparse
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys

LABELS = {"red", "green", "blue", "yellow"}
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
COUNT = re.compile(r"([0-9]+) object\(s\) detected")
DETECTION = re.compile(
    rf"detected: (\S+) @ px\({NUMBER}, {NUMBER}\) -> mm\(({NUMBER}), ({NUMBER})\)"
)


def parse_detections(stdout):
    counts = []
    detections = []
    for line in stdout.splitlines():
        if match := COUNT.fullmatch(line):
            counts.append(int(match[1]))
        if line.startswith("detected:"):
            match = DETECTION.fullmatch(line)
            if match is None:
                raise ValueError(f"Malformed detection line: {line}")
            label, x, y = match.groups()
            x, y = float(x), float(y)
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError(f"Non-finite detection position: {line}")
            detections.append((label, x, y))
    if counts != [len(detections)]:
        raise ValueError("Expected one object count matching the detection lines")
    return detections


def match_errors(truth, detections):
    errors = []
    remaining = list(detections)
    for obj in truth:
        candidates = [
            (math.hypot(x - obj["x_mm"], y - obj["y_mm"]), index)
            for index, (label, x, y) in enumerate(remaining)
            if label == obj["label"]
        ]
        if candidates:
            distance, index = min(candidates)
            if distance <= 10:
                errors.append(distance)
                remaining.pop(index)
    return errors


def evaluate_scene(binary, scene):
    try:
        truth = json.loads((scene / "ground_truth.json").read_text(encoding="utf-8"))
        if len(truth) != 4 or {obj["label"] for obj in truth} != LABELS:
            raise ValueError("Expected one ground-truth object per detector label")
        if not all(math.isfinite(obj[axis]) for obj in truth for axis in ("x_mm", "y_mm")):
            raise ValueError("Non-finite ground-truth position")
        process = subprocess.run(
            [str(binary), "--image", str(scene / "scene.png"),
             "--calibration", str(scene / "calibration.txt")],
            capture_output=True, text=True, timeout=30,
        )
        if process.returncode:
            detail = process.stderr.strip() or process.stdout.strip()
            raise ValueError(f"color_sort exited with status {process.returncode}: {detail}")
        return match_errors(truth, parse_detections(process.stdout))
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"{scene}: {error}") from error


def evaluate_set(binary, directory):
    scenes = [directory / f"scene_{number:02d}" for number in range(1, 21)]
    errors = sorted(error for scene in scenes for error in evaluate_scene(binary, scene))
    expected = len(scenes) * len(LABELS)
    p95 = None
    if errors:
        rank = 0.95 * (len(errors) - 1)
        lower, upper = math.floor(rank), math.ceil(rank)
        p95 = errors[lower] + (rank - lower) * (errors[upper] - errors[lower])
    return {
        "scenes": len(scenes),
        "expected_objects": expected,
        "matched_objects": len(errors),
        "detection_rate": len(errors) / expected,
        "median_error_mm": statistics.median(errors) if errors else None,
        "p95_error_mm": p95,
    }


def summarize(report):
    def mm(value):
        return "n/a" if value is None else f"{value:.3f} mm"

    lines = []
    for name in ("clean", "degraded"):
        metrics = report[name]
        lines.append(
            f"{name}: {metrics['matched_objects']}/{metrics['expected_objects']} "
            f"detected ({metrics['detection_rate']:.1%}), "
            f"median {mm(metrics['median_error_mm'])}, p95 {mm(metrics['p95_error_mm'])}"
        )
    lines.append(f"Clean verdict: {report['clean_verdict']} (degraded set is report-only)")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built color_sort binary")
    parser.add_argument("scenes", type=Path, help="Directory containing clean and degraded scenes")
    args = parser.parse_args()

    try:
        # A failed run must not leave a previous run's verdict behind.
        for name in ("report.json", "summary.txt"):
            (args.scenes / name).unlink(missing_ok=True)
        binary = args.binary.resolve()
        report = {name: evaluate_set(binary, args.scenes / name) for name in ("clean", "degraded")}
        clean = report["clean"]
        passed = (
            clean["detection_rate"] >= 0.95
            and clean["median_error_mm"] <= 2.0
            and clean["p95_error_mm"] <= 5.0
        )
        report["clean_verdict"] = "PASS" if passed else "FAIL"
        summary = summarize(report)
        (args.scenes / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (args.scenes / "summary.txt").write_text(summary, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Harness error: {error}", file=sys.stderr)
        return 2
    print(summary, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
