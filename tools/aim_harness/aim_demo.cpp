#include <iomanip>
#include <iostream>
#include <limits>

#include "core/aim.h"

int main() {
  arm::CameraMount mount{};
  double target_x;
  double target_y;
  std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
  // Each input row contains mount x, y, z, forward azimuth, target x and y.
  while (std::cin >> mount.x_mm) {
    if (!(std::cin >> mount.y_mm >> mount.z_mm >> mount.forward_azimuth_deg >>
          target_x >> target_y)) {
      return 1;
    }
    const auto aim = arm::solveAim(mount, target_x, target_y);
    std::cout << aim.reachable << ' ' << aim.pan_deg << ' ' << aim.tilt_deg
              << '\n';
  }
  return std::cin.eof() ? 0 : 1;
}
