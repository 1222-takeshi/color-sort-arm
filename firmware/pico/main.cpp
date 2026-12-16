// Pan-tilt firmware for the ESP32-CAM mount (Raspberry Pi Pico).
//
// Wiring: I2C0 on GP4 (SDA) / GP5 (SCL) to the PCA9685 (address 0x40).
// Channel 0 = pan servo, channel 1 = tilt servo. Servo power (5-6 V) is
// fed to the PCA9685 V+ from a separate supply; the Pico shares GND with
// the PCA9685 and powers its VCC (logic) from 3V3. Behavior: boots holding the home pose (pan 0, looking down at
// the workspace) and takes pose commands over USB serial; the pan sweep is
// opt-in. Commands, limits and the pulse mapping live in firmware/pan_tilt
// (host-tested).
#include <cstdio>

#include "hardware/i2c.h"
#include "pca9685.h"
#include "pca9685_driver.h"
#include "pico/stdlib.h"

#include "firmware/pan_tilt/command_parser.h"
#include "firmware/pan_tilt/pan_tilt.h"

namespace {
constexpr double kPanHomeDeg = 0.0;
constexpr double kTiltHomeDeg = -45.0;   // look down at the workspace
constexpr double kPanSweepSpeed = 30.0;  // deg/s
constexpr int kStepMs = 20;              // 50 Hz update, matches PWM rate
// Bounds the serial reads per cycle so a flooding host cannot stall the
// servo updates.
constexpr int kMaxCharsPerCycle = 128;

// Angles are stored clamped, so GET reports what the servos are sent.
struct PoseState {
  double pan = kPanHomeDeg;
  double tilt = kTiltHomeDeg;
  bool sweeping = false;
};

// Each failing write costs at most pca9685::kWriteTimeoutUs; both axes are
// written per cycle, so a dead bus stalls a cycle by at most 2x that. The
// bound must stay well inside the 20 ms servo period.
static_assert(2 * pca9685::kWriteTimeoutUs <= kStepMs * 1000 / 4,
              "I2C timeouts must not eat the servo update period");

// Returns false if the write failed (NAK or timeout).
bool setAxis(Pca9685& pwm, int channel, double angle_deg,
             const pantilt::AxisConfig& axis) {
  const int pulse_us = pantilt::angleToPulseUs(angle_deg, axis);
  return pwm.setOffCount(static_cast<uint8_t>(channel),
                         pantilt::pulseUsToCounts(pulse_us));
}

// A command that sets pan (POSE, PAN, HOME) also ends a sweep; TILT does
// not. SWEEP OFF holds the pan angle where the sweep stopped.
void applyCommand(const pantilt::Command& command, PoseState& pose,
                  pantilt::Sweeper& sweeper) {
  using pantilt::clampAngle;
  using pantilt::CommandType;
  switch (command.type) {
    case CommandType::kSetPose:
      pose.pan = clampAngle(command.pan, pantilt::kPanConfig);
      pose.tilt = clampAngle(command.tilt, pantilt::kTiltConfig);
      pose.sweeping = false;
      break;
    case CommandType::kSetPan:
      pose.pan = clampAngle(command.pan, pantilt::kPanConfig);
      pose.sweeping = false;
      break;
    case CommandType::kSetTilt:
      pose.tilt = clampAngle(command.tilt, pantilt::kTiltConfig);
      break;
    case CommandType::kHome:
      pose = PoseState{};
      break;
    case CommandType::kSweep:
      if (command.sweep_on && !pose.sweeping) {
        // Start from the current pan angle so the servo does not jump.
        sweeper = pantilt::Sweeper(pantilt::kPanConfig, kPanSweepSpeed,
                                   pose.pan);
      }
      pose.sweeping = command.sweep_on;
      break;
    case CommandType::kGetPose:
      std::printf("POSE %.1f %.1f\n", pose.pan, pose.tilt);
      break;
    case CommandType::kError:
      std::printf("ERR\n");
      break;
  }
}
}  // namespace

int main() {
  stdio_init_all();
  i2c_init(i2c0, pca9685::kI2cBaudHz);
  gpio_set_function(4, GPIO_FUNC_I2C);
  gpio_set_function(5, GPIO_FUNC_I2C);
  gpio_pull_up(4);
  gpio_pull_up(5);

  Pca9685 pwm(i2c0);
  if (!pwm.init()) {
    // No PCA9685 answering: blink the LED so the failure is visible
    // without a serial console, and keep retrying once per second.
    const uint boot_led = PICO_DEFAULT_LED_PIN;
    gpio_init(boot_led);
    gpio_set_dir(boot_led, GPIO_OUT);
    while (true) {
      gpio_put(boot_led, 1);
      sleep_ms(200);
      gpio_put(boot_led, 0);
      sleep_ms(800);
      if (pwm.init()) break;
    }
  }

  // After a successful init the LED doubles as the runtime I2C fault
  // indicator: solid on while pose writes are failing, off when healthy.
  const uint led = PICO_DEFAULT_LED_PIN;
  gpio_init(led);
  gpio_set_dir(led, GPIO_OUT);
  gpio_put(led, 0);
  pca9685::FaultLatch fault;

  pantilt::CommandParser parser;
  PoseState pose;
  pantilt::Sweeper sweeper(pantilt::kPanConfig, kPanSweepSpeed, pose.pan);
  while (true) {
    for (int i = 0; i < kMaxCharsPerCycle; ++i) {
      const int c = getchar_timeout_us(0);
      if (c == PICO_ERROR_TIMEOUT) break;
      pantilt::Command command;
      if (parser.feed(static_cast<char>(c), &command)) {
        applyCommand(command, pose, sweeper);
      }
    }
    if (pose.sweeping) pose.pan = sweeper.update(kStepMs / 1000.0);
    // Re-assert both axes every cycle, so a transient I2C error on one
    // write cannot leave a servo uncommanded until reboot. Both writes are
    // always attempted (each is time-bounded); a failure latches the LED
    // and the chip is re-initialised once writes succeed again.
    const bool pan_ok = setAxis(pwm, pantilt::kPanChannel, pose.pan,
                                pantilt::kPanConfig);
    const bool tilt_ok = setAxis(pwm, pantilt::kTiltChannel, pose.tilt,
                                 pantilt::kTiltConfig);
    gpio_put(led, fault.update(pan_ok && tilt_ok, [&] { return pwm.init(); }));
    sleep_ms(kStepMs);
  }
}
