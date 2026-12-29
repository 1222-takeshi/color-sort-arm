# ESP32-CAM pan-tilt mount: CAD verification notes

Status: verification of the draft generator parts (2026-11-07). The three
parts already exist in `cad/make_parts.py` (the local draft generator and
the copy in this repository are identical). Nothing has been printed yet.

## Parts and printability (Adventurer 3, 150 x 150 x 150 mm)

Bounding boxes measured from the generated STL output of the current
generator code:

| Part | Bounding box [mm] | Fits build volume | Notes |
|---|---|---|---|
| 09_cam_pan_base | 60.0 x 60.0 x 6.0 | yes, large margin | round base plate, 9 g servo pocket, 4 screw holes |
| 10_cam_tilt_arm | 8.0 x 14.0 x 56.0 | yes | vertical arm, pan-axis hole at the bottom, tilt-axis hole at the top |
| 11_cam_holder | 46.0 x 6.0 x 36.0 | yes | back plate with a bottom lip and a lens window |

All three parts print without splitting. The split-and-screw construction
applies to the height pole (see gap 4), not to these parts.

## Assumed dimensions (to be confirmed on the physical parts)

| Item | Assumption used here | Source / confidence |
|---|---|---|
| ESP32-CAM board (in-stock unit HW-0055) | AI-Thinker type, 27.0 x 40.5 mm, portrait, lens near the top | common variant; **assumed, not measured** |
| 9 g servo (x2, in stock) | SG90 class: body 22.2 x 11.8 mm, height ~31 mm incl. flange, pocket 23.2 x 12.6 mm in the generator | generator parameters |
| PCA9685 board | not modelled in CAD; sits beside the mount | - |
| Reference case on hand (downloaded design) | 33.0 x 46.5 mm footprint, portrait | measured from the STL; consistent with the portrait board assumption |

## Fit-check points and known gaps

1. **Holder size does not match the portrait board (blocking for print).**
   The holder back plate is 46 mm wide x 36 mm tall, which fits a
   landscape board. Under the portrait assumption the board is 27 mm wide
   x 40.5 mm tall: taller than the holder, with ~19 mm of width slack.
   Action: measure the actual HW-0055 board (W x H, lens center offset,
   connector side), then resize the holder to portrait (roughly 34 x 47 mm
   class, like the reference case) and re-derive the lens window position
   from the measured lens offset. The current window (30 x 12 mm at
   z = 20..32 mm) is a landscape assumption and will move.
2. **No mount for the tilt servo (blocking for print).**
   Parts 09-11 contain a pocket only for the pan servo. The tilt "axis" is
   a plain hole in the tilt arm (r = 2.2 mm) plus a shallow mark on the
   holder: a passive pivot with nothing to drive it. The second 9 g servo
   has no home. Decision needed before printing: (a) pocket for the tilt
   servo at the top of the tilt arm, holder fixed to its horn, or
   (b) tilt servo on the holder back, arm as the fixed pivot side.
   Option (a) keeps the moving mass low and matches common pan-tilt kits.
3. **Pan servo pocket cuts through the base plate (check on the servo).**
   The pocket box is 7 mm deep in a 6 mm plate, so the pocket is open at
   the bottom. The servo is then held only by its flange ears resting on
   the plate. Verify with the actual servo that the ears fully cover the
   23.2 mm pocket length and add ear screw holes if they do not; otherwise
   reduce the pocket depth so a floor remains.
4. **Camera height is far below the design intent (decision needed).**
   Assembled height is roughly 62 mm + holder, putting the lens around
   90-100 mm above the desk. The original design note aims for ~200 mm
   with a ~45 degree down-tilt to overlook the whole workspace; at
   ~100 mm the OV2640 field of view covers only part of a 200 mm wide
   workspace. Options: print pole segments (split, screw-joined) to reach
   ~200 mm, or accept a smaller workspace. This does not block the
   control firmware, only the final mount geometry.
5. **Screw sizes are placeholders (check on the hardware).**
   Base holes are r = 1.7 mm (M3 clearance) at +/-24 mm; the design notes
   elsewhere assume brass heat-set inserts, whose pilot holes differ.
   The tilt arm's pan-axis hole (r = 2.6 mm) is sized for a horn center
   screw without a horn screw pattern. Confirm screw/insert sizes against
   the actual servos and the insert stock (HW-0027) before printing.
6. **No cable provision.** The ESP32-CAM needs a 5 V feed; no clip or
   channel is modelled. Add a cable clip to the pole/arm in the final
   revision so the cable cannot pull the camera off aim.

## What is ready despite the gaps

The control side (Pico + PCA9685 firmware, angle limits, sweep) does not
depend on gaps 1-5 and proceeds in parallel. Printing waits until gaps 1
and 2 are resolved and the board has been measured (user task, see the
assembly guide).

## Pan-tilt CAD v2: generation verified (2026-11-11)

