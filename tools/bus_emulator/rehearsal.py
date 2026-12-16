#!/usr/bin/env python3
"""Rehearse color_sort against a local camera server and emulated servo bus."""

import argparse
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import quote

# Find the sibling pty_check even under python -I or PYTHONSAFEPATH,
# which leave the script's own directory off sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pty_check import SERVO_IDS, evaluate, open_pty, read_log, stop_process


def serve_image(stack, image):
    handler = partial(SimpleHTTPRequestHandler, directory=str(image.parent))
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), handler))
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    stack.callback(thread.join)
    stack.callback(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}/{quote(image.name)}"


def relay(product, peers, timeout):
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        exited = product.poll() is not None
        readable, _, _ = select.select(list(peers), [], [], min(0.05, remaining))
        if exited and not readable:
            return
        for source in readable:
            try:
                pending = memoryview(os.read(source, 4096))
            except BlockingIOError:
                continue
            destination = peers[source]
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("PTY relay timed out")
                _, writable, _ = select.select([], [destination], [], min(0.05, remaining))
                if writable:
                    try:
                        pending = pending[os.write(destination, pending):]
                    except BlockingIOError:
                        continue
    raise TimeoutError("color_sort timed out")


def captured(file):
    file.seek(0)
    return file.read().decode(errors="replace")


def run(args):
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        bus_master, bus_port = open_pty(stack)
        # Give each subprocess a named slave and relay between the open masters.
        product_master, product_port = open_pty(stack)
        log_path = temp / "bus.jsonl"
        state_path = temp / "state.json"
        emulator_stderr = stack.enter_context(tempfile.TemporaryFile())
        emulator = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("sts3215_emulator.py")),
             "--port", bus_port, "--log", str(log_path), "--state-out", str(state_path),
             "--settle-before-torque-off"],
            stderr=emulator_stderr,
        )
        stack.callback(stop_process, emulator)
        deadline = time.monotonic() + 5
        while not log_path.exists() or not log_path.stat().st_size:
            if emulator.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("emulator failed to start: " + captured(emulator_stderr))
            time.sleep(0.01)

        if args.synthetic:
            source = ["--synthetic"]
        else:
            url = serve_image(stack, args.image.absolute())
            source = ["--camera-url", url, "--calibration", str(args.calibration)]

        output = stack.enter_context(tempfile.TemporaryFile())
        errors = stack.enter_context(tempfile.TemporaryFile())
        product = subprocess.Popen(
            [str(args.bin.resolve()), *source, "--port", product_port],
            stdout=output, stderr=errors,
        )
        stack.callback(stop_process, product)
        problems = []
        try:
            relay(product, {bus_master: product_master, product_master: bus_master},
                  args.timeout)
        except OSError as exc:
            problems.append(str(exc))
            stop_process(product)
        if emulator.poll() is None:
            emulator.terminate()
            try:
                emulator.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                problems.append("emulator shutdown timed out")
                stop_process(emulator)
        if emulator.returncode:
            problems.append(f"emulator exited {emulator.returncode}: "
                            + captured(emulator_stderr))

        events, state = [], {}
        try:
            events = read_log(log_path)
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append(f"could not read emulator results: {exc}")
        return product.returncode, captured(output), captured(errors), events, state, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True, help="path to color_sort")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--image", type=Path, help="JPEG to serve in camera mode")
    parser.add_argument("--calibration", type=Path, help="calibration file for camera mode")
    parser.add_argument("--timeout", type=float, default=60, help="host timeout in seconds")
    args = parser.parse_args()
    if args.image and not args.calibration:
        parser.error("--image requires --calibration")
    if args.synthetic and args.calibration:
        parser.error("--calibration requires --image")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")

    try:
        returncode, stdout, stderr, events, state, problems = run(args)
    except (OSError, RuntimeError) as exc:
        returncode, stdout, stderr, events, state = None, "", "", [], {}
        problems = [f"rehearsal setup failed: {exc}"]

    print(f"color_sort exit code: {returncode}", flush=True)
    if stdout:
        print(stdout, end="" if stdout.endswith("\n") else "\n", flush=True)
    if stderr:
        print(stderr, file=sys.stderr, end="" if stderr.endswith("\n") else "\n")
    for problem in problems:
        print(problem, file=sys.stderr)

    count = 4 if args.synthetic else 2
    expected = f"{count} object(s) detected"
    completion, *bus_checks = evaluate(returncode, stdout, events)
    deltas = {servo_id: abs(servo["present"] - servo["goal"])
              for servo_id, servo in sorted(state.items())}
    settled = deltas.keys() == {str(servo_id) for servo_id in SERVO_IDS} and all(
        delta <= 30 for delta in deltas.values()
    )
    results = [
        (bool(re.search(r"(?<!\d)" + re.escape(expected), stdout)),
         f'stdout contains "{expected}"'),
        completion,
        (all(passed for passed, _ in bus_checks), "bus discipline (C2–C5)"),
        (settled, f"final position within 30 steps of goal for every servo (deltas: {deltas})"),
    ]
    for number, (passed, description) in enumerate(results, 1):
        print(f"R{number} {'PASS' if passed else 'FAIL'}: {description}")
        if number == 3:
            for criterion, (passed, detail) in enumerate(bus_checks, 2):
                print(f"  C{criterion} {'PASS' if passed else 'FAIL'}: {detail}")
    passed = not problems and all(result for result, _ in results)
    print(f"Verdict: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
