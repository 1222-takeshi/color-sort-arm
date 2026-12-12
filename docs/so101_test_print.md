# SO-101 base motor holder test print (#130)

The STL, orientation, starting profile, and estimate are ready for one
`Motor_holder_SO101_Base.stl` test print. Payment for the STS3215 parts is
postponed to 2027, so a real servo test fit is currently unavailable.
Filament stock and type are still unconfirmed in the
[print checklist](so101_print_checklist.md#step-3-pre-print-readiness).

Prefer to print after the STS3215 is available and the filament is confirmed,
with the owner's print approval. If the owner wants an early printer check,
confirm the filament and get approval for one holder. An early print can
check only the printer and printed dimensions. The
[print-order gate](so101_print_checklist.md#step-25-print-order-print-package)
requires a physical pocket fit with the STS3215.

PLA+ is the starting profile's recommended filament. It follows the
[upstream SO-101 material recommendation](https://github.com/TheRobotStudio/SO-ARM100#step-1-choose-a-printer)
and is a practical starting point for checking pocket dimensions and removing
support. Use the same filament and profile for subsequent pocket-critical parts
if the test passes.

## Geometry and orientation

![STL render with the broad flat face on the bed, a 28.0 by 55.1 mm footprint and a 38.1 mm height](so101_base_motor_holder.png)

The figure projects the triangles of the
[official individual STL](https://github.com/TheRobotStudio/SO-ARM100/blob/a758567c3978/STL/SO101/Individual/Motor_holder_SO101_Base.stl).
Input SHA-256: `f9971aa805e2d6fb61726d2787e752a6fe0ff21d3c66023296ee4c57a2b100a4`.
At 100% scale, the vertex bounds span **28.00 × 38.10 × 55.08 mm** in
stored XYZ. Signed tetrahedron volumes sum to **13,307 mm³ (13.31 cm³)**
for the watertight mesh.

Rotate **−90° about STL X**, put the broad flat face (STL Y = −17 mm)
on the bed, and center the part. Printer XYZ is **28.00 × 55.08 × 38.10 mm**.
A 5 mm brim adds up to 10 mm to each footprint axis, for at most
**38.00 × 65.08 mm** before support. Verify the support footprint in preview.
The layout has ample room under the checklist's 140 mm working limit
and the printer's 150 × 150 × 150 mm build volume. [Adventurer 3 manual](https://en.fss.flashforge.com/10000/software/2ff1e48618315861cfee296866c0392a.pdf#page=9)

## FlashPrint starting profile

| Setting | Adventurer 3 test holder |
|---|---|
| Filament / nozzle | 1.75 mm PLA+ / 0.4 mm nozzle |
| Nozzle / bed | 210 °C / 55 °C as a starting point, within the spool's specified ranges |
| Layer height | 0.20 mm |
| Shells / solid layers | 3 perimeters (about 1.2 mm) and 4 top / 4 bottom layers (0.8 mm each) |
| Infill | 20% grid, matching the case profile with a modest increase over upstream's 15% |
| Support | Removable sparse linear support where needed, including inside the pocket under the broad roof. Allow support to start on the model there. Check that it can be pulled out through the open ends and keep unnecessary support out of small holes. |
| Adhesion | 5 mm brim, raft off |
| Print speed | 50 mm/s nominal, 40 mm/s outer walls, 20 mm/s first layer |

## Planning estimate for one holder

**About 16–20 g (5.4–6.7 m), 1.1–2.0 hours including warm-up, and
¥50–70 for filament and electricity.** These are planning estimates.
Use the FlashPrint preview to confirm the support layout and record its
filament and time figures before asking the owner to approve printing.

- **Part volume after infill.** Sample mesh cross-sections at 0.20 mm layer
  midpoints. Inset each section by 1.2 mm for the perimeter allowance and
  intersect that core with sections four layers above and below to allow
  for solid skins. Integrating those areas gives about 9.31 cm³ of shell
  and skin plus 4.00 cm³ of core. At 20% infill the part uses about
  9.31 + 0.20 × 4.00 = **10.11 cm³**.
- **Support and adhesion.** A rough pocket support envelope of
  28 × 32 × 28 mm at 10–18% effective fill gives 2.5–4.5 cm³.
  Allow another 0.4 cm³ for brim/prime and round the budget to 13–16 cm³
  total. Use assumed PLA+ density 1.24 g/cm³ and divide volume by the
  1.75 mm filament cross-section (2.405 mm²) for length.
- **Time.** Reuse the [case estimate's](esp32cam_case.md)
  effective extrusion rate of 3.0 mm³/s including travel. At 13–16 cm³,
  that gives 1.20–1.48 h before warm-up. Varying the rate to 2.4–3.6 mm³/s
  and adding 5–10 min for warm-up gives roughly 1.1–2.0 h. Support
  toolpaths, bridging, small features and acceleration can move the result.
- **Cost.** At an assumed ¥3,000/kg, filament is ¥48–60. At an assumed
  0.10 kW average draw and ¥35/kWh, electricity is about ¥4–7. The
  estimate covers one attempt at those rates.

## Test fit after cooling

Remove the brim and all pocket support. Inspect for lifting, roof sag,
support residue and distorted holes. Slide the real STS3215 into the
pocket by hand and check for binding, rocking, full seating and flange
alignment. Check that the intended screws and inserts fit and that
fastening does not pull the servo out of alignment. Record the fit,
profile, actual time and filament in the [print checklist](so101_print_checklist.md).
If the servo pocket fails, stop the print set, address the print settings
at 100% scale, and repeat the holder check.
