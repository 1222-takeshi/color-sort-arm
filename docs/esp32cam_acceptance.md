# ESP32-CAM real-camera acceptance checks

Pre-registered acceptance criteria for the ESP32-CAM integration (Issue #7),
written before the first real camera session. The session grades against
these lines; impressions during the session do not move them. Tuning and
grading are separate steps: tune first if needed, freeze, then grade.

## Preconditions

- The stocked board (a measured variant, PCB about 36 x 39 mm) is powered
  from its own regulated 5.0 V supply on the 5 V and GND pins. Never power
  it from the servo rail (brownout risk, see `docs/wiring.md`). Record
  the supply used and, if measurable, the voltage at the pins under load.
- Firmware from `firmware/esp32cam/` is flashed; host and camera are on
  the same Wi-Fi network; the board sits in the printed case on the
  pan-tilt holder.
- Endpoints: `GET /capture` (one JPEG frame) and `GET /status` (JSON:
  framesize, rssi, uptime_ms) are graded below. `GET /stream` exists for
  debugging and is not graded; the host application uses `/capture`.
  If camera initialization fails and the HTTP server is reachable,
  `/capture` answers 503 (`camera not initialized`) and `/status` still
  answers 200 with a hard-coded `framesize` of `VGA`. Check `/capture`
  and the serial log at 115200 for `Camera init failed: 0x...`, followed
  by `Camera not initialized; check ribbon cable and pin map` about
  every 10 seconds. Camera initialization runs once at boot. Fix the
  cause and reset the board. If `/status` is unreachable or returns an
  error, follow Section A's suspect order and check the serial log for
  `HTTP server start failed`.
- The expected framesize is VGA, as configured in the firmware. Detection
  and calibration below assume it; a different framesize invalidates
  both and must be recorded.

## A. Pin-map and bring-up verification

The firmware assumes the AI-Thinker pin map; the stocked board is a
different measured variant, so the pin map is verified here, on hardware.
Place an asymmetric marker (for example a card with one corner cut) in
the scene before starting, so orientation errors are visible.

1. Power on. `GET /status` answers 200, and its framesize equals the
   expected framesize (VGA).
2. `GET /capture` returns a JPEG that decodes at the framesize
   dimensions, is neither uniformly dark nor blown out (mean brightness
   strictly between near-black and near-white), shows the marker in the
   expected corner (orientation correct), and shows no gross color
   corruption (no full-frame green/purple cast, no torn half-frame).
3. If either fails, suspect in this order: supply voltage at the pins
   under load (a reboot loop shows up as `uptime_ms` resetting between
   polls), cabling and connectors, camera FPC seating, GPIO0 strapping
   left in flash mode, Wi-Fi/DHCP reachability. Only after those are
   excluded is the firmware pin map the suspect.

Pass: both steps succeed. Record which step failed, if any, and the fix.

## B. Capture reliability

50 consecutive `GET /capture` requests at about 1 request/second. A
request succeeds when it returns HTTP 200 within 5 seconds and the body
decodes as a JPEG at the expected dimensions.

Pass: at least 49 of 50 succeed; no request hangs past the timeout (a
hang is a wedge and fails the section regardless of the count); and
`uptime_ms` sampled at the start and end of the run is non-decreasing
(a decrease means the board silently rebooted, which fails the section
even at 50/50). Record: successes, failure count by type (503, timeout,
undecodable), longest response time, uptime before/after.

## C. Reconnect after a Wi-Fi drop

With captures running, note the board's IP and `uptime_ms`. Drop the
Wi-Fi (access point off, or move the board out of range) for about 30
seconds, then restore it. Time zero is when the host machine has
reconnected to the access point.

Pass: `/capture` succeeds again within 60 seconds of time zero, without
a power cycle. If the board returns on a different DHCP address, use the
new address; record both. Record also whether `uptime_ms` kept
increasing across the drop (genuine reconnect) or reset (the board
rebooted; that still passes only if capture recovered in time, and the
reboot is recorded as a finding).

## D. Stale-frame check

Guards against a frozen or one-frame-lagged frame buffer being served
as live. Take a reference capture of the uncovered scene. Cover the
lens fully for 10 seconds and capture: this frame must be dark (mean
brightness near black), proving it was taken while covered. Uncover and
capture again: this frame must show the live scene (mean brightness
back near the reference, marker visible).

Pass: the covered frame is dark AND the uncovered frame matches the
live scene. Two frames merely differing is not a pass. Record:
pass/fail and the three mean brightness values.

## E. Detection on real objects

Fixed test scene: one object of each detector label color, placed at
marked positions inside the workspace. Record the lighting (which lamps
are on; daylight or not). Run the host application in `--camera-url`
mode 10 times against the untouched scene (each run takes a fresh
capture). A run is correct for an object when it is detected with the
right label and its reported position is within 10 mm (Euclidean) of
the marked position.

Pass: every object is correct in at least 9 of 10 runs, and no run
reports a label that is not in the scene (no false positives). One
additional run against the empty workspace must report zero objects.

HSV tuning procedure (only if the graded run fails): record the failing
grade first. Adjust the ranges in `software/vision/color_detector.cpp`,
re-running the full 10-run set after each change, and stop as soon as a
full set passes; then re-grade from scratch with the frozen ranges and
record the re-grade separately. Ranges tuned on this scene are a
starting point, not a general guarantee.

## F. Planar calibration on the real workspace

Run the 4-point calibration (`PlaneCalibration`) with the camera in its
final mounted position and height, at the expected framesize.

Note: a 4-point homography fits its 4 points exactly by construction,
so residuals at the fit points carry no information and are not graded.
Grade on held-out points instead: at least 4 additional check points
spread across the workspace (including near the edges, where lens
distortion is worst), none of them used in the fit.

Pass: every check point's reported position is within 5 mm (Euclidean)
of its measured position.

Re-check: any change to camera position, pole height, holder angle, or
framesize invalidates the calibration; repeat this section. Record the
pole segment count, the pan-tilt angle, and the calibration file name
with the session.

## Session record format

One log entry per session, kept with the session notes. The session as
a whole passes only when every section A-F passes.

- date, firmware git hash, host software git hash, supply used
- A: pass/fail + notes; B: successes/50, failures by type, longest
  response, uptime before/after; C: recovery seconds or fail, IP
  before/after, uptime continuity; D: pass/fail + brightness values
- E: lighting note, per-object correct counts out of 10, false-positive
  count, empty-scene result, initial grade and re-grade (if tuned),
  final HSV ranges if tuned
- F: per-check-point errors, calibration file name, pole segment count,
  pan-tilt angle, framesize

## Scope note

These criteria are new with this document. They do not relax any other
pre-registered criteria in this repository.
