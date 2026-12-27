#!/usr/bin/env python3
"""Show what changed between two batch_report.json files from run_batch.py.

Reporting only: the comparison itself has no pass/fail verdict. Exit status is
0 when both files parse, whatever the differences, and 2 on invalid input.
"""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "vision_harness"))

import run_batch  # noqa: E402

OUTCOMES = ("PASS", "FAIL", "ERROR")


def is_entry(entry):
    if not isinstance(entry, dict):
        return False
    failed = entry.get("failed_criteria")
    return (isinstance(entry.get("name"), str) and entry.get("outcome") in OUTCOMES
            and isinstance(failed, list)
            and all(key in run_batch.BREAKDOWN_KEYS[:-1] for key in failed))


def load_report(path):
    """Return the parsed report, or raise ValueError naming the file."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error
    if not (run_batch.is_batch_report(report) and all(map(is_entry, report["entries"]))):
        raise ValueError(f"{path}: not a batch report")
    if len({entry["name"] for entry in report["entries"]}) != len(report["entries"]):
        raise ValueError(f"{path}: duplicate set names")
    return report


def describe(entry):
    failed = entry["failed_criteria"]
    return entry["outcome"] + (f" ({', '.join(failed)})" if failed else "")


def compare(old, new):
    """Return the plain-text comparison of two loaded reports."""
    before = {entry["name"]: entry for entry in old["entries"]}
    after = {entry["name"]: entry for entry in new["entries"]}
    lines = ["Set changes:"]
    changed = unchanged = 0
    for name in sorted(before.keys() | after.keys()):
        if name not in after:
            lines.append(f"  {name}: removed, was {describe(before[name])}")
        elif name not in before:
            lines.append(f"  {name}: added, {describe(after[name])}")
        elif describe(before[name]) != describe(after[name]):
            changed += 1
            lines.append(f"  {name}: {describe(before[name])} -> {describe(after[name])}")
        else:
            unchanged += 1
    if len(lines) == 1:
        lines.append("  none")

    lines.append("Failure counts (old -> new):")
    for key in run_batch.BREAKDOWN_KEYS:
        first, second = old["failure_breakdown"][key], new["failure_breakdown"][key]
        lines.append(f"  {key}: {first} -> {second} ({second - first:+d})")

    totals = ", ".join(f"{outcome} {old['totals'][outcome.lower()]} -> "
                       f"{new['totals'][outcome.lower()]}" for outcome in OUTCOMES)
    lines.append(f"Summary: {changed} changed, {len(after.keys() - before.keys())} added, "
                 f"{len(before.keys() - after.keys())} removed, {unchanged} unchanged; {totals}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="Earlier batch_report.json")
    parser.add_argument("new", type=Path, help="Later batch_report.json")
    args = parser.parse_args()

    try:
        output = compare(load_report(args.old), load_report(args.new))
    except (OSError, ValueError) as error:
        print(f"Compare error: {error}", file=sys.stderr)
        return 2
    print(output, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
