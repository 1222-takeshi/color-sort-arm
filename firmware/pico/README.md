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
- If PCA9685 initialization fails at boot, the onboard LED blinks and
  initialization is retried about once per second. The firmware starts
  processing commands and writing poses once initialization succeeds.
- Each `i2c_write_timeout_us()` call uses a 2 ms transaction timeout.
  The longest write takes about 140 µs on the wire at 400 kHz. A timeout
  resets the Pico I2C controller before the next transfer. The two pose
  writes have a combined timeout budget of 4 ms, and a recovery cycle
  budgets up to 13 ms for initialization, oscillator startup and pose writes.
- If either pose write fails at runtime, the onboard LED stays solid on.
  Each recovery cycle reinitializes the PCA9685 before sending the pose.
  The LED turns off once initialization and both pose writes succeed.
- First power-up: run the servos unloaded (horns off), confirm the center
  at boot, then send `SWEEP ON` to confirm the sweep direction before
  attaching the camera holder.
