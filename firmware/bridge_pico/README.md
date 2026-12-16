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
  At each toggle, the firmware checks the counter for drops from either
  ring buffer since the previous toggle (or since startup for the first
  one). If the counter is nonzero, the firmware clears it and adds 100 ms
  to the previous deadline. Otherwise it adds 1 s. The scheduled full
  cycle is 2 s without drops. An isolated drop schedules one 100 ms on or
  off phase after the next toggle. A drop in every short phase sustains a
  200 ms scheduled cycle (5 Hz). The firmware checks the deadline after
  forwarding, so a slow pass can delay a toggle.
- UART RX hardware errors are counted from the PL011 data register
  flags (framing, parity, break, overrun; parity cannot occur with the
  8N1 format but is counted for completeness). The flagged byte is still
  forwarded unchanged: the bridge stays transparent and the host
  validates checksums. At a toggle, if any UART error was seen since the
  previous toggle, the next phase is 50 ms instead of 100 ms (UART errors
  take priority over ring drops), so a 50 ms phase means a UART error and
  a 100 ms phase means a ring-buffer drop. Counts are per character with
  a flag (a break counts as both break and framing; one overrun flag can
  cover several lost characters), so they are event counts, not byte
  counts. Per-kind lifetime totals live in RAM (`g_faults`, readable with
  a debugger) and are deliberately not sent over USB: adding anything to
  the CDC stream would corrupt the servo packets, and a side channel
  would be a host protocol change. Host code that wants to detect line
  noise still sees it as checksum failures in `sts::StreamParser`.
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
