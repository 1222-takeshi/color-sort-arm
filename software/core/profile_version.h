// Shared profile version constant and formatting for calibration artifacts.
#pragma once

#include <optional>
#include <string>

namespace arm {

inline constexpr int kCalibrationProfileVersion = 1;

inline std::string formatProfileVersion(std::optional<int> version) {
  return version ? std::to_string(*version) : "unversioned";
}

}  // namespace arm
