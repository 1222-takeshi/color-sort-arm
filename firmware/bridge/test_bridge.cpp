// Host tests for the bridge ring buffer. Assert-style, no dependencies.
#include <cstdio>

#include "firmware/bridge/fault_counters.h"
#include "firmware/bridge/ring_buffer.h"

namespace {
int g_checks = 0;
int g_failures = 0;
void report(bool ok, const char* expr, int line) {
  ++g_checks;
  if (!ok) {
    ++g_failures;
    std::printf("FAIL (line %d): %s\n", line, expr);
  }
}
#define CHECK(cond) report(static_cast<bool>(cond), #cond, __LINE__)

void testBasic() {
  bridge::RingBuffer<8> rb;
  uint8_t out = 0;
  CHECK(rb.empty() && rb.size() == 0);
  CHECK(!rb.pop(out));
  CHECK(rb.push(0x11) && rb.push(0x22));
  CHECK(rb.size() == 2);
  CHECK(rb.pop(out) && out == 0x11);
  CHECK(rb.pop(out) && out == 0x22);
  CHECK(rb.empty());
}

void testFullAndWrap() {
  bridge::RingBuffer<8> rb;  // usable capacity 7
  for (int i = 0; i < 7; ++i) CHECK(rb.push(static_cast<uint8_t>(i)));
  CHECK(rb.full());
  CHECK(!rb.push(0xFF));  // full: rejected, nothing overwritten
  uint8_t out = 0;
  for (int i = 0; i < 3; ++i) {
    CHECK(rb.pop(out) && out == i);
  }
  // Wrap the write position around the end of the array.
  for (int i = 7; i < 10; ++i) CHECK(rb.push(static_cast<uint8_t>(i)));
  CHECK(rb.full());
  for (int i = 3; i < 10; ++i) {
    CHECK(rb.pop(out) && out == i);
  }
  CHECK(rb.empty());
}

void testUartErrorFlagsMatchPl011Layout() {
  // PL011 UARTDR: data 7:0, FE 8, PE 9, BE 10, OE 11.
  CHECK(bridge::kUartDrFramingError == 0x100u);
  CHECK(bridge::kUartDrParityError == 0x200u);
  CHECK(bridge::kUartDrBreakError == 0x400u);
  CHECK(bridge::kUartDrOverrunError == 0x800u);
}

void testCleanBytesAreNotFaults() {
  bridge::FaultCounters f;
  for (uint32_t b = 0; b < 256; ++b) f.noteUartRx(b);  // data bits only
  CHECK(f.framingErrors() == 0 && f.parityErrors() == 0);
  CHECK(f.breakErrors() == 0 && f.overrunErrors() == 0);
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkIdleMs);
}

void testEachUartErrorIsCountedSeparately() {
  bridge::FaultCounters f;
  f.noteUartRx(0xFF | bridge::kUartDrFramingError);
  f.noteUartRx(0x00 | bridge::kUartDrParityError);
  f.noteUartRx(0x00 | bridge::kUartDrBreakError);
  f.noteUartRx(0x55 | bridge::kUartDrOverrunError);
  CHECK(f.framingErrors() == 1 && f.parityErrors() == 1);
  CHECK(f.breakErrors() == 1 && f.overrunErrors() == 1);
  // A break also raises framing on real hardware; both are counted.
  f.noteUartRx(bridge::kUartDrBreakError | bridge::kUartDrFramingError);
  CHECK(f.breakErrors() == 2 && f.framingErrors() == 2);
  CHECK(f.drops() == 0);  // UART errors are not ring drops
}

void testBlinkPeriodPrioritizesAndClears() {
  bridge::FaultCounters f;
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkIdleMs);
  f.noteDrop();
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkDropMs);
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkIdleMs);  // cleared
  f.noteUartRx(bridge::kUartDrOverrunError);
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkUartErrorMs);
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkIdleMs);
  f.noteDrop();
  f.noteUartRx(bridge::kUartDrFramingError);  // both pending: UART wins
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkUartErrorMs);
  CHECK(f.takeBlinkPeriodMs() == bridge::kBlinkIdleMs);
  // Lifetime totals survive clearing the pending flags.
  CHECK(f.drops() == 2 && f.overrunErrors() == 1 && f.framingErrors() == 1);
}
}  // namespace

int main() {
  testBasic();
  testFullAndWrap();
  testUartErrorFlagsMatchPl011Layout();
  testCleanBytesAreNotFaults();
  testEachUartErrorIsCountedSeparately();
  testBlinkPeriodPrioritizesAndClears();
  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) std::printf("ALL TESTS PASSED\n");
  return g_failures == 0 ? 0 : 1;
}
