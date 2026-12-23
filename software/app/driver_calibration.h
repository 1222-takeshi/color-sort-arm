#pragma once

#include <array>
#include <filesystem>
#include <optional>
#include <string_view>

#include "app/arm_driver.h"
#include "core/profile_version.h"

namespace arm {

struct DriverCalibration {
  std::optional<int> profile_version;  // std::nullopt for legacy unversioned files.
  std::array<JointCalibration, 5> joints{};  // ID n is at index n - 1.
  int closed_steps = 0;
  int open_steps = 0;
  ArmParams arm_params{};
};

// Parse converter JSON with literal ASCII schema keys and joint names.
// Both functions throw std::runtime_error on invalid input or file errors.
DriverCalibration parseDriverCalibration(std::string_view json);
DriverCalibration loadDriverCalibration(const std::filesystem::path& path);

class Sts3215ArmDriver;

// Apply loaded calibration before connecting the driver.
void applyDriverCalibration(Sts3215ArmDriver& driver,
                            const DriverCalibration& calibration);

}  // namespace arm
