# Assembly procedure (for #4, #9)

Build order for the arm and the camera mount. Prerequisites: parts
arrived and ID assignment stock checked (#1), frame parts printed
per docs/so101_print_checklist.md, camera parts printed per
docs/esp32cam_case.md (print package), wiring per docs/wiring.md.
Calibration, link-length measurement and first motion are NOT here;
they are docs/calibration_first_motion.md, which starts where this
document ends.

## Phase A: assign servo IDs before assembly (#1)

Do this while the servos are still loose - IDs are much harder to
fix once the bus is stacked inside the frame. Procedure details and
safety limits: docs/servo_bringup.md. Summary:

1. Connect ONE servo to the adapter (bench PSU 7.40 V, ~1 A limit).
2. PING the factory default ID, then assign the joint's ID
   (LOCK=0 -> write ID -> LOCK=1 -> PING the new ID to verify).
3. Label the servo body with its ID and joint name (tape + marker).
4. Repeat for all six, one at a time, and fill in the record:

| ID | Joint | Gear spec (per SO-101 BOM) | Labelled | Verified by PING |
|---|---|---|---|---|
| 1 | base | | | |
| 2 | shoulder | | | |
| 3 | elbow | | | |
| 4 | wrist pitch | | | |
| 5 | wrist roll | | | |
| 6 | gripper | | | |

## Phase B: frame assembly

Assemble in the print-package groups (docs/so101_print_checklist.md
step 2.5). At every joint:

1. Seat the servo in its printed pocket; check the pocket fit before
   fastening (a pocket that needs force is a print problem - stop
   and note it, do not ream servo pockets oversize).
2. Before fitting the horn/link, power that servo alone and command
   the center position (2048) using the bring-up setup, so the horn
   goes on at the mechanical center. Torque off before handling.
3. Fit the horn and link so the joint sits at the reference-pose
   direction (arm reaching forward, links straight - the pose the
   calibration doc defines), then fasten per the official BOM.
4. Route the bus cable to the next joint as you go (docs/wiring.md):
   slack for full travel, no pinch at either travel limit - swing
   the joint by hand through its whole range and watch the cable.
5. Fasteners: official SO-101 BOM (M3 lengths as listed there);
   do not substitute longer screws into servo pockets.

Order: base stack (Base + motor holder + WaveShare plate; confirm
the bus adapter seats on the plate) -> shoulder (Rotation_Pitch) ->
Under_arm -> elbow -> Upper_arm -> wrist pitch (Wrist_Roll_Pitch)
-> wrist roll (Wrist_Roll_Follower) -> gripper (Moving_Jaw).

## Phase C: camera mount assembly (#9)

1. Center the pan and tilt servos first: drive each with the
   PCA9685 at 1500 us (the firmware/pan_tilt mapping's center) from
   the pan-tilt Pico, then fit the tilt arm and holder so pan 0 deg
   faces the workspace center and tilt 0 deg is level.
2. Assemble pole segments to the planned camera height (start with
   the ~200 mm plan; the stream check in phase D may change it).
3. ESP32-CAM into its case: board corners onto the front ledges,
   cable out through the right-side notch, back cover on with
   M2 x 6 x4 - the corner pads should hold the board without
   flexing it (docs/esp32cam_case.md print package step 3).
4. Case into the holder pocket; confirm the lens barrel protrudes
   through the holder window and the case sits flush.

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
| Phase A: IDs 1-6 assigned, labelled, PING-verified | | |
| Phase B: frame assembled, cables free at all limits | | |
| Phase C: mount assembled, case fitted, lens clear | | |
| Phase D: wiring checklist + power gates passed | | |
| Camera pose recorded: pan ____ deg, tilt ____ deg | | |
