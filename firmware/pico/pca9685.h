#pragma once
// Minimal PCA9685 driver for the Pico (I2C, 16-channel PWM controller).
// Only what the pan-tilt mount needs: init at a fixed PWM frequency and
// set one channel's pulse by its off-count. The logic lives in
// pca9685_driver.h (host-tested); this file binds it to the Pico SDK.
//
// Every write uses i2c_write_timeout_us(), so a stuck or absent bus makes
// the call fail after pca9685::kWriteTimeoutUs instead of hanging the
// firmware inside i2c_write_blocking().
#include <cstddef>
#include <cstdint>

#include "hardware/i2c.h"
#include "pca9685_driver.h"
#include "pico/stdlib.h"

class PicoI2cBus {
 public:
  explicit PicoI2cBus(i2c_inst_t* i2c) : i2c_(i2c) {}

  // Returns bytes written; negative on NAK (PICO_ERROR_GENERIC) or timeout
  // (PICO_ERROR_TIMEOUT).
  int write(uint8_t address, const uint8_t* data, int len) {
    return i2c_write_timeout_us(i2c_, address, data, static_cast<size_t>(len),
                                false, pca9685::kWriteTimeoutUs);
  }
  void delayUs(uint32_t us) { busy_wait_us(us); }

 private:
  i2c_inst_t* i2c_;
};

class Pca9685 {
 public:
  static constexpr uint8_t kDefaultAddress =
      pca9685::Driver<PicoI2cBus>::kDefaultAddress;

  explicit Pca9685(i2c_inst_t* i2c, uint8_t address = kDefaultAddress)
      : bus_(i2c), driver_(bus_, address) {}
  Pca9685(const Pca9685&) = delete;  // driver_ refers to bus_
  Pca9685& operator=(const Pca9685&) = delete;

  bool init(double freq_hz = 50.0) { return driver_.init(freq_hz); }
  bool setOffCount(uint8_t channel, int off_count) {
    return driver_.setOffCount(channel, off_count);
  }

 private:
  PicoI2cBus bus_;
  pca9685::Driver<PicoI2cBus> driver_;
};
