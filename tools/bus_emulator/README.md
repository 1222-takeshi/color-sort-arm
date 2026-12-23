# STS3215 bus emulator

The Python 3 emulator models servo IDs 1–6 over a raw serial device. It
handles PING, READ, WRITE, SYNC_READ, and SYNC_WRITE. Each servo starts
with torque off and its goal and present position at 2048 steps. With
torque on, the present position moves toward the goal at 600 steps/s.
Instruction and reply logs are JSON Lines, with a request number linking
each reply to its instruction.

## Opt-in CTest suite

From the repository root, configure a separate build and run the bus
harnesses, their start-up checks, and unit tests:

```sh
cmake -S software -B /tmp/color-sort-bus-build -DENABLE_BUS_HARNESSES=ON
cmake --build /tmp/color-sort-bus-build
(cd /tmp/color-sort-bus-build && ctest -L '^bus_harness$' --output-on-failure)
```

`ENABLE_BUS_HARNESSES` defaults to `OFF`. The PTY check, SIGINT check,
fault-injection check, and synthetic rehearsal require a native Unix
build, PTYs, and Python 3.8 or newer with its standard library. They use
the built `color_sort` binary and run one at a time even with parallel
CTest. No OpenCV, hardware, or network access is needed. Four start-up
checks (`bus_*_isolated_start`) run each script's `--help` under
`python -I`, so the scripts also start when their own directory is not
on `sys.path` (`-I` or `PYTHONSAFEPATH`); they open no PTY.

Allow about a minute for the suite on DGX Spark. macOS verification is
still needed.

## Standalone PTY check

From the repository root, build and run the check with:

```sh
cmake -S software -B /tmp/color-sort-build
cmake --build /tmp/color-sort-build
python3 tools/bus_emulator/pty_check.py --bin /tmp/color-sort-build/color_sort
```

OpenCV is optional for this synthetic run. Arguments following `--`
are passed through to `color_sort`. The checker sets `--port` and rejects
it and its abbreviations (`--p`, `--po`, `--por`) before launch, with either
a separate value or an `=` value. On Linux, opening a PTY master pathname
allocates a fresh pair. The checker therefore gives
`color_sort` the slave path of a second raw PTY and relays bytes between
the two open masters. The emulator opens the first PTY's slave.

To run the emulator separately on an existing serial device:

```sh
python3 tools/bus_emulator/sts3215_emulator.py --port /dev/pts/X --baud 1000000 --log bus.jsonl
```

Baud defaults to 1000000 and logging defaults to stdout.

## SIGINT check

With the same build:

```sh
python3 tools/bus_emulator/interrupt_check.py --bin /tmp/color-sort-build/color_sort
```

It sends SIGINT 2 s after `color_sort` starts and grades S1a-S1c, which
are listed in the script's docstring (registered 2026-12-02; see also
`docs/stop_behavior.md`).

## Fault-injection check

`sts3215_emulator.py` supports deterministic reply fault injection:

- `--fault {no-response,garbled-reply}` — suppress replies or send
  corrupted bytes instead of a valid status frame (logged as `"event": "fault"`).
- `--garble-mode {bad-checksum,truncated,garbage}` — corruption mode for
  `garbled-reply` (default: `bad-checksum`).
- `--fault-id ID` — limit faults to one or more servo IDs (repeatable;
  default: all servos 1–6).
- `--fault-instruction {PING,READ,SYNC_READ}` — limit faults to specific
  replying instructions (repeatable; default: all).
- `--fault-after N` — answer the first `N` matching instructions normally
  before faulting subsequent ones (default: `0`).

To run the end-to-end fault-injection check against `color_sort`:

```sh
python3 tools/bus_emulator/fault_check.py --bin /tmp/color-sort-build/color_sort
```

It exercises startup and mid-run `no-response` and `garbled-reply`
faults and verifies that no motion is commanded on bad or absent data
(and torque is disabled on mid-run failure), failure completes within a
bounded timeout (`--timeout`, default 5 s), and a diagnostic error with
non-zero exit status is surfaced.

## Acceptance criteria (pre-registered 2026-11-29)

- **C1** — `color_sort` exits 0 and prints `sorting complete`.
- **C2** — Every servo ID from 1 through 6 receives a PING before the
  first SYNC_WRITE.
- **C3** — Exactly six WRITE instructions set TORQUE_ENABLE to 1, one
  per servo, all before the first SYNC_WRITE, with no repeat afterwards.
- **C4** — At least one SYNC_READ covering all six IDs receives six
  corresponding status replies.
- **C5** — Exactly six final WRITE instructions set TORQUE_ENABLE to 0
  at disconnect, one per servo, after the last SYNC_WRITE.

A PTY exercises the protocol and software sequence. Real 1 Mbaud timing
and electrical behavior remain part of on-hardware acceptance #5/#6.

## Camera-to-bus rehearsal

From the repository root, use the binary built above for a synthetic smoke run:

```sh
python3 tools/bus_emulator/rehearsal.py --bin /tmp/color-sort-build/color_sort --synthetic
```

Camera mode requires a `color_sort` build with OpenCV, a JPEG containing
one red object and one blue object, and a calibration file for that image:

```sh
python3 tools/bus_emulator/rehearsal.py --bin /tmp/color-sort-build/color_sort \
  --image /path/to/rehearsal.jpg --calibration /path/to/calib.txt
```

The harness serves the JPEG's directory on an ephemeral loopback port
and uses the real serial driver over relayed PTYs in both modes. The
host timeout defaults to 60 seconds and can be changed with `--timeout`.
The emulator's optional `--state-out PATH` writes each servo's final
goal and present position in steps as JSON on SIGTERM or SIGINT.
The rehearsal enables `--settle-before-torque-off` because the host
queues goals and torque-off without waiting for physical motion. The
emulator lets each powered servo finish moving at 600 steps/s before
applying its torque-off write. R4 measures the final state with that
settling window.

### Rehearsal criteria (pre-registered 2026-11-29)

- **R1** — The host prints `2 object(s) detected` in camera mode or
  `4 object(s) detected` in synthetic mode.
- **R2** — The host exits 0 and prints `sorting complete`.
- **R3** — C2–C5 above all pass using the same grader as `pty_check.py`.
- **R4** — Each of the six servos finishes within 30 steps of its goal
  in the final state JSON.

The harness prints each criterion result and exits 0 only on a PASS verdict.
