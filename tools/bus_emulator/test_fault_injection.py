import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fault_check
import pty_check
import sts3215_emulator as emu


def ping_frame(servo_id):
    body = bytes((servo_id, 2, 1))
    return emu.HEADER + body + bytes((emu.checksum(body),))


def read_frame(servo_id, address=emu.PRESENT_POSITION, size=2):
    body = bytes((servo_id, 4, 2, address, size))
    return emu.HEADER + body + bytes((emu.checksum(body),))


def sync_read_frame(ids, address=emu.PRESENT_POSITION, size=6):
    body = bytes((emu.BROADCAST, len(ids) + 4, 0x82, address, size, *ids))
    return emu.HEADER + body + bytes((emu.checksum(body),))


def run_bus_exchange(instructions, fault=None):
    read_fd, write_fd = os.pipe()
    os.set_blocking(read_fd, False)
    log = io.StringIO()
    try:
        bus = emu.Bus(write_fd, log, fault=fault)
        parser = emu.StreamParser()
        for raw in instructions:
            for parsed in parser.feed(raw):
                bus.handle(*parsed)
        try:
            reply_bytes = os.read(read_fd, 65536)
        except BlockingIOError:
            reply_bytes = b""
    finally:
        os.close(read_fd)
        os.close(write_fd)
    events = [json.loads(line) for line in log.getvalue().splitlines()]
    return reply_bytes, events


def parse_status_frames(data):
    """Parse valid STS3215 status frames from a byte stream."""
    frames = []
    buf = bytearray(data)
    while True:
        idx = buf.find(emu.HEADER)
        if idx < 0:
            break
        del buf[:idx]
        if len(buf) < 6:
            break
        length = buf[3]
        total = length + 4
        if length < 2 or len(buf) < total:
            del buf[0]
            continue
        frame = bytes(buf[:total])
        if emu.checksum(frame[2:-1]) == frame[-1]:
            frames.append((frame[2], frame[4], frame[5:-1]))
            del buf[:total]
        else:
            del buf[0]
    return frames


