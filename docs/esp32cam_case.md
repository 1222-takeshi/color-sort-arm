# ESP32-CAM formal case: design (for #9)

Status: design ready for the owner's print approval. Nothing is
printed until the owner approves (printing is an approval step).
Dimensioned drawing: docs/esp32cam_case_drawing.html.
Generator: cad/esp32cam_case.py (CadQuery, parametric).

## Why a new case

The white case in the 2026-11-28 photos is a temporary one the owner
made. This is the formal replacement, designed around the measured
board and the existing pan-tilt holder.

## Measured basis (owner photos, 2026-11-28)

| Item | Value | Notes |
|---|---|---|
| Board (PCB) | 36 x 39 mm (+/-1.5) | **not** the 27 x 40.5 AI-Thinker nominal; the case fits the board in hand |
| Lens center | 15.6 mm from board left edge; 7.9 mm above board bottom edge | pixel-measured against the ruler |
| Temporary case outer | 46 x 49 mm (+/-2) | the holder v3 pocket was sized to this |

If a true AI-Thinker board (27 x 40.5) is ever fitted instead, this
case will not fit it; that is accepted for this design. At print
time, one caliper measurement of the actual board (1 minute) removes
the remaining photo tolerance before the first test print.

## Design

Two parts, outer 46 x 49 mm (drops into the holder v3 pocket),
total depth 12.6 mm:

- **Front shell** (10.6 mm deep): board pocket with 0.8 mm clearance
  per side (absorbs the photo-measurement tolerance); four corner
  ledges (3 x 3 mm) hold the board's front face - corner areas are
  component-free on typical boards, confirmed at the test fit; lens
  aperture dia 12 mm (the ~9.5 mm barrel protrudes through it; the
  aperture plane sits 4.0-6.5 mm in front of the board's front
  face); LED window dia 3.5 mm at the onboard LED (position
  approximate); cable notch 4 mm high through the right wall, open
  at the back rim so a wired board drops in without threading
  connectors through a hole - the closed back cover retains the
  cable; 3 vent slots through the top wall (exhaust) and 3 through
  the bottom wall (intake); M2 pilot holes (dia 1.7) in the four
  corners.
- **Back cover** (2 mm plate): 4 vent slots; four corner clamping
  pads opposite the front ledges, tips 0.2 mm behind the board's
  back face, so the closed cover keeps the board in place without
  ever pressing on mid-board back-side components (the microSD cage
  sits mid-board); 4 corner screw holes (M2); optional direct-mount
  bosses behind the ENABLE_BOSSES flag (default off): dia 10 x 5 mm
  with a dia 4.2 blind hole for an M3 heat-set insert. With bosses
  enabled the case no longer seats in the holder at the designed
  depth - enable them only for a holder-less mount.
- Screws: M2 x 6 self-tap x4 (2 mm cover + 4 mm pilot engagement).
- Depth stack (front to back): front wall 2.5 / front clear 4.0
  (camera FPC socket) / board 1.6 / back clear 2.5 (microSD side) /
  back plate 2.0.
- microSD access: remove the back cover (4 screws) - decided
  closed. A tool-less side slot is out of scope: the board's back
  side has never been photographed, so it is not designed in;
  it would only be revisited on an explicit request (input: a
  back-side photo of the board).
- Cooling: bottom intake -> top exhaust chimney path plus the back
  vents. Material choice interacts with the heat - see Materials.

## Generation verified (CadQuery 2.8.0, point probes)

| Part | Design bbox [mm] | Print bbox [mm] |
|---|---|---|
| 20_case_front | 46.0 x 10.6 x 49.0 | 46.0 x 49.0 x 10.6 (front face down) |
| 21_case_back | 46.0 x 4.3 x 49.0 (incl. pads) | 46.0 x 49.0 x 4.3 (outer face down) |

Probes confirm: lens aperture, LED window, pocket, corner ledges,
top and bottom vents cut through, cable notch open through the
wall and at the back rim, screw pilots, back vents, clamping pads
present with the 0.2 mm tip gap, and no bosses in the default
configuration. An earlier draft had blind top vents and a 0.5 mm
membrane closing the cable slot; an independent design review
caught both, the fixes above are probe-verified, and the probe set
now covers those points explicitly.

