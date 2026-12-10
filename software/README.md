# Color-Sort Arm — PC-side Software (C++)

PC-side software for the 6-axis color-sorting pick-and-place arm
(STS3215 bus servos + ESP32-CAM vision). The detection -> coordinate
conversion -> inverse kinematics -> drive pipeline runs end to end as a
dry run with a stub driver; the real hardware has not arrived yet.

## Layout

| Path | Contents |
|---|---|
| `core/` | Dependency-free pure C++ library. `ik` (planar 2-link + wrist IK/FK, parameterized geometry, reachability check) and `calibration` (4-point homography, computed with a hand-written Gaussian-elimination solver; plain-text save/load). |
| `vision/` | HSV color detection. `detection.h` holds the shared data types and has no OpenCV dependency; `color_detector.*` is the only code that uses OpenCV (BGR -> HSV, per-color masks with red hue wrap-around, morphology, contours). |
| `app/` | `arm_driver` (driver interface + stub implementation; includes the STS3215 joint-ID map and degrees-to-steps conversion) and `main.cpp` (the pick-and-place sequence). |
| `tests/` | Tests for `ik` and `calibration` in a single assert-style binary with no external dependencies. |

## Build

```sh
cmake -S . -B build
cmake --build build
./build/arm_tests            # unit tests (core only, no OpenCV needed)
./build/color_sort --synthetic   # dry run with synthetic detections
```

Requirements: a C++17 compiler and CMake. OpenCV is optional: if CMake
finds it, the vision module is built and the `--image` and
`--camera-url` modes are enabled;
without OpenCV only the `--synthetic` dry run is available. The
`--synthetic` path constructs its detections directly and never touches
an image, so it works in the no-OpenCV build.

For real images (OpenCV build only):

```sh
./build/color_sort --image photo.jpg --calibration calib.txt
```

To sort from one frame fetched over HTTP (e.g. the ESP32-CAM's
`/capture` endpoint):

```sh
./build/color_sort --camera-url http://<camera-ip>/capture --calibration calib.txt
```

The URL must be `http://host[:port]/path` (no HTTPS, authentication,
redirects, IPv6 literals or chunked responses). The server must close
the connection after the response; the fetch fails after 10 s otherwise
(name resolution is not covered by that limit). `--camera-url` and
`--image` are mutually exclusive.

`--cycles <n>` (default 1) repeats capture, detection and sorting `n`
times, fetching a new frame each time with no added delay; the reported
count is the total over all cycles. Values above 1 require
`--camera-url`. A failed fetch ends the run, and with `--port` torque-off
is attempted. Objects already placed are not excluded from later frames,
so any that remain in view can be picked again.

`--calibration` takes the plain-text plane mapping written by
`PlaneCalibration::save` in `core/calibration.cpp`.

Use `--arm-calibration arm.json` with any input mode to load the
[converted arm calibration record](../tools/session_records/calibration_first_motion.md)
before connecting to the arm.

```sh
./build/color_sort --synthetic --arm-calibration arm.json
```

The stub uses the measured geometry for IK and validates the joint settings
and gripper endpoints. With `--port <device>`, the STS3215 driver applies
those servo settings before connecting.

## Not yet verified

- `vision/` and the `--image` path were compile-checked and run
  against a synthetic image on macOS with OpenCV 5.1 (2026-11-11).
  OpenCV 5 moved some imgproc functions into the geometry module;
  `vision/color_detector.cpp` includes that header under a version
  guard, so OpenCV 4 builds keep working. Real-camera HSV ranges are
  still untuned (see issue #7).
- The STS3215 driver (`app/sts3215_driver.*`) and the POSIX serial
  transport are implemented and host-tested against a fake bus
  (`driver_tests`, 57 checks); `color_sort --port <device>` selects
  the real driver. Each move, wrist-roll and gripper command waits
  until the commanded joints are within 2 degrees of the goal, and
  fails after 6 s (constructor parameters), which aborts the sort and,
  with `--port`, attempts to turn torque off. A closing gripper command
  also succeeds when the gripper stalls short of its goal after moving
  at least 1 degree (position steady within 0.5 degrees over 5 polls
  and about 100 ms); opening must reach the goal.
  On-hardware verification is still pending (issue
  #6 acceptance): no servo has been attached yet, and the joint
  direction / center conventions are the #4 calibration's job.
- The IK link lengths in `ik.h` (`ArmParams`) are provisional estimates
  for an SO-101-class arm, not measured values.

## To replace when the hardware arrives

1. `core/ik.h`: set `ArmParams` to the measured link lengths.
2. `app/arm_driver.*`: add a real driver implementing `ArmDriver`
   (Pico USB-serial relay or a bus servo adapter; the degrees-to-steps
   conversion can be reused), and switch `main.cpp` to use it.
3. `app/main.cpp`: check `--camera-url` against the real ESP32-CAM,
   and tune the HSV ranges, placement spots, and grasp heights to the
   real setup.
