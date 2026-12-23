// Planar calibration.
//
// Computes a homography from 4 point correspondences (known points on the
// work plane and their pixel positions in the image) and converts between
// pixel coordinates [px] and work-plane coordinates [mm] in both
// directions. The homography and the source correspondences can be saved
// to and loaded from a plain-text file.
#pragma once

#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "core/profile_version.h"

namespace arm {

class PlaneCalibration {
 public:
  // Optional profile version loaded from or written to file; std::nullopt
  // denotes a legacy unversioned file.
  std::optional<int> profile_version;
  // 3x3 homography, pixel -> world (mm), row-major.
  std::array<std::array<double, 3>, 3> homography{};
  std::vector<std::pair<double, double>> pixel_points;
  std::vector<std::pair<double, double>> world_points;

  // Compute the homography from exactly 4 correspondences.
  // pixel_points and world_points must be in matching order.
  // Throws std::invalid_argument unless both lists have exactly 4 points.
  static PlaneCalibration compute(
      const std::vector<std::pair<double, double>>& pixel_points,
      const std::vector<std::pair<double, double>>& world_points);

  // Convert a pixel coordinate (u, v) to a work-plane coordinate (x, y).
  // Both conversions throw std::invalid_argument for non-finite inputs and
  // std::runtime_error for near-zero denominators or non-finite calculations.
  std::pair<double, double> pixelToWorld(double u, double v) const;
  // Convert a work-plane coordinate (x, y) [mm] to a pixel coordinate.
  // Also throws std::runtime_error if the homography is singular.
  std::pair<double, double> worldToPixel(double x, double y) const;
  // Batch version of pixelToWorld.
  std::vector<std::pair<double, double>> pixelsToWorld(
      const std::vector<std::pair<double, double>>& points) const;

  // Save/load in the plain-text format described in calibration.cpp.
  void save(const std::string& path) const;
  // Requires one homography and both point sections, each with the four
  // correspondences produced by compute(). Section order is flexible and
  // '#' comments are allowed. Invalid files throw std::runtime_error.
  static PlaneCalibration load(const std::string& path);
};

}  // namespace arm
