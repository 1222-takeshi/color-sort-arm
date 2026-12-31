# Stop and fault behavior (policy, decided 2026-12-02)

How the sorter stops in every situation, and what the operator
must do. Decided before hardware so the bench sessions (#4/#6)
test against this table instead of improvising.

| Situation | Behavior | Operator notes |
|---|---|---|
| Normal end of a sort | disconnect(): all six torque-off writes, exit 0 | none |
| Error during a run (unreachable handled per-object; bus error, arrival timeout, opening jam) | the run aborts, disconnect() is attempted inside a nested try/catch, exit 1 | the arm may sag once torque is off - see the support rule below |
| Ctrl-C (SIGINT) | the sort stops at the next step boundary (the arrival and inter-cycle settle waits poll the interrupt flag too, so a long move or wait is cut short), disconnect() is attempted, `interrupted` on stderr, exit 130 | verified offline by tools/bus_emulator/interrupt_check.py (criteria S1a-S1c) |
| Communication loss mid-run | reads/writes fail in the driver, which throws - same path as Error. If the bus itself is dead, no torque-off can be delivered; the servos keep their last commanded state | cut rail power at the PSU if the arm must be made safe; this is the one case where host-side torque-off cannot be guaranteed |
| Gripper jam while closing | NOT a fault: closing onto an object stalls by design and counts as a grasp (with the minimum-movement guard - a gripper that never moved still faults) | see software/README.md for the exact rule |
| Gripper jam while opening | arrival timeout -> Error path (the object is not silently carried away) | free the jam by hand after torque is off |

Support rule for bench work: whenever torque may be cut while the
arm is raised (error, Ctrl-C, power loss), the arm can sag or drop
what it holds. During #4/#6 bench sessions, keep the workspace
under the arm clear of hands and fragile objects, and support the
arm by hand before deliberately interrupting a run that holds an
object. Unconditional torque-off on every fault is the chosen
policy anyway: an arm pushing against an obstruction with torque
on (overheat / overload) is the worse failure.

Not covered: SIGTERM and host sleep/suspend are treated as
communication loss. A watchdog on the Pico bridge (host heartbeat)
is a possible #8 hardening item, not current behavior.

## Stop confirmation and restart (policy, decided 2026-12-31)

- On any fault, torque goes off unconditionally (reaffirms the rule
  above). Where the host cannot deliver torque-off, switch off the
  PSU output.
- After a fault stop, confirm it with both checks: look for motion
  to stop, then feel for residual holding torque. Keep hands out from
  under the arm and ensure it is supported against sag or drop before
  touching it. From the side, apply light fingertip pressure to a
  cool horn or link and feel whether it yields under that pressure.
  Avoid hot servo cases and never force a geared servo to turn.
  If the check cannot be made safely or the result is unclear, leave
  the stop unconfirmed and keep power off.
- Restart is manual only, after the operator has checked the arm and
  bench in person. Nothing restarts automatically.
