# Handover: Claude 3D Builds preview versions of the printable parts

## Ground rules

- **Print data source of truth stays the existing CAD / STL.** Builds
  versions are for preview and review only. Do not slice or print
  them, and do not feed their dimensions back into the CAD.
- Use only the dimensions in the sources listed here. Where a value
  is missing, leave it visibly unresolved in the preview (label it as
  a placeholder) and do not guess. Gaps are listed as **GAP**.
- Units are mm. Never scale the SO-101 frame parts.
- If sources disagree, the generator or official STL wins over prose.

## SG90 dimensions and credit

The repo's SG90-class values come from this project's generator
parameters and notes (`docs/pan_tilt_mount.md`), not from an external
library: body 22.2 x 11.8, height ~31 incl. flange; pocket in the
generator 23.2 x 12.6.

If a Builds version references SG90 dimensions from
electronic-parts-3d (CC BY 4.0), show this credit with the preview:

> Electronic Parts 3D Library by sin1's studio (CC BY 4.0,
> https://creativecommons.org/licenses/by/4.0/)

State any changes made to the library's data. **GAP:** no
electronic-parts-3d URL, version or dimension value is recorded in
this repo.

## 1. SO-101 follower frame (10 parts)

**Source of truth:** the official individual STLs,
https://github.com/TheRobotStudio/SO-ARM100 under
`STL/SO101/Individual/`, commit `a758567c3978`. A local copy is at
`~/workspace/so101-stl/` on the Mac (outside the repo, not committed).
Do not use the combined plates under `STL/SO101/Follower/`.

Bounding boxes are as stored in the STL (from
`docs/so101_print_checklist.md`, which is also the source for the set).

| File | BBox X x Y x Z | Note |
|---|---|---|
| `Base_SO101.stl` | 110.9 x 72.0 x 87.0 | |
| `Motor_holder_SO101_Base.stl` | 28.0 x 38.1 x 55.1 | first test print |
| `Motor_holder_SO101_Wrist.stl` | 28.0 x 36.9 x 56.4 | |
| `Moving_Jaw_SO101.stl` | 22.3 x 92.0 x 48.0 | gripper jaw |
| `Rotation_Pitch_SO101.stl` | 59.8 x 84.2 x 46.0 | |
| `Under_arm_SO101.stl` | 130.7 x 24.0 x 64.4 | |
| `Upper_arm_SO101.stl` | 142.1 x 24.5 x 67.3 | over the 140 working limit; print diagonally or without brim |
| `WaveShare_Mounting_Plate_SO101.stl` | 51.0 x 42.0 x 7.6 | |
| `Wrist_Roll_Follower_SO101.stl` | 65.2 x 52.0 x 105.4 | |
| `Wrist_Roll_Pitch_SO101.stl` | 62.3 x 35.7 x 77.8 | |

Excluded: `Base_motor_holder`, `Seeedstudio_Mounting_Plate`,
`Handle`, `Trigger`, `Wrist_Roll_SO101`.

- A bounding box does not define a shape. Build previews from the
  official STL geometry, not from this table.
- **GAP:** hole, pocket and shaft dimensions are not recorded here.
- **GAP:** `Wiring_holder` clips appear in the assembly but upstream
  distributes no STL.
- **GAP:** fit against a real STS3215 is unverified.
- **GAP:** check the upstream repository's license and attribution
  terms before publishing any preview derived from these STLs.

## 2. ESP32-CAM case (2 parts)

**Source of truth:** `cad/esp32cam_case.py`, with decisions in
`docs/esp32cam_case.md` (design frozen 2026-12-04). Drawing:
`docs/esp32cam_case_drawing.html`. Running the generator writes STEP
and STL to `cad/out_esp32cam_case/` (not committed).

| Part | Design BBox X x Y x Z | Print BBox |
|---|---|---|
| `20_case_front` | 46.0 x 10.6 x 49.0 | 46.0 x 49.0 x 10.6, front face down |
| `21_case_back` | 46.0 x 4.3 x 49.0 (incl. pads) | 46.0 x 49.0 x 4.3, outer face down |

