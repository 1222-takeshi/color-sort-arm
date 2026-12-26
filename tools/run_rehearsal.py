#!/usr/bin/env python3
"""Run synthetic sorting, bus fault injection, and vision batch rehearsal suites.

Reuses existing runners and exit codes without adding new acceptance criteria,
and writes one aggregated JSON rehearsal report.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TOOLS_DIR = Path(__file__).resolve().parent
REHEARSAL_SCRIPT = TOOLS_DIR / "bus_emulator" / "rehearsal.py"
FAULT_CHECK_SCRIPT = TOOLS_DIR / "bus_emulator" / "fault_check.py"
GEN_SCENES_SCRIPT = TOOLS_DIR / "vision_harness" / "gen_scenes.py"
RUN_BATCH_SCRIPT = TOOLS_DIR / "vision_harness" / "run_batch.py"
DEFAULT_SEEDS = (50, 51, 52)
NO_OPENCV_MARKER = "no OpenCV support"
MISSING_VISION_DEPS = ("No module named 'numpy'", "No module named 'PIL'")


def resolve_path(path):
    try:
        return path.resolve()
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc


def outcome_for_exit(code):
    return "PASS" if code == 0 else "FAIL" if code == 1 else "ERROR"


def suite_result(name, outcome, exit_code=None, output="", note=None):
    entry = {"name": name, "outcome": outcome, "exit_code": exit_code, "output": output}
    if note is not None:
        entry["note"] = note
    return entry


def run_command(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def run_suite(name, cmd):
    try:
        proc = run_command(cmd)
    except OSError as exc:
        return suite_result(name, "ERROR", note=str(exc))
    return suite_result(name, outcome_for_exit(proc.returncode), proc.returncode, proc.stdout or "")


def run_vision_batch(vision_bin, vision_python, seeds, explicit_vision_bin=False):
    name = "vision_batch"
    missing_outcome = "ERROR" if explicit_vision_bin else "SKIP"
    if not vision_bin.exists():
        return suite_result(name, missing_outcome, note=f"vision binary missing: {vision_bin}")
    if not vision_bin.is_file() or not os.access(vision_bin, os.X_OK):
        return suite_result(name, missing_outcome, note=f"vision binary not executable: {vision_bin}")

    with tempfile.TemporaryDirectory(prefix="rehearsal-vision-") as temp_dir:
        temp = Path(temp_dir)
        probe_cmd = [
            str(vision_bin),
            "--image", str(temp / "probe.png"),
            "--calibration", str(temp / "probe_calibration.txt"),
        ]
        try:
            probe = run_command(probe_cmd)
        except OSError as exc:
            return suite_result(name, "ERROR", note=f"failed to run vision binary: {exc}")
        probe_output = probe.stdout or ""
        if NO_OPENCV_MARKER in probe_output:
            return suite_result(name, "SKIP", output=probe_output,
                                note="color_sort built without OpenCV support")
        if probe.returncode != 1:
            return suite_result(name, "ERROR", probe.returncode, probe_output,
                                note=f"vision capability probe failed (exit {probe.returncode})")

        batch_dir = temp / "batch"
        batch_dir.mkdir()
        for seed in seeds:
            gen_cmd = [
                str(vision_python), "-B", str(GEN_SCENES_SCRIPT),
                "--seed", str(seed), str(batch_dir / f"seed_{seed}"),
            ]
            try:
                gen = run_command(gen_cmd)
            except OSError as exc:
                return suite_result(name, "ERROR", note=f"failed to run scene generator: {exc}")
            gen_output = gen.stdout or ""
            if gen.returncode != 0:
                if any(marker in gen_output for marker in MISSING_VISION_DEPS):
                    return suite_result(name, "SKIP", output=gen_output,
                                        note="vision scene generator requires NumPy and Pillow")
                return suite_result(
                    name, "ERROR", gen.returncode, gen_output,
                    note=f"scene generation failed for seed {seed} (exit {gen.returncode})",
                )

        batch_cmd = [sys.executable, "-B", str(RUN_BATCH_SCRIPT), str(vision_bin), str(batch_dir)]
        result = run_suite(name, batch_cmd)
        batch_report_path = batch_dir / "batch_report.json"
        if batch_report_path.is_file():
            try:
                result["batch_report"] = json.loads(batch_report_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return result


def aggregate(suites):
    totals = {
        "suites": len(suites),
        "pass": sum(suite["outcome"] == "PASS" for suite in suites),
        "fail": sum(suite["outcome"] == "FAIL" for suite in suites),
        "error": sum(suite["outcome"] == "ERROR" for suite in suites),
        "skip": sum(suite["outcome"] == "SKIP" for suite in suites),
    }
    verdict = "ERROR" if totals["error"] else "FAIL" if totals["fail"] else "PASS"
    return {"verdict": verdict, "totals": totals, "suites": suites}


def format_summary(report, output_path):
    lines = []
    for suite in report["suites"]:
        detail = suite.get("note") or f"exit {suite['exit_code']}"
        lines.append(f"{suite['name']}: {suite['outcome']} ({detail})")
    totals = report["totals"]
    lines.append(
        f"Rehearsal: {totals['pass']} PASS, {totals['fail']} FAIL, "
        f"{totals['error']} ERROR, {totals['skip']} SKIP"
    )
    lines.append(f"Report: {output_path}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True,
                        help="path to the built color_sort binary")
    parser.add_argument("--vision-bin", type=Path, default=None,
                        help="optional OpenCV-enabled color_sort binary (default: --bin)")
    parser.add_argument("--vision-python", default=sys.executable,
                        help="Python interpreter with NumPy and Pillow for scene generation")
    parser.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS),
                        help="scene generation seeds for vision batch (default: 50 51 52)")
    parser.add_argument("--output", type=Path, default=Path("rehearsal_report.json"),
                        help="path to write the aggregated JSON rehearsal report")
    args = parser.parse_args(argv)

    if any(seed < 0 for seed in args.seeds) or len(set(args.seeds)) != len(args.seeds):
        parser.error("--seeds must be unique non-negative integers")

    try:
        binary = resolve_path(args.bin)
        vision_bin = binary if args.vision_bin is None else resolve_path(args.vision_bin)
    except (OSError, ValueError) as exc:
        print(f"Rehearsal error: {exc}", file=sys.stderr)
        return 2

    if not binary.is_file() or not os.access(binary, os.X_OK):
        print(f"Rehearsal error: binary is not an executable file: {binary}", file=sys.stderr)
        return 2

    suites = [
        run_suite(
            "synthetic_sorting",
            [sys.executable, "-B", str(REHEARSAL_SCRIPT), "--bin", str(binary), "--synthetic"],
        ),
        run_suite(
            "bus_fault_injection",
            [sys.executable, "-B", str(FAULT_CHECK_SCRIPT), "--bin", str(binary)],
        ),
        run_vision_batch(
            vision_bin, args.vision_python, args.seeds,
            explicit_vision_bin=args.vision_bin is not None,
        ),
    ]
    report = aggregate(suites)
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"Rehearsal error: could not write report {args.output}: {exc}", file=sys.stderr)
        return 2

    print(format_summary(report, args.output), end="")
    totals = report["totals"]
    return 2 if totals["error"] else 1 if totals["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
