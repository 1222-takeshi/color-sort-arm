# SO-101 frame print order (#222)

Plan for one set of the 10 follower frame parts in the [frame print pack](frame_print_pack.md).
Start only after the [pre-print readiness checks](so101_print_checklist.md#step-3-pre-print-readiness)
and owner approval. Use the pack's orientations and 100% scale on the Adventurer 3.

## Material and plate order

All nine plates use the same 1.75 mm PLA+ profile (0.20 mm layers, 20% grid
infill). If using the available natural PLA, confirm the spool's temperature
range and use that spool for the first holder fit check before continuing with it.

The X × Y envelopes below use the full oriented model bounds plus space for a
5 mm brim on each side, except where noted. The 140 mm working target for model
dimensions leaves room for adhesion on the 150 × 150 mm plate. Center each
envelope on the bed. Check the actual supports, adhesion and any skirt against
the printable area in FlashPrint before approving the layout.

| Plate | Parts in print order | Planned X × Y envelope (mm) | Body (g) | Filament budget (g) | Time (h) |
|---|---|---|---:|---:|---:|
| 1 | `Motor_holder_SO101_Base` | 38.0 × 65.1 | 13 | 16–20 | 1.1–2.0 |
| 2 | `Motor_holder_SO101_Wrist` | 38.0 × 66.4 | 14 | 17–21 | 1.1–2.1 |
| 3 | `Base_SO101` | 120.9 × 97.0 | 79 | 91–111 | 5.7–10.5 |
| 4 | `WaveShare_Mounting_Plate_SO101` | 61.0 × 52.0 | 8 | 9–12 | 0.6–1.3 |
| 5 | `Rotation_Pitch_SO101` | 56.0 × 94.2 | 35 | 41–49 | 2.6–4.7 |
| 6 | `Under_arm_SO101` | 140.7 × 74.4, long axis along X | 46 | 53–65 | 3.4–6.2 |
| 7 | `Upper_arm_SO101` | 148.1 × 148.1, rotated 45° in XY, no brim | 57 | 66–80 | 4.2–7.6 |
| 8 | `Wrist_Roll_Pitch_SO101` and `Wrist_Roll_Follower_SO101` | 115.4 × 112.7, side by side along Y | 59 | 68–83 | 4.3–7.9 |
| 9 | `Moving_Jaw_SO101` | 32.3 × 102.0, candidate orientation | 14 | 17–20 | 1.1–2.0 |
| **PLA+ subtotal and overall total** | **10 parts on 9 plates** | | **325** | **378–461** | **24.1–44.3** |

- **Plates 1–2.** Print each holder separately. Verify the first holder's pocket
  with a real STS3215 before starting plate 2. Check the wrist holder's pocket
  the same way before starting the base stack. Stop and correct the profile if
  either fit check fails.
- **Plates 3–4.** Keep the base and adapter plate on separate jobs. With both
  brims, even the tighter axis-aligned stack along Y spans 149 mm before any
  gap. Check that the WaveShare adapter seats before proceeding to the arm.
- **Plates 6–7.** The under arm's 130.7 mm body leaves room for its 5 mm brim
  on the physical bed. The upper arm's diagonal envelope is calculated from
  its 142.1 × 67.3 mm oriented bounds. Its brimless layout leaves about 1 mm
  per side in the bounding-box check. Confirm support and edge clearance in
  preview and adjust the in-plane angle or position if needed.
- **Plate 8.** Align both wrist parts with their longer footprints along X.
  Their brimmed rectangles are 87.8 × 45.7 mm and 115.4 × 62.0 mm.
  Leave a 5 mm gap between them along Y and print by layer. If supports
  prevent a fit, use separate plates and update both totals from preview.
- **Plate 9.** Keep the jaw last. Verify its small contact face, support and
  brim in preview before settling on the orientation.

## Estimate basis

Body mass sums the print pack's rounded part rows (325 g). Use the
[test-print estimate](so101_test_print.md#planning-estimate-for-one-holder)
for plate 1. For the other plates, the budget includes provisional allowances
for supports, adhesion and priming, with the largest reserve on the base.
Estimate time by dividing the budgeted mass by the PLA density (1.24 g/cm³)
and an effective extrusion rate of 2.4–3.6 mm³/s, then adding 5–10 minutes
of warm-up per plate. Totals sum the displayed plate estimates and cover
one attempt per plate.

A full 500 g spool leaves roughly 39–122 g at these estimates. Before
printing, record each plate's FlashPrint filament and time estimates and
compare their sum with the filament actually remaining on the spool.
