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
   <-> bus adapter share the UART signal ground wire. Do not tie
   the 7.4 V arm rail to the 5-6 V pan/tilt rail; the two servo
   systems are electrically separate.

## Arm bus (STS3215 x6)

| From | To | Detail |
|---|---|---|
| Bench PSU + | Adapter power in + | 7.40 V set unloaded, current limit ~1 A for bring-up (docs/power_check.md) |
| Bench PSU - | Adapter power in - | |
| Adapter bus port | Servo ID 1 (base) | 3-wire bus cable (GND / V+ / signal) |
| Servo chain | ID 1 -> 2 -> 3 -> 4 -> 5 -> 6 | daisy-chain in joint order: base, shoulder, elbow, wrist pitch, wrist roll, gripper |
| Bridge Pico GP0 (TX) | Adapter RX | crossover: TX goes to RX |
| Bridge Pico GP1 (RX) | Adapter TX | crossover: RX goes to TX |
| Bridge Pico GND | Adapter GND | signal reference |
| Bridge Pico USB | Host PC | appears as a CDC serial device; the host program opens it with --port |

Notes: keep the bus cable slack at each joint so full travel does
not pull connectors; route along the links, not across joint axes.
The adapter model and its pinout silkscreen are confirmed against
the physical unit at #5 acceptance.

## Pan-tilt mount (Pico + PCA9685)

| From | To | Detail |
|---|---|---|
| Pan-tilt Pico GP4 (SDA) | PCA9685 SDA | I2C0, 400 kHz |
| Pan-tilt Pico GP5 (SCL) | PCA9685 SCL | address 0x40 |
| Pan-tilt Pico GND | PCA9685 GND | shared ground (required) |
| 5-6 V servo supply + | PCA9685 V+ | separate supply, never the Pico |
| 5-6 V servo supply - | PCA9685 GND | |
| PCA9685 channel 0 | Pan servo | signal / V+ / GND per servo lead |
| PCA9685 channel 1 | Tilt servo | |
| Pan-tilt Pico USB | Host PC | power for the Pico + the pose command channel (firmware/pico) |

Servo range planning: pan +/-85 deg, tilt -75..+35 deg, tilt home
-45 deg (looking down at the workspace). Pulse mapping and limits
live in firmware/pan_tilt (host-tested).

## ESP32-CAM

| Item | Detail |
|---|---|
| Power | 5 V pin, from a regulated 5.0 V USB supply (adapter or power bank). Do not feed it from the 5-6 V servo rail unless that rail is set to exactly 5.0 V |
| Data | Wi-Fi only: /capture for the host program, /stream for viewing (firmware/esp32cam) |
| Cable exit | through the case's right-side notch (docs/esp32cam_case.md); leave a service loop so the tilt axis does not pull the cable at its limits |

## Pre-power checklist

- [ ] PSU reads 7.40 V unloaded at the adapter input (multimeter).
- [ ] No 12 V source connected anywhere in the arm chain.
- [ ] Bus chain order and ID labels match docs/assembly.md phase A.
- [ ] UART crossover verified (Pico TX -> adapter RX).
- [ ] PCA9685 V+ fed from the 5-6 V supply, Pico not powering servos.
- [ ] ESP32-CAM on its own regulated 5.0 V.
- [ ] Then follow docs/power_check.md (voltage gates) before any
      motion command.
