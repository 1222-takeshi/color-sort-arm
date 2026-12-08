# ESP32-CAM real-camera acceptance checks

Pre-registered acceptance criteria for the ESP32-CAM integration (Issue #7),
written before the first real camera session. The session grades against
these lines; impressions during the session do not move them. Tuning and
grading are separate steps: tune first if needed, freeze, then grade.

## Preconditions

- The stocked board (a measured variant, PCB about 36 x 39 mm) is powered
  from its own regulated 5.0 V supply on the 5 V and GND pins. Never power
  it from the servo rail (brownout risk, see `docs/wiring.md`).
- Firmware from `firmware/esp32cam/` is flashed; host and camera are on
  the same Wi-Fi network; the board sits in the printed case on the
  pan-tilt holder.
- Endpoints under test: `GET /capture` (one JPEG frame), `GET /stream`,
  `GET /status` (JSON: framesize, rssi, uptime_ms). `/capture` and
  `/stream` answer 503 when the camera did not initialize.

## A. Pin-map and bring-up verification

The firmware assumes the AI-Thinker pin map; the stocked board is a
different measured variant, so the pin map is verified here, on hardware.

1. Power on. `GET /status` answers 200 with plausible rssi / uptime.
2. `GET /capture` returns a JPEG that decodes and shows a recognizable
   image of the scene (not black, not noise).
3. If either fails, suspect in this order: supply voltage at the pins,
   cabling and connectors, camera FPC seating. Only after those are
   excluded is the firmware pin map the suspect.

Pass: both steps succeed. Record which step failed, if any, and the fix.

## B. Capture reliability

50 consecutive `GET /capture` requests at about 1 request/second.

Pass: at least 49 of 50 succeed, and no wedged state (a failed request
followed by success on retry is a failure counted once, not a wedge).
Record: successes, failures, longest response time.

## C. Reconnect after a Wi-Fi drop

With captures running, drop the Wi-Fi (access point off, or move the
board out of range) for about 30 seconds, then restore it.

Pass: `/capture` succeeds again within 60 seconds of the network coming
back, without a power cycle. Record: time to recover.

## D. Stale-frame check

Cover the lens for 10 seconds, take a capture, uncover, take another.

Pass: the two frames differ visibly (guards against a frozen frame
buffer being served as live). Record: pass/fail only.

## E. Detection on real objects

Fixed test scene: one object of each detector label color, placed at
marked positions inside the workspace, under normal room light. Run the
host application in `--camera-url` mode 10 times against the scene
(each run takes a fresh capture).

Pass: every object is detected with the correct label in at least 9 of
10 runs.

HSV tuning procedure (only if the graded run fails): adjust the ranges
in `software/vision/color_detector.cpp`, re-run the full scene after
each change, and stop tuning as soon as a full run passes; then re-grade
from scratch with the frozen ranges. Record the final ranges in the
session log. Ranges tuned on this scene are a starting point, not a
general guarantee.

## F. Planar calibration on the real workspace

Run the 4-point calibration (`PlaneCalibration`) with the camera in its
final mounted position and height.

Pass: reprojection residual at the 4 fit points is at most 3 mm each,
and one additional check point near the workspace center (not used in
the fit) lands within 5 mm of its measured position.

Re-check: any change to camera position, pole height, or holder angle
invalidates the calibration; repeat this section. Record the pole
segment count / camera height with the session.

## Session record format

One log entry per session, kept with the session notes:

- date, firmware git hash, supply used
- A: pass/fail + notes; B: successes/50 + longest response; C: recovery
  seconds or fail; D: pass/fail
- E: per-object detection counts out of 10, final HSV ranges if tuned
- F: 4 residuals + center check error, calibration file name, camera
  height

## Scope note

These criteria are new with this document. They do not relax any other
pre-registered criteria in this repository.
