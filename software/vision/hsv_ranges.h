#pragma once

#include <filesystem>
#include <string_view>

#include "vision/detection.h"

namespace arm {

// Read the bare final_hsv_ranges object from an ESP32-CAM acceptance record.
// Results follow defaultColors() label order. Invalid input or I/O errors
// throw std::runtime_error.
std::vector<ColorRange> parseHsvRanges(std::string_view json);
std::vector<ColorRange> loadHsvRanges(const std::filesystem::path& path);

}  // namespace arm
