# SO-101 frame parts: 3D Builds comparison sheet (#216)

Sheet for measuring 3D Builds candidates against the canonical SO-101
frame parts. Source: docs/so101_print_checklist.md (step 2). If they
disagree, the checklist wins. The official STL files stay the print
data source of truth: do not feed Builds values back into them, and
never scale frame parts (docs/so101_print_checklist.md).

Candidate: ______  Date: ______

Only the 10 follower parts of the print set are listed. Parts marked
"not used", "leader only" or "leader/generic" in the checklist are
excluded. "#" is the checklist row number.

## Bounding boxes

Units are mm, X x Y x Z as stored in the STL, before any slicer
orientation. Compare the candidate in the same orientation.
Difference = candidate - canonical, per axis. Enter "n/a" for a part
the candidate does not have or that cannot be measured.

| # | Part | Canonical | Builds measured | Difference |
|---|---|---|---|---|
| 1 | Base_SO101 | 110.9 x 72.0 x 87.0 | | |
| 4 | Motor_holder_SO101_Base | 28.0 x 38.1 x 55.1 | | |
| 5 | Motor_holder_SO101_Wrist | 28.0 x 36.9 x 56.4 | | |
| 6 | Moving_Jaw_SO101 | 22.3 x 92.0 x 48.0 | | |
| 7 | Rotation_Pitch_SO101 | 59.8 x 84.2 x 46.0 | | |
| 10 | Under_arm_SO101 | 130.7 x 24.0 x 64.4 | | |
| 11 | Upper_arm_SO101 | 142.1 x 24.5 x 67.3 | | |
| 12 | WaveShare_Mounting_Plate_SO101 | 51.0 x 42.0 x 7.6 | | |
| 13 | Wrist_Roll_Follower_SO101 | 65.2 x 52.0 x 105.4 | | |
| 14 | Wrist_Roll_Pitch_SO101 | 62.3 x 35.7 x 77.8 | | |

## Printability criteria (confirmed)

Record each result per part; all four must pass.

| # | Part | Non-manifold edges: 0 | Single solid | Fits within the 150 mm build volume | Slicer loads it without error |
|---|---|---|---|---|---|
| 1 | Base_SO101 | | | | |
| 4 | Motor_holder_SO101_Base | | | | |
| 5 | Motor_holder_SO101_Wrist | | | | |
| 6 | Moving_Jaw_SO101 | | | | |
| 7 | Rotation_Pitch_SO101 | | | | |
| 10 | Under_arm_SO101 | | | | |
| 11 | Upper_arm_SO101 | | | | |
| 12 | WaveShare_Mounting_Plate_SO101 | | | | |
| 13 | Wrist_Roll_Follower_SO101 | | | | |
| 14 | Wrist_Roll_Pitch_SO101 | | | | |

Upper_arm's 142.1 mm axis fits the 150 mm volume but exceeds the
140 mm working limit: print it diagonally or without a brim.

## Dimension tolerance

**Undecided.** No pass/fail limit applies to the differences above
until measured print reproducibility data exists. Record them as
measured.
