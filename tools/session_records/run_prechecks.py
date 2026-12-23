"""Run guided recorder pre-checks (bench, esp32cam, calibration) in dry/preparation mode."""

import argparse
from dataclasses import dataclass
from decimal import DecimalException
from pathlib import Path
import stat
import sys

try:
    from . import (
        grade_bench_session_1 as bench_grader,
        grade_calibration_first_motion as calibration_grader,
        grade_esp32cam_acceptance as esp32cam_grader,
        record_bench_session_1 as bench_recorder,
        record_calibration_first_motion as calibration_recorder,
        record_esp32cam_acceptance as esp32cam_recorder,
    )
except ImportError:
    _DIR = str(Path(__file__).resolve().parent)
    if _DIR not in sys.path:
        sys.path.insert(0, _DIR)
    import grade_bench_session_1 as bench_grader
    import grade_calibration_first_motion as calibration_grader
    import grade_esp32cam_acceptance as esp32cam_grader
    import record_bench_session_1 as bench_recorder
    import record_calibration_first_motion as calibration_recorder
    import record_esp32cam_acceptance as esp32cam_recorder

ERRORS = (OSError, ValueError, DecimalException, RecursionError)
EXIT_CODES = bench_grader.EXIT_CODES


@dataclass(frozen=True)
class PrecheckStage:
    name: str
    heading: str
    load_template: object
    load_record: object
    merge: object
    prompt: object
    grade: object


STAGES = (
    PrecheckStage(
        name="bench",
        heading="\n[1/3] bench: 事前準備 (docs/wiring.md / docs/bench_session_1.md)",
        load_template=bench_recorder.load_template,
        load_record=bench_recorder.load_record_strict,
        merge=bench_recorder.merge_with_template,
        prompt=bench_recorder.prompt_prerequisites,
        grade=bench_grader.grade_prerequisites,
    ),
    PrecheckStage(
        name="esp32cam",
        heading="\n[2/3] esp32cam: 事前条件 (docs/esp32cam_acceptance.md Preconditions)",
        load_template=esp32cam_recorder.load_template,
        load_record=esp32cam_recorder.load_record_strict,
        merge=esp32cam_recorder.merge_with_template,
        prompt=esp32cam_recorder.prompt_preconditions,
        grade=esp32cam_grader.grade_preconditions,
    ),
    PrecheckStage(
        name="calibration",
        heading="[3/3] calibration: 事前条件 (docs/calibration_first_motion.md Prerequisites)",
        load_template=calibration_recorder.load_template,
        load_record=calibration_recorder.load_record,
        merge=calibration_recorder.merge_with_template,
        prompt=calibration_recorder.prompt_prerequisites,
        grade=calibration_grader.grade_prerequisites,
    ),
)


class _DryPrompter(bench_recorder._SessionPrompter):
    """In-memory prompter that reuses recorder input handling without writing files."""

    def __init__(self, *, stdin, stdout):
        super().__init__(
            path=None,
            record=None,
            allow_replace=False,
            resume=False,
            stdin=stdin,
            stdout=stdout,
        )

    def _autosave(self):
        pass

    def ensure_saved(self):
        pass


def _write_error(stderr, message):
    try:
        stderr.write(message + "\n")
    except UnicodeError:
        stderr.write(message.encode("ascii", "backslashreplace").decode("ascii") + "\n")
    return 2


def _readiness(verdict):
    return "READY" if verdict == "PASS" else "NOT READY"


def _format_summary(stage_results, overall_verdict):
    lines = [
        "\n=== 事前確認サマリー (Dry / Preparation Mode) ===",
        "",
        "| Stage | Readiness | Verdict | Passed | Failed | Incomplete |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, rows, verdict in stage_results:
        passed = sum(result == "PASS" for _, result, _ in rows)
        failed = sum(result == "FAIL" for _, result, _ in rows)
        incomplete = sum(result == "INCOMPLETE" for _, result, _ in rows)
        lines.append(
            f"| {name} | {_readiness(verdict)} | {verdict} | {passed} | {failed} | {incomplete} |"
        )
    lines.extend([
        "",
        "| Stage | Check | Result | Details |",
        "| --- | --- | --- | --- |",
    ])
    for name, rows, _ in stage_results:
        for check, result, details in rows:
            lines.append(f"| {name} | {check} | {result} | {details} |")
    lines.append(f"\n**Overall: {_readiness(overall_verdict)} ({overall_verdict})**")
    return "\n".join(lines) + "\n"


def run_prechecks(
    *,
    records=None,
    no_prompt=False,
    stdin=None,
    stdout=None,
    stderr=None,
    stages=STAGES,
):
    """Run all stage pre-checks in order without hardware, motion, or disk writes."""
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    record_paths = {} if records is None else records

    loaded = []
    for stage in stages:
        path = record_paths.get(stage.name)
        try:
            if path is None:
                record = stage.load_template()
            else:
                if not stat.S_ISREG(path.stat().st_mode):
                    raise ValueError(f"Expected a regular JSON record file: {path}")
                record = stage.merge(stage.load_record(path))
        except ERRORS as error:
            return _write_error(stderr, f"エラー ({stage.name}): {error}")
        loaded.append((stage, record))

    if not no_prompt:
        prompter = _DryPrompter(stdin=stdin, stdout=stdout)
        prompter.say("=== セッション事前確認 (Dry / Preparation Mode: bench -> esp32cam -> calibration) ===")
        prompter.say("入力方法: はい/いいえ=[y/n], スキップ=Enter, 中断=q")
        prompter.say("ハードウェア接続・動作コマンド・ファイル保存は一切行いません。")
        try:
            for stage, record in loaded:
                stage.prompt(prompter, record, heading=stage.heading)
        except bench_recorder._StopSession as stop:
            reason = "入力終端 (EOF)" if stop.eof else "ユーザー中断"
            prompter.say(f"\n{reason}のため事前確認を中断しました。これまでの回答で集計します。")
        except KeyboardInterrupt:
            prompter.say("\n割り込み (Ctrl+C) により事前確認を中断しました。")
            return 130

    stage_results = []
    all_rows = []
    for stage, record in loaded:
        try:
            rows = stage.grade(record)
        except ERRORS as error:
            return _write_error(stderr, f"エラー ({stage.name}): {error}")
        stage_results.append((stage.name, rows, esp32cam_grader._verdict(rows)))
        all_rows.extend(rows)

    overall_verdict = esp32cam_grader._verdict(all_rows)
    stdout.write(_format_summary(stage_results, overall_verdict))
    stdout.flush()
    return EXIT_CODES[overall_verdict]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, help="Optional existing bench session 1 record (read-only).")
    parser.add_argument("--esp32cam", type=Path, help="Optional existing ESP32-CAM acceptance record (read-only).")
    parser.add_argument("--calibration", type=Path, help="Optional existing calibration/first-motion record (read-only).")
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Evaluate loaded records or blank templates without interactive prompts.",
    )
    args = parser.parse_args(argv)
    records = {
        "bench": args.bench,
        "esp32cam": args.esp32cam,
        "calibration": args.calibration,
    }
    return run_prechecks(records=records, no_prompt=args.no_prompt)


if __name__ == "__main__":
    sys.exit(main())
