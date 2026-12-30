# ESP32-CAM case: 3D Builds comparison sheet (#213)

Sheet for measuring a 3D Builds candidate against the canonical case.
Sources: docs/esp32cam_case.md and, for positions and sizes it does
not state, cad/esp32cam_case.py. If they disagree, the generator
wins. The CAD / STL stay the print data source of truth: do not feed
Builds values back into the CAD (docs/3dbuilds_handover.md).

Candidate: ______  Date: ______

## Dimensions

Units are mm. X is measured from the case left edge (seen from the
front), Z from the case bottom edge, Y from the front face.
Difference = candidate - canonical. Enter "n/a" for a feature the
candidate does not have or that cannot be measured.

| Feature | Canonical | Builds measured | Difference |
|---|---|---|---|
| Closed outer W (X) | 46.0 | | |
| Closed outer H (Z) | 49.0 | | |
| Closed outer D (Y) | 12.6 | | |
| Front shell bbox X x Y x Z (design frame) | 46.0 x 10.6 x 49.0 | | |
| Back cover bbox X x Y x Z (incl. pads) | 46.0 x 4.3 x 49.0 | | |
| Board pocket W x H | 37.6 x 40.6 | | |
| Board pocket left / bottom edge (X / Z) | 4.2 / 4.2 | | |
| Board pocket depth (front wall to back rim) | 8.1 | | |
| Lens center (X / Z) | 20.6 / 12.9 | | |
| Lens aperture diameter | 12.0 | | |
| LED window center (X / Z), approximate | 10.0 / 40.5 | | |
| LED window diameter | 3.5 | | |
| Screw axes X (left / right) | 2.25 / 43.75 | | |
| Screw axes Z (bottom / top) | 2.25 / 46.75 | | |
| Screw pilot diameter (front shell, x4) | 1.7 | | |
| Screw pilot depth from back rim | 6.0 | | |
| Screw clearance hole diameter (back cover, x4) | 2.2 | | |

The pocket values are for the 36 x 39 mm photo-measured board
(+/-1.5) with 0.8 clearance per side. The board is not calipered.

## Printability criteria (confirmed)

Record each result per part; all four must pass.

| Criterion | Front shell | Back cover |
|---|---|---|
| Non-manifold edges: 0 | | |
| Single solid per part | | |
| Fits within the 150 mm build volume | | |
| Slicer loads it without error | | |

## Dimension tolerance

**Undecided.** No pass/fail limit applies to the differences above
until measured print reproducibility data exists. Record them as
measured.
