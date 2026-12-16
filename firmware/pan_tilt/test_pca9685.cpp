// Host-side tests for the PCA9685 driver core (firmware/pico/pca9685_driver.h)
// using a fake I2C bus to check failure propagation and recovery order.
#include <cstdio>
#include <vector>

#include "firmware/pico/pca9685_driver.h"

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

// Wire-time bound: derived from the bus speed, not guessed.
static_assert(pca9685::writeTimeUs(5, 400000) == 140, "5-byte write @400k");
static_assert(pca9685::writeTimeUs(5, 100000) == 560, "5-byte write @100k");
static_assert(pca9685::kWriteTimeoutUs > pca9685::writeTimeUs(5, 100000),
              "timeout above the slowest healthy write");

struct FakeBus {
  int fail_after = -1;  // writes >= this index fail; -1 = never
  int fail_ret = -2;    // Negative SDK error (NAK or timeout, depending on version).
  int writes = 0;
  uint32_t delays_us = 0;
  std::vector<std::vector<uint8_t>> log;

  int write(uint8_t, const uint8_t* data, int len) {
    const bool fail = fail_after >= 0 && writes >= fail_after;
    ++writes;
    if (fail) return fail_ret;
    log.emplace_back(data, data + len);
    return len;
  }
  void delayUs(uint32_t us) { delays_us += us; }
};

void testSuccess() {
  FakeBus bus;
  pca9685::Driver<FakeBus> pwm(bus);
  CHECK(pwm.init());
  const std::vector<std::vector<uint8_t>> init_writes = {
      {0x00, 0x10}, {0xFE, 121}, {0x00, 0x20}, {0x00, 0xA0}};
  CHECK(bus.log == init_writes);
  CHECK(bus.delays_us == 1000);
  CHECK(pwm.setOffCount(1, 307));
  // Channel 1 -> LED1_ON_L = 0x0A; off count 307 = 0x133.
  const std::vector<uint8_t> expect = {0x0A, 0x00, 0x00, 0x33, 0x01};
  CHECK(bus.log.back() == expect);
}

void testBadChannelNotWritten() {
  FakeBus bus;
  pca9685::Driver<FakeBus> pwm(bus);
  CHECK(!pwm.setOffCount(16, 100));
  CHECK(bus.writes == 0);
}

void testWriteFailureSurfaces() {
  for (int ret : {-1, -2, 0, 1}) {  // SDK errors and short data-NAK counts
    FakeBus bus;
    bus.fail_after = 0;
    bus.fail_ret = ret;
    pca9685::Driver<FakeBus> pwm(bus);
    CHECK(!pwm.setOffCount(0, 307));
    CHECK(!pwm.init());
    CHECK(bus.writes == 2);  // init stops at its first failed write
  }
}

void testInitFailsMidSequence() {
  for (int n = 0; n < 4; ++n) {
    FakeBus bus;
    bus.fail_after = n;
    pca9685::Driver<FakeBus> pwm(bus);
    CHECK(!pwm.init());
    CHECK(bus.writes == n + 1);
  }
}

void testFaultLatch() {
  FakeBus bus;
  pca9685::Driver<FakeBus> pwm(bus);
  pca9685::FaultLatch fault;
  auto update = [&] {
    return fault.update([&] { return pwm.init(); }, [&] {
      const bool pan_ok = pwm.setOffCount(0, 300);
      const bool tilt_ok = pwm.setOffCount(1, 307);
      return pan_ok && tilt_ok;
    });
  };
  CHECK(!update());
  CHECK(bus.writes == 2);  // Healthy cycles only write the pose.

  bus.fail_after = bus.writes;
  CHECK(update());
  CHECK(bus.writes == 4);  // Both axes are attempted.

  bus.fail_after = bus.writes + 2;  // Reinit fails at the wake write.
  CHECK(update());
  CHECK(bus.writes == 7);  // No pose writes after failed reinit.

  bus.fail_after = bus.writes + 5;  // Reinit and pan succeed, tilt fails.
  CHECK(update());
  CHECK(bus.writes == 13);

  bus.fail_after = -1;
  bus.log.clear();
  CHECK(!update());
  const std::vector<std::vector<uint8_t>> recovered_writes = {
      {0x00, 0x10}, {0xFE, 121}, {0x00, 0x20}, {0x00, 0xA0},
      {0x06, 0x00, 0x00, 0x2C, 0x01}, {0x0A, 0x00, 0x00, 0x33, 0x01}};
  CHECK(bus.log == recovered_writes);

  CHECK(!update());
  CHECK(bus.writes == 21);
}
}  // namespace

int main() {
  testSuccess();
  testBadChannelNotWritten();
  testWriteFailureSurfaces();
  testInitFailsMidSequence();
  testFaultLatch();
  std::printf("%d checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
