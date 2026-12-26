# Roadmap

Development follows the process in CONTRIBUTING.md: roadmap -> issues ->
TDD (tests first) -> small PRs (roughly 200 lines or less) -> AI review ->
merge.

## M0 - Foundations (done)

- [x] PC-side software skeleton in C++: color detection, planar
  calibration, inverse kinematics, pick-and-place sequence (dry-run)
- [x] Unit tests for IK and calibration passing

## M1 - Hardware bring-up

- [ ] STS3215 ID assignment and single-servo check over the bus adapter
- [ ] 7.4 V power rail check under load (voltage sag with all joints)
- [x] Bench-session record and pass/fail aggregation tooling
- [ ] Frame printing from the official SO-101 data (verify each part fits
  the Adventurer 3 build volume; camera pan-tilt mount is custom)

## M2 - Assembly and calibration

- [ ] Assemble the arm; LeRobot-style calibration
- [ ] Measure actual link lengths for the arm calibration record
- [x] Calibration and first-motion record and aggregation tooling
- [x] Convert passing calibration records to JSON and load measured geometry,
  joint settings, and gripper endpoints in the app with `--arm-calibration`

## M3 - Real servo driver

- [x] Pico serial bridge firmware (USB serial <-> bus adapter UART), with
  host tests for the shared ring buffer
- [x] Real STS3215 `ArmDriver` selectable with `--port`, with fake-transport
  tests and a serial rehearsal harness using a bus emulator
- [ ] Pico bridge and driver acceptance on the physical STS3215 bus (#5/#6)

## M4 - Vision integration

- [x] ESP32-CAM firmware with JPEG `/capture` and MJPEG `/stream`, and host
  HTTP capture and detection via `--camera-url` in OpenCV builds
- [ ] Verify capture and streaming on the real ESP32-CAM
- [ ] HSV range tuning and workspace calibration on the real setup
- [x] ESP32-CAM acceptance record and aggregation tooling
- [x] Host validation harnesses for synthetic vision and pan-tilt aiming

## M5 - End-to-end sorting

- [x] One-command software rehearsal report for synthetic sorting, bus
  fault injection, and vision batch evaluation (#194)
- [x] Bounded detect -> pick -> place cycles via `--cycles`, with a new
  capture request per camera cycle, a configurable post-retreat settle
  wait (`--settle-ms`), excluding successfully placed positions from
  later cycles of the same run, skipping unreachable targets before
  commanding motion, and stopping cleanly when a fresh capture has no
  sortable objects
- [ ] Detect -> pick -> place loop running continuously on real hardware.
  The arm retreats above the placement spot without parking between
  captures.
- [ ] Grasp verification using servo position/current feedback plus camera
