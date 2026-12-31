# Bench session 1: first power (servos loose on the bench)

One sitting that takes the arm electronics from parts to a
verified bus. Scope: #1 (servo ID assignment = docs/assembly.md
phase A), #2 (power gates), and the first real-bus contact for
#5/#6, ending with an optional full-sequence run against the real
servos. Frame assembly and the camera are NOT in this session
(they need prints and their own sessions). Estimated 60-90
minutes; every step names the document that governs it.

## Prerequisites

- [ ] 6x STS3215 + bus adapter arrived; markings checked (below).
- [ ] Bench PSU (LONGWEI), multimeter, host PC with this repo.
- [ ] Bridge Pico flashed (firmware/bridge_pico) and labelled
      BRIDGE; USB cable for it. To avoid plugging in the wrong board,
      see docs/wiring.md "Pre-power checklist": label the Picos BRIDGE
      and PAN-TILT, and connect only one at a time while flashing.
- [ ] Tape + marker for labels, paint pen for center marks.
- [ ] docs/wiring.md pre-power checklist, section 1 (supplies
      standalone) done: PSU 7.40 V unloaded at its own terminals,
      polarity confirmed, current limit ~1 A.
- [ ] Adapter gate cleared (docs/wiring.md): UART side confirmed
      3.3 V logic, mode jumper on UART if present.

## Step 1: per-servo loop, six times (#1)

Per docs/servo_bringup.md and docs/assembly.md phase A, one servo
at a time on the adapter:

1. Check the model marking: STS3215-C001, 7.4 V. Any other variant
   (C044 / C046 / C018) is set aside, never assigned an ID - the
   follower is six identical C001 (1:345).
2. PING the factory default ID (1); assign the joint's ID
   (LOCK=0 -> write -> LOCK=1 -> PING the new ID).
3. Command center (2048); paint-mark the shaft and one horn spline.
4. Direction sanity: command +20 deg from center and note the
   rotation sense (CW/CCW viewed from the shaft front) in the
   record - the calibration session (#4) consumes this.
5. Label the body: ID + joint name.

Record: the phase A table in docs/assembly.md, plus the direction
column:

| ID | Joint | Marking C001 | Direction (+20 deg) | Notes |
|---|---|---|---|---|
| 1 | base | | | |
| 2 | shoulder | | | |
| 3 | elbow | | | |
| 4 | wrist pitch | | | |
| 5 | wrist roll | | | |
| 6 | gripper | | | |

If interrupted: cut PSU power at the break. Note the last step
confirmed done for that servo; write anything uncertain as
"unconfirmed", not done. If an ID write was interrupted and the
servo does not answer, do not write again: report first and stop.

## Step 2: chain power gates (#2)

Chain all six in ID order on the bench, laid out and taped so
they cannot walk or tangle cables. Before applying power, trace
the wiring by hand and confirm the order runs ID 1 to 6. Then
docs/power_check.md, unchanged criteria:

1. No-load far-end voltage 7.35-7.45 V.
2. PING all six through the bridge Pico; one SYNC_READ answered by
   all six.
3. 30 s 3-axis load: far-end >= 6.8 V, no voltage error bits, no
   lost PINGs, drift <= 0.1 V, heat check by hand afterwards.

If interrupted: cut PSU power at the break and note which gates
were completed.

## Step 3: first motion against the real bus (#5/#6 first contact)

Servos still loose and secured. Run:

    color_sort --synthetic --port <bridge-device>

This drives the full sort sequence through the real bridge and
driver against the real servos, including the arrival waits.
Keep `--port`: without it the command is a dry run on the stub
driver, and its time is not comparable.
Wall time starts when you launch the command (press Enter) and ends
when the process exits.
Record: exit code, the full stdout, total wall time, and any
arrival timeout (the error names the joint). This log is also the
first input to the arrival-tuning record (harness candidate C2):
note any joint that needed noticeably longer to settle, by
watching the run.

If interrupted, including a break without a fault: cut PSU power
at the break and record how far the run got.

## Stop conditions (any step)

Stop the session if any of these occurs:

- a servo gets hot to the touch;
- the PSU enters current limiting with no load commanded;
- a voltage error bit appears outside the load gate;
- a servo stops answering PING after its ID write.

Power off first, record afterwards:

1. Switch off the output of the bench PSU.
2. Confirm the stop with both checks. Visually verify that the PSU
   output is off and nothing moves. Keep hands out from under the arm
   and make sure the parts are supported against sag or drop. From
   the side, apply light fingertip pressure to a cool horn or link
   to feel for residual holding torque, following
   [the stop confirmation procedure](stop_behavior.md#stop-confirmation-and-restart-policy-decided-2026-12-31).
   Avoid hot servo cases and never force a geared servo to turn.
3. Record what happened.

Do not repeat ID writes blindly on a silent servo - that is a
report-first fault. Restart only by hand, after you have checked
the bench in person (docs/stop_behavior.md).

## Send back after the session

- The filled phase A table (a photo of the paper or the values).
- The #2 gate numbers (no-load, load far-end, drift).
- Step 3 stdout + exit code, if run.
- One photo of the labelled chain layout.
With those, the PM side updates the driver/bring-up records and
prepares session 2 (frame assembly + #4 calibration).
