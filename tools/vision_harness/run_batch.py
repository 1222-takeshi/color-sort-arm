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
TOTALS_LINE = "Batch: {} PASS, {} FAIL, {} ERROR"
TOTALS_PATTERN = re.compile(r"Batch: [0-9]+ PASS, [0-9]+ FAIL, [0-9]+ ERROR")
BREAKDOWN_KEYS = ("detection_rate", "median_error_mm", "p95_error_mm", "error")
BREAKDOWN_PREFIX = "Failure breakdown: "
BREAKDOWN_PATTERN = re.compile(BREAKDOWN_PREFIX + ", ".join(f"{k} [0-9]+" for k in BREAKDOWN_KEYS))


def grade_entry(binary, directory):
    entry = {"name": directory.name}
    try:
        clean = run_harness.evaluate_set(binary, directory / "clean")
        degraded = run_harness.evaluate_set(binary, directory / "degraded")
    except (OSError, ValueError) as error:
        entry.update(outcome="ERROR", failed_criteria=[], error=str(error))
        return entry
    failed = run_harness.failed_criteria(clean)
    entry.update(outcome="FAIL" if failed else "PASS", failed_criteria=failed,
                 clean=clean, degraded=degraded)
    return entry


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
    breakdown = report["failure_breakdown"]
    lines.append(BREAKDOWN_PREFIX + ", ".join(f"{k} {breakdown[k]}" for k in BREAKDOWN_KEYS))
    totals = report["totals"]
    lines.append(TOTALS_LINE.format(totals["pass"], totals["fail"], totals["error"]))
    return "\n".join(lines) + "\n"


def is_batch_output(path):
    return run_harness.is_output(path, REPORT_NAME, is_batch_report, is_batch_summary)


def is_batch_report(report):
    if (not isinstance(report, dict)
            or report.keys() != {"entries", "totals", "failure_breakdown"}
            or not isinstance(report["entries"], list)):
        return False
    return all(
        isinstance(counts, dict) and counts.keys() == keys
        and all(type(value) is int and value >= 0 for value in counts.values())
        for counts, keys in (
            (report["totals"], {"entries", "pass", "fail", "error"}),
            (report["failure_breakdown"], set(BREAKDOWN_KEYS)),
        )
    )


def is_batch_summary(lines):
    return (len(lines) >= 2 and BREAKDOWN_PATTERN.fullmatch(lines[-2]) is not None
            and TOTALS_PATTERN.fullmatch(lines[-1]) is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built color_sort binary")
    parser.add_argument("batch", type=Path, help="Directory of scene-set subdirectories")
    args = parser.parse_args()

    try:
        report_path = args.batch / REPORT_NAME
        summary_path = args.batch / SUMMARY_NAME
        run_harness.clear_stale_reports((report_path, summary_path), is_batch_output)
        binary = run_harness.resolve_binary(args.binary)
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
