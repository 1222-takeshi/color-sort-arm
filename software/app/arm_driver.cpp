#include "app/arm_driver.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <stdexcept>

namespace arm {

int angleToSteps(double angle_deg, const JointCalibration& calibration) {
  const double direction = calibration.sign_flip ? -1.0 : 1.0;
  const long steps =
      std::lround(calibration.reference_steps +
                  direction * angle_deg * kStepsPerRevolution / 360.0);
  return static_cast<int>(
      std::max(0L, std::min(static_cast<long>(kStepsPerRevolution - 1), steps)));
}

double stepsToAngle(int steps, const JointCalibration& calibration) {
  const int direction = calibration.sign_flip ? -1 : 1;
  return direction * (steps - calibration.reference_steps) * 360.0 /
         kStepsPerRevolution;
}

const char* gripperCloseOutcomeName(GripperCloseOutcome outcome) {
  switch (outcome) {
    case GripperCloseOutcome::kReachedClosed:
      return "reached_closed";
    case GripperCloseOutcome::kStoppedShort:
      return "stopped_short";
  }
  return "unknown";
}

ArmState::ArmState() {
  for (const auto& entry : jointIds()) joints[entry.first] = 0.0;
}

void StubArmDriver::connect() {
  connected = true;
  last_gripper_close_outcome_.reset();
  command_log.push_back("connect");
  std::cout << "[stub] connect\n";
}

void StubArmDriver::disconnect() {
  connected = false;
  last_gripper_close_outcome_.reset();
  command_log.push_back("disconnect");
  std::cout << "[stub] disconnect\n";
}

void ArmDriver::validateJointAngles(const JointAngles& angles) {
  if (!std::isfinite(angles.base) || !std::isfinite(angles.shoulder) ||
      !std::isfinite(angles.elbow) || !std::isfinite(angles.wrist)) {
    throw std::invalid_argument("moveJoints angles must be finite");
  }
}

void StubArmDriver::moveJoints(const JointAngles& angles) {
  validateJointAngles(angles);
  state_.joints["base"] = angles.base;
  state_.joints["shoulder"] = angles.shoulder;
  state_.joints["elbow"] = angles.elbow;
  state_.joints["wrist_pitch"] = angles.wrist;
  char buf[160];
  std::snprintf(buf, sizeof(buf),
                "move base=%.1f shoulder=%.1f elbow=%.1f wrist=%.1f",
                angles.base, angles.shoulder, angles.elbow, angles.wrist);
  command_log.emplace_back(buf);
  std::cout << "[stub] " << buf << "\n";
}

void StubArmDriver::setWristRoll(double angle_deg) {
  if (!std::isfinite(angle_deg)) {
    throw std::invalid_argument("setWristRoll angle must be finite");
  }
  state_.joints["wrist_roll"] = angle_deg;
  char buf[64];
  std::snprintf(buf, sizeof(buf), "wrist_roll=%.1f", angle_deg);
  command_log.emplace_back(buf);
  std::cout << "[stub] " << buf << "\n";
}

void StubArmDriver::setGripper(double open_fraction) {
  if (!std::isfinite(open_fraction)) {
    throw std::invalid_argument("setGripper open fraction must be finite");
  }
  open_fraction = std::max(0.0, std::min(1.0, open_fraction));
  const bool closing = open_fraction < state_.gripper_open;
  state_.gripper_open = open_fraction;
  state_.joints["gripper"] = open_fraction * 90.0;  // virtual opening angle
  if (closing || open_fraction == 0.0) {
    last_gripper_close_outcome_ = GripperCloseOutcome::kReachedClosed;
  } else {
    last_gripper_close_outcome_.reset();
  }
  char buf[64];
  std::snprintf(buf, sizeof(buf), "gripper=%.2f", open_fraction);
  command_log.emplace_back(buf);
  std::cout << "[stub] " << buf << "\n";
}

std::optional<GripperCloseOutcome> StubArmDriver::lastGripperCloseOutcome()
    const {
  return last_gripper_close_outcome_;
}

ArmState StubArmDriver::readState() { return state_; }

}  // namespace arm
