#!/usr/bin/env python3
"""Run color_sort against six emulated STS3215 servos."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import time
import tty

SERVO_IDS = set(range(1, 7))
TIMEOUT = 60  # harness limit only (the C1-C5 criteria are unchanged):
# with arrival waiting, a synthetic sort takes ~29 s at the
# emulator's 600 steps/s, so 30 s left almost no margin


def read_log(path):
    with path.open(encoding="utf-8") as log:
        return [json.loads(line) for line in log]


def evaluate(returncode, stdout, events):
    instructions = [event for event in events if event["event"] == "instruction"]
    sync_writes = [event["request"] for event in instructions
                   if event["name"] == "SYNC_WRITE"]
    first_sync = min(sync_writes, default=0)
    last_sync = max(sync_writes, default=0)

    ping_ids = {event["packet_id"] for event in instructions
                if event["name"] == "PING" and event["request"] < first_sync}
    torque_writes = {0: [], 1: []}
    for event in instructions:
        params = event["params"]
        if event["name"] == "WRITE" and params:
            offset = 40 - params[0] + 1
            if 1 <= offset < len(params) and params[offset] in torque_writes:
                torque_writes[params[offset]].append(event)

    def one_write_per_servo(writes):
        return len(writes) == 6 and {event["packet_id"] for event in writes} == SERVO_IDS

    enables, disables = torque_writes[1], torque_writes[0]
    answered = {}
    for event in events:
        if event["event"] == "reply" and event["name"] == "SYNC_READ" and not event["error"]:
            answered.setdefault(event["request"], {})[event["ids"][0]] = len(event["data"])
    full_read = any(
        event["name"] == "SYNC_READ"
        and len(event["params"]) >= 2
        and SERVO_IDS <= set(event["ids"])
        and all(answered.get(event["request"], {}).get(servo_id) == event["params"][1]
                for servo_id in SERVO_IDS)
        for event in instructions
    )
    return [
        (returncode == 0 and "sorting complete" in stdout,
         'exit 0 and stdout contains "sorting complete"'),
        (SERVO_IDS <= ping_ids, f"PING before first SYNC_WRITE for IDs {sorted(ping_ids)}"),
        (one_write_per_servo(enables) and all(event["request"] < first_sync for event in enables),
         f"exactly six torque-enable WRITEs before the first SYNC_WRITE (observed {len(enables)} total)"),
        (full_read, "one SYNC_READ requesting and receiving replies from all six IDs"),
        (bool(last_sync) and one_write_per_servo(disables) and disables == instructions[-6:]
         and all(event["request"] > last_sync for event in disables),
         f"exactly six final torque-disable WRITEs after the last SYNC_WRITE (observed {len(disables)} total)"),
    ]


def open_pty(stack):
    master, slave = pty.openpty()
    stack.callback(os.close, master)
    stack.callback(os.close, slave)
    tty.setraw(slave)
    os.set_blocking(master, False)
    return master, os.ttyname(slave)


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def relay(product, masters, timeout=TIMEOUT):
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        exited = product.poll() is not None
        readable, _, _ = select.select(list(masters), [], [], min(0.05, remaining))
        if exited and not readable:
            return
        for source in readable:
            try:
                pending = memoryview(os.read(source, 4096))
            except BlockingIOError:
                continue
            destination = masters[source]
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("PTY relay timed out")
                _, writable, _ = select.select([], [destination], [], min(0.05, remaining))
                if writable:
                    try:
                        sent = os.write(destination, pending)
                    except BlockingIOError:
                        sent = 0
                    pending = pending[sent:]
    raise TimeoutError("color_sort timed out")


def run(binary, extra):
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        bus_master, bus_port = open_pty(stack)
        # Linux's clone master cannot be reopened by pathname. A second
        # slave gives the product a device path onto the first master.
        product_master, product_port = open_pty(stack)
        log_path = temp / "bus.jsonl"
        emulator_stderr = stack.enter_context(tempfile.TemporaryFile())
        emulator = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("sts3215_emulator.py")),
             "--port", bus_port, "--log", str(log_path)], stderr=emulator_stderr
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
        product = subprocess.Popen([binary, "--synthetic", "--port", product_port, *extra],
                                   stdout=output, stderr=errors)
        stack.callback(stop_process, product)
        problem = None
        try:
            relay(product, {bus_master: product_master, product_master: bus_master})
        except TimeoutError as exc:
            problem = str(exc)
            stop_process(product)
        stop_process(emulator)
        if emulator.returncode:
            emulator_stderr.seek(0)
            problem = (f"emulator exited {emulator.returncode}: "
                       + emulator_stderr.read().decode(errors="replace"))
        output.seek(0)
        errors.seek(0)
        return (product.returncode, output.read().decode(errors="replace"),
                errors.read().decode(errors="replace"), read_log(log_path), problem)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", required=True, help="path to the built color_sort binary")
    arguments = sys.argv[1:]
    if "--" in arguments:
        separator = arguments.index("--")
        options, extra = arguments[:separator], arguments[separator + 1:]
    else:
        options, extra = arguments, []
    args = parser.parse_args(options)
    port_options = {"--p", "--po", "--por", "--port"}
    if any(arg.partition("=")[0] in port_options for arg in extra):
        parser.error("--port is set by the checker and cannot be passed through")
    try:
        returncode, stdout, stderr, events, problem = run(str(Path(args.bin).resolve()), extra)
    except (OSError, RuntimeError) as exc:
        print(f"Check setup failed: {exc}", file=sys.stderr)
        returncode, stdout, stderr, events, problem = None, "", "", [], str(exc)

    print(f"color_sort exit code: {returncode}")
    if stdout:
        print(stdout, end="" if stdout.endswith("\n") else "\n")
    if stderr:
        print(stderr, file=sys.stderr, end="" if stderr.endswith("\n") else "\n")
    if problem:
        print(problem, file=sys.stderr)
    results = evaluate(returncode, stdout, events)
    for number, (passed, description) in enumerate(results, 1):
        print(f"C{number} {'PASS' if passed else 'FAIL'}: {description}")
    passed = problem is None and all(result for result, _ in results)
    print(f"Verdict: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
