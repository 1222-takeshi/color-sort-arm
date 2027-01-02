# Assembly Sprint Guide

Concise workbench plan for printing, assembling, wiring, and verifying the
SO-101 follower arm and ESP32-CAM pan-tilt mount. Reuses the procedures and
safety gates in [so101_print_checklist.md](so101_print_checklist.md),
[so101_test_print.md](so101_test_print.md), [esp32cam_case.md](esp32cam_case.md),
[pan_tilt_mount.md](pan_tilt_mount.md), [assembly.md](assembly.md),
[wiring.md](wiring.md), [power_check.md](power_check.md),
[servo_bringup.md](servo_bringup.md),
[calibration_first_motion.md](calibration_first_motion.md), and
[esp32cam_acceptance.md](esp32cam_acceptance.md).

Use the [assembly day runbook](assembly_runbook.md) for the timed checklist
once the frame is printed and the servos are on hand. If using the guided
recorders, see the
[combined pre-check dry run](../tools/session_records/README.md#combined-pre-check-dry-run)
to check recording readiness before connecting hardware.

Unknown screw lengths, torque ratings, or unmeasured quantities are marked
**check-on-site** rather than assumed.

---

## 1. Inventory & Blockers

### Owned (verified in owner's parts ledger)

- **Filament**: PLA 500 g (natural), PETG 500 g (black)
- **Fasteners**: M2 / M3 screw sets
- **Camera**: ESP32-CAM board (measured ~36 × 39 mm PCB variant, HW-0055)
- **Pan-tilt electronics**: PCA9685 board, Raspberry Pi Pico, 2× 9 g servos (SG90 class)

### Missing / Blockers for Final Assembly (NOT in ledger)

Payment for the STS3215 parts is postponed to 2027, so the following are **not on hand**:

- **6× STS3215-C001 (7.4 V, 1:345 gearing) serial bus servos**
- **Waveshare bus servo adapter**

**What can proceed now vs. what is blocked:**

- **Can proceed now**: printer calibration, FlashPrint slicing, ESP32-CAM
  caliper check, Print Pack 1 (case + holder) and pan-tilt mount printing,
  pan-tilt + ESP32-CAM assembly and bench checks
  ([ESP32-CAM acceptance](esp32cam_acceptance.md) A–D),
  and exploratory SO-101 frame prints / dimensional checks (with owner print
  approval).
- **Blocked until servos & adapter arrive**: physical servo pocket fit gate on
  `Motor_holder_SO101_Base` (required before committing the full arm print set
  per [so101_print_checklist.md](so101_print_checklist.md)), Waveshare adapter
  plate fit & 3.3 V UART logic check, Phase A servo ID assignment, Phase B arm
  frame assembly, arm bus wiring, 7.4 V power gates, and arm calibration /
  first motion.

### Check-on-site (confirm at bench before starting)

- Exact M3 screw lengths/counts required by the official SO-101 BOM (do not
  substitute longer screws into servo pockets).
- M2 × 6 self-tap screws ×4 for the ESP32-CAM back cover; pan-tilt base/pole/horn
  screw lengths and brass heat-set inserts (HW-0027) fit.
- Whether 500 g natural PLA covers all 10 SO-101 parts plus spares (confirm
  total filament mass in FlashPrint preview) and the natural PLA spool's printed
  temperature range vs. the PLA+ starting profile.
- Dedicated second Raspberry Pi Pico for the arm UART bridge (ledger lists a
  Pico for pan-tilt; two Picos are used in the full system).
- Supplies & bench tools: LONGWEI LW-K3010D bench PSU (7.40 V), 5–6 V pan-tilt
  servo supply, regulated 5.0 V USB supply for ESP32-CAM, multimeter, calipers,
  300 mm ruler, jumper wires, USB cables, tape, marker, paint pen.

---

## 2. Print List & FlashPrint Settings

Printer: **FLASHFORGE Adventurer 3** (150 × 150 × 150 mm build volume, 140 mm
working limit, 0.4 mm nozzle). **Never scale frame parts** (keep 100% scale so
servo pockets and shaft spacing stay on spec).

### Print List

#### A. SO-101 Follower Frame (10 parts, `print=yes` in [so101_print_checklist.md](so101_print_checklist.md))

Print in the checklist's pocket-first order. Do **not** print leader-only or
unused STLs (`Handle_SO101`, `Trigger_SO101`, `Wrist_Roll_SO101`,
`Base_motor_holder_SO101`, `Seeedstudio_Mounting_Plate_SO101`).

| Order | Part (STL) | Stored BBox X × Y × Z [mm] | Fit / Notes |
|---|---|---|---|
| 1 | `Motor_holder_SO101_Base.stl` | 28.0 × 38.1 × 55.1 | **Test print / gate**; rotate −90° about STL X (broad face down); physical STS3215 pocket fit required before bulk printing |
| 2 | `Motor_holder_SO101_Wrist.stl` | 28.0 × 36.9 × 56.4 | Second pocket variant; check fit against physical STS3215 |
| 3 | `Base_SO101.stl` | 110.9 × 72.0 × 87.0 | Base stack |
| 3 | `WaveShare_Mounting_Plate_SO101.stl` | 51.0 × 42.0 × 7.6 | Base stack; confirm Waveshare adapter seats on plate |
| 4 | `Rotation_Pitch_SO101.stl` | 59.8 × 84.2 × 46.0 | Arm chain |
| 4 | `Under_arm_SO101.stl` | 130.7 × 24.0 × 64.4 | Arm chain |
| 4 | `Upper_arm_SO101.stl` | 142.1 × 24.5 × 67.3 | **Volume-only caution** (>140 mm limit): print diagonally on the 150 × 150 mm bed (~212 mm diagonal) or with no brim; never scale |
| 5 | `Wrist_Roll_Pitch_SO101.stl` | 62.3 × 35.7 × 77.8 | Wrist assembly |
| 5 | `Wrist_Roll_Follower_SO101.stl` | 65.2 × 52.0 × 105.4 | Wrist assembly |
| 6 | `Moving_Jaw_SO101.stl` | 22.3 × 92.0 × 48.0 | Gripper jaw (print last; quickest to iterate) |

*Planning reference: one `Motor_holder_SO101_Base` is ~16–20 g / 1.1–2.0 h
([so101_test_print.md](so101_test_print.md)); full SO-101 set order-of-magnitude
is ~51 h. Confirm exact per-part time and grams in FlashPrint preview.*

#### B. ESP32-CAM Case & Pan-Tilt Holder (Print Pack 1, [esp32cam_case.md](esp32cam_case.md) & [pan_tilt_mount.md](pan_tilt_mount.md))

| Order | Part (STL) | Print / Design BBox [mm] | Notes |
|---|---|---|---|
| 1 | `20_case_front` | 46.0 × 49.0 × 10.6 | Print front-face down (as exported); caliper board first |
| 1 | `12_cam_holder_v3` | 56.0 × 16.6 × 55.0 | Sized for formal case (`CASE_D = 12.6`); test-fit with `20_case_front` |
| 2 | `21_case_back` | 46.0 × 49.0 × 4.3 | Print outer-face down (as exported); closes with M2 × 6 ×4 |

*Follow-on mount parts (after Print Pack 1 fit passes, per
[esp32cam_case.md](esp32cam_case.md) step 4 &
[pan_tilt_mount.md](pan_tilt_mount.md)): `09_cam_pan_base` (60.0 × 60.0 × 6.0 mm),
`13_cam_tilt_arm_v2` (34.0 × 14.0 × 56.0 mm), and `14_pole_segment_70`
(30.0 × 30.0 × 70.0 mm; segment count check-on-site for ~200 mm target height).
Case front + back planning estimate: ~20 g PETG, ~1.4 h.*

### FlashPrint Settings per Part Group

| Setting | SO-101 Frame (PLA+ standard) | ESP32-CAM Case (PETG) | Pan-Tilt Holder & Mount |
|---|---|---|---|
| Source | [so101_test_print.md](so101_test_print.md) / [so101_print_checklist.md](so101_print_checklist.md) | [esp32cam_case.md](esp32cam_case.md) | [pan_tilt_user_tasks.md](pan_tilt_user_tasks.md) / [esp32cam_case.md](esp32cam_case.md) |
| Filament | 1.75 mm PLA+ *(owned: natural PLA — verify spool temp range on-site)* | 1.75 mm PETG *(owned: black PETG; recommended for ~50–60 °C streaming heat)* | PLA+ or PETG (check-on-site) |
| Nozzle / Bed | **210 °C / 55 °C** | **240 °C / 80 °C** *(PLA intermittent alt: 205 / 55 °C)* | Match chosen filament (210/55 °C PLA+ or 240/80 °C PETG) |
| Layer height | 0.20 mm | 0.20 mm | 0.20 mm |
| Shells | 3 perimeters (~1.2 mm) | 3 perimeters (~1.2 mm) | 3 perimeters (~1.2 mm) |
| Top / Bottom | 4 / 4 layers (0.8 mm) | 4 / 4 layers (0.8 mm) | 4 / 4 layers (0.8 mm) |
| Infill | 20% grid | 20% grid | 20% grid |
| Speed | 50 mm/s nominal, 40 mm/s outer wall (20 mm/s first layer) | 50 mm/s nominal, 40 mm/s outer wall | 50 mm/s nominal, 40 mm/s outer wall |
| Supports | Sparse linear support where needed (inside holder pocket under roof; keep out of small holes); confirm per part in preview | **None** (vents and notch are short bridges) | **None**, except under holder lip (check-on-site in preview) |
| Brim / Raft | 5 mm brim, raft off (`Upper_arm`: **diagonal / no brim**) | **None / None** | Confirm in preview (check-on-site) |

---

## 3. Safety Rules (Read Before Starting)

1. **No power before wiring check**: complete the [wiring.md](wiring.md)
   pre-power checklist before the first power-on of every configuration.
2. **7.40 V only on the arm bus — never 12 V**: the Waveshare bus adapter
   passes its input voltage straight through to the 7.4 V STS3215-C001 servos.
   Set and measure the bench PSU at 7.40 V unloaded before connecting any servo.
3. **Servo power never comes from a Pico**: arm servos are powered at the bus
   adapter; pan/tilt servos are powered at PCA9685 `V+` (5–6 V); ESP32-CAM runs
   on its own regulated 5.0 V supply (never from a servo rail).
4. **3-year-old helper boundaries**:
   - **`[child-ok]`** steps are strictly **unpowered, no tools, no small parts**
     (sorting clean large printed parts, handing large parts to the adult, or
     watching unpowered work).
   - **`[adult-only]`** applies to every step involving tools, screws/inserts,
     servo horns, small parts (choking hazards), 3D printer operation, wiring,
     flashing, or electrical power. Keep small-parts trays out of reach.

---

## 4. Assembly Steps

Follow this order (matching [assembly.md](assembly.md), [wiring.md](wiring.md),
and [power_check.md](power_check.md)). Steps marked **BLOCKED** wait for the
STS3215 servos and Waveshare bus adapter; all other steps can proceed now.

### Step 1 `[adult-only]` — Pre-print measurement & slicing approval
- **Required items**: ESP32-CAM board, calipers, Adventurer 3 printer,
  FlashPrint, official SO-101 STLs, generated case/holder STLs.
- **Actions**:
  1. Caliper the ESP32-CAM PCB (width, height, thickness). If any axis differs
     from 36 × 39 × 1.6 mm by >0.5 mm, update `cad/esp32cam_case.py` and
     regenerate STLs before printing.
  2. Confirm Adventurer 3 bed adhesion / calibration cube is within tolerance.
  3. Slice Print Pack 1 and `Motor_holder_SO101_Base.stl` at 100% scale with
     the Section 2 profiles; record preview time/filament and get owner print
     approval.
- **Check points**:
  - [ ] ESP32-CAM PCB dimensions verified (or STLs regenerated).
  - [ ] All sliced parts sit within 150 × 150 × 150 mm at 100% scale
        (`Upper_arm` oriented diagonally / no brim).
  - [ ] Filament on hand covers sliced mass + spare (check-on-site).

### Step 2 `[adult-only]` — Print Pack 1 (camera case & holder) + mount parts
- **Required items**: Adventurer 3, PETG 500 g black, Print Pack 1 STLs
  (`20_case_front`, `12_cam_holder_v3`, `21_case_back`), follow-on mount STLs
  (`09_cam_pan_base`, `13_cam_tilt_arm_v2`, `14_pole_segment_70`), flush
  cutters / deburring tool, ESP32-CAM board, 2× 9 g servos.
- **Actions**:
  1. Print `20_case_front` and `12_cam_holder_v3` first; cool and remove any
     lip support.
  2. Test-fit the ESP32-CAM board into `20_case_front` and the shell into
     `12_cam_holder_v3`.
  3. Print `21_case_back`, then the remaining mount parts (`09_cam_pan_base`,
     `13_cam_tilt_arm_v2`, and `14_pole_segment_70` segments as needed for
     ~200 mm camera height — check-on-site).
  4. Dry-fit the 9 g servos in the pan base and tilt arm pockets; confirm
     flange ears sit flat and verify servo lead-wire clearance (check-on-site
     per [pan_tilt_mount.md](pan_tilt_mount.md#servo-lead-wire-clearance-check)).
- **Check points**:
  - [ ] Board seats cleanly on the four front corner ledges; lens barrel
        protrudes through the 12 mm aperture and holder window; LED window
        roughly aligns; right-side cable notch is clear.
  - [ ] Case seats flush in `12_cam_holder_v3` without forcing.
  - [ ] 9 g servos fit their pockets and flange ears rest cleanly.

### Step 3 `[adult-only]` — Print SO-101 follower frame parts
- **Required items**: Adventurer 3, PLA 500 g natural (confirm spool temp
  range), 10 follower STLs from Section 2A, flush cutters / deburring tool.
- **Actions**:
  1. Print `Motor_holder_SO101_Base.stl` first (broad flat face down, 5 mm
     brim, sparse pocket support). Clean off brim and pocket support.
  2. **Print-order gate**: physical servo pocket fit requires a real
     STS3215-C001 (**BLOCKED** until servos arrive). Early prints can verify
     printer quality and printed dimensions only; do not commit the full set
     without owner approval if the servo is still missing.
  3. Once gated/approved, print remaining parts in Section 2A order 2 → 6
     (`Upper_arm_SO101.stl` diagonal / no brim). Remove all brims, supports,
     and sharp plastic edges before Step 4.
- **Check points**:
  - [ ] No warping, lifting, roof sag, or distorted holes; no support residue
        in servo pockets or screw holes.
  - [ ] Actual print time and filament recorded in
        [so101_print_checklist.md](so101_print_checklist.md).

### Step 4 `[child-ok]` — Sort and count cleaned printed frame parts
- **Required items**: Cleaned, cooled, deburred large SO-101 printed parts
  only (no screws, no electronics, no tools, no power), sorting tray/mat.
- **Actions**:
  1. Together with the 3-year-old, count and sort the 10 printed follower parts
     onto the mat against the Section 2A list.
  2. Visually compare parts and set aside any piece with obvious cracks or
     remaining plastic strings for the adult to clean.
- **Check points**:
  - [ ] All 10 follower parts accounted for (or printed subset verified).
  - [ ] Workspace has zero small fasteners, tools, or powered hardware within
        child reach.

### Step 5 `[adult-only]` — Flash controllers & bench-verify ESP32-CAM
- **Required items**: Pan-tilt Pico, Bridge Pico (check-on-site if second Pico
  needed), ESP32-CAM board (open, before closing case), USB cables, host PC,
  tape + marker.
- **Actions**:
  1. Connect **one Pico at a time**. Flash `firmware/pico` onto the pan-tilt
     Pico and label it `PAN-TILT`. Flash `firmware/bridge_pico` onto the arm
     bridge Pico and label it `BRIDGE`.
  2. With the ESP32-CAM still open (boot/reset accessible), flash
     `firmware/esp32cam` and verify Wi-Fi + `/stream` and `/status` on the
     bench using a regulated 5.0 V supply.
- **Check points**:
  - [ ] Both Picos flashed and physically labelled `BRIDGE` / `PAN-TILT`.
  - [ ] ESP32-CAM boots cleanly on Wi-Fi, `/status` returns 200 (`VGA`), and
        `/stream` shows a live image.

### Step 6 `[adult-only]` — Standalone power check & adapter 3.3 V gate *(Arm items BLOCKED until adapter arrives)*
- **Required items**: Bench PSU (LONGWEI LW-K3010D), 5–6 V pan-tilt servo
  supply, regulated 5.0 V ESP32-CAM supply, multimeter, Waveshare bus adapter
  (when arrived).
- **Actions**:
  1. With **nothing connected** to the outputs, measure each supply standalone:
     - Bench PSU: **7.40 V ± 0.05 V**, polarity verified, current limit **~1 A**.
     - Pan-tilt servo supply: **5–6 V**, polarity verified.
     - ESP32-CAM supply: **regulated 5.0 V**, polarity verified.
  2. *(Blocked until adapter arrives)* Inspect the Waveshare adapter silkscreen
     / manual: confirm the UART side is **3.3 V logic** (do not wire 5 V UART
     to Pico GP1) and set any USB/UART mode jumper to `UART`.
- **Check points**:
  - [ ] All three supplies measured unloaded at target voltage and polarity.
  - [ ] No 12 V source connected anywhere in the arm chain.
  - [ ] Adapter UART side confirmed 3.3 V logic and set to UART mode.

### Step 7 `[adult-only]` — Phase A: STS3215 pocket fit gate & ID assignment *(BLOCKED until servos & adapter arrive)*
- **Required items**: 6× STS3215-C001 servos (horns OFF), Waveshare bus
  adapter, Bridge Pico (or direct USB to adapter), bench PSU at 7.40 V / ~1 A,
  `Motor_holder_SO101_Base` & `Motor_holder_SO101_Wrist`, paint pen, tape +
  marker.
- **Actions**:
  1. **Pocket fit gate**: slide a real STS3215 by hand into
     `Motor_holder_SO101_Base` and `Motor_holder_SO101_Wrist`. Stop and fix
     print settings at 100% scale if it binds or rocks; never ream pockets
     oversize.
  2. Check model markings on **all 6 servos**: every unit must be
     **STS3215-C001 (7.4 V, 1:345)**. Reject and set aside any C044 / C046 /
     C018 unit.
  3. Connect **one servo at a time** per [servo_bringup.md](servo_bringup.md)
     and [assembly.md](assembly.md) Phase A:
     - PING default ID 1; verify hand-turn readback and +1024 tick move.
     - Assign ID (`LOCK=0` → write ID → `LOCK=1` → PING new ID):
       `1=base, 2=shoulder, 3=elbow, 4=wrist_pitch, 5=wrist_roll, 6=gripper`.
     - Command center (`2048`) and paint-mark the output shaft and one horn
       spline.
     - Label the servo body with ID + joint name.
- **Check points**:
  - [ ] All 6 servos verified as C001 (7.4 V, 1:345).
  - [ ] Pocket fit passed on both motor holders.
  - [ ] IDs 1–6 assigned, PING-verified, center-marked, labelled, and recorded
        in [assembly.md](assembly.md) Phase A table.

### Step 8 `[child-ok]` — Stage printed frame links in assembly order
- **Required items**: Verified large SO-101 printed parts (unpowered, no
  screws, no horns, no tools).
- **Actions**:
  1. Keep all screws, horns, and tools in a separate adult-only tray out of
     reach.
  2. Have the 3-year-old hand each large printed part to the adult in build
     order as requested: base stack (`Base`, `Motor_holder_SO101_Base`,
     `WaveShare_Mounting_Plate`) → `Rotation_Pitch` → `Under_arm` →
     `Upper_arm` → `Motor_holder_SO101_Wrist` → `Wrist_Roll_Pitch` →
     `Wrist_Roll_Follower` → `Moving_Jaw`.
- **Check points**:
  - [ ] Parts handed in order; no small hardware or powered cables in the
        child's area.

### Step 9 `[adult-only]` — Phase B: SO-101 frame assembly & bus cable routing *(BLOCKED until servos & adapter arrive)*
- **Required items**: 10 printed follower parts, ID-labelled STS3215 servos
  1–6, Waveshare bus adapter, servo horns & bus cables, official SO-101 BOM M3
  screws (lengths check-on-site), drivers/hex keys.
- **Actions**:
  1. Power OFF throughout. Assemble in [assembly.md](assembly.md) Phase B
     order: base stack (`Base` + `Motor_holder_SO101_Base` +
     `WaveShare_Mounting_Plate` with adapter seated) → shoulder
     (`Rotation_Pitch`) → `Under_arm` → elbow → `Upper_arm` → wrist pitch
     (`Motor_holder_SO101_Wrist` + `Wrist_Roll_Pitch`) → wrist roll
     (`Wrist_Roll_Follower`) → gripper (`Moving_Jaw`).
  2. At each joint: seat servo without forcing; press horn onto the Phase A
     2048 paint marks aligned to the reference pose (links straight forward,
     wrist roll straight with forearm, gripper half open); fasten with official
     BOM M3 lengths (never substitute longer screws into servo pockets).
  3. Daisy-chain bus cables (`ID 1 → 2 → 3 → 4 → 5 → 6`) along the links with
     a service loop at each joint.
- **Check points**:
  - [ ] All screws snug; no cracked pockets; zero play between horn and link.
  - [ ] Slow hand-swing through every joint's full travel (never force a geared
        servo) confirms cables never pull taut, pinch, or rub sharp edges.

### Step 10 `[adult-only]` — Phase C: Pan-tilt camera mount & ESP32-CAM case *(Can proceed now)*
- **Required items**: Printed case front/back, `12_cam_holder_v3`,
  `09_cam_pan_base`, `13_cam_tilt_arm_v2`, `14_pole_segment_70` segments,
  2× 9 g servos + horns/screws (check-on-site), M2 × 6 self-tap screws ×4,
  pole/base fasteners (check-on-site), flashed ESP32-CAM with bare 5 V / GND
  leads, Pan-tilt Pico + PCA9685 + 5–6 V supply.
- **Actions**:
  1. Wire Pan-tilt Pico + PCA9685 per [wiring.md](wiring.md) (GP4 SDA, GP5 SCL,
     3V3 → VCC, shared GND; 5–6 V supply to PCA9685 `V+`; ch 0 = pan, ch 1 =
     tilt; check header silkscreen).
  2. Drive both 9 g servos to center (`1500 us`) with horns OFF, then cut servo
     power before pressing horns on.
  3. Assemble base, tilt arm, and holder so pan `0°` faces workspace center and
     tilt `0°` is level. Run sign check: command tilt `−10°` and confirm the
     camera pitches **DOWN** (if up, flip tilt servo mounting or firmware sign
     and record which).
  4. Assemble pole segments to the planned ~200 mm height (check-on-site) and
     fasten the pole base.
  5. Seat ESP32-CAM corners on `20_case_front` ledges, route 5 V / GND leads
     out the right-side notch (right when looking at lens), and fasten
     `21_case_back` with M2 × 6 ×4 (confirm corner pads hold board without
     flexing).
  6. Seat the closed case into `12_cam_holder_v3` and route the power cable with
     a service loop.
- **Check points**:
  - [ ] Lens barrel protrudes cleanly through holder window; case sits flush.
  - [ ] Tilt `−10°` pitches camera DOWN.
  - [ ] Servo lead-wire clearance checks pass
        ([pan_tilt_mount.md](pan_tilt_mount.md#servo-lead-wire-clearance-check)),
        and hand-swing across full pan/tilt travel with servo leads and power
        cable routed shows no pulling, pinching, or fouling against pole/arm.

### Step 11 `[adult-only]` — Phase D: Final wiring & pre-power checklist (POWER OFF) *(Arm bus BLOCKED until servos & adapter arrive)*
- **Required items**: Assembled arm + mount, Bridge Pico (`BRIDGE`), Pan-tilt
  Pico (`PAN-TILT`), PCA9685, Waveshare adapter, bench PSU (OFF), 5–6 V supply
  (OFF), 5.0 V ESP32-CAM supply (OFF), USB cables to host PC.
- **Actions**:
  1. Complete all wiring with **all power supplies OFF** per
     [wiring.md](wiring.md):
     - Arm bus: Bench PSU +/− → adapter power in; Bridge Pico `GP0` (TX) →
       adapter `RX`, `GP1` (RX) → adapter `TX`, `GND` → `GND`; bus daisy-chain
       ID 1 → 6.
     - Pan-tilt: Pan-tilt Pico `GP4` → `SDA`, `GP5` → `SCL`, `3V3` → `VCC`,
       `GND` → `GND`; 5–6 V supply → PCA9685 `V+` / `GND`; ch 0 pan, ch 1 tilt.
     - ESP32-CAM: own regulated 5.0 V on `5V` / `GND` pins.
  2. Walk every item in the [wiring.md](wiring.md#pre-power-checklist)
     pre-power checklist before connecting any supply.
- **Check points**:
  - [ ] Positive rails are strictly separate (only GND shared where specified).
  - [ ] UART TX/RX crossover and signal GND confirmed; adapter UART is 3.3 V.
  - [ ] Servo leads match PCA9685 silkscreen column order (`GND`/`V+`/`SIG`).
  - [ ] Zero 12 V sources connected; no hot-plugging servos onto a live rail.

### Step 12 `[adult-only]` — First power-up, voltage gates & camera pose lock *(Arm rail BLOCKED until servos & adapter arrive)*
- **Required items**: Wired system (Step 11 passed), multimeter, host PC.
- **Actions**:
  1. Connect supplies in order, **arm bench PSU last** (7.40 V unloaded,
     current limit ~1 A initially).
  2. Confirm logic boards boot (Bridge Pico normal 1 s LED toggle; Pan-tilt
     Pico enumerates on USB; ESP32-CAM serves `/status` and `/stream`).
  3. Set the fixed camera pan/tilt pose so the full sorting workspace is in
     frame; record the exact pan/tilt angles and pole segment count (calibration
     depends on this fixed pose).
  4. Proceed directly into Section 5 post-assembly checks before any arm
     motion.
- **Check points**:
  - [ ] No abnormal heat, smell, or bench PSU constant-current trip at idle.
  - [ ] Fixed camera pose recorded: `pan ____ deg, tilt ____ deg`, pole
        segments `____`.

---

## 5. Post-Assembly Checks (Run Order)

Execute in the order below. Do not loosen pre-registered pass criteria; record
all measurements in each linked document's table.

> **Note on ordering**: Unloaded 7.40 V / ~1 A PSU setup from
> [power_check.md](power_check.md) is a prerequisite before powering any servo
> in [servo_bringup.md](servo_bringup.md). Sections A–D of
> [esp32cam_acceptance.md](esp32cam_acceptance.md) can already be run on the
> pan-tilt mount before the arm servos arrive.

### 1. Servo Bring-up — [servo_bringup.md](servo_bringup.md) *(Blocked until servos & adapter arrive)*
- [ ] Single-servo check (7.40 V, ~1 A, horns off): PING ID 1, smooth hand-turn
      `PRESENT_POSITION` readback, +1024 tick move & readback, rotation
      direction noted.
- [ ] IDs 1–6 assigned (`LOCK=0` → ID → `LOCK=1`), new ID PING passes, old ID
      silent, all bodies labelled.
- [ ] Full-bus check: all 6 connected, PING 1–6 all answer, `SYNC_READ`
      position returns 6 sane responses with zero checksum errors.

### 2. 7.4 V Power Rail Gates — [power_check.md](power_check.md) *(Blocked until servos & adapter arrive)*
- [ ] Unloaded source at point A: 7.40 V ± 0.05 V (PSU current limit **8 A**
      for load test; entering CC mode = FAIL).
- [ ] Criterion 1: No-load far-end rail (point B) is **7.35–7.45 V**.
- [ ] Criterion 2: 30 s simultaneous shoulder + elbow + base load test (all 6
      connected, torque ON) — point B stays **≥ 6.8 V** at all times.
- [ ] Criterion 3: No brown-outs, no lost PINGs (1–6 before/after), no voltage
      error bit (bit 1) in post-test status.
- [ ] Criterion 4: Point A drift **≤ 0.1 V**; no connector/cable too hot to
      touch.

### 3. Calibration & First Motion — [calibration_first_motion.md](calibration_first_motion.md) *(Blocked until servos & adapter arrive)*
- [ ] Torque-off mechanical verification (screws snug, horns on 2048 marks,
      cables slack through full travel, no interference at extremes).
- [ ] Axis-to-axis link lengths measured (`link1`, `link2`, `link3`,
      `shoulder_z`, `shoulder_offset`) to update `software/core/ik.h`.
- [ ] Joint offset calibration at reference pose; re-check within **±2°** on
      all 6 joints (sign flips recorded).
- [ ] Gripper `closed_steps` and `open_steps` found in ~20-step increments
      without holding stalled; 0.0 / 0.5 / 1.0 open fractions track cleanly.
- [ ] Camera plane calibration (`PlaneCalibration`, ≥4 markers, 6–9 preferred):
      reprojection residual **≤ 2 mm** at every marker.
- [ ] First-motion check (bench PSU limit **~1 A**, hand near power switch):
      PING 1–6, stable position reads, torque ON hold without sag/buzz, +10°
      and return per joint (`wrist_roll` → `gripper` → `wrist_pitch` → `elbow`
      → `shoulder` → `base`, within ~5° of goal), slow combined move to
      reference pose, then torque OFF.

### 4. ESP32-CAM Real-Camera Acceptance (A–F) — [esp32cam_acceptance.md](esp32cam_acceptance.md)
- [ ] **A. Pin-map & bring-up**: `GET /status` 200 (`VGA`); `GET /capture`
      decodes cleanly, asymmetric marker in expected corner, no gross color
      corruption.
- [ ] **B. Capture reliability**: ≥49/50 consecutive `GET /capture` (~1 req/s,
      ≤5 s each), zero hangs, `uptime_ms` non-decreasing.
- [ ] **C. Wi-Fi reconnect**: `/capture` recovers within **60 s** after ~30 s
      AP drop without power cycle; IP and `uptime_ms` recorded.
- [ ] **D. Stale-frame check**: live reference → cover lens 10 s (dark frame) →
      uncover (live scene restored); three mean brightness values logged.
- [ ] **E. Real-object detection**: 10 runs on marked color objects — every
      object ≥9/10 right label & within **10 mm** Euclidean, 0 false positives,
      0 detections on empty workspace (tune & re-grade from scratch if needed).
- [ ] **F. Planar calibration**: 4-point `PlaneCalibration` at final mounted
      pose & height graded on ≥4 held-out check points across workspace — every
      check point within **5 mm** Euclidean.
