# Wiring plan (for #5, #6, #7, #9)

The whole system at a glance. Voltages and pin assignments here are
the plan of record; the bring-up procedures that use this wiring are
docs/servo_bringup.md (#1), docs/power_check.md (#2) and
docs/calibration_first_motion.md (#4).

```
                         7.40 V (bench PSU, current-limited)
                                   |
Host PC --USB--> Bridge Pico       v
   ^            (UART 1 Mbps)  Waveshare bus adapter == bus == STS3215 x6
   |                                 (IDs 1..6, base -> gripper)
   |
   +--USB--> Pan-tilt Pico --I2C--> PCA9685 --PWM--> pan / tilt servos
   |                                    ^
   |                              5-6 V servo supply (V+)
   |
   +--Wi-Fi-- ESP32-CAM (5 V USB supply) in the pan-tilt holder
```

## Safety rules (read first)

1. **The bus adapter passes its input voltage straight through.**
   The servos are the 7.4 V version: never feed the adapter 12 V.
   Arm bus power is the bench PSU at 7.40 V (docs/power_check.md);
   the 12 V adapter + buck converter chain is only for later
   untethered operation and only after the buck output is verified
   at 7.4 V unloaded.
2. **Servo power never comes from a Pico.** Both Picos are logic
   only. The STS3215 bus is powered at the adapter; the pan/tilt
   servos are powered at the PCA9685 V+ terminal.
3. Grounds: Pico <-> PCA9685 share GND (I2C reference). Bridge Pico
   <-> bus adapter share the UART signal ground wire. The two
   systems' POSITIVE rails are separate and must never be joined;
   their grounds are common through the host PC's USB connections,
   so a wiring fault can return current through the PC - one more
   reason for the polarity checks below.

## Arm bus (STS3215 x6)

| From | To | Detail |
|---|---|---|
| Bench PSU + | Adapter power in + | 7.40 V set unloaded, current limit ~1 A for bring-up (docs/power_check.md) |
| Bench PSU - | Adapter power in - | |
| Adapter bus port | Servo ID 1 (base) | 3-wire bus cable (GND / V+ / signal) |
| Servo chain | ID 1 -> 2 -> 3 -> 4 -> 5 -> 6 | daisy-chain in joint order: base, shoulder, elbow, wrist pitch, wrist roll, gripper |
| Bridge Pico GP0 (TX, pin 1) | Adapter RX | crossover: TX goes to RX |
| Bridge Pico GP1 (RX, pin 2) | Adapter TX | crossover: RX goes to TX |
| Bridge Pico GND | Adapter GND | signal reference |
| Bridge Pico USB | Host PC | appears as a CDC serial device; the host program opens it with --port |

Notes: keep the bus cable slack at each joint so full travel does
not pull connectors; route along the links, not across joint axes.
The adapter model and its pinout silkscreen are confirmed against
the physical unit at #5 acceptance. One part of that check gates
assembly phase A: **confirm the adapter's UART side is 3.3 V logic**
(silkscreen / manual) before connecting GP1 - if the adapter is a
5 V UART model, do not wire it directly to the Pico; resolve this
first. Some adapters also have a USB/UART mode jumper; set it to
UART. The bridge Pico normally schedules LED toggles 1 s apart. If
either ring buffer drops a byte, the phase after the next toggle is
scheduled for 100 ms. Fast blinking continues only while at least one
byte drops in each short phase. A UART receive error (framing, break,
overrun) uses a faster 50 ms phase instead: suspect baud rate, wiring or
noise, or the Pico being too slow draining the UART. See the
[bridge firmware notes](../firmware/bridge_pico/README.md#behavior-notes) for timing details.

## Pan-tilt mount (Pico + PCA9685)

| From | To | Detail |
|---|---|---|
| Pan-tilt Pico GP4 (SDA, pin 6) | PCA9685 SDA | I2C0, 400 kHz |
| Pan-tilt Pico GP5 (SCL, pin 7) | PCA9685 SCL | address 0x40 |
| Pan-tilt Pico 3V3 (pin 36) | PCA9685 VCC | logic power for the PCA9685 - required, and it keeps the I2C lines at 3.3 V. Never power VCC from the 5-6 V servo rail |
| Pan-tilt Pico GND | PCA9685 GND | shared ground (required) |
| 5-6 V servo supply + | PCA9685 V+ | separate supply, never the Pico |
| 5-6 V servo supply - | PCA9685 GND | |
| PCA9685 channel 0 | Pan servo | check the header silkscreen for the GND / V+ / signal column order before plugging in |
| PCA9685 channel 1 | Tilt servo | servo leads: signal = yellow/orange/white, V+ = red, GND = brown/black |
| Pan-tilt Pico USB | Host PC | power for the Pico + the pose command channel (firmware/pico) |

Servo range planning: pan +/-85 deg, tilt -75..+35 deg, tilt home
-45 deg (looking down at the workspace). Pulse mapping and limits
live in firmware/pan_tilt (host-tested).

## ESP32-CAM

| Item | Detail |
|---|---|
| Power | 5 V and GND pins, from a regulated 5.0 V USB supply via a USB breakout or stripped cable. On the bench an ESP32-CAM-MB carrier board is fine, but the carrier does not fit the printed case - the final install lands bare leads on the 5 V / GND pins, routed through the case notch. Never feed it from the servo rail (servo current spikes brown out the camera) |
| Data | Wi-Fi only: /capture for the host program, /stream for viewing (firmware/esp32cam) |
| Cable exit | through the case's right-side notch (docs/esp32cam_case.md); leave a service loop so the tilt axis does not pull the cable at its limits |

## Untethered power budget for #8 (draft, 2026-12-02)

The bench phases run on the bench PSU. The #8 end state replaces
it with the 12 V adapter + HW-0047 buck converter; that chain is
NOT covered by the #2 bench gates, so its budget is tracked here
and closed before #8 integration:

| Item | Value | Status |
|---|---|---|
| 12 V adapter output | 12 V / 5 A (60 W) | per the purchase plan; confirm the nameplate at #8 |
| HW-0047 buck rating | TBD | read the board marking when its location is confirmed (deferred item) |
| Rail target | 7.40 V at the adapter input, set unloaded | same rule as the bench PSU |
| Servo draw, 6 axes typical | TBD | measure during #2 (bench PSU current readout at the load test) |
| Servo draw, worst case | TBD | sum of per-servo stall draw from the C001 datasheet, checked against the buck rating with >= 30% headroom |
| Transient behavior | TBD | at #8: far-end voltage during the same 30 s 3-axis load as #2, run on the untethered chain; the #2 voltage gates apply unchanged |

Until every TBD is measured, the untethered chain is not used for
motion - bench PSU only.

## Pre-power checklist

Applies before the FIRST power-on of every new configuration, not
only at final assembly. Flash both Picos and the ESP32-CAM before
assembly (firmware/bridge_pico, firmware/pico, firmware/esp32cam)
and label the Picos BRIDGE and PAN-TILT - they are indistinguishable
once plugged in; connect only one at a time while flashing.

Supplies, checked standalone (everything else still unpowered):

- [ ] Bench PSU reads 7.40 V unloaded at its own terminals,
      polarity confirmed, current limit set (~1 A for bring-up).
- [ ] 5-6 V servo supply: voltage and polarity confirmed.
- [ ] ESP32-CAM supply: regulated 5.0 V, polarity confirmed.

Wiring, all power off:

- [ ] Bus chain order and ID labels match docs/assembly.md phase A,
      and the adapter's UART side is confirmed 3.3 V (see above).
- [ ] UART crossover both ways (Pico TX -> adapter RX, Pico RX ->
      adapter TX) and signal GND connected.
- [ ] PCA9685: SDA/SCL (GP4/GP5), VCC from Pico 3V3, GND shared,
      V+ from the 5-6 V supply, servo leads in the silkscreened
      column order.
- [ ] ESP32-CAM on its own regulated 5.0 V (5 V + GND pair).
- [ ] No 12 V source connected anywhere in the arm chain, and no
      servo being hot-plugged onto a live rail.

Then connect the supplies (arm PSU last) and follow
docs/power_check.md (voltage gates) before any motion command.
