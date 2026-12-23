#!/usr/bin/env python3
"""Grade several generated scene sets in one run and write one aggregate report.

Each immediate subdirectory of the batch directory is one entry: a scenes
directory with clean/ and degraded/ sets, exactly as run_harness.py expects.
Entries are graded with run_harness's evaluation and clean criteria; the batch
only counts outcomes.
"""

import argparse
import json
from pathlib import Path
import re
import sys

import run_harness

REPORT_NAME = "batch_report.json"
SUMMARY_NAME = "batch_summary.txt"
SETS = ("clean", "degraded")
TOTALS_LINE = "Batch: {} PASS, {} FAIL, {} ERROR"
TOTALS_PATTERN = re.compile(r"Batch: [0-9]+ PASS, [0-9]+ FAIL, [0-9]+ ERROR")
BREAKDOWN_KEYS = ("detection_rate", "median_error_mm", "p95_error_mm", "error")


def grade_entry(binary, directory):
    entry = {"name": directory.name, "scenes": {}}
    metrics, problems = {}, []
    for kind in SETS:
        entry["scenes"][kind] = []
        try:
            metrics[kind] = run_harness.evaluate_set(binary, directory / kind,
                                                     entry["scenes"][kind])
        except (OSError, ValueError) as error:
            problems.append(str(error))
    if problems:
        entry.update(outcome="ERROR", failed_criteria=[], error="; ".join(problems))
        return entry
    failed = run_harness.failed_criteria(metrics["clean"])
    entry.update(outcome="FAIL" if failed else "PASS", failed_criteria=failed, **metrics)
    return entry


def scene_breakdown(entries, kind):
    scenes = [scene for entry in entries for scene in entry["scenes"][kind]]
    missed = [scene.get("missed_labels", []) for scene in scenes]
    return {
        "scenes": len(scenes),
        "with_missed_objects": sum(bool(labels) for labels in missed),
        "errors": sum("error" in scene for scene in scenes),
        "missed_by_label": {label: sum(label in labels for labels in missed)
                            for label in sorted(run_harness.LABELS)},
    }


def aggregate(entries):
    count = lambda outcome: sum(e["outcome"] == outcome for e in entries)  # noqa: E731
    breakdown = {key: sum(key in e["failed_criteria"] for e in entries)
                 for key in BREAKDOWN_KEYS[:-1]}
    breakdown["error"] = count("ERROR")
    return {
        "entries": entries,
        "totals": {"entries": len(entries), "pass": count("PASS"),
                   "fail": count("FAIL"), "error": count("ERROR")},
        "failure_breakdown": breakdown,
        "scene_breakdown": {kind: scene_breakdown(entries, kind) for kind in SETS},
    }


def summarize(report):
    lines = []
    for entry in report["entries"]:
        detail = ""
        if entry["outcome"] == "ERROR":
            detail = f": {entry['error']}"
        elif entry["failed_criteria"]:
            detail = f": failed {', '.join(entry['failed_criteria'])}"
        lines.append(f"{entry['name']}: {entry['outcome']}{detail}")
        # Only clean-set problems are listed; batch_report.json has every scene.
        for scene in entry["scenes"]["clean"]:
            prefix = f"  {entry['name']}/clean/{scene['scene']}:"
            if "error" in scene:
                lines.append(f"{prefix} error: {scene['error']}")
            elif scene["missed_labels"]:
                lines.append(f"{prefix} {scene['matched_objects']}/{scene['expected_objects']} "
                             f"matched, missed {', '.join(scene['missed_labels'])}")
    breakdown = report["failure_breakdown"]
    lines.append("Failure breakdown: " + ", ".join(f"{k} {breakdown[k]}" for k in BREAKDOWN_KEYS))
    for kind, counts in report["scene_breakdown"].items():
        missed = ", ".join(f"{k} {v}" for k, v in counts["missed_by_label"].items())
        lines.append(f"Scene breakdown ({kind}): {counts['scenes']} scenes, "
                     f"{counts['with_missed_objects']} with misses, {counts['errors']} errors; "
                     f"missed objects: {missed}")
    totals = report["totals"]
    lines.append(TOTALS_LINE.format(totals["pass"], totals["fail"], totals["error"]))
    return "\n".join(lines) + "\n"


def is_batch_output(path):
    return run_harness.is_output(
        path, REPORT_NAME,
        lambda report: (isinstance(report, dict) and {"entries", "totals"} <= report.keys()
                        and isinstance(report["entries"], list)),
        lambda line: TOTALS_PATTERN.fullmatch(line) is not None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built color_sort binary")
    parser.add_argument("batch", type=Path, help="Directory of scene-set subdirectories")
    args = parser.parse_args()

    try:
        report_path = args.batch / REPORT_NAME
        summary_path = args.batch / SUMMARY_NAME
        run_harness.clear_stale_reports((report_path, summary_path), is_batch_output)
        binary = args.binary.resolve()
        directories = sorted(path for path in args.batch.iterdir() if path.is_dir())
        if not directories:
            raise ValueError(f"{args.batch}: no scene-set subdirectories")
        report = aggregate([grade_entry(binary, directory) for directory in directories])
        summary = summarize(report)
        run_harness.write_reports(
            ((report_path, json.dumps(report, indent=2) + "\n"), (summary_path, summary)))
    except (OSError, ValueError) as error:
        print(f"Batch error: {error}", file=sys.stderr)
        return 2
    print(summary, end="")
    totals = report["totals"]
    return 2 if totals["error"] else 1 if totals["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
