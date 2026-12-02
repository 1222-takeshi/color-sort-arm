# Assembly procedure (for #4, #9)

Build order for the arm and the camera mount. Prerequisites: parts
arrived and ID assignment stock checked (#1), frame parts printed
per docs/so101_print_checklist.md, camera parts printed per
docs/esp32cam_case.md (print package), wiring per docs/wiring.md.
Calibration, link-length measurement and first motion are NOT here;
they are docs/calibration_first_motion.md, which starts where this
document ends.

Before phase A: flash both Picos and the ESP32-CAM and label the
Picos (docs/wiring.md checklist section). Phases A-C run on the
bench bring-up rig under docs/servo_bringup.md and the
docs/power_check.md limits (single servo at a time, ~1 A limit);
phase D is the first full-system power gate. The wiring.md
pre-power checklist applies before the first power-on of every new
configuration along the way.

## Phase A: assign servo IDs before assembly (#1)

Do this while the servos are still loose - IDs are much harder to
fix once the bus is stacked inside the frame. Procedure details and
safety limits: docs/servo_bringup.md. Summary:

0. Verify all six servos are the same spec first: the SO-101
   FOLLOWER uses six identical STS3215-C001 (7.4 V, 1:345 gearing)
   - the mixed ratios (1:191 / 1:147, C044 / C046) belong to the
   LEADER arm and must not be in this set. Check the model marking
   on every unit; a C044/C046/C018 unit goes back, it is not
   assigned an ID. (This corrects an earlier draft of this step
   that imported the leader's mix.) Also clear the adapter gate in
   docs/wiring.md (UART side confirmed 3.3 V) before the first
   connection.
1. Connect ONE servo to the adapter (bench PSU 7.40 V, ~1 A limit).
2. PING the factory default ID (1), then assign the joint's ID
   (LOCK=0 -> write ID -> LOCK=1 -> PING the new ID to verify).
3. With the servo still on the bench, command the center position
   (2048) and paint-mark the output shaft and one horn spline so
   the center can be refitted exactly during phase B.
4. Label the servo body with its ID and joint name (tape + marker).
5. Repeat for all six, one at a time, and fill in the record:

| ID | Joint | Spec (all joints: C001, 7.4 V, 1:345) | Labelled | Verified by PING |
|---|---|---|---|---|
| 1 | base | marking checked: | | |
| 2 | shoulder | marking checked: | | |
| 3 | elbow | marking checked: | | |
| 4 | wrist pitch | marking checked: | | |
| 5 | wrist roll | marking checked: | | |
| 6 | gripper | | | |

## Phase B: frame assembly

Assemble in the print-package groups (docs/so101_print_checklist.md
step 2.5). At every joint:

1. Seat the servo in its printed pocket; check the pocket fit before
   fastening (a pocket that needs force is a print problem - stop
   and note it, do not ream servo pockets oversize).
2. Fit the horn on the phase A alignment marks (servo unpowered),
   so the horn goes on at the mechanical center.
3. Fit the horn and link so the joint sits at the reference-pose
   direction (arm reaching forward, links straight - the pose the
   calibration doc defines; wrist roll link straight with the
   forearm, gripper half open per the calibration doc), then
   fasten per the official BOM.
4. Route the bus cable to the next joint as you go (docs/wiring.md):
   slack for full travel, no pinch at either travel limit. Check
   twice - once roughly now, once properly after the next joint is
   installed: with power off, swing the joint by hand slowly
   through its whole range and watch the cable. Never force a
   geared servo by hand.
5. Fasteners: official SO-101 BOM (M3 lengths as listed there);
   do not substitute longer screws into servo pockets.

Order: base stack (Base + motor holder + WaveShare plate; confirm
the bus adapter seats on the plate) -> shoulder (Rotation_Pitch) ->
Under_arm -> elbow -> Upper_arm -> wrist pitch (Wrist_Roll_Pitch)
-> wrist roll (Wrist_Roll_Follower) -> gripper (Moving_Jaw).

## Phase C: camera mount assembly (#9)

0. ESP32-CAM first, while it is still open: flash firmware/esp32cam
   and verify Wi-Fi + /stream on the bench (this needs boot/reset
   access that the closed case makes awkward).
1. Center the pan and tilt servos first: drive each with the
   PCA9685 at 1500 us (the firmware/pan_tilt mapping's center) from
   the pan-tilt Pico, then switch the servo power off before
   pressing horns on. Fit the tilt arm and holder so pan 0 deg
   faces the workspace center and tilt 0 deg is level. Sign check
   before final tightening: command tilt -10 deg and confirm the
   camera pitches DOWN; if it pitches up, the tilt servo is
   mounted mirrored - flip the mounting (or the sign in the
   firmware/pan_tilt config) and record which was done.
2. Assemble pole segments to the planned camera height (start with
   the ~200 mm plan; the stream check in phase D may change it),
   and fasten the pole base to the desk / base plate.
3. ESP32-CAM into its case: board corners onto the front ledges,
   power leads and cable out through the right-side notch (right
   as seen looking at the lens, front view), back cover on with
   M2 x 6 x4 - the corner pads should hold the board without
   flexing it (docs/esp32cam_case.md print package step 3).
4. Case into the holder pocket; confirm the lens barrel protrudes
   through the holder window and the case sits flush.
5. With the power cable routed through the notch (the as-used
   state, not bare on the bench), swing the mount by hand through
   the full pan and tilt ranges: the cable must not pull, pinch or
   limit travel at either end, and the case must not foul the pole
   or the tilt arm. Interference found here is a case/holder
   revision item, not something to force.

## Phase D: wiring and handoff

1. Wire everything per docs/wiring.md, including its pre-power
   checklist and the safety rules (7.40 V only; servo power never
   from a Pico).
2. Power gates: docs/power_check.md (#2) - all gates pass before
   any motion.
3. ESP32-CAM stream check (docs/pan_tilt_user_tasks.md step 6):
   stable image, workspace in frame; set the fixed camera pose with
   the pan-tilt firmware's pose commands and record the pose - the
   camera calibration assumes this exact pose from here on.
4. Hand off to docs/calibration_first_motion.md (#4): offsets,
   link lengths, gripper endpoints, camera plane calibration,
   first motion.

## Sign-off

| Item | Done | Notes |
|---|---|---|
| Adapter UART side confirmed 3.3 V (wiring gate) | | |
| Phase A: IDs 1-6 assigned, labelled, PING-verified | | |
| Phase B: frame assembled, cables free at all limits | | |
| Phase C: mount assembled, case fitted, lens clear | | |
| Phase D: wiring checklist + power gates passed | | |
| Camera pose recorded: pan ____ deg, tilt ____ deg | | |
