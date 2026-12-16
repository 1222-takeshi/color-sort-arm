#!/usr/bin/env python3
"""Acceptance check S1: Ctrl-C stops color_sort cleanly on the bus.

Runs `color_sort --synthetic --port <pty>` against the STS3215 emulator,
sends SIGINT 2 s after start, and grades the criteria registered by the
PM on 2026-12-02:

  S1a: the process exits with code 130 within 3 s of the signal.
  S1b: the emulator log shows exactly 6 torque-off writes.
  S1c: no SYNC_WRITE appears in the log after the first torque-off write
       of the shutdown.

Stdlib only. Usage: interrupt_check.py --bin path/to/color_sort
"""

import argparse
from contextlib import ExitStack
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

# Find the sibling pty_check even under python -I or PYTHONSAFEPATH,
# which leave the script's own directory off sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pty_check import open_pty, read_log, relay, stop_process

SIGNAL_AFTER = 2.0
EXIT_WITHIN = 3.0


def torque_off_writes(events):
    """Instruction events that write 0 to the torque-enable register (40)."""
    found = []
    for event in events:
        params = event.get("params") or []
        if event["event"] == "instruction" and event["name"] == "WRITE" and params:
            offset = 40 - params[0] + 1
            if 1 <= offset < len(params) and params[offset] == 0:
                found.append(event)
    return found


def evaluate(returncode, elapsed, events):
    offs = torque_off_writes(events)
    first_off = min((e["request"] for e in offs), default=None)
    late_sync = [e for e in events
                 if e["event"] == "instruction" and e["name"] == "SYNC_WRITE"
                 and first_off is not None and e["request"] > first_off]
    return [
        (returncode == 130 and elapsed is not None and elapsed <= EXIT_WITHIN,
         f"exit code 130 within {EXIT_WITHIN:g} s of SIGINT "
         f"(code {returncode}, after {elapsed if elapsed is None else round(elapsed, 2)} s)"),
        (len(offs) == 6, f"exactly 6 torque-off writes (observed {len(offs)})"),
        (first_off is not None and not late_sync,
         f"no SYNC_WRITE after the first torque-off write "
         f"(observed {len(late_sync)} after it)"),
    ]


def run(binary):
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        bus_master, bus_port = open_pty(stack)
        product_master, product_port = open_pty(stack)
        log_path = temp / "bus.jsonl"
        emulator_stderr = stack.enter_context(tempfile.TemporaryFile())
        emulator = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("sts3215_emulator.py")),
             "--port", bus_port, "--log", str(log_path)], stderr=emulator_stderr)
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
        product = subprocess.Popen([binary, "--synthetic", "--port", product_port],
                                   stdout=output, stderr=errors)
        stack.callback(stop_process, product)

        timing = {}

        def interrupter():
            time.sleep(SIGNAL_AFTER)
            if product.poll() is None:
                timing["signal"] = time.monotonic()
                product.send_signal(signal.SIGINT)
                while product.poll() is None:
                    time.sleep(0.005)
                timing["exit"] = time.monotonic()

        thread = threading.Thread(target=interrupter, daemon=True)
        thread.start()
        problem = None
        try:
            relay(product, {bus_master: product_master, product_master: bus_master})
        except TimeoutError as exc:
            problem = str(exc)
            stop_process(product)
        thread.join(timeout=1)
        stop_process(emulator)
        if emulator.returncode:
            emulator_stderr.seek(0)
            problem = (f"emulator exited {emulator.returncode}: "
                       + emulator_stderr.read().decode(errors="replace"))
        output.seek(0)
        errors.seek(0)
        elapsed = (timing["exit"] - timing["signal"]
                   if "signal" in timing and "exit" in timing else None)
        return (product.returncode, elapsed, output.read().decode(errors="replace"),
                errors.read().decode(errors="replace"), read_log(log_path), problem)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", required=True, help="path to the built color_sort binary")
    args = parser.parse_args()
    try:
        returncode, elapsed, stdout, stderr, events, problem = run(
            str(Path(args.bin).resolve()))
    except (OSError, RuntimeError) as exc:
        print(f"Check setup failed: {exc}", file=sys.stderr)
        returncode, elapsed, stdout, stderr, events, problem = None, None, "", "", [], str(exc)

    print(f"color_sort exit code: {returncode}")
    if stdout:
        print(stdout, end="" if stdout.endswith("\n") else "\n")
    if stderr:
        print(stderr, file=sys.stderr, end="" if stderr.endswith("\n") else "\n")
    if problem:
        print(problem, file=sys.stderr)
    results = evaluate(returncode, elapsed, events)
    for name, (passed, description) in zip(("S1a", "S1b", "S1c"), results):
        print(f"{name} {'PASS' if passed else 'FAIL'}: {description}")
    passed = problem is None and all(result for result, _ in results)
    print(f"Verdict: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
