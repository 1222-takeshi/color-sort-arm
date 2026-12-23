#!/usr/bin/env python3
"""Grade a built color_sort binary against generated work-plane scenes."""

import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import re
import stat
import statistics
import subprocess
import sys

LABELS = {"red", "green", "blue", "yellow"}
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
COUNT = re.compile(r"([0-9]+) object\(s\) detected")
DETECTION = re.compile(
    rf"detected: (\S+) @ px\({NUMBER}, {NUMBER}\) -> mm\(({NUMBER}), ({NUMBER})\)"
)
VERDICT_LINE = "Clean verdict: {} (degraded set is report-only)"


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
        detections = parse_detections(process.stdout)
        # Labels are unique per scene, so matching one object at a time is equivalent.
        return {obj["label"]: next(iter(match_errors([obj], detections)), None) for obj in truth}
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"{scene}: {error}") from error


def scene_record(name, matched):
    return {
        "scene": name,
        "expected_objects": len(matched),
        "matched_objects": sum(error is not None for error in matched.values()),
        "missed_labels": sorted(label for label, error in matched.items() if error is None),
        "errors_mm": {label: error for label, error in matched.items() if error is not None},
    }


def evaluate_set(binary, directory, scene_results=None):
    """Metrics for one set. With scene_results, record every scene before failing."""
    scenes = [directory / f"scene_{number:02d}" for number in range(1, 21)]
    errors = []
    failures = []
    for scene in scenes:
        try:
            matched = evaluate_scene(binary, scene)
        except ValueError as error:
            if scene_results is None:
                raise
            failures.append(str(error))
            scene_results.append({"scene": scene.name, "error": str(error)})
            continue
        errors.extend(error for error in matched.values() if error is not None)
        if scene_results is not None:
            scene_results.append(scene_record(scene.name, matched))
    if failures:
        raise ValueError(f"{len(failures)} scene(s) not graded; first: {failures[0]}")
    errors.sort()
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


def failed_criteria(clean):
    """Names of the pre-registered clean criteria that the metrics miss."""
    median, p95 = clean["median_error_mm"], clean["p95_error_mm"]
    checks = (
        ("detection_rate", clean["detection_rate"] >= 0.95),
        ("median_error_mm", median is not None and median <= 2.0),
        ("p95_error_mm", p95 is not None and p95 <= 5.0),
    )
    return [name for name, ok in checks if not ok]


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
    lines.append(VERDICT_LINE.format(report["clean_verdict"]))
    return "\n".join(lines) + "\n"


def is_harness_output(path):
    return is_output(path, "report.json", is_report, is_verdict_line)


def is_report(report):
    return (
        isinstance(report, dict)
        and {"clean", "degraded"} <= report.keys()
        and report.get("clean_verdict") in ("PASS", "FAIL")
    )


def is_verdict_line(line):
    return line in (VERDICT_LINE.format("PASS"), VERDICT_LINE.format("FAIL"))


def is_output(path, report_name, is_report_content, is_last_line):
    if not stat.S_ISREG(path.lstat().st_mode):
        return False
    content = path.read_text(encoding="utf-8")
    if path.name == report_name:
        return is_report_content(json.loads(content))
    lines = content.splitlines()
    return bool(lines) and is_last_line(lines[-1])


def clear_stale_reports(paths, recognize=is_harness_output):
    # A blocked path must not prevent cleanup of the other verdict file.
    errors = []
    for path in paths:
        try:
            if not recognize(path):
                raise ValueError("existing path is not a harness report")
            path.unlink()
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            errors.append(f"{path}: {error}")
    if errors:
        raise OSError(", ".join(errors))


def write_reports(outputs):
    with ExitStack() as cleanup:
        for path, content in outputs:
            with path.open("x", encoding="utf-8") as stream:
                cleanup.callback(path.unlink, missing_ok=True)
                stream.write(content)
        cleanup.pop_all()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built color_sort binary")
    parser.add_argument("scenes", type=Path, help="Directory containing clean and degraded scenes")
    args = parser.parse_args()

    try:
        report_path = args.scenes / "report.json"
        summary_path = args.scenes / "summary.txt"
        clear_stale_reports((report_path, summary_path))
        binary = args.binary.resolve()
        report = {name: evaluate_set(binary, args.scenes / name) for name in ("clean", "degraded")}
        clean = report["clean"]
        passed = not failed_criteria(clean)
        report["clean_verdict"] = "PASS" if passed else "FAIL"
        summary = summarize(report)
        write_reports(((report_path, json.dumps(report, indent=2) + "\n"), (summary_path, summary)))
    except (OSError, ValueError) as error:
        print(f"Harness error: {error}", file=sys.stderr)
        return 2
    print(summary, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
