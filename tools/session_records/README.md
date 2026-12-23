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
| `step_3` | Step 3 is optional and report-only because the bench session document defines no pass line for it. Record whether it ran, the exit code, total wall time, a file with full stdout, joint names from each arrival timeout, and settling observations. The timeout list starts empty. When skipped, set `run` to false and leave the other fields at their defaults. |
| `stop_conditions` | Record whether a servo became hot to the touch, the PSU limited current with no load commanded, a voltage error appeared outside the load gate, or a servo stopped answering after an ID write. Describe what happened in the section notes. |
| `attachments` and top-level `notes` | Reference photos of the phase A record and labelled chain layout, and add any session-wide context. |

For each PING ID list, include only IDs that responded to the check. Use
`[]` if the check was performed and none responded. Use joint names from
the servo entries for the load axes and arrival timeouts.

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
