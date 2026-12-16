# Pan-tilt firmware (Raspberry Pi Pico + PCA9685)

Minimal firmware that drives the ESP32-CAM pan-tilt mount: it holds a
camera pose and takes pose commands over USB serial. Command parsing,
angle limits and pulse mapping live in `../pan_tilt/` and are unit-tested
on the host:

```sh
cmake -S ../pan_tilt -B build-host && cmake --build build-host
ctest --test-dir build-host --output-on-failure
```

## Boot behavior

The firmware boots into **HOLD** at the home pose (pan 0, tilt -45) and
asserts both axes every cycle. It does not sweep unless told to.

Why: the host's camera calibration assumes one pose, so the camera must
stay at a fixed, reproducible one. Send `HOME` to return to it after any
other command. The pose is not saved across a reset.

## Serial commands

Open the Pico's USB serial port and send one command per line, ending in
`\n` (`\r` is ignored). Commands are **uppercase-only**; separate arguments
with spaces or tabs. Angles are in degrees.

| Command | Effect |
|---|---|
| `POSE <pan> <tilt>` | Set both axes and HOLD |
| `PAN <deg>` | Set pan and HOLD; tilt unchanged |
| `TILT <deg>` | Set tilt; a running sweep continues |
| `HOME` | Pan 0, tilt -45, HOLD |
| `SWEEP ON` | Sweep pan from its current angle; tilt unchanged |
| `SWEEP OFF` | HOLD at the pan angle where the sweep stopped |
| `GET` | Reply `POSE <pan> <tilt>`, one decimal |

- Out-of-range angles are clamped to the axis limits, and `GET` reports
  the clamped values. These are commanded angles, not measured ones.
- A successful command has no reply except `GET`. An unknown or malformed
  line, or one longer than 64 characters, replies `ERR` and leaves the
  pose unchanged. Blank lines are ignored.

## Wiring

| Connection | Pins |
|---|---|
| Pico I2C0 -> PCA9685 | GP4 = SDA, GP5 = SCL, address 0x40 |
| Pan servo | PCA9685 channel 0 |
| Tilt servo | PCA9685 channel 1 |
| Servo power | 5-6 V supply into PCA9685 V+ (not the Pico 5 V pin) |
| Grounds | Pico GND and servo supply GND common |

## Build and flash

Use a complete Arm GCC toolchain with a C library (the Arm GNU
Toolchain release works; a binutils-only or newlib-less install fails
at link time with missing -lc/-lg).

```sh
PICO_SDK_PATH=~/pico/pico-sdk cmake -S . -B build
cmake --build build
# Hold BOOTSEL while plugging in the Pico, then copy the UF2:
cp build/pan_tilt_pico.uf2 /Volumes/RPI-RP2/
```

## Behavior and safety

- Angles are clamped to the per-axis limits in `../pan_tilt/pan_tilt.h`
  (pan +/-85 deg, tilt -75..+35 deg) before any pulse is emitted, and
  pulses are clamped to 600..2400 us.
- If the PCA9685 does not answer on I2C, the onboard LED blinks and init
  is retried once per second; no pulses are emitted and no commands are
  processed in that state.
- Every I2C write is bounded by `i2c_write_timeout_us()` at 2 ms. A write
  is 140 us on the wire at 400 kHz (560 us at 100 kHz) and the PCA9685
  never clock-stretches, so 2 ms is ~14x the real time yet a stuck bus
  costs at most 4 ms per 20 ms cycle (two axes) instead of hanging.
- If pose writes fail at runtime (cable pulled, chip browned out), the
  onboard LED stays solid on. Writes keep being retried each cycle; once
  they succeed the PCA9685 is re-initialised and the LED goes off.
- Host tests: `cmake -S firmware/pan_tilt -B build && cmake --build build
  && ctest --test-dir build` (includes `pca9685_tests`, a fake-bus test of
  the driver and fault latch).
- First power-up: run the servos unloaded (horns off), confirm the center
  at boot, then send `SWEEP ON` to confirm the sweep direction before
  attaching the camera holder.
