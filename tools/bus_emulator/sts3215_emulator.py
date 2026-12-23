#!/usr/bin/env python3
"""Emulate six STS3215 servos on a serial device."""

import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
import os
import select
import signal
import sys
import termios
import time
import tty

HEADER = b"\xff\xff"
SERVO_IDS = tuple(range(1, 7))
BROADCAST = 0xFE
TORQUE_ENABLE = 40
GOAL_POSITION = 42
PRESENT_POSITION = 56
STEPS_PER_SECOND = 600
INSTRUCTIONS = {1: "PING", 2: "READ", 3: "WRITE", 0x82: "SYNC_READ",
                0x83: "SYNC_WRITE"}
FAULT_KINDS = ("no-response", "garbled-reply")
GARBLE_MODES = ("bad-checksum", "truncated", "garbage")
REPLY_INSTRUCTIONS = ("PING", "READ", "SYNC_READ")


def checksum(data):
    return ~sum(data) & 0xFF


class StreamParser:
    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        while True:
            header = self.buffer.find(HEADER)
            if header < 0:
                self.buffer[:] = self.buffer[-1:] if self.buffer.endswith(b"\xff") else b""
                return
            del self.buffer[:header]
            if len(self.buffer) < 4:
                return
            length = self.buffer[3]
            if self.buffer[2] == 0xFF or not 2 <= length <= 64:
                del self.buffer[0]
                continue
            total = length + 4
            if len(self.buffer) < total:
                return
            frame = bytes(self.buffer[:total])
            if checksum(frame[2:-1]) != frame[-1]:
                del self.buffer[0]
                continue
            del self.buffer[:total]
            yield frame[2], frame[4], frame[5:-1]


class Servo:
    def __init__(self):
        self.registers = bytearray(256)
        self.registers[GOAL_POSITION:GOAL_POSITION + 2] = (2048).to_bytes(2, "little")
        # Speed and load are zero. Voltage is 7.4 V and temperature is 25 C.
        self.registers[62:64] = bytes((74, 25))
        self.position = 2048.0
        self.updated_at = time.monotonic()

    @property
    def goal(self):
        encoded = int.from_bytes(
            self.registers[GOAL_POSITION:GOAL_POSITION + 2], "little"
        )
        return -(encoded & 0x7FFF) if encoded & 0x8000 else encoded

    def advance(self, now):
        distance = (now - self.updated_at) * STEPS_PER_SECOND
        self.updated_at = now
        if self.registers[TORQUE_ENABLE]:
            delta = self.goal - self.position
            self.position += max(-distance, min(distance, delta))

    def write(self, address, data, now):
        self.advance(now)
        end = min(address + len(data), len(self.registers))
        self.registers[address:end] = data[:end - address]

    def read(self, address, size, now):
        self.advance(now)
        position = round(self.position)
        encoded = abs(position) | (0x8000 if position < 0 else 0)
        self.registers[PRESENT_POSITION:PRESENT_POSITION + 2] = encoded.to_bytes(2, "little")
        return bytes(self.registers[address:address + size]).ljust(size, b"\0")


def write_all(fd, data):
    while data:
        data = data[os.write(fd, data):]


