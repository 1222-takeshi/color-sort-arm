# Bench session 1 record

The session-record tools require Python 3.8 or newer.

Copy [the template](bench_session_1.template.json) for each session. Keep
`schema` as `"bench_session_1"`, `schema_version` as the integer `2`, and
the six servo entries in ID order.

Record raw measured values and explicit observations. Never hand-enter
derived verdicts. `null` means not yet recorded. Use JSON booleans for
yes/no observations once checked, numbers for measurements (`_v` in volts,
`_a` in amperes, `_s` in seconds), and integers for counts, ticks, IDs, and
exit codes. Notes are strings and start empty. File fields are relative
paths or filenames, resolved from the directory containing the record.

The governing documents remain the source of truth for procedure and
criteria. See [bench session 1](../../docs/bench_session_1.md),
[servo bring-up](../../docs/servo_bringup.md),
[power check](../../docs/power_check.md), and
[assembly phase A](../../docs/assembly.md#phase-a-assign-servo-ids-before-assembly-1).

| Section | Field meanings |
| --- | --- |
| `session` | Session date as `YYYY-MM-DD`, Git hashes of the host software and flashed bridge firmware, and session metadata notes. |
| `prerequisites` | Adapter UART logic confirmed at 3.3 V, mode jumper set to `"uart"` or `"not_present"` if there is no jumper, unloaded bench PSU terminal voltage, polarity confirmation, single-servo current limit, and whether the bridge Pico was both flashed and labelled. |
| `servos` | IDs 1–6 map to base, shoulder, elbow, wrist_pitch, wrist_roll, and gripper. Record whether the C001 and 7.4 V markings were present, the default-ID PING answered, hand-turn readback was smooth, and commanded motion was observed. Enter the goal and read-back positions in ticks for the default-ID move. Record the operator’s observation in `readback_within_few_ticks`. Record `"CW"` or `"CCW"` for +20 degrees viewed from the shaft front. Record whether the assigned ID answered, the old ID was silent, center was paint-marked, and the body was labelled. When the assigned ID is still 1, leave `old_id_silent` null and explain in the servo notes. |
| `full_bus` | List the IDs that answered PING, record whether SYNC_READ returned six sane responses, and enter the checksum error count. |
| `power` | Use `"bench_psu"` or `"buck_chain"` for the source. Record the no-load setpoint at A (source terminals) and no-load voltage at B (last servo connector). The current-limit settings and constant-current observation apply to the bench PSU. Leave those fields null where inapplicable and explain in the power notes. |
| `power` (load) | Record actual duration and joint names in `load_axes`, minimum B voltage, responding PING IDs before and after, whether any servo reset, lost PING response count, whether the voltage error bit was seen in the post-test read, and whether the PSU entered constant-current mode. Record the A voltages at start and end for drift, and whether the post-load heat check found all connectors and cables clear. |
| `step_3` | Step 3 is optional and report-only because the bench session document defines no pass line for it. Record whether it ran, the exit code, total wall time, a file with full stdout when the command completes (see below for interruptions), joint names from each arrival timeout, and settling observations. The timeout list starts empty. When skipped, set `run` to false and leave the other fields at their defaults. |
| `stop_conditions` | Record whether a servo became hot to the touch, the PSU limited current with no load commanded, a voltage error appeared outside the load gate, or a servo stopped answering after an ID write. Describe what happened in the section notes. |
| `attachments` and top-level `notes` | Reference photos of the phase A record and labelled chain layout, and add any session-wide context. |

For each PING ID list, include only IDs that responded to the check. Use
`[]` if the check was performed and none responded. Use joint names from
the servo entries for the load axes and arrival timeouts.

## Recording notes

### Step 3 not run or interrupted

- **Not run** (the command was never started): set `step_3.run` to `false`,
  leave the other `step_3` fields at their defaults, and put any reason in the
  top-level `notes`.
- **Interrupted** (started, then stopped): set `step_3.run` to `true` and write
  where and why it stopped in `step_3.settling_notes`. Save all stdout captured
  before the interruption and reference that file in `step_3.stdout_file`.
  Leave `stdout_file`, `exit_code`, or `wall_time_s` null if the corresponding
  output or value was not captured. If a
  [stop condition](../../docs/bench_session_1.md#stop-conditions-any-step)
  caused the stop, record that under `stop_conditions` too.

### Transcribing a photo of the paper table

The [paper table](../../docs/bench_session_1.md#step-1-per-servo-loop-six-times-1)
has the columns ID, Joint, Marking C001, Direction (+20 deg), and Notes.
Marking C001, Direction, and Notes go to `c001_7_4v_marking`,
`plus_20_deg_direction`, and `notes` of the matching servo entry.

- Copy what the photo shows. Do not fill a gap from memory, from neighbouring
  rows, or from the expected value.
- If Marking C001 or Direction cannot be read, leave its typed JSON field
  `null` and describe the unreadable cell in the servo's `notes`, for example
  `Direction [unreadable]`. Put ambiguous marks or uncertainty annotations
  in the string `notes` field, for example `Notes [0/O?]`. Mark an empty
  cell `[blank on paper]` so it is distinct from an unreadable one.
- If the photo does not establish the row's ID or Joint, do not guess either
  value or assign the row to a servo entry. Describe the unidentified row
  in the top-level `notes`.
- Keep the photo and enter its filename in `attachments.phase_a_photo_file`.

### Cables and tape after the load test

The recording, hand heat check, and current-limit restore below apply after
normal completion of the load test. If the test is stopped or interrupted,
follow the [stop procedure](../../docs/bench_session_1.md#stop-conditions-any-step)
first, with power cutoff taking priority.

Record what is visible in `power.notes`, before touching the chain if
possible:

- cable slack or a shift from where it was taped, with its location;
- cable twist, kink, or rubbing contact;
- tape lifting at an edge or over an area.

Say whether each was seen, not seen, or not checked. Do not pull the cables, or
peel or press the tape, to find out how far it has come loose.

Then do the hand heat check
([power check](../../docs/power_check.md#pre-registered-pass-criteria),
criterion 4) and record it in `heat_check_clear`. Set the bench PSU current
limit back to about 1 A, as in
[P2 of the assembly runbook](../../docs/assembly_runbook.md#p2-74-v-rail-gates-30-min).
`current_limit_a` keeps the load-test setting; note the restore in
`power.notes`.

## Guided recording (Japanese CLI)

To fill in a version 2 record interactively with Japanese prompts, minimal
input (`y`/`n`, `1-6`, `1-3`), validation, atomic autosave after each answer,
and automatic grading at the end (no hardware commands are run):

```sh
python3 tools/session_records/record_bench_session_1.py path/to/record.json
```

The script refuses to overwrite an existing file silently. Pass `--resume` to
continue an incomplete record (only unrecorded fields are prompted), or
`--force` to replace an existing file with a fresh session.

## Grade a record

From the repository root, run:

```sh
python3 tools/session_records/grade_bench_session_1.py path/to/record.json
```

The command prints a Markdown table and overall verdict. Exit codes are
`0` for PASS, `1` for FAIL, `2` for malformed input, and `3` for
INCOMPLETE. A failure takes precedence over missing observations.
Version 2 uses the operator's read-back observation and displays the
absolute tick delta for reference. Step 3 is report-only.

## Combined pre-check dry run

Use the [assembly sprint guide](../../docs/assembly_sprint.md) to plan bring-up
and the [assembly day runbook](../../docs/assembly_runbook.md) for the timed
checklist. Follow their hardware checks and sign-off steps during bring-up.

To run the pre-checks of all three guided recorders (`bench`, `esp32cam`,
`calibration`) in order in dry/preparation mode and print one consolidated
`READY` / `NOT READY` summary without connecting to hardware, sending motion,
or writing session records:

```sh
python3 tools/session_records/run_prechecks.py
```

Pass `--bench`, `--esp32cam`, or `--calibration` to pre-load existing JSON
records read-only, and `--no-prompt` to evaluate without interactive prompts.
Exit codes match the graders (`0` READY/PASS, `1` NOT READY/FAIL, `2` input
error, `3` NOT READY/INCOMPLETE, `130` Ctrl+C).
