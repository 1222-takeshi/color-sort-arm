#pragma once
// SDK-free PCA9685 driver core, templated on a bus so it can be unit
// tested on the host (firmware/pan_tilt/test_pca9685.cpp). pca9685.h binds
// it to the Pico SDK I2C API. Register values follow the PCA9685 datasheet.
#include <cstdint>

namespace pca9685 {

constexpr uint32_t kI2cBaudHz = 400 * 1000;         // fast mode, set in main
constexpr uint32_t kI2cSlowestBaudHz = 100 * 1000;  // standard-mode fallback

// Wire time of one write of `payload_bytes` after the address byte: START +
// (address + payload) bytes at 9 bit-times each (8 data + ACK) + STOP,
// rounded up to whole microseconds.
constexpr uint32_t writeTimeUs(uint32_t payload_bytes, uint32_t baud_hz) {
  const uint32_t bits = 1 + 9 * (1 + payload_bytes) + 1;
  return (bits * 1000000u + baud_hz - 1) / baud_hz;
}

// Longest write the driver issues: register byte + 4 channel bytes.
constexpr uint32_t kMaxPayloadBytes = 5;

// Upper bound on one I2C write. The PCA9685 does not clock-stretch, so a
// healthy write takes only its wire time: 140 us at 400 kHz (560 us even at
// 100 kHz). 2 ms is >= 3.5x the slowest case and ~14x the real one, so
// jitter never trips it, yet a stuck bus (SDA/SCL held low, missing
// pull-ups, a dead chip) costs at most 2 ms instead of blocking forever.
constexpr uint32_t kWriteTimeoutUs = 2000;
static_assert(kWriteTimeoutUs >=
                  3 * writeTimeUs(kMaxPayloadBytes, kI2cSlowestBaudHz),
              "timeout must leave margin over the slowest wire time");
static_assert(kWriteTimeoutUs <=
                  20 * writeTimeUs(kMaxPayloadBytes, kI2cBaudHz),
              "timeout must stay close to the real wire time");

// Bus requirements:
//   int write(uint8_t addr, const uint8_t* data, int len)
//       returns len on success, anything else on NAK/timeout, and must not
//       block longer than kWriteTimeoutUs;
//   void delayUs(uint32_t us)
template <typename Bus>
class Driver {
 public:
  static constexpr uint8_t kDefaultAddress = 0x40;

  explicit Driver(Bus& bus, uint8_t address = kDefaultAddress)
      : bus_(bus), address_(address) {}

  // Set the PWM frequency (50 Hz for hobby servos) and enable
  // auto-increment. Returns false on any I2C error or timeout.
  bool init(double freq_hz = 50.0) {
    if (!writeReg(kMode1, 0x00)) return false;  // normal mode (not a reset)
    // Prescale can only be set while MODE1.SLEEP is on.
    const uint8_t prescale =
        static_cast<uint8_t>(25.0e6 / (4096.0 * freq_hz) - 1.0 + 0.5);
    if (!writeReg(kMode1, 0x10)) return false;  // sleep
    if (!writeReg(kPrescale, prescale)) return false;
    if (!writeReg(kMode1, 0x20)) return false;  // wake, auto-increment
    bus_.delayUs(1000);  // oscillator stabilisation after wake
    if (!writeReg(kMode1, 0xA0)) return false;  // restart + auto-increment
    return true;
  }

  // Set a channel fully on at count 0 and off at off_count (0..4095).
  // Returns false on a bad channel, I2C error or timeout.
  bool setOffCount(uint8_t channel, int off_count) {
    if (channel > 15) return false;
    if (off_count < 0) off_count = 0;
    if (off_count > 4095) off_count = 4095;
    const uint8_t base = static_cast<uint8_t>(kLed0OnL + 4 * channel);
    const uint8_t data[4] = {0x00, 0x00, static_cast<uint8_t>(off_count & 0xFF),
                             static_cast<uint8_t>((off_count >> 8) & 0x0F)};
    return writeBytes(base, data, 4);
  }

 private:
  static constexpr uint8_t kMode1 = 0x00;
  static constexpr uint8_t kPrescale = 0xFE;
  static constexpr uint8_t kLed0OnL = 0x06;

  bool writeReg(uint8_t reg, uint8_t value) {
    return writeBytes(reg, &value, 1);
  }
  bool writeBytes(uint8_t reg, const uint8_t* data, int len) {
    uint8_t buf[kMaxPayloadBytes];
    buf[0] = reg;
    for (int i = 0; i < len; ++i) buf[1 + i] = data[i];
    return bus_.write(address_, buf, len + 1) == len + 1;
  }

  Bus& bus_;
  uint8_t address_;
};

// Latches an I2C fault while writes fail so the firmware can surface it
// (main.cpp lights the LED). While faulted, a cycle whose writes all
// succeed first re-runs init(), because a chip that browned out or was
// hot-plugged has lost its prescale/MODE1 setup and would otherwise ACK
// writes yet emit no correct pulses. The fault clears only once init()
// succeeds.
class FaultLatch {
 public:
  template <typename ReinitFn>
  bool update(bool writes_ok, ReinitFn reinit) {
    if (!writes_ok) {
      faulted_ = true;
    } else if (faulted_ && reinit()) {
      faulted_ = false;
    }
    return faulted_;
  }
  bool faulted() const { return faulted_; }

 private:
  bool faulted_ = false;
};

}  // namespace pca9685
