#pragma once

#include <filesystem>
#include <optional>
#include <string_view>

#include "core/profile_version.h"
#include "vision/detection.h"

namespace arm {

struct HsvRangesProfile {
  std::optional<int> profile_version;  // std::nullopt for legacy unversioned files.
  std::vector<ColorRange> colors;
};

// Read exported HSV ranges JSON (with optional profile_version).
// Results follow defaultColors() label order. Invalid input or I/O errors
// throw std::runtime_error.
HsvRangesProfile parseHsvRangesProfile(std::string_view json);
HsvRangesProfile loadHsvRangesProfile(const std::filesystem::path& path);

std::vector<ColorRange> parseHsvRanges(std::string_view json);
std::vector<ColorRange> loadHsvRanges(const std::filesystem::path& path);

}  // namespace arm
