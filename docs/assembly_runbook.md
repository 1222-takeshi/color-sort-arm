# Assembly Day Runbook

Timed, tick-as-you-go version of [assembly_sprint.md](assembly_sprint.md) for
the day the SO-101 frame is already printed and the STS3215 servos are on hand.
Procedures, limits, and pass criteria live in the linked documents; if this
sheet and a linked document disagree, stop and follow the linked document.

**Times are unmeasured planning estimates**, not limits. Never skip a check to
catch up. Write the actual start and end times, and stop at any step boundary
(power off) if the session runs long.

All steps are **`[adult-only]`** except R4, which is **`[child-ok]`**
(unpowered, no tools, no small parts).

## Before the day (do not start without these)

- [ ] If using the guided recorders, review the
      [combined pre-check dry run](../tools/session_records/README.md#combined-pre-check-dry-run)
      to check recording readiness before connecting hardware.
- [ ] Frame: the 10 follower parts of
      [assembly_sprint.md](assembly_sprint.md#2-print-list--flashprint-settings)
      Section 2A are printed and cleaned.
- [ ] 6× STS3215-C001 (7.4 V, 1:345) **and the Waveshare bus adapter**, with
      bus cables and horns.
- [ ] Camera side printed: `20_case_front`, `21_case_back`,
      `12_cam_holder_v3`, `09_cam_pan_base`, `13_cam_tilt_arm_v2`,
      `14_pole_segment_70` segments.
- [ ] Pan-tilt Pico, Bridge Pico (second Pico), PCA9685, 2× 9 g servos with
      horns and screws, ESP32-CAM, host PC with this repo's `color_sort` built.
- [ ] Bench PSU (LONGWEI LW-K3010D), 5–6 V servo supply, regulated 5.0 V
      ESP32-CAM supply, multimeter, calipers, 300 mm ruler, jumper wires, USB
      cables, drivers/hex keys, flush cutters, tape, marker, paint pen.
- [ ] Fasteners: official SO-101 BOM M3 screws, M2 × 6 self-tap ×4, pole/base
      screws (lengths **check-on-site**).

A missing item blocks the steps that use it. Do not substitute parts or longer
screws.

## Stop conditions (apply to every step)

Cut power at the supply first, then investigate, if any of these occur:

- Abnormal heat, smell, noise, or vibration; a hot servo case, cable, or
  connector.
- Bench PSU enters constant-current mode.
- A status packet shows any error bit; `PRESENT_LOAD` spikes or stays high on
  an unloaded joint.
- A joint is more than ~5° from its goal after settling.
- Wrong voltage or polarity, any 12 V source in the arm chain, or a child near
  tools, small parts, or powered hardware.

The arm can sag or drop when torque is cut: keep hands and fragile objects out
from under it and support it before deliberately cutting torque
([stop_behavior.md](stop_behavior.md)). Never hot-plug a servo, never force a
geared servo by hand, never ream a servo pocket.

## Timeline

| Step | What | Estimate | Start | End |
|---|---|---|---|---|
| R1 | Layout and parts check | 20 min | | |
| R2 | Flash controllers, ESP32-CAM bench check | 30 min | | |
| R3 | Supplies and adapter gate | 20 min | | |
| R4 | Sort and stage printed parts | 10 min | | |
| R5 | Pocket fit gate and servo IDs | 75 min | | |
| R6 | Arm frame assembly | 120 min | | |
| R7 | Camera mount and case | 60 min | | |
| R8 | Final wiring, power off | 30 min | | |
| R9 | First power-up and camera pose | 20 min | | |
| P1–P4 | Post-assembly checks | 180 min | | |

Total about 9.5 h. A natural split is day 1 = R1–R9, day 2 = P1–P4.

## Steps

### R1. Layout and parts check (20 min)

- **Items**: everything under "Before the day".
- **Do**: clear the bench, separate a small-parts tray out of child reach,
  count parts, keep all supplies off and unconnected.
- **Check**
  - [ ] All items present; printed parts free of cracks, warping, and support
        residue in pockets and holes.
- **Stop if**: a frame part is cracked or distorted (reprint first).

### R2. Flash controllers, ESP32-CAM bench check (30 min)

- **Items**: both Picos, open ESP32-CAM, 5.0 V supply, multimeter, USB cables,
  tape and marker.
- **Do**
  1. One Pico at a time: `firmware/pico` → label `PAN-TILT`;
     `firmware/bridge_pico` → label `BRIDGE`.
  2. Confirm the 5.0 V supply's voltage and polarity unloaded before connecting
     it ([wiring.md](wiring.md#pre-power-checklist)).
  3. Flash `firmware/esp32cam` while the board is open.
- **Check**
  - [ ] Picos labelled.
  - [ ] `/status` returns 200 (`VGA`); `/stream` shows a live image.
- **Stop if**: the supply is off-voltage or the board reboots repeatedly.

### R3. Supplies and adapter gate (20 min)

- **Items**: all three supplies, multimeter, Waveshare adapter.
- **Do**: with nothing on the outputs, measure each supply. Read the adapter
  silkscreen/manual and set the mode jumper to `UART` if it has one.
- **Check**
  - [ ] Bench PSU **7.40 V ± 0.05 V**, current limit **~1 A**, polarity OK.
  - [ ] Pan-tilt supply 5–6 V, ESP32-CAM supply 5.0 V, polarity OK.
  - [ ] Adapter UART side is **3.3 V logic**.
- **Stop if**: the adapter is 5 V UART or cannot be confirmed (do not connect it
  to the Pico).

### R4. Sort and stage printed parts `[child-ok]` (10 min)

- **Items**: cleaned large frame parts and a mat only. No screws, horns,
  servos, tools, or power.
- **Do**: count and sort the parts together in build order: `Base`,
  `Motor_holder_SO101_Base`, `WaveShare_Mounting_Plate`, `Rotation_Pitch`,
  `Under_arm`, `Upper_arm`, `Motor_holder_SO101_Wrist`, `Wrist_Roll_Pitch`,
  `Wrist_Roll_Follower`, `Moving_Jaw`.
- **Check**
  - [ ] 10 parts accounted for.
- **Stop if**: any small part, tool, or powered item is within reach.

### R5. Pocket fit gate and servo IDs (75 min)

- **Items**: 6 servos (horns off), adapter, Bridge Pico or direct USB, bench PSU,
  both motor holders, paint pen, tape and marker.
- **Do**
  1. Slide a servo by hand into `Motor_holder_SO101_Base` and
     `Motor_holder_SO101_Wrist`.
  2. Check the model marking on all 6 units: C001 only.
  3. Apply the [pre-power checklist](wiring.md#pre-power-checklist), then follow
     [servo_bringup.md](servo_bringup.md), **one servo connected at a time**,
     power off while swapping. IDs: `1 base, 2 shoulder, 3 elbow,
     4 wrist_pitch, 5 wrist_roll, 6 gripper`.
  4. Command center (2048), paint-mark shaft and one horn spline, label ID and
     joint.
- **Check**
  - [ ] Pocket fit passes on both holders.
  - [ ] Six C001 servos, IDs 1–6 PING-verified, old ID silent.
  - [ ] Recorded in [assembly.md](assembly.md#phase-a-assign-servo-ids-before-assembly-1).
- **Stop if**: a pocket binds or rocks (fix printing at 100% scale; do not
  assemble), a servo is C044/C046/C018, or a servo fails the single-servo check
  (set it aside, no ID).

### R6. Arm frame assembly, power off (120 min)

- **Items**: 10 frame parts, labelled servos, horns, bus cables, adapter, BOM M3
  screws, drivers.
- **Do**: follow [assembly.md Phase B](assembly.md#phase-b-frame-assembly):
  base stack (with adapter seated) → shoulder → `Under_arm` → elbow →
  `Upper_arm` → wrist pitch → wrist roll → gripper. Fit horns on the 2048 marks
  in the reference pose. Daisy-chain `1 → 6` with a service loop at each joint.
- **Check** (after each joint, and once at the end)
  - [ ] Screws snug, no cracked pockets, no horn play.
  - [ ] Slow hand swing: cables never taut, pinched, or rubbing.
- **Stop if**: a servo or screw needs force, or a pocket cracks.

### R7. Camera mount and case (60 min)

- **Items**: printed camera parts, 9 g servos, horns, screws, Pan-tilt Pico,
  PCA9685, 5–6 V supply, flashed ESP32-CAM with 5 V / GND leads.
- **Do**
  1. Wire Pico and PCA9685 per [wiring.md](wiring.md#pan-tilt-mount-pico--pca9685)
     with power off, and walk the pre-power checklist.
  2. Center both servos (`1500 us`) with horns off, cut servo power, then press
     horns on.
  3. Assemble base, tilt arm, holder, pole (~200 mm, **check-on-site**) per
     [assembly.md Phase C](assembly.md#phase-c-camera-mount-assembly-9).
  4. Sign check: command tilt `−10°`; the camera must pitch **down**.
  5. Cut power. Close the case (M2 × 6 ×4), leads out the right-side notch,
     seat it in the holder.
- **Check**
  - [ ] Lens clear, case flush; tilt sign correct (record any flip).
  - [ ] Hand swing over full travel with cables routed: no pull, pinch, or
        fouling ([lead-wire check](pan_tilt_mount.md#servo-lead-wire-clearance-check)).
- **Stop if**: a servo buzzes against a limit or the case/holder interferes.

### R8. Final wiring, all power off (30 min)

- **Items**: assembled arm and mount, both Picos, PCA9685, adapter, three
  supplies (off), USB cables.
- **Do**: wire per [wiring.md](wiring.md), then walk the whole
  [pre-power checklist](wiring.md#pre-power-checklist).
- **Check**
  - [ ] Positive rails separate; TX/RX crossed; signal GND connected.
  - [ ] Servo leads match PCA9685 column order; no 12 V source.
- **Stop if**: any checklist item cannot be ticked.

### R9. First power-up and camera pose (20 min)

- **Items**: wired system, multimeter, host PC.
- **Do**: connect supplies with the **arm bench PSU last** (7.40 V, ~1 A). Frame
  the whole sorting workspace and lock the pan/tilt pose.
- **Check**
  - [ ] Bridge Pico LED toggles every 1 s, Pan-tilt Pico enumerates, `/status`
        and `/stream` work.
  - [ ] No heat, smell, or current-limit trip at idle.
  - [ ] Pose recorded: `pan ____ deg, tilt ____ deg`, pole segments `____`.
- **Stop if**: any general stop condition occurs.

## Post-assembly check order

Run P1 → P4 in order. A failed gate blocks the later arm steps. Pass criteria
are pre-registered: do not loosen them; record values as measured. ESP32-CAM
A–D do not need the arm and may be run earlier.

### P1. Servo bus check (15 min)

- **Items**: wired arm, bench PSU (~1 A), host PC.
- **Do**: full-bus step of [servo_bringup.md](servo_bringup.md).
- **Check**
  - [ ] PING 1–6 all answer; `SYNC_READ` returns six sane positions, no checksum
        errors.
- **Stop if**: any ID is missing or errors appear.

### P2. 7.4 V rail gates (30 min)

- **Items**: multimeter, bench PSU, [power_check.md](power_check.md) record
  sheet.
- **Do**: first, torque off, hand-swing every joint to confirm nothing
  interferes. Run the gates; raise the limit to **8 A for the load test only**,
  then **set it back to ~1 A**.
- **Check**
  - [ ] No-load far end **7.35–7.45 V**.
  - [ ] 30 s shoulder + elbow + base load: far end **≥ 6.8 V** throughout.
  - [ ] No resets, lost PINGs, or voltage error bit.
  - [ ] Source drift **≤ 0.1 V**; nothing too hot to touch.
  - [ ] Current limit back to ~1 A.
- **Stop if**: any criterion fails or the PSU enters CC mode (record as failed).

### P3. Calibration and first motion (90 min)

- **Items**: calipers, ruler, markers (4 minimum, 6–9 preferred), host PC, hand
  near the PSU switch.
- **Do**: follow
  [calibration_first_motion.md](calibration_first_motion.md) in its own section
  order, bench PSU ~1 A.
- **Check**
  - [ ] Torque-off mechanical verification; link lengths measured.
  - [ ] Joint offsets within **±2°**.
  - [ ] Gripper `closed_steps` / `open_steps` recorded, never held stalled.
  - [ ] Plane calibration residual **≤ 2 mm** at every marker.
  - [ ] First motion per joint, then slow reference pose, then torque off.
- **Stop if**: any stop criterion of that document occurs.

### P4. ESP32-CAM acceptance A–F (45 min)

- **Items**: mounted camera at the recorded pose, marked color objects, access
  point control.
- **Do**: [esp32cam_acceptance.md](esp32cam_acceptance.md) A → F.
- **Check**
  - [ ] A. `/status` 200, `/capture` decodes with correct orientation and color.
  - [ ] B. ≥49/50 captures, no hangs, `uptime_ms` non-decreasing.
  - [ ] C. Recovers within 60 s after a ~30 s AP drop.
  - [ ] D. Lens-cover stale-frame test passes.
  - [ ] E. 10 runs: each object ≥9/10 and within 10 mm, no false positives.
  - [ ] F. Held-out check points (≥4) all within 5 mm.
- **Stop if**: the camera pose moved (redo pose record and calibration).

## Close out

- [ ] Torque off, supplies off.
- [ ] [assembly.md sign-off](assembly.md#sign-off) filled in; measurements
      pasted into the matching issues.
- [ ] Unfinished steps and failed values noted, with the next step to resume at.
