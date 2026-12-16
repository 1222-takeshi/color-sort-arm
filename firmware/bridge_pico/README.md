# Pico serial bridge firmware (STS3215 bus)

Transparent USB-serial <-> UART bridge between the host PC and the
STS3215 servo bus, implementing issue #5 to the design in
`docs/pico_bridge_design.md`. The bridge forwards bytes only; all
framing and packet recovery live on the host (`software/proto`,
`sts::StreamParser`). The byte ring buffers are shared with the
host-tested code in `../bridge/`.

## Wiring

| Connection | Pins |
|---|---|
| Pico UART0 -> bus adapter | GP0 = TX, GP1 = RX, 1,000,000 baud 8N1 |
| Host | USB (CDC) |
| Servo power | 7.4 V rail per docs/power_check.md; never from the Pico |

The bus adapter handles the half-duplex servo bus; the Pico side is
plain full-duplex UART. Confirm the adapter's TX/RX crossover against
the adapter documentation at first wiring (issue #5 acceptance).

## Behavior notes

- The heartbeat LED first toggles after the initial forwarding pass.
  At each toggle, the firmware uses faults seen since the previous toggle
  (or since startup for the first one) to advance the previous deadline.
  The scheduled interval is 50 ms for a UART RX error, 100 ms for a drop
  from either ring buffer alone, and 1 s when neither occurred. An isolated
  fault schedules one short phase. Repeated UART errors in every phase
  sustain a scheduled 100 ms cycle (10 Hz), repeated ring drops alone give
  a 200 ms cycle (5 Hz), and the idle cycle is 2 s. The firmware checks the
  deadline after forwarding. A slow pass can delay a toggle and shorten
  the following visible phase as the schedule catches up.
- UART RX hardware errors are counted from the PL011 data register
  flags (framing, parity, break, overrun; parity cannot occur with the
  8N1 format but is counted for completeness). Each set flag increments
  its own total. The UART copies an overrun flag into the FIFO with the
  next character it can enqueue. One flag can cover several lost bytes,
  and reporting waits for that next character if traffic stops. Bytes
  with flags follow the usual forwarding path. Per-kind lifetime totals
  live in RAM (`g_faults`, readable with a debugger), and USB CDC carries
  the raw servo stream.
- The bridge enables USB CDC stdio and disables UART stdio. The SDK
  defaults to UART0 on the Pico, where the servo bus is wired. The
  `bridge_pico_stdio_config` host test checks both settings.
- Traffic model is request/response, so the polling pump is enough;
  this is not a sustained full-duplex 1 Mbps streaming design.

## Build and flash

Use a Pico SDK checkout with TinyUSB available through its submodule or
`PICO_TINYUSB_PATH`. Use a complete Arm GCC toolchain with a C library
(the Arm GNU Toolchain release works; a newlib-less install fails at
link time).

```sh
PICO_SDK_PATH=~/pico/pico-sdk cmake -S . -B build
cmake --build build
# Hold BOOTSEL while plugging in the Pico, then copy the UF2:
cp build/bridge_pico.uf2 /Volumes/RPI-RP2/
```