class EmulatorFaultInjectionTest(unittest.TestCase):
    def test_no_response_on_targeted_ping_leaves_others_intact(self):
        fault = emu.FaultInjector(
            kind="no-response", ids=[3], instructions=["PING"]
        )
        reply_bytes, events = run_bus_exchange(
            [ping_frame(1), ping_frame(3), ping_frame(2)], fault=fault
        )
        frames = parse_status_frames(reply_bytes)
        self.assertEqual([f[0] for f in frames], [1, 2])
        fault_events = [e for e in events if e["event"] == "fault"]
        self.assertEqual(len(fault_events), 1)
        self.assertEqual(fault_events[0]["fault"], "no-response")
        self.assertEqual(fault_events[0]["name"], "PING")
        self.assertEqual(fault_events[0]["ids"], [3])

    def test_no_response_on_sync_read_drops_only_target(self):
        fault = emu.FaultInjector(
            kind="no-response", ids=[4], instructions=["SYNC_READ"]
        )
        reply_bytes, events = run_bus_exchange(
            [sync_read_frame([1, 2, 3, 4, 5, 6])], fault=fault
        )
        frames = parse_status_frames(reply_bytes)
        self.assertEqual([f[0] for f in frames], [1, 2, 3, 5, 6])
        fault_events = [e for e in events if e["event"] == "fault"]
        self.assertEqual(len(fault_events), 1)
        self.assertEqual(fault_events[0]["ids"], [4])

    def test_garbled_reply_modes_produce_unparseable_frames(self):
        for mode in emu.GARBLE_MODES:
            with self.subTest(mode=mode):
                fault = emu.FaultInjector(
                    kind="garbled-reply", ids=[2], instructions=["PING"],
                    garble_mode=mode,
                )
                reply_bytes, events = run_bus_exchange(
                    [ping_frame(2)], fault=fault
                )
                self.assertGreater(len(reply_bytes), 0)
                self.assertEqual(parse_status_frames(reply_bytes), [])
                fault_events = [e for e in events if e["event"] == "fault"]
                self.assertEqual(len(fault_events), 1)
                self.assertEqual(fault_events[0]["fault"], "garbled-reply")
                self.assertEqual(fault_events[0]["mode"], mode)
                self.assertEqual(bytes(fault_events[0]["raw"]), reply_bytes)
                if mode == "bad-checksum":
                    self.assertEqual(len(reply_bytes), 6)
                    self.assertEqual(reply_bytes[:2], emu.HEADER)
                    self.assertNotEqual(
                        emu.checksum(reply_bytes[2:-1]), reply_bytes[-1]
                    )
                elif mode == "truncated":
                    self.assertLess(len(reply_bytes), 6)
                elif mode == "garbage":
                    self.assertNotIn(emu.HEADER, reply_bytes)

    def test_fault_after_skips_initial_matching_instructions(self):
        fault = emu.FaultInjector(
            kind="no-response", ids=[5], instructions=["SYNC_READ"], after=1
        )
        reply_bytes, events = run_bus_exchange(
            [
                ping_frame(5),  # non-matching instruction
                sync_read_frame([1, 2, 3, 4, 5, 6]),  # match #1: normal
                sync_read_frame([1, 2, 3, 4, 5, 6]),  # match #2: faulted
            ],
            fault=fault,
        )
        frames = parse_status_frames(reply_bytes)
        # 1 PING + 6 replies from 1st SYNC_READ + 5 replies from 2nd SYNC_READ
        self.assertEqual(len(frames), 12)
        fault_events = [e for e in events if e["event"] == "fault"]
        self.assertEqual(len(fault_events), 1)
        self.assertEqual(fault_events[0]["request"], 3)
        self.assertEqual(fault_events[0]["ids"], [5])

    def test_default_fault_targets_all_servos_and_reply_instructions(self):
        fault = emu.FaultInjector(kind="no-response")
        reply_bytes, events = run_bus_exchange(
            [ping_frame(1), read_frame(2), sync_read_frame([1, 2, 3, 4, 5, 6])],
            fault=fault,
        )
        self.assertEqual(reply_bytes, b"")
        fault_events = [e for e in events if e["event"] == "fault"]
        self.assertEqual(len(fault_events), 8)
        self.assertEqual([e["name"] for e in fault_events[:2]], ["PING", "READ"])

    def test_cli_validation_rejects_misconfigured_fault_flags(self):
        invalid_cases = [
            (["--port", "/dev/null", "--garble-mode", "truncated"],
             "--garble-mode requires --fault garbled-reply"),
            (["--port", "/dev/null", "--fault", "no-response",
              "--garble-mode", "truncated"],
             "--garble-mode requires --fault garbled-reply"),
            (["--port", "/dev/null", "--fault-id", "3"],
             "require --fault"),
            (["--port", "/dev/null", "--fault-instruction", "PING"],
             "require --fault"),
            (["--port", "/dev/null", "--fault-after", "1"],
             "require --fault"),
            (["--port", "/dev/null", "--fault", "no-response",
              "--fault-after", "-1"],
             "--fault-after must be non-negative"),
        ]
        for argv, message in invalid_cases:
            with self.subTest(argv=argv):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as ctx:
                        emu.parse_args(argv)
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn(message, stderr.getvalue())

        valid = emu.parse_args([
            "--port", "/dev/null",
            "--fault", "garbled-reply",
            "--garble-mode", "garbage",
            "--fault-id", "2",
            "--fault-instruction", "SYNC_READ",
            "--fault-after", "1",
        ])
        self.assertEqual(valid.fault, "garbled-reply")
        self.assertEqual(valid.garble_mode, "garbage")
        self.assertEqual(valid.fault_id, [2])
        self.assertEqual(valid.fault_instruction, ["SYNC_READ"])
        self.assertEqual(valid.fault_after, 1)


