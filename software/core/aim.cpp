#include "core/aim.h"

#include <cmath>

namespace arm {
namespace {

constexpr double kRadToDeg = 180.0 / 3.14159265358979323846;

// Axis limits mirrored from firmware/pan_tilt/pan_tilt.h.
constexpr double kPanMinDeg = -85.0;
constexpr double kPanMaxDeg = 85.0;
constexpr double kTiltMinDeg = -75.0;
constexpr double kTiltMaxDeg = 35.0;

}  // namespace

AimResult solveAim(const CameraMount& mount, double target_x_mm,
                   double target_y_mm) {
  const double dx = target_x_mm - mount.x_mm;
  const double dy = target_y_mm - mount.y_mm;
  const double range = std::hypot(dx, dy);
  if (range == 0.0 || !std::isfinite(range) || !std::isfinite(mount.z_mm) ||
      !std::isfinite(mount.forward_azimuth_deg)) {
    return {};
  }

  const double azimuth = std::atan2(dy, dx) * kRadToDeg;
  const double forward = std::remainder(mount.forward_azimuth_deg, 360.0);
  const double pan = std::remainder(azimuth - forward, 360.0);
  const double tilt = std::atan2(-mount.z_mm, range) * kRadToDeg;
  return {pan, tilt, pan >= kPanMinDeg && pan <= kPanMaxDeg &&
                         tilt >= kTiltMinDeg && tilt <= kTiltMaxDeg};
}

}  // namespace arm
