# Color-Sort Arm — PC-side Software (C++)

PC-side software for the 6-axis color-sorting pick-and-place arm
(STS3215 bus servos + ESP32-CAM vision). The detection -> coordinate
conversion -> inverse kinematics -> drive pipeline uses a stub driver by
default. On POSIX hosts, `--port <device>` selects the STS3215 driver over
serial. Operation on real hardware is still unverified.

## Layout

| Path | Contents |
|---|---|
| `core/` | Dependency-free C++ library. `ik` provides parameterized IK/FK and reachability checks, `calibration` maps pixels to the work plane using a 4-point homography, and `aim` computes camera pan and tilt toward a work-plane target. |
| `proto/` | Dependency-free STS3215 packet encoding and status packet parsing. |
| `vision/` | Shared detection types in `detection.h` and OpenCV-based HSV color detection in `color_detector.*`. |
| `app/` | `arm_driver` defines the driver interface, stub, joint-ID map and angle/step conversions. `sts3215_driver` implements the bus driver, `serial_transport` provides POSIX serial I/O, and `driver_calibration` loads and applies arm calibration JSON. `sort_sequence` runs pick-and-place cycles, and `main.cpp` handles the CLI and image input. |
| `tests/` | CTest suites for IK, planar calibration and aiming (`arm_tests`), packets (`proto_tests`), the driver over a fake transport (`driver_tests`), sorting (`sequence_tests`), arm calibration (`driver_calibration_tests`), camera URL parsing (`camera_url_tests`), CLI parsing (`cli_tests`), and color detection when OpenCV is available (`vision_tests`). |

## Build

```sh
cmake -S . -B build
cmake --build build
(cd build && ctest --output-on-failure)
./build/color_sort --synthetic   # dry run with synthetic detections
```

Run the commands from `software/` with a C++17 compiler and CMake.
When CMake finds OpenCV it builds the vision module and enables
`--image` and `--camera-url`. The `--synthetic` mode constructs detections
directly and works without OpenCV.

CTest also runs the firmware host suites without a Pico SDK or hardware.
`bridge_tests` covers the bridge ring buffer, `pan_tilt_tests` covers pan-tilt
control, and `command_parser_tests` covers pan-tilt serial commands.

Python is optional for the default build. When CMake finds Python 3.8 or
newer, CTest also runs `session_record_tests`, covering session-record
templates, graders, and calibration conversion without network or hardware
access. Run the suite on its own from `software/`.

```sh
(cd build && ctest -V -R '^session_record_tests$')
```

With Python 3.8 or newer, `aim_harness_tests` also runs the
[geometric aiming harness](../tools/aim_harness/README.md) against `aim_demo`.

```sh
(cd build && ctest -V -R '^aim_harness_tests$')
```

