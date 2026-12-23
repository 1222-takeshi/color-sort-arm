#!/usr/bin/env python3
"""Verify color_sort fails safely under bus emulator fault injection.

Runs color_sort --synthetic --port <pty> against sts3215_emulator.py with
no-response and garbled-reply faults at startup and mid-run, verifying:
  - no motion is commanded on bad or absent bus data (and torque is
    disabled on mid-run shutdown),
  - failure occurs within a bounded timeout,
  - a non-zero exit and diagnostic error are surfaced.

Stdlib only. Usage: fault_check.py --bin path/to/color_sort
"""

import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time

# Find the sibling pty_check even under python -I or PYTHONSAFEPATH,
# which leave the script's own directory off sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pty_check import SERVO_IDS, open_pty, read_log, relay, stop_process
from sts3215_emulator import GOAL_POSITION, TORQUE_ENABLE

DEFAULT_TIMEOUT = 5.0


@dataclass(frozen=True)
class Scenario:
    code: str
    description: str
    emulator_args: tuple
    fault_kind: str
    expected_error: str
    expect_mid_run: bool = False


SCENARIOS = (
    Scenario(
        code="F1",
        description="no-response on startup PING (servo 3)",
        emulator_args=("--fault", "no-response",
                       "--fault-instruction", "PING", "--fault-id", "3"),
        fault_kind="no-response",
        expected_error="no PING reply from servo id 3",
    ),
    Scenario(
        code="F2",
        description="no-response on initial SYNC_READ (servo 4)",
        emulator_args=("--fault", "no-response",
                       "--fault-instruction", "SYNC_READ", "--fault-id", "4"),
        fault_kind="no-response",
        expected_error="missing reply from servo id 4",
    ),
    Scenario(
        code="F3",
        description="garbled bad-checksum reply on startup PING (servo 2)",
        emulator_args=("--fault", "garbled-reply", "--garble-mode", "bad-checksum",
                       "--fault-instruction", "PING", "--fault-id", "2"),
        fault_kind="garbled-reply",
        expected_error="no PING reply from servo id 2",
    ),
    Scenario(
        code="F4",
        description="garbled bad-checksum reply on initial SYNC_READ (servo 2)",
        emulator_args=("--fault", "garbled-reply", "--garble-mode", "bad-checksum",
                       "--fault-instruction", "SYNC_READ", "--fault-id", "2"),
        fault_kind="garbled-reply",
        expected_error="missing reply from servo id 2",
    ),
    Scenario(
        code="F5",
        description="garbled truncated reply on initial SYNC_READ (servo 6)",
        emulator_args=("--fault", "garbled-reply", "--garble-mode", "truncated",
                       "--fault-instruction", "SYNC_READ", "--fault-id", "6"),
        fault_kind="garbled-reply",
        expected_error="missing reply from servo id 6",
    ),
    Scenario(
        code="F6",
        description="garbled junk reply on initial SYNC_READ (servo 1)",
        emulator_args=("--fault", "garbled-reply", "--garble-mode", "garbage",
                       "--fault-instruction", "SYNC_READ", "--fault-id", "1"),
        fault_kind="garbled-reply",
        expected_error="missing reply from servo id 1",
    ),
    Scenario(
        code="F7",
        description="no-response mid-run on 2nd SYNC_READ (servo 5)",
        emulator_args=("--fault", "no-response", "--fault-instruction", "SYNC_READ",
                       "--fault-after", "1", "--fault-id", "5"),
        fault_kind="no-response",
        expected_error="missing reply from servo id 5",
        expect_mid_run=True,
    ),
    Scenario(
        code="F8",
        description="garbled bad-checksum reply mid-run on 2nd SYNC_READ (servo 5)",
        emulator_args=("--fault", "garbled-reply", "--garble-mode", "bad-checksum",
                       "--fault-instruction", "SYNC_READ",
                       "--fault-after", "1", "--fault-id", "5"),
        fault_kind="garbled-reply",
        expected_error="missing reply from servo id 5",
        expect_mid_run=True,
    ),
)


def register_value(params, address):
    """Value written to address, if the WRITE covers it."""
    offset = address - params[0] + 1
    return params[offset] if 1 <= offset < len(params) else None


