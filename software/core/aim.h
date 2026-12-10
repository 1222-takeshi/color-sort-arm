#pragma once

namespace arm {

struct CameraMount {
  double x_mm;
  double y_mm;
  double z_mm;
  double forward_azimuth_deg;
};

struct AimResult {
  double pan_deg = 0.0;
  double tilt_deg = 0.0;
  bool reachable = false;
};

// Aim at (target_x_mm, target_y_mm, 0) from the mount's optical origin.
// The work-plane frame is right-handed with +Z up. Azimuth increases from
// +X toward +Y (counterclockwise viewed from above). Pan is the signed
// offset from the forward azimuth, positive to the camera's left when
// looking along its forward direction. Tilt is elevation from horizontal,
// negative toward the work plane for a camera above it.
//
// The angles are in degrees, in POSE <pan> <tilt> order. At the servo
// centers, pan zero is assumed to face the supplied forward azimuth and
// tilt zero is assumed to point horizontally. Confirm these physical zero
// directions and the pan sign at the Issue #9 fit check. Firmware HOME
// commands tilt -45 degrees.
//
// Reachability uses inclusive firmware axis limits. Out-of-range angles
// are returned unclamped. Nonfinite inputs and targets with no horizontal
// displacement return an unreachable result with zero angles.
AimResult solveAim(const CameraMount& mount, double target_x_mm,
                   double target_y_mm);

}  // namespace arm