class FaultCheckGraderTest(unittest.TestCase):
    def make_startup_events(self, fault_kind="no-response", servo_id=1):
        return [
            {"event": "ready", "request": 0},
            {"event": "instruction", "request": 1, "name": "PING",
             "packet_id": servo_id, "ids": [servo_id], "params": []},
            {"event": "fault", "request": 1, "fault": fault_kind,
             "name": "PING", "ids": [servo_id]},
        ]

    def test_startup_fault_passes_when_safe(self):
        scenario = fault_check.Scenario(
            code="F1",
            description="startup no-response",
            emulator_args=("--fault", "no-response"),
            fault_kind="no-response",
            expected_error="no PING reply",
            expect_mid_run=False,
        )
        results = fault_check.evaluate(
            scenario,
            returncode=1,
            elapsed=0.25,
            timeout=5.0,
            stdout="",
            stderr="error: STS3215 connect: no PING reply from servo id 1\n",
            events=self.make_startup_events(),
        )
        self.assertTrue(all(passed for passed, _ in results), results)

    def test_startup_fault_fails_if_motion_or_torque_commanded(self):
        scenario = fault_check.Scenario(
            code="F1",
            description="startup no-response",
            emulator_args=("--fault", "no-response"),
            fault_kind="no-response",
            expected_error="no PING reply",
            expect_mid_run=False,
        )
        events = self.make_startup_events() + [
            {"event": "instruction", "request": 2, "name": "WRITE",
             "packet_id": 1, "ids": [1], "params": [40, 1]},
            {"event": "instruction", "request": 3, "name": "SYNC_WRITE",
             "packet_id": 254, "ids": [1, 2, 3, 4, 5, 6], "params": [41, 7]},
        ]
        results = fault_check.evaluate(
            scenario, 1, 0.25, 5.0, "", "error: no PING reply\n", events
        )
        self.assertFalse(all(passed for passed, _ in results))

    def test_startup_fault_fails_on_timeout_or_silent_exit(self):
        scenario = fault_check.Scenario(
            code="F1",
            description="startup no-response",
            emulator_args=("--fault", "no-response"),
            fault_kind="no-response",
            expected_error="no PING reply",
            expect_mid_run=False,
        )
        events = self.make_startup_events()
        # Exit 0 is a failure.
        res_zero = fault_check.evaluate(
            scenario, 0, 0.25, 5.0, "sorting complete\n", "", events
        )
        self.assertFalse(all(passed for passed, _ in res_zero))
        # Exceeding bounded timeout is a failure.
        res_slow = fault_check.evaluate(
            scenario, 1, 6.0, 5.0, "", "error: no PING reply\n", events
        )
        self.assertFalse(all(passed for passed, _ in res_slow))

    def test_startup_fault_rejects_unsafe_unicast_writes(self):
        scenario = fault_check.SCENARIOS[0]
        for params in ([42, 0, 8], [43, 8], [39, 0, 2]):
            with self.subTest(params=params):
                events = self.make_startup_events(servo_id=3) + [
                    {"event": "instruction", "request": 2, "name": "WRITE",
                     "packet_id": 1, "ids": [1], "params": params},
                ]
                checks = fault_check.evaluate(
                    scenario, 1, 0.25, 5.0, "",
                    "error: no PING reply from servo id 3\n", events,
                )
                self.assertFalse(all(passed for passed, _ in checks), checks)

    def test_fault_requires_error_exit_and_matching_diagnostic(self):
        scenario = fault_check.SCENARIOS[0]
        for code, stderr in (
            (-11, "error: no PING reply from servo id 3\n"),
            (1, "warning: no PING reply from servo id 3\nerror: unrelated\n"),
        ):
            with self.subTest(code=code):
                checks = fault_check.evaluate(
                    scenario, code, 0.25, 5.0, "", stderr,
                    self.make_startup_events(servo_id=3),
                )
                self.assertFalse(all(passed for passed, _ in checks), checks)

    def test_mid_run_fault_requires_no_late_sync_write_and_torque_off(self):
        scenario = fault_check.Scenario(
            code="F7",
            description="mid-run no-response",
            emulator_args=("--fault", "no-response", "--fault-after", "1"),
            fault_kind="no-response",
            expected_error="missing reply",
            expect_mid_run=True,
        )
        base_events = [
            {"event": "instruction", "request": 1, "name": "SYNC_WRITE",
             "packet_id": 254, "ids": [1, 2, 3, 4, 5, 6], "params": [41, 7]},
            {"event": "instruction", "request": 2, "name": "SYNC_READ",
             "packet_id": 254, "ids": [1, 2, 3, 4, 5, 6], "params": [56, 6]},
            {"event": "fault", "request": 2, "fault": "no-response",
             "name": "SYNC_READ", "ids": [5]},
        ]
        torque_offs = [
            {"event": "instruction", "request": 2 + sid, "name": "WRITE",
             "packet_id": sid, "ids": [sid], "params": [40, 0]}
            for sid in range(1, 7)
        ]
        ok = fault_check.evaluate(
            scenario, 1, 0.3, 5.0, "", "error: missing reply from servo id 5\n",
            base_events + torque_offs,
        )
        self.assertTrue(all(passed for passed, _ in ok), ok)

        # Late SYNC_WRITE after fault must fail.
        late_move = base_events + [
            {"event": "instruction", "request": 3, "name": "SYNC_WRITE",
             "packet_id": 254, "ids": [1, 2, 3, 4, 5, 6], "params": [41, 7]},
        ] + torque_offs
        bad = fault_check.evaluate(
            scenario, 1, 0.3, 5.0, "", "error: missing reply from servo id 5\n",
            late_move,
        )
        self.assertFalse(all(passed for passed, _ in bad))

        for events in (
            base_events[1:] + torque_offs,
            base_events + torque_offs + [
                {"event": "instruction", "request": 9, "name": "WRITE",
                 "packet_id": 1, "ids": [1], "params": [40, 1]},
            ],
            base_events + torque_offs + [
                {"event": "instruction", "request": 9, "name": "WRITE",
                 "packet_id": 1, "ids": [1], "params": [41, 20, 0, 8]},
            ],
        ):
            checks = fault_check.evaluate(
                scenario, 1, 0.3, 5.0, "", "error: missing reply from servo id 5\n",
                events,
            )
            self.assertFalse(all(passed for passed, _ in checks), checks)

    def test_fault_check_rejects_invalid_timeout_before_launch(self):
        for bad_timeout in ("0", "-1", "nan", "inf"):
            with self.subTest(timeout=bad_timeout):
                argv = ["fault_check.py", "--bin", "color_sort",
                        "--timeout", bad_timeout]
                stderr = io.StringIO()
                with mock.patch.object(sys, "argv", argv), \
                        mock.patch.object(fault_check, "run_scenario") as run_mock, \
                        contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as ctx:
                        fault_check.main()
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn("--timeout must be a positive finite number",
                              stderr.getvalue())
                run_mock.assert_not_called()


class FaultCheckRelayTest(unittest.TestCase):
    def test_short_timeout_caps_relay_waits(self):
        for pending in (False, True):
            with self.subTest(pending=pending):
                clock = 0.0

                def select_wait(readable, writable, exceptional, timeout):
                    nonlocal clock
                    if pending and readable:
                        return [readable[0]], [], []
                    clock += timeout
                    return [], [], []

                product = mock.Mock()
                product.poll.return_value = None
                with mock.patch.object(pty_check.time, "monotonic", lambda: clock), \
                        mock.patch.object(pty_check.select, "select", select_wait), \
                        mock.patch.object(pty_check.os, "read", return_value=b"x"):
                    with self.assertRaises(TimeoutError):
                        pty_check.relay(product, {1: 2}, timeout=0.01)
                self.assertAlmostEqual(clock, 0.01)


if __name__ == "__main__":
    unittest.main()