def evaluate(scenario, returncode, elapsed, timeout, stdout, stderr, events):
    faults = [e for e in events
              if e.get("event") == "fault" and e.get("fault") == scenario.fault_kind]
    first_fault = min((e["request"] for e in faults), default=None)
    instructions = [e for e in events if e.get("event") == "instruction"]
    sync_writes = [e for e in instructions if e.get("name") == "SYNC_WRITE"]
    writes = [e for e in instructions if e.get("name") == "WRITE" and e.get("params")]
    goal_writes = [e for e in writes
                   if any(register_value(e["params"], address) is not None
                          for address in (GOAL_POSITION, GOAL_POSITION + 1))]
    enables = [e for e in writes if register_value(e["params"], TORQUE_ENABLE)]
    motion_writes = sync_writes + goal_writes
    unsafe_writes = motion_writes + enables
    elapsed_text = "none" if elapsed is None else f"{elapsed:.2f} s"
    diagnostic = any(line.startswith("error: ") and scenario.expected_error in line
                     for line in stderr.splitlines())

    checks = [
        (bool(faults),
         f"emulator logged {scenario.fault_kind} fault (observed {len(faults)})"),
        (returncode is not None and returncode > 0
         and elapsed is not None and elapsed <= timeout,
         f"error exit within {timeout:g} s (code {returncode}, elapsed {elapsed_text})"),
        (diagnostic and "sorting complete" not in stdout,
         f'stderr surfaces "{scenario.expected_error}" and stdout has no "sorting complete"'),
    ]
    if not scenario.expect_mid_run:
        checks.append((
            not unsafe_writes,
            f"no motion commanded (goal or SYNC_WRITE: {len(motion_writes)}, torque-enable: {len(enables)})",
        ))
    else:
        motion_started = first_fault is not None and any(
            e["request"] < first_fault for e in motion_writes
        )
        late_writes = [e for e in unsafe_writes
                       if first_fault is not None and e["request"] > first_fault]
        offs = [e for e in writes
                if first_fault is not None and e["request"] > first_fault
                and register_value(e["params"], TORQUE_ENABLE) == 0]
        off_ids = {e["packet_id"] for e in offs}
        checks.append((
            motion_started,
            "motion commanded before fault",
        ))
        checks.append((
            first_fault is not None and not late_writes,
            f"no motion or torque-enable writes after fault (observed {len(late_writes)})",
        ))
        checks.append((
            len(offs) == 6 and off_ids == SERVO_IDS,
            f"six torque-off WRITEs after fault for IDs 1..6 (observed {len(offs)}, ids {sorted(off_ids)})",
        ))
    return checks


def run_scenario(binary, scenario, timeout):
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        bus_master, bus_port = open_pty(stack)
        product_master, product_port = open_pty(stack)
        log_path = temp / "bus.jsonl"
        emulator_stderr = stack.enter_context(tempfile.TemporaryFile())
        emulator = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("sts3215_emulator.py")),
             "--port", bus_port, "--log", str(log_path), *scenario.emulator_args],
            stderr=emulator_stderr,
        )
        stack.callback(stop_process, emulator)
        deadline = time.monotonic() + 5
        while not log_path.exists() or not log_path.stat().st_size:
            if emulator.poll() is not None or time.monotonic() >= deadline:
                emulator_stderr.seek(0)
                raise RuntimeError("emulator failed to start: "
                                   + emulator_stderr.read().decode(errors="replace"))
            time.sleep(0.01)

        output = stack.enter_context(tempfile.TemporaryFile())
        errors = stack.enter_context(tempfile.TemporaryFile())
        started = time.monotonic()
        product = subprocess.Popen(
            [binary, "--synthetic", "--port", product_port],
            stdout=output, stderr=errors,
        )
        stack.callback(stop_process, product)
        problem = None
        try:
            relay(product, {bus_master: product_master, product_master: bus_master},
                  timeout=timeout - (time.monotonic() - started))
            elapsed = time.monotonic() - started
        except TimeoutError as exc:
            elapsed = time.monotonic() - started
            problem = str(exc)
            stop_process(product)
        stop_process(emulator)
        if emulator.returncode:
            emulator_stderr.seek(0)
            problem = (f"emulator exited {emulator.returncode}: "
                       + emulator_stderr.read().decode(errors="replace"))
        output.seek(0)
        errors.seek(0)
        return (product.returncode, elapsed,
                output.read().decode(errors="replace"),
                errors.read().decode(errors="replace"),
                read_log(log_path), problem)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", required=True, help="path to the built color_sort binary")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help="per-scenario bounded timeout in seconds (default: 5)")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")

    binary = str(Path(args.bin).resolve())
    all_passed = True
    for scenario in SCENARIOS:
        try:
            returncode, elapsed, stdout, stderr, events, problem = run_scenario(
                binary, scenario, args.timeout
            )
        except (OSError, RuntimeError) as exc:
            returncode, elapsed, stdout, stderr, events, problem = (
                None, None, "", "", [], f"scenario setup failed: {exc}"
            )
        results = evaluate(
            scenario, returncode, elapsed, args.timeout, stdout, stderr, events
        )
        passed = problem is None and all(ok for ok, _ in results)
        all_passed = all_passed and passed
        print(f"{scenario.code} {'PASS' if passed else 'FAIL'}: {scenario.description}")
        if problem:
            print(f"  problem: {problem}", file=sys.stderr)
        for ok, detail in results:
            print(f"  {'PASS' if ok else 'FAIL'}: {detail}")
        if not passed and stderr:
            print(f"  stderr: {stderr.strip()}", file=sys.stderr)
    print(f"Verdict: {'PASS' if all_passed else 'FAIL'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