The v2 generator (`cad/pan_tilt.py`, PR #15) was executed with
CadQuery 2.8.0 after this document was first written. All three parts
generate without errors and fit the Adventurer 3 working limit:

| Part | Bounding box [mm] | Volume check |
|---|---|---|
| 12_cam_holder_v2 | 35.0 x 6.0 x 46.5 | lens window and pivot hole remove 0.59 cm3 vs. the uncut holder |
| 13_cam_tilt_arm_v2 | 34.0 x 14.0 x 56.0 | servo pocket and holes remove ~4.3 cm3 vs. the solid block |
| 14_pole_segment_70 | 30.0 x 30.0 x 70.0 | cable channel and M3 holes remove ~8.0 cm3 vs. the solid block |

The holder dimensions follow the parameter block (board 27.0 x
40.5 mm assumed, plus walls and clearance), so the sizes above move
with the parameters once the real board is measured. Still open
before printing: the board measurement itself (gap 1), the tilt
servo pocket fit against a real 9 g servo (gap 2 follow-up), and the
pole count decision (gap 4). Nothing has been printed.

## Case measurement and holder v3 (2026-11-28)

The owner measured the stock ESP32-CAM (HW-0055) in its white case
with ruler photos (2026-11-28). The values below were read from the
photos twice (direct ruler reading and pixel measurement against the
ruler marks); the two reads agree within ~2 mm. A first estimate of
52 mm for the width could not be reproduced from the photos and was
not used.

| Item | Value | Notes |
|---|---|---|
| White case, width | 46 mm (+/-2) | photo reads 44.5-47.7 mm |
| White case, height | 49 mm (+/-2) | photo reads ~49 mm |
| Lens position | centered horizontally (+/-1); ~12 mm above the case bottom edge | from both photos |
| White case, depth | **not measured** | CASE_D stays a 12 mm placeholder |

Design decision: the holder grips the white case as-is (the board is
not removed from its tray). `cad/pan_tilt.py` now carries CASE_W /
CASE_H / CASE_D / CLEAR parameters, and the holder (v3) is a pocket
with 2 mm side clearance per side, which absorbs the +/-2 mm photo
tolerance. Generated 2026-11-28 with CadQuery 2.8.0:

| Part | Bounding box [mm] |
|---|---|
| 12_cam_holder_v3 | 56.0 x 16.0 x 55.0 (CASE_D = 12.0 placeholder; see the follow-up below) |
| 13_cam_tilt_arm_v2 | 34.0 x 14.0 x 56.0 (unchanged) |
| 14_pole_segment_70 | 30.0 x 30.0 x 70.0 (unchanged) |

Gap 1 is closed for the case approach. Still open before printing
the holder: measure the case depth (one number, ~1 minute) so CASE_D
can be fixed; a caliper confirmation of width/height at the same
time would let the clearance shrink back to 1 mm. A bare-board
measurement is not needed. Print order: holder alone first, test-fit
the case, then the rest.

Follow-up (2026-11-28): a formal case was designed at the owner's
request (docs/esp32cam_case.md, PR #29). The holder parameters now
follow that design instead of the temporary case: CASE_D = 12.6,
lens window offsets LENS_DX = -2.4, LENS_DY = -11.6 (lens at
20.6 mm from the case left edge, 12.9 mm above its bottom edge).
The temporary case's own depth was never measured and no longer
needs to be: the formal case supersedes it.

With CASE_D = 12.6 the holder is 0.6 mm deeper than in the table
above: `cad/pan_tilt.py` (CadQuery 2.8.0) prints
`12_cam_holder_v3: 56.0 x 16.6 x 55.0 mm`. The depth is the back
plate plus the case plus the front slack: WALL + CASE_D + 1.0 =
3.0 + 12.6 + 1.0 = 16.6 mm. Width, height and the other two parts
are unchanged. Nothing has been printed, so this depth has not been
checked on a printed part.

## Servo lead-wire clearance check

Background: raised by the owner on 2026-12-26 when fitting a real SG90
into a body-only gauge.

Check points for design and assembly review (dimensions and CAD are
unchanged):

- **Lead exit direction and position vs. neighbours**: confirm which
  side and height on the SG90 body the lead exits from, and check its
  position against adjacent walls, flange ears, base plate, pole top,
  tilt arm, or camera holder in the mounted orientation.
- **Clearance space, groove, or opening near the exit**: verify there
  is dedicated clearance (space, groove, slot, or opening) beside the
  exit so the servo seats flush without crushing or displacing the
  wire root.
- **Bend radius (no sharp folds)**: confirm the wire can leave the exit
  in a gentle curve with no sharp folds or kinks against pocket walls,
  lips, or mounting faces.
- **Assembly threading order**: verify whether the lead and 3-pin
  connector must be threaded through a pocket, base opening, or pole
  channel before seating the servo or fastening adjacent parts.
- **Full pan/tilt motion range**: sweep both pan and tilt across their
  full travel with leads routed and check for interference, pulling
  taut, or pinching against moving parts and edges.

## SG90 pocket cross-check against catalog values (#203)

`cad/pan_tilt.py` defines only the pocket (`SG_POCKET_L` = 23.2,
`SG_POCKET_W` = 12.6). The SG90-class body values (22.2 x 11.8 mm,
height ~31 mm incl. flange) are the ones recorded in the assumption
table above; the script does not define them.

| Item [mm] | Catalog-class body | Script pocket | Pocket minus body | Status |
|---|---|---|---|---|
| Length | 22.2 | 23.2 | 1.0 total (0.5 per side if centered) | needs-real-measurement |
| Width | 11.8 | 12.6 | 0.8 total (0.4 per side if centered) | needs-real-measurement |
| Height incl. flange | ~31 | not defined | not comparable | needs-real-measurement |

The "pocket minus body" column is design clearance on paper, not a
measured error.

- **Catalog values are not measurements.** A matching pocket does not
  show that a real servo fits.
- **No measured SG90 dimensions are recorded in this repo**, so there is
  nothing to compare them with yet. The measured notes above cover the
  camera case, and the lead-wire check records no numbers.
- When a measurement is recorded, any difference over 0.5 mm from the
  values above must be flagged as needs-real-measurement and measured
  again before it is used.
- **Do not change the CAD on catalog data alone.** This check changes
  no CAD.
- The electronic-parts-3d model files were not consulted for this check,
  and no value here is taken from them.

Parts dataset credit: Electronic Parts 3D Library by sin1's studio
(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). No data from
the library is modified or redistributed here.