Frame: X = width seen from the front, Z = up, Y = depth from the
front face (0) to the back (12.6). Positions below are from the case
left (X) and bottom (Z) edges.

| Feature | Value |
|---|---|
| Closed outer size | 46 x 49 x 12.6 |
| Depth stack, front to back | wall 2.5 / clear 4.0 / board 1.6 / clear 2.5 / cover 2.0 |
| Board | 36 x 39 (+/-1.5, photo), thickness 1.6 (assumed) |
| Board pocket clearance | 0.8 per side; board lower-left at X 5, Z 5 |
| Lens aperture | dia 12 at X 20.6, Z 12.9 |
| LED window | dia 3.5 at X 10, Z 40.5 (approximate) |
| Corner ledges / clamping pads | 3 x 3; pad tips 0.2 behind the board |
| Cable notch | right wall, 4 high, centered at 0.45 x 49, open to the back rim |
| Vent slots, top and bottom | 3 each, 7.5 wide, centered at X 13 / 23 / 33 |
| Back vents | 4 slots, 24 x 2, at Z 19 / 25 / 31 / 38 |
| Screws | M2 x 6 x4; axes 2.25 from outer faces; pilot dia 1.7, cover hole dia 2.2 |
| Mount bosses | not adopted (`ENABLE_BOSSES = False`) |

- **GAP:** board width, height and thickness are not calipered.
- **GAP:** LED position is approximate; the board back side has never
  been photographed; corner areas being component-free is unverified.
- **GAP:** the board and its components are not modelled, so a preview
  must not present them as measured geometry.

## 3. Pan-tilt holder and mount

**Source of truth:** `cad/pan_tilt.py` (parts 12-14) and
`docs/pan_tilt_mount.md`. The pan base `09_cam_pan_base` comes from
`cad/make_parts.py`. `10_cam_tilt_arm` and `11_cam_holder` there are
superseded: do not preview them.

| Part | BBox X x Y x Z | Source |
|---|---|---|
| `09_cam_pan_base` | 60.0 x 60.0 x 6.0 | `cad/make_parts.py` |
| `12_cam_holder_v3` | 56.0 x 16.6 x 55.0 | `cad/pan_tilt.py` |
| `13_cam_tilt_arm_v2` | 34.0 x 14.0 x 56.0 | `cad/pan_tilt.py` |
| `14_pole_segment_70` | 30.0 x 30.0 x 70.0 | `cad/pan_tilt.py` |

- `09`: round plate dia 60 x 6; 23.2 x 12.6 pan-servo opening cut
  through the plate; 4 holes radius 1.7 at +/-24 on X and Y.
- `12`: back plate 56 x 3 x 55; side rails 2 thick, centered at
  X +/-26; bottom lip 4 high; lens window 14 x 14, offset X -2.4,
  Z -11.6 from the plate center; pivot hole radius 2.2 at Z 6; case
  (46 x 49 x 12.6) slides in from the front, 2 clearance per side.
- `13`: block 34 x 14 x 56; pan horn screw hole radius 2.6, 8 deep
  from the bottom; tilt-servo pocket 23.2 (X) x 12.6 (Z) through the
  Y depth, centered at Z 44.
- `14`: center cable channel radius 5; 4 through holes radius 1.7 at
  (+/-11, +/-11).

### Gaps

- **GAP:** pole segment count for the ~200 mm camera height is open.
- **GAP:** no pole base or joint between the pole, `09` and the desk
  is modelled, and `09` holes (+/-24) do not match pole holes (+/-11).
- **GAP:** screw and insert sizes, servo ear holes and horn screw
  pattern are placeholders; fit on a real SG90 is unverified.
- **GAP:** servo lead exit, clearance and routing are not modelled
  (check points in `docs/pan_tilt_mount.md`).
- **GAP:** no cable clip is modelled.

### Review items found while writing this (from code, not tested)

- The holder lip top is at Z 4, but the lens window offset matches a
  case bottom at Z 3. With the case resting on the lip, the lens
  would sit about 1 mm above the window center.
- The right rail has no cutout beside the case's cable notch; the
  side gap there is 2.

Show these as they are in the preview. Changes belong in the CAD, as
a separate task.