The opt-in `vision_harness` test (`-DENABLE_VISION_HARNESS=ON`, needs OpenCV,
NumPy and Pillow) runs the [vision-to-pick harness](../tools/vision_harness/README.md#run-through-ctest-opt-in).

To run all software rehearsal suites (synthetic sorting, bus fault injection,
and vision batch evaluation when OpenCV, NumPy, and Pillow are available) in
one command and write one aggregated JSON report:

```sh
python3 ../tools/run_rehearsal.py --bin build/color_sort --output rehearsal_report.json
```

Pass `--vision-bin` if OpenCV is built in a separate binary and
`--vision-python` for a Python environment with NumPy and Pillow; unavailable
vision prerequisites are recorded as `SKIP` with a clear note rather than
failing the rehearsal.

### Trend over repeated runs

Save each run under its own name in one directory, then summarise that
directory. From `software/`:

```sh
for i in 1 2 3; do
  python3 ../tools/run_rehearsal.py --bin build/color_sort --output rehearsal_reports/run_$i.json
done
python3 ../tools/rehearsal_trend.py rehearsal_reports
```

Reusing a file name overwrites that report, so use new numbers for later runs.
Sample output without OpenCV (`vision_batch` is skipped):

```text
Reports: 3 valid, 0 invalid (skipped)
Run order:
  1. run_1.json: PASS
  2. run_2.json: PASS
  3. run_3.json: PASS
Suites (trend follows run order, - = not in report):
  bus_fault_injection: 3 PASS, 0 FAIL, 0 ERROR, 0 SKIP; passed 3 of 3
    trend: PASS PASS PASS
  synthetic_sorting: 3 PASS, 0 FAIL, 0 ERROR, 0 SKIP; passed 3 of 3
    trend: PASS PASS PASS
  vision_batch: 0 PASS, 0 FAIL, 0 ERROR, 3 SKIP; passed 0 of 3
    trend: SKIP SKIP SKIP
```

- Run order is the file-name order with numbers compared numerically
  (`run_2` before `run_10`); reports carry no timestamp.
- Each run is listed with its overall verdict. A run whose only non-passing
  suites are `SKIP` still has the verdict `PASS`.
- Each suite shows outcome counts, the number of passes among the reports that
  include it, and its outcomes in run order.
- Only `*.json` files directly in the directory are read. Invalid ones are
  listed and skipped.
- The summary gives no pass/fail verdict: it exits 0 if at least one report
  is valid and 2 otherwise.

For real images (OpenCV build only):

```sh
./build/color_sort --image photo.jpg --calibration calib.txt
```

To sort from one frame fetched over HTTP (e.g. the ESP32-CAM's
`/capture` endpoint):

```sh
./build/color_sort --camera-url http://<camera-ip>/capture --calibration calib.txt
```

Use `http://host[:port]/path` (defaults to port 80 and path `/`).
The host is a name or IPv4 address (letters, digits, `.`, `-`, `_`) and
the port is 1-65535. A query may follow the path, and a `#fragment` is
ignored. Whitespace, control characters and malformed `%` escapes in the
path or query are rejected. An invalid URL exits with status 2 before any
file, network or serial access.
HTTPS, authentication, redirects, IPv6 literals and `Transfer-Encoding`
(including chunked responses) are unsupported. The fetch requires a
well-formed HTTP/1.0 or HTTP/1.1 status line with status 200, CRLF-delimited
headers, and a nonempty body. If present, `Content-Length` must occur once
(case-insensitive) and contain only decimal digits apart from surrounding
spaces or tabs. The fetch finishes as soon as the declared body arrives,
even if the connection stays open. Early EOF is an error, and any extra
bytes already received are discarded. Without `Content-Length`, the fetch
reads the body until the server closes the connection. The 16 MiB limit
applies to all received bytes, including headers.
The 10 s deadline is shared by the connect, send and receive waits for
each fetch. Blocking name resolution can outlast the deadline, which
is set before resolution starts. Image decoding happens after the fetch.
`--camera-url` and `--image` are mutually exclusive.

`--cycles <n>` (default 1) repeats capture, detection and sorting up to
`n` times, fetching a new frame each time; the
reported count is the total over all cycles. Values above 1 require
`--camera-url`. A failed fetch ends the run, and with `--port` torque-off
is attempted. After a successful place, detections of that color within
20 mm of its placement spot are excluded in later cycles of the same run,
so already-placed objects remaining in view are not re-targeted while
fresh targets elsewhere still run. All pick and place IK waypoints are
checked before issuing any driver commands: an unreachable target is
never commanded, is skipped with a warning and summary count, and
remaining reachable objects continue in the same run. When a fresh
capture has no sortable objects (an empty scene or only already-placed,
unreachable, or otherwise unsortable detections), the loop stops cleanly
with no motion for that cycle and exits 0. The sequence retreats above
the placement spot and has no park move between captures. After retreat
and before each subsequent fresh capture, the loop waits
`--settle-ms <ms>` (default 300 ms; `0` disables the wait) while polling
for Ctrl-C so interrupts stop promptly. The 300 ms default is a
provisional starting point to tune on real hardware, not an acceptance
criterion.

`--calibration` takes the plain-text plane mapping written by
`PlaneCalibration::save` in `core/calibration.cpp`. Exported calibration
files (`--arm-calibration`, `--calibration`, `--hsv-ranges`) carry
`profile_version` (currently `1`); `color_sort` logs the applied profile
version for each loaded file, and legacy files without a version still load
and are reported as `unversioned`.

Use `--arm-calibration arm.json` with any input mode to load the
[converted arm calibration record](../tools/session_records/calibration_first_motion.md)
before connecting to the arm.

```sh
./build/color_sort --synthetic --arm-calibration arm.json
```

The sorting sequence uses the measured geometry for IK when the file is supplied.
The loader validates the joint settings and gripper endpoints in either
mode. With `--port <device>`, those settings are applied to the STS3215
driver before connecting. Without `--arm-calibration`, IK uses the
provisional SO-101-class geometry in `core/ik.h`.

## Driver behavior

Motion commands wait for the commanded joints to come within 2 degrees
of their goals by default, with a 6 s arrival timeout. A timeout aborts
the sort and the CLI attempts to disable torque. Closing the gripper
can also complete on a stall after at least 1 degree of movement, with
a position range of at most 0.5 degrees across at least 5 polls spanning
at least 100 ms. Opening requires reaching the goal tolerance. After a
closing command, the driver reports whether it ended by reaching the
commanded closed position (`reached_closed`) or stopping short of it
(`stopped_short`); sorting cycles log and record this outcome as a
record-only grasp observation without changing motion, sorted counts, or
exit codes.

## Not yet verified

- Servo operation over serial and the measured joint directions and
  centers still require hardware verification (issues #6 and #4).
- Capture from a real ESP32-CAM still needs verification. HSV ranges
  (issue #7), placement spots and grasp heights are provisional.