## Print package (ready for approval)

Print order and checks, once printing is approved:

1. Caliper the real board (width, height, thickness) - 1 minute.
   If it differs from 36 x 39 x 1.6 by more than 0.5 mm, adjust
   PCB_W / PCB_H / PCB_T in cad/esp32cam_case.py and regenerate
   before printing anything.
2. Print from the STL exports (the STEP files keep the unrotated
   design frame for CAD use). Print 20_case_front and the holder
   v3 (cad/pan_tilt.py) first;
   test-fit the board in the shell and the case in the holder;
   confirm the lens barrel protrudes through the aperture and the
   LED window roughly aligns.
3. Print 21_case_back (STL); close the case with M2 x 6 screws x4;
   confirm the pads hold the board without flexing it.
4. Print the tilt arm v2 and pole segments; assemble the mount per
   docs/pan_tilt_user_tasks.md.

Material: PETG recommended for the as-used (continuous) case -
see Materials below for the reasoning; PLA acceptable under the
conditions stated there.

FlashPrint settings (Adventurer 3, 0.4 mm nozzle) - the estimates
below assume exactly these:

| Setting | Front shell / back cover |
|---|---|
| Material | PETG (PLA alternative: nozzle 205 C, bed 55 C) |
| Nozzle / bed | 240 C / 80 C |
| Layer height | 0.2 mm |
| Shells (perimeters) | 3 (about 1.2 mm wall) |
| Top / bottom solid layers | 4 / 4 (0.8 mm) |
| Infill | 20 %, grid (the parts are mostly wall; infill is minor) |
| Orientation | as exported in the STL (front shell front-face down, back cover outer-face down) |
| Supports | none (vents and the notch are short bridges by design) |
| Brim / raft | none / none (large flat contact faces) |
| Print speed | 50 mm/s nominal (40 mm/s outer wall) |

Estimates on these settings (solid volumes 10.6 + 4.8 = 15.4 cm3;
effective extrusion 3.0 mm3/s including travel, the standing
assumption for these print packages): filament about 20 g PETG
(1.27 g/cm3), about 6.4 m; time about 1.4 h for both parts;
material + electricity about 65 yen. Slicer numbers will differ;
these are planning figures.
Model volumes (solid, before slicing): front shell 10.6 cm3,
back cover 4.8 cm3.

## Materials: why PETG is recommended (and when PLA is fine)

The ESP32-CAM runs warm under load: with the camera streaming over
Wi-Fi, the board and the air inside a closed case heat up, and the
case wall near the board can approach 50-60 degC in continuous use.

- PLA's glass transition is about 60 degC. Near it, PLA softens
  and creeps under sustained load - here that load is real: the
  back-cover screws, the corner ledges and the clamping pads all
  hold the board by pressure. A PLA case in continuous streaming
  service can slowly warp, loosening the board and shifting the
  camera pose the calibration depends on.
- PETG's glass transition is about 80 degC, which keeps a working
  margin at the same temperatures, and it is less brittle than PLA
  around the M2 screw pilots.
- PLA is acceptable if the camera is used intermittently (bench
  checks, short captures) and the case is allowed to cool between
  sessions; check the fit again after any long hot run.

This is a risk-margin recommendation, not a hard requirement: the
owner's call at print time, with the caliper check unchanged.

## Decisions (2026-12-04 - design frozen)

Decided by the PM under the standing policy that routine design
choices do not wait for the owner, and approved by the owner the
same day (screws / right side / no bosses, as below). Only the
print itself still needs the owner's go-ahead.

1. Back cover fixing: **screws** (the current design, M2 x 6 x4).
   A snap fit is tolerance-sensitive across printers and wears
   with repeated microSD access; screws are reversible and
   already designed.
2. Cable exit: **right side** (the current design), matching the
   holder and pole layout in docs/assembly.md.
3. Direct-mount bosses: **not adopted** (ENABLE_BOSSES stays off).
   The holder is the mount; bosses would also break the designed
   seating depth in the holder pocket.
4. Board thickness (1.6 mm) and the corner-ledge assumption are
   verified at the first test fit (print package step 2) - this
   one is a measurement, not a decision.
