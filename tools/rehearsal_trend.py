#!/usr/bin/env python3
"""Summarise a directory of rehearsal reports from run_rehearsal.py over time.

Reports carry no timestamp, so run order is the natural order of the file names
(run_2.json before run_10.json). Only *.json files directly in the directory are
read. Invalid ones are reported and skipped.

Reporting only, with no pass/fail verdict. Exit status is 0 when at least one
report is valid, and 2 otherwise.
"""

import argparse
from pathlib import Path
import re
import sys

from compare_rehearsal_reports import OUTCOMES, load_report

ABSENT = "-"


def run_order(path):
    parts = re.split(r"([0-9]+)", path.name)
    return [int(part) if i % 2 else part for i, part in enumerate(parts)], path.name


def load_directory(directory):
    """Return ([(file name, report)] in run order, [error message])."""
    reports, errors = [], []
    paths = [path for path in directory.iterdir() if path.name.endswith(".json")]
    for path in sorted(paths, key=run_order):
        if not path.is_file():
            errors.append(f"{path}: not a regular file")
            continue
        try:
            reports.append((path.name, load_report(path)))
        except (OSError, ValueError) as error:
            errors.append(str(error))
    return reports, errors


def summarise(reports, errors):
    """Return the plain-text trend summary."""
    lines = [f"Reports: {len(reports)} valid, {len(errors)} invalid (skipped)"]
    lines.extend(f"  invalid: {error}" for error in errors)

    if reports:
        lines.append("Run order:")
        lines.extend(f"  {number}. {name}: {report['verdict']}"
                     for number, (name, report) in enumerate(reports, 1))

        runs = [{suite["name"]: suite["outcome"] for suite in report["suites"]}
                for _, report in reports]
        lines.append(f"Suites (trend follows run order, {ABSENT} = not in report):")
        for name in sorted(set().union(*runs)):
            trend = [run.get(name, ABSENT) for run in runs]
            counts = ", ".join(f"{trend.count(outcome)} {outcome}" for outcome in OUTCOMES)
            present = len(trend) - trend.count(ABSENT)
            lines.append(f"  {name}: {counts}; passed {trend.count('PASS')} of {present}")
            lines.append(f"    trend: {' '.join(trend)}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory of rehearsal report JSON files")
    args = parser.parse_args()

    try:
        reports, errors = load_directory(args.directory)
    except OSError as error:
        print(f"Trend error: {error}", file=sys.stderr)
        return 2
    print(summarise(reports, errors), end="")
    return 0 if reports else 2


if __name__ == "__main__":
    sys.exit(main())
