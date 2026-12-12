# SO-101 frame printing: checklist (for #3)

Status: in progress. Step 1 (download) and step 2 (fit check) were
done on 2026-11-18; step 3 and printing remain. Nothing is printed
until the owner approves printing (parts, time, and filament are
reported first).

## Step 1: obtain the official data

- Done 2026-11-18: downloaded from the official source,
  https://github.com/TheRobotStudio/SO-ARM100 (STL/SO101/Individual/),
  upstream main at commit a758567c3978 (2026-10-06). Files are kept
  outside the repo at ~/workspace/so101-stl/ on the Mac (15 STLs).
  The combined print plates under STL/SO101/Follower/ target other
  printers' beds and are not used; the individual parts below are
  the print set.
- The frame must be the follower configuration (this arm has no
  leader). Camera pan-tilt parts are custom and are NOT part of this
  checklist (see docs/pan_tilt_mount.md).
- Role column below: "leader only" and "not used" parts are not
  printed. Variant resolution (done 2026-11-23 against the official
  SO101 Assembly STEP, v4, same upstream repo): the assembly uses
  Motor_holder_SO101_Base and the WaveShare mounting plate;
  Base_motor_holder and the Seeedstudio plate do not appear in it
  at all. The assembly also contains small Wiring_holder clips for
  which upstream distributes no STL; they are not part of the
  print set.

## Step 2: per-part fit check (Adventurer 3, 150 x 150 x 150 mm)

For every STL: measure the bounding box (slicer or a script), choose
a print orientation, and fill in one row. A part passes if every
dimension is <= 150 mm in the chosen orientation; plan with a 140 mm
working limit so brims and skirts fit. If a part fails, record the
split plan (cut plane + joining method: screws / inserts) instead of
scaling the part - never scale frame parts, the servo pockets and
shaft spacing are dimensioned for the official size.

| # | File | BBox X x Y x Z [mm] | Role | Fits | Notes |
|---|---|---|---|---|---|
| 1 | Base_SO101.stl | 110.9 x 72.0 x 87.0 | follower | yes | |
| 2 | Base_motor_holder_SO101.stl | 47.6 x 31.4 x 80.2 | not used | - | absent from the official assembly |
| 3 | Handle_SO101.stl | 88.1 x 25.0 x 60.1 | leader only | - | do not print |
| 4 | Motor_holder_SO101_Base.stl | 28.0 x 38.1 x 55.1 | follower | yes | the base holder in the official assembly |
| 5 | Motor_holder_SO101_Wrist.stl | 28.0 x 36.9 x 56.4 | follower | yes | |
| 6 | Moving_Jaw_SO101.stl | 22.3 x 92.0 x 48.0 | follower | yes | gripper jaw |
| 7 | Rotation_Pitch_SO101.stl | 59.8 x 84.2 x 46.0 | follower | yes | |
| 8 | Seeedstudio_Mounting_Plate_SO101.stl | 51.0 x 42.0 x 7.6 | not used | - | absent from the official assembly |
| 9 | Trigger_SO101.stl | 42.0 x 61.0 x 32.0 | leader only | - | do not print |
| 10 | Under_arm_SO101.stl | 130.7 x 24.0 x 64.4 | follower | yes | |
| 11 | Upper_arm_SO101.stl | 142.1 x 24.5 x 67.3 | follower | volume only | see below |
| 12 | WaveShare_Mounting_Plate_SO101.stl | 51.0 x 42.0 x 7.6 | follower | yes | the plate in the official assembly; matches this build's adapter |
| 13 | Wrist_Roll_Follower_SO101.stl | 65.2 x 52.0 x 105.4 | follower | yes | |
| 14 | Wrist_Roll_Pitch_SO101.stl | 62.3 x 35.7 x 77.8 | follower | yes | |
| 15 | Wrist_Roll_SO101.stl | 65.2 x 52.0 x 42.8 | leader/generic | - | follower uses #13 |

Bounding boxes are as stored in the STL (measured by script,
2026-11-18), before any slicer orientation. Verdict summary: every
follower part fits the 150 mm build volume in its stored
orientation, so no part needs splitting and none may be scaled.
One caution: Upper_arm's longest dimension (142.1 mm) exceeds the
140 mm working limit, leaving no room for a brim along that axis -
print it diagonally on the bed (the 150 x 150 diagonal is ~212 mm)
or without a brim. Final orientation, time, and filament per part
are filled in at slicing time (step 3).

## Step 2.5: print order (print package)

Print in this order once step 3 is green and printing is approved.
Pocket-critical parts come first so a fit problem surfaces before
the long prints are committed:

1. Motor_holder_SO101_Base - the step-3 test print: check the servo
   pocket against a real STS3215 before anything else. See the
   [test-print figure, profile and estimate](so101_test_print.md).
2. Motor_holder_SO101_Wrist - the second pocket variant, same check.
3. Base_SO101 and WaveShare_Mounting_Plate_SO101 - the base stack;
   check the bus adapter seats on the plate.
4. Rotation_Pitch_SO101, Under_arm_SO101, Upper_arm_SO101 - the arm
   chain. Upper_arm prints diagonally with no brim (see step 2).
5. Wrist_Roll_Pitch_SO101, Wrist_Roll_Follower_SO101.
6. Moving_Jaw_SO101 - the gripper jaw, last: it is the smallest part
   and the quickest to reprint if its fit needs iteration.

Print pocket-critical parts one at a time; the rest may be batched
per bed where the slicer layout allows. Record actual time and
filament per part in the step-2 table as printing proceeds.

Record each part as it comes off the printer - the step-2.5 first
print (Motor_holder_SO101_Base) is the gate for the rest of the
set: if its servo pocket does not fit the real servo, stop and fix
the print settings before printing anything else.

| Part | Pocket / hole fit vs the real part | Fasteners (screw / insert) fit | Slicer profile used | Verdict (pass / reprint) |
|---|---|---|---|---|
| Motor_holder_SO101_Base (test print / gate) | | | | |
| Motor_holder_SO101_Wrist | | | | |
| Base | | | | |
| WaveShare_Mounting_Plate_SO101 | | | | |
| Rotation_Pitch | | | | |
| Under_arm | | | | |
| Upper_arm | | | | |
| Wrist_Roll_Pitch | | | | |
| Wrist_Roll_Follower | | | | |
| Moving_Jaw | | | | |

## Step 3: pre-print readiness

Payment for the STS3215 parts is postponed to 2027, so the physical
pocket-fit check is pending. Prefer to print once the servo is available
and the filament is confirmed. If the owner wants an early printer check,
confirm the filament and get approval for one holder to check the printer
and printed dimensions. The print-order gate still requires the real servo.

- [ ] Filament on hand covers the total estimate from step 2, plus
      one spare part's worth. Filament stock and type are unconfirmed.
      (The org-side estimate for a full
      SO-101 set was roughly 51 hours of printing; treat as an
      order-of-magnitude reference, not a quote.)
- [ ] Fasteners ready per the official BOM: M3 screws in the lengths
      the BOM lists, plus the brass heat-set inserts used elsewhere
      in this project (HW-0027). Record any missing length here
      before printing starts.
- [ ] Printer check: bed adhesion test / calibration cube within
      tolerance; servo pocket dimensions depend on it.
- [ ] One test print first: the part with a servo pocket, checked
      against a real STS3215 (body 40.7 x 20 mm class pocket fit)
      before printing the whole set.

## Acceptance (from #3, restated)

All frame parts printed and listed in the table, each verified
against the build volume. The filled-in table is pasted into #3.