class FaultInjector:
    def __init__(self, kind=None, ids=None, instructions=None, after=0,
                 garble_mode="bad-checksum"):
        if kind is not None and kind not in FAULT_KINDS:
            raise ValueError(f"unknown fault kind: {kind}")
        if garble_mode not in GARBLE_MODES:
            raise ValueError(f"unknown garble mode: {garble_mode}")
        if after < 0:
            raise ValueError("fault after must be non-negative")
        self.kind = kind
        self.ids = set(SERVO_IDS) if ids is None else set(ids)
        self.instructions = (set(REPLY_INSTRUCTIONS) if instructions is None
                             else set(instructions))
        self.after = after
        self.garble_mode = garble_mode
        self.matched = 0
        self._active_request = None

    def begin_instruction(self, request, name, target_ids):
        if self.kind is None or name not in self.instructions:
            return
        if any(servo_id in self.ids and servo_id in SERVO_IDS
               for servo_id in target_ids):
            self.matched += 1
            if self.matched > self.after:
                self._active_request = request

    def should_fault(self, request, name, servo_id):
        return (self.kind is not None
                and self._active_request == request
                and name in self.instructions
                and servo_id in self.ids)

    def garble(self, frame):
        if self.garble_mode == "bad-checksum":
            return frame[:-1] + bytes((frame[-1] ^ 0xFF,))
        if self.garble_mode == "truncated":
            return frame[:max(1, len(frame) // 2)]
        return bytes(((i * 37 + 0x55) & 0x7F) for i in range(len(frame)))


class Bus:
    def __init__(self, fd, log, settle_before_torque_off=False, fault=None):
        self.fd = fd
        self.log = log
        self.servos = {servo_id: Servo() for servo_id in SERVO_IDS}
        self.sequence = 0
        self.settle_before_torque_off = settle_before_torque_off
        self.fault = fault if fault is not None else FaultInjector()

    def write(self, servo, address, data, now):
        torque_offset = TORQUE_ENABLE - address
        if (self.settle_before_torque_off and 0 <= torque_offset < len(data)
                and data[torque_offset] == 0 and servo.registers[TORQUE_ENABLE]):
            servo.advance(now)
            time.sleep(abs(servo.goal - servo.position) / STEPS_PER_SECOND)
            now = time.monotonic()
        servo.write(address, data, now)

    def record(self, event, **fields):
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        print(json.dumps(dict(timestamp=timestamp, event=event,
                              request=self.sequence, **fields)),
              file=self.log, flush=True)

    def final_state(self):
        now = time.monotonic()
        state = {}
        for servo_id, servo in self.servos.items():
            servo.advance(now)
            state[str(servo_id)] = {"goal": servo.goal, "present": round(servo.position)}
        return state

    def reply(self, name, servo_id, data=b""):
        body = bytes((servo_id, len(data) + 2, 0)) + data
        frame = HEADER + body + bytes((checksum(body),))
        if self.fault.should_fault(self.sequence, name, servo_id):
            if self.fault.kind == "no-response":
                self.record("fault", fault="no-response", name=name, ids=[servo_id])
                return
            corrupt = self.fault.garble(frame)
            write_all(self.fd, corrupt)
            self.record("fault", fault="garbled-reply", mode=self.fault.garble_mode,
                        name=name, ids=[servo_id], raw=list(corrupt))
            return
        write_all(self.fd, frame)
        self.record("reply", name=name, ids=[servo_id], error=0, data=list(data))

    def handle(self, servo_id, opcode, params):
        self.sequence += 1
        name = INSTRUCTIONS.get(opcode, f"UNKNOWN_0x{opcode:02X}")
        ids = list(SERVO_IDS) if servo_id == BROADCAST else [servo_id]
        if name == "SYNC_READ" and len(params) >= 2:
            ids = list(params[2:])
        elif name == "SYNC_WRITE" and len(params) >= 2:
            ids = list(params[2::params[1] + 1])
        self.record("instruction", name=name, ids=ids, packet_id=servo_id,
                    params=list(params))

        now = time.monotonic()
        if name == "PING" and not params and servo_id in self.servos:
            self.fault.begin_instruction(self.sequence, name, [servo_id])
            self.reply(name, servo_id)
        elif name == "WRITE" and len(params) >= 2:
            for target in ids:
                if target in self.servos:
                    self.write(self.servos[target], params[0], params[1:], time.monotonic())
        elif name == "READ" and len(params) == 2 and servo_id in self.servos:
            address, size = params
            if size <= 253:
                self.fault.begin_instruction(self.sequence, name, [servo_id])
                self.reply(name, servo_id, self.servos[servo_id].read(address, size, now))
        elif name == "SYNC_READ" and servo_id == BROADCAST and len(params) >= 2:
            address, size = params[:2]
            if size <= 253:
                targets = [target for target in ids if target in self.servos]
                self.fault.begin_instruction(self.sequence, name, targets)
                for target in targets:
                    self.reply(name, target, self.servos[target].read(address, size, now))
        elif name == "SYNC_WRITE" and servo_id == BROADCAST and len(params) >= 2:
            address, size = params[:2]
            stride = size + 1
            if size and (len(params) - 2) % stride == 0:
                for offset in range(2, len(params), stride):
                    target = params[offset]
                    if target in self.servos:
                        self.servos[target].write(address, params[offset + 1:offset + stride], now)


def run(fd, baud, log, settle_before_torque_off=False, fault=None):
    tty.setraw(fd)
    settings = termios.tcgetattr(fd)
    settings[2] |= termios.CLOCAL | termios.CREAD
    settings[2] &= ~getattr(termios, "CRTSCTS", 0)
    if baud is not None:
        settings[4] = settings[5] = baud
    termios.tcsetattr(fd, termios.TCSANOW, settings)

    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    parser = StreamParser()
    bus = Bus(fd, log, settle_before_torque_off, fault=fault)
    bus.record("ready")
    while True:
        readable, _, _ = select.select([fd], [], [], 0 if stopping else 0.1)
        if not readable:
            if stopping:
                break
            continue
        data = os.read(fd, 4096)
        if not data:
            break
        for instruction in parser.feed(data):
            bus.handle(*instruction)
    return bus


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, default=1000000)
    parser.add_argument("--log")
    parser.add_argument("--state-out", help="write final servo positions as JSON on shutdown")
    parser.add_argument("--settle-before-torque-off", action="store_true",
                        help="allow powered motion to finish before applying torque-off")
    parser.add_argument("--fault", choices=FAULT_KINDS,
                        help="inject a bus fault on matching replies")
    parser.add_argument("--garble-mode", choices=GARBLE_MODES,
                        help="corruption mode for --fault garbled-reply (default: bad-checksum)")
    parser.add_argument("--fault-id", type=int, action="append", choices=SERVO_IDS,
                        help="limit fault injection to servo ID (repeatable; default: all)")
    parser.add_argument("--fault-instruction", action="append", choices=REPLY_INSTRUCTIONS,
                        help="limit fault injection to instruction (repeatable; default: all)")
    parser.add_argument("--fault-after", type=int, default=0,
                        help="answer this many matching instructions normally before faulting")
    args = parser.parse_args(argv)
    if args.fault_after < 0:
        parser.error("--fault-after must be non-negative")
    if args.garble_mode is not None and args.fault != "garbled-reply":
        parser.error("--garble-mode requires --fault garbled-reply")
    if args.fault is None and (args.fault_id or args.fault_instruction or args.fault_after):
        parser.error("--fault-id, --fault-instruction, and --fault-after require --fault")
    return args


def main():
    args = parse_args()
    baud = getattr(termios, f"B{args.baud}", None)
    if baud is None:
        # Some platforms (e.g. macOS) have no termios constant for
        # 1000000 baud. A PTY ignores the rate entirely, so continue
        # without setting it; on a real port, choose a supported rate.
        print(f"warning: no termios constant for baud {args.baud} on "
              "this platform; leaving the port rate unchanged",
              file=sys.stderr)
    fault = FaultInjector(
        kind=args.fault,
        ids=args.fault_id,
        instructions=args.fault_instruction,
        after=args.fault_after,
        garble_mode=args.garble_mode or "bad-checksum",
    )
    log = open(args.log, "w", encoding="utf-8") if args.log else nullcontext(sys.stdout)
    with log as output:
        fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY)
        try:
            bus = run(fd, baud, output, args.settle_before_torque_off, fault=fault)
            if args.state_out:
                with open(args.state_out, "w", encoding="utf-8") as state:
                    json.dump(bus.final_state(), state)
                    state.write("\n")
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
