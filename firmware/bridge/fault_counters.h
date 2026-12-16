// Fault accounting for the Pico serial bridge (firmware/bridge_pico).
// Header-only and SDK-free so it is host-testable. It never touches the
// byte stream: faults are only counted here and surfaced on the LED, so
// the USB CDC stream stays the raw servo-bus bytes and no host protocol
// is added or changed.
//
// UART RX errors come from the PL011 data register (UARTDR) word: the
// received byte is bits 7:0 and the per-character error flags are
// bits 11:8. The Pico SDK's uart_getc() masks these away, so the
// firmware reads the register once and passes the whole word here.
#pragma once

#include <cstdint>

namespace bridge {

constexpr uint32_t kUartDrFramingError = 1u << 8;
constexpr uint32_t kUartDrParityError = 1u << 9;
constexpr uint32_t kUartDrBreakError = 1u << 10;
constexpr uint32_t kUartDrOverrunError = 1u << 11;
constexpr uint32_t kUartDrErrorMask = kUartDrFramingError |
                                      kUartDrParityError |
                                      kUartDrBreakError | kUartDrOverrunError;

// LED toggle periods (ms). Faults of both kinds switch the LED to a fast
// phase; UART errors are faster than ring-buffer drops so the cause is
// distinguishable by eye.
constexpr uint32_t kBlinkIdleMs = 1000;
constexpr uint32_t kBlinkDropMs = 100;
constexpr uint32_t kBlinkUartErrorMs = 50;

class FaultCounters {
 public:
  // Ring buffer full: one byte was discarded.
  void noteDrop() {
    ++drops_total_;
    drops_pending_ = true;
  }

  // Record the error flags of one UARTDR word. The byte itself is still
  // forwarded by the caller (the bridge is transparent; the host
  // validates checksums). Counts are per received character; a break
  // sets both the break and framing flags, and an overrun flag may cover
  // several lost characters, so these are event counts, not byte counts.
  void noteUartRx(uint32_t dr) {
    if ((dr & kUartDrErrorMask) == 0) return;
    if (dr & kUartDrFramingError) ++framing_;
    if (dr & kUartDrParityError) ++parity_;
    if (dr & kUartDrBreakError) ++break_;
    if (dr & kUartDrOverrunError) ++overrun_;
    uart_pending_ = true;
  }

  // Called at each LED toggle: returns the period to schedule and clears
  // the pending flags. Lifetime totals are kept (readable with a
  // debugger; not exposed on the wire).
  uint32_t takeBlinkPeriodMs() {
    const uint32_t period = uart_pending_    ? kBlinkUartErrorMs
                            : drops_pending_ ? kBlinkDropMs
                                             : kBlinkIdleMs;
    uart_pending_ = false;
    drops_pending_ = false;
    return period;
  }

  uint32_t drops() const { return drops_total_; }
  uint32_t framingErrors() const { return framing_; }
  uint32_t parityErrors() const { return parity_; }
  uint32_t breakErrors() const { return break_; }
  uint32_t overrunErrors() const { return overrun_; }

 private:
  uint32_t drops_total_ = 0;
  uint32_t framing_ = 0;
  uint32_t parity_ = 0;
  uint32_t break_ = 0;
  uint32_t overrun_ = 0;
  bool drops_pending_ = false;
  bool uart_pending_ = false;
};

}  // namespace bridge
