#!/usr/bin/env python3
"""Show what changed between two rehearsal reports from run_rehearsal.py.

Reporting only: the comparison itself has no pass/fail verdict. Exit status is
0 when both files parse, whatever the differences, and 2 on invalid input.
"""

import argparse
import json
from pathlib import Path
import sys

import run_rehearsal

OUTCOMES = ("PASS", "FAIL", "ERROR", "SKIP")


def is_suite(suite):
    return (isinstance(suite, dict) and isinstance(suite.get("name"), str)
            and suite.get("outcome") in OUTCOMES)


def load_report(path):
    """Return the parsed report, or raise ValueError naming the file."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error
    suites = report.get("suites") if isinstance(report, dict) else None
    if not (isinstance(suites, list) and all(map(is_suite, suites))):
        raise ValueError(f"{path}: not a rehearsal report")
    expected = run_rehearsal.aggregate(suites)
    if any(report.get(key) != expected[key] for key in ("verdict", "totals")):
        raise ValueError(f"{path}: verdict or totals do not match the suites")
    if len({suite["name"] for suite in suites}) != len(suites):
        raise ValueError(f"{path}: duplicate suite names")
    return report


def compare(old, new):
    """Return the plain-text comparison of two loaded reports."""
    before = {suite["name"]: suite["outcome"] for suite in old["suites"]}
    after = {suite["name"]: suite["outcome"] for suite in new["suites"]}
    lines = ["Suite changes:"]
    changed = unchanged = 0
    for name in sorted(before.keys() | after.keys()):
        if name not in after:
            lines.append(f"  {name}: removed, was {before[name]}")
        elif name not in before:
            lines.append(f"  {name}: added, {after[name]}")
        elif before[name] != after[name]:
            changed += 1
            lines.append(f"  {name}: {before[name]} -> {after[name]}")
        else:
            unchanged += 1
    if len(lines) == 1:
        lines.append("  none")

    lines.append("Totals (old -> new):")
    for key, first in old["totals"].items():
        second = new["totals"][key]
        lines.append(f"  {key}: {first} -> {second} ({second - first:+d})")

    lines.append(f"Summary: {changed} changed, {len(after.keys() - before.keys())} added, "
                 f"{len(before.keys() - after.keys())} removed, {unchanged} unchanged; "
                 f"verdict {old['verdict']} -> {new['verdict']}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="Earlier rehearsal report JSON")
    parser.add_argument("new", type=Path, help="Later rehearsal report JSON")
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
