# ESP32-CAM acceptance record

Copy [the template](esp32cam_acceptance.template.json) for each session.
Keep `schema` as `"esp32cam_acceptance"` and `schema_version` as the
integer `1`.

[The acceptance checks](../../docs/esp32cam_acceptance.md) are the source of
truth for procedure and criteria.

## Grade a session

Run the grader from the repository root with the path to your JSON record.

```sh
python3 tools/session_records/grade_esp32cam_acceptance.py path/to/record.json
```

The grader prints a Markdown table and an overall verdict. The exit code identifies the result.

| Code | Result |
| --- | --- |
| 0 | PASS |
| 1 | FAIL |
| 2 | Input error |
| 3 | INCOMPLETE |

## Guided recording (Japanese CLI)

To fill in a record interactively with Japanese prompts, minimal input
(`y`/`n`, numbers, short lists), validation, atomic autosave after each
answer, and automatic grading at the end (no camera or network access):

```sh
python3 tools/session_records/record_esp32cam_acceptance.py path/to/record.json
```

It refuses to overwrite an existing file silently. Pass `--resume` to
continue an incomplete record (only unrecorded fields are prompted;
unknown keys are preserved), or `--force` to replace an existing file with
a fresh session. Enter skips a field, `q` stops (`:q` in note fields).
Frozen-repeat and `final_hsv_ranges` prompts appear only when tuning was
performed. It asks for the four template check points; to add more, edit
the JSON and resume. Exit codes match the grader, plus `130` after Ctrl+C.

## Export tuned HSV ranges

Once the whole record grades overall `PASS` and `tuning_performed` is true,
export `final_hsv_ranges` as the JSON object (with `profile_version: 1`)
the app loads:

```sh
python3 tools/session_records/export_esp32cam_hsv_ranges.py \
  path/to/record.json --output path/to/hsv_ranges.json
```

The tool re-runs the grader and refuses any other verdict, untuned records,
and invalid or duplicate intervals. Output is deterministic (labels in
red, green, blue, yellow order). Without `--output` it prints to stdout. With
`--output` it writes atomically, refuses to replace an existing file unless
`--force` is given, and leaves nothing behind on failure. Exit code is `0`
on success and `2` on any refusal or input error, with no JSON written.
Pass the file to `color_sort --hsv-ranges`.

## Conventions

- `null` means not yet recorded. Notes are strings and start empty.
- Use JSON booleans for yes/no observations, numbers for measurements, and
  integers for counts and HTTP status codes.
- Units follow the key suffix: `_v` volts, `_s` seconds, `_ms` milliseconds,
  `_px` pixels, `_mm` millimetres, `_deg` degrees.
- File fields are relative paths, resolved from the directory containing the
  record.
- Record raw values and observations. Never hand-enter derived verdicts.
- Qualitative checks (brightness, orientation, color corruption, live scene)
  keep the raw values plus an explicit operator observation. There is no
  numeric brightness or corruption line. State the brightness scale and
  method in the section notes, and use the same ones for every frame.

## Fields

| Section | Field meanings |
| --- | --- |
| `session` | Date as `YYYY-MM-DD`, Git hashes of the flashed firmware and the host software, a description of the supply used, and the voltage at the board pins under load (leave null if not measurable and say so in `notes`). |
| `preconditions` | Whether each precondition was confirmed: the camera's own regulated 5.0 V supply, flashed firmware, host and camera on the same Wi-Fi, board in the printed case on the pan-tilt holder, and asymmetric marker placed. `expected_framesize` is prefilled. |
| `a_bring_up` | HTTP status and reported framesize from `/status`; HTTP status, decoded dimensions, and mean brightness from `/capture`; and four observations about that frame. `problem_step` lists the Section A step numbers that had a problem, such as `[2]`, or `[]` if neither did. Describe the problem and fix in `notes`. |
| `b_reliability` | Request and success counts, error counts for HTTP 503, timeout, and undecodable responses (use `0` when none occurred), whether any request hung past the timeout, longest response time, and `uptime_ms` at the start and end. |
| `c_reconnect` | How long Wi-Fi was dropped, seconds from time zero to the first successful capture (leave null if it never recovered and say so in `notes`), whether it recovered without a power cycle, IP address and uptime before and after, and whether uptime kept increasing. Record findings, such as a reboot, in `notes`. |
| `d_stale_frame` | Mean brightness of the reference, covered, and uncovered frames, whether the covered frame was dark, and whether the uncovered frame matched the live scene. |
| `e_detection` | `lamps_on` is a text description of the lamps in use (`"none"` if all were off); `daylight` is a boolean. `objects` gives each detector label's marked workspace position. Each run set holds, per label, the number of correct runs out of 10, the false-positive count across those runs, and the object count from the empty-workspace run. |
| `f_calibration` | Calibration file, pole segment count, pan and tilt angles, framesize in use, and each held-out check point's measured and reported position. |
| `attachments` and top-level `notes` | The Section A capture, the three Section D frames, and any session-wide context. |

## Tuning and the frozen repeat

`initial_run_set` is the first 10-run set, recorded before any tuning. Set
`tuning_performed` to true or false. `frozen_repeat` and `final_hsv_ranges`
apply only when it is true: the former is the separate from-scratch 10-run
set with the ranges frozen, plus its empty-workspace run. Otherwise leave
the `frozen_repeat` values null and its notes empty, and leave
`final_hsv_ranges` null.

`final_hsv_ranges` is an object keyed by detector label, covering all four.
Each value is a list of intervals, because a hue that wraps around (red)
needs two. Bounds are `[H, S, V]` integers in the OpenCV convention (H
0-179, S and V 0-255). This shows the shape only; the other labels follow it:

```json
{
  "red": [
    {"lower": [0, 90, 70], "upper": [10, 255, 255]},
    {"lower": [170, 90, 70], "upper": [179, 255, 255]}
  ]
}
```

## Check points

The template has four, `check_1` to `check_4`, which is the minimum. To add
more, append objects with the same fields to `check_points`, continuing with
`check_5` and so on. None may be a point used in the calibration fit; spread
them across the workspace, including near the edges.
