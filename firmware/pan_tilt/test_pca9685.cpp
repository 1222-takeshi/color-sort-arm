// Host-side tests for the PCA9685 driver core (firmware/pico/pca9685_driver.h)
// using a fake I2C bus: failure propagation, timeout bound, fault latch.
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
  int fail_ret = -2;    // PICO_ERROR_TIMEOUT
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
  CHECK(bus.writes == 5);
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
  for (int ret : {-1, -2, 0}) {  // NAK, timeout, short write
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
  for (int n = 0; n < 5; ++n) {
    FakeBus bus;
    bus.fail_after = n;
    pca9685::Driver<FakeBus> pwm(bus);
    CHECK(!pwm.init());
    CHECK(bus.writes == n + 1);
  }
}

void testFaultLatch() {
  pca9685::FaultLatch fault;
  int reinits = 0;
  bool reinit_ok = true;
  auto reinit = [&] {
    ++reinits;
    return reinit_ok;
  };
  CHECK(!fault.update(true, reinit));  // healthy: no re-init
  CHECK(reinits == 0);
  CHECK(fault.update(false, reinit));  // failure latches
  CHECK(fault.update(false, reinit));  // stays latched, no re-init attempt
  CHECK(reinits == 0);
  reinit_ok = false;
  CHECK(fault.update(true, reinit));  // writes ok but init fails: still faulted
  CHECK(reinits == 1);
  reinit_ok = true;
  CHECK(!fault.update(true, reinit));  // recovers once init succeeds
  CHECK(reinits == 2);
  CHECK(!fault.update(true, reinit));
  CHECK(reinits == 2);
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
