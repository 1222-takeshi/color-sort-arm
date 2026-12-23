# Calibration and first-motion record

Use the guided recorder or copy [the template](calibration_first_motion.template.json)
for each session. Keep `schema` as `"calibration_first_motion"` and
`schema_version` as the integer `1`.
[The session procedure](../../docs/calibration_first_motion.md) is the
source of truth for procedure and criteria.

Use `null` for anything not yet recorded, `""` for empty notes, and JSON
booleans for yes/no observations. Use `[]` when a recorded list has no entries.
Use integers for servo IDs and raw step counts, and numbers for measurements.
The suffixes `_mm` and `_deg` mean millimetres and degrees. Pixel coordinates
are in pixels. Resolve file paths relative to the directory containing the record.

| Section | What to record |
| --- | --- |
| `session` | Date as `YYYY-MM-DD`, operator name, Git hash of the host software used, and session setup notes. |
| `prerequisites` | Whether bring-up was done, the power check passed, and tools were ready. Describe the supply used in `supply_used`. |
| `assembly_verification` | The six checklist observations. List joint names from `joint_calibration` in `unknown_horn_joints` for horns installed at an unknown position, for example `["elbow"]`. |
| `link_measurements` | The second reading for each dimension in the link length table. Differences from nominal can be derived later. |
| `joint_calibration` | Keep the rows in ID order. Record raw reference-pose steps, whether the sign is flipped relative to the IK convention, and the re-read angle after applying the offset. Derive offsets later from the raw steps. The gripper has no `sign_flip` field because it is inapplicable. |
| `gripper` | Measured closed and open endpoints, plus one observation of whether the gripper tracked the 0.0, 0.5, and 1.0 commands without stalling. |
| `camera_calibration` | Path to the saved PlaneCalibration text file. For each marker, record world x/y, frame pixel u/v, and reprojection residual. To add markers, append rows with the same fields and continue the integer IDs from 7. Leave unused rows blank. |
| `first_motion` | List the responding servo IDs in `ping_ids`. Record position plausibility, stability across two reads, and the hold observation. Keep the joint rows in the template order and enter the commanded and settled angles, whether the return was OK, and any notes. Describe the whole path of the combined reference-pose move in `combined_reference_pose_observation`. |
| `first_motion.stop_events` | List objects with `joint` (joint name or `null` if no joint was identified), `observation` (what triggered the stop), and `resolution` (what was done, or `null` if pending). |
| `arm_params_update_commit`, `attachments`, `notes` | Git hash if ArmParams changed, a list of relative paths to supporting files if attached, and any session-wide notes. |

## Guided recording (Japanese CLI)

Run from the repository root. The guide records observations offline and
runs the existing grader when you finish.

```sh
python3 tools/session_records/record_calibration_first_motion.py path/to/record.json
python3 tools/session_records/record_calibration_first_motion.py --resume path/to/record.json
```

- Use `y` or `n` for observations, `1-6` for all six PING replies, and joint
  IDs or names for unknown horns. Use `none` for a confirmed empty list.
- Enter skips an unmeasured field. At the date prompt, Enter uses today's
  date and `-` skips it. Enter marker measurements together as `x y u v
  residual`. Enter on a blank marker row leaves it unused. The guide offers
  extra rows after the existing slots are full. Once PING replies and four
  complete markers are recorded, resume skips unused marker rows.
- Record stop events as `joint | observation | resolution`, using `-` for
  an unidentified joint. Omit a pending resolution and enter it on resume.
  Enter attachment paths separated by commas.
- Each answer is saved atomically. Use `q` (`:q` in notes and observations),
  EOF, or Ctrl+C to pause. `--resume` keeps existing answers and prompts
  for missing values. `--force` starts a fresh record and replaces the old
  file on the first save.

## Grade a record

Run from the repository root.

```sh
python3 tools/session_records/grade_calibration_first_motion.py path/to/record.json
```

The command prints a Markdown table and overall verdict. Exit codes are
`0` for PASS, `1` for FAIL, `2` for malformed or unreadable input, and
`3` for INCOMPLETE. A failure takes precedence over an incomplete check.
The guided recorder uses the same codes, with `3` for a pause via `q` or EOF
and `130` for Ctrl+C.
The table reports reached minus goal in degrees for operator review.
Record the combined reference-pose observation and any stop events in the
JSON. The table reports their recording and resolution status.

## Convert a passing record

Run from the repository root once the record grades as `PASS`:

```sh
python3 tools/session_records/convert_calibration_first_motion.py \
  --wrist-roll-pose-deg <deg> path/to/record.json
```

The tool re-runs the grader, refuses non-`PASS` records, and prints
deterministic JSON with `profile_version` (`1`), logical-zero `reference_steps` and `sign_flip` for
joints 1–5, measured gripper `closed_steps` and `open_steps` (not the
half-open pose reading), and `arm_params` in millimetres. Exit codes are `0`
on success and `2` on any non-`PASS`, malformed, unreadable, or out-of-range
error (no JSON on stdout).

> **Warning (`wrist_roll`):** The procedure does not define a reference-pose
> angle for `wrist_roll`, so the operator must pass the angle used via
> `--wrist-roll-pose-deg`. `wrist_pitch` converts from `-90` degrees (`1024`
> steps), non-integer `wrist_roll` shifts round half away from zero to match
> the driver, and out-of-range steps (`0..4095`) or equal gripper endpoints
> error instead of clamping.

## Export the camera plane calibration

Run from the repository root with a calibration/first-motion record that
grades overall `PASS` and contains exactly four complete camera markers.

```sh
python3 tools/session_records/export_plane_calibration.py path/to/record.json \
  --output path/to/plane.txt
```

The exporter recomputes the pixel-to-world homography from the four measured
correspondences in record order and writes the text format (including
`profile_version 1`) accepted by
`color_sort --calibration path/to/plane.txt`. The recorded calibration file
path serves as session metadata. Completely blank marker rows are allowed.
More than four complete markers makes the original fit ambiguous, so keep and
use the calibration file saved during that session. The grader still requires
at least four complete markers and applies the existing residual criteria.

Omit `--output` to write to stdout. Use `--force` with `--output` to replace
an existing output file. The tool exits with `2` for invalid input, a
non-PASS record, an ambiguous or unusable fit, or an output error.
Input and fit errors produce no calibration on stdout and leave the output
file untouched.
