#include "app/sort_sequence.h"

#include <array>
#include <iostream>
#include <map>
#include <stdexcept>

#include "core/ik.h"

namespace arm {
namespace {

// Sequence parameters (provisional; tune on the real hardware/layout).
constexpr double kGraspZ = 20.0;        // gripper tip height when grasping [mm]
constexpr double kApproachLift = 60.0;  // extra height above a target [mm]
constexpr double kPlaceZ = 45.0;        // tip height when placing [mm]
constexpr double kToolDown = -90.0;     // tool pitch for pick/place [degrees]

// Placement spots per color, work-plane coordinates [mm].
const std::map<std::string, std::array<double, 3>>& placePoses() {
  static const std::map<std::string, std::array<double, 3>> kPoses = {
      {"red", {140.0, -90.0, kPlaceZ}},
      {"blue", {140.0, 90.0, kPlaceZ}},
      {"green", {110.0, -110.0, kPlaceZ}},
      {"yellow", {110.0, 110.0, kPlaceZ}},
  };
  return kPoses;
}

// Move the tip to a position (tool pointing straight down).
// Treat invalid IK input as an unreachable target for the sequence.
void moveTo(ArmDriver& driver, double x, double y, double z,
            const ArmParams& params) {
  JointAngles angles;
  try {
    angles = solveIk(x, y, z, kToolDown, ElbowMode::kUp, params);
  } catch (const std::invalid_argument& e) {
    throw UnreachableError(e.what());
  }
  driver.moveJoints(angles);
}

}  // namespace

// Pick one object and carry it to the placement spot for its color.
// Returns true on success.
bool pickAndPlace(ArmDriver& driver, const std::string& label,
                  const std::pair<double, double>& world_xy,
                  const ArmParams& params) {
  const auto it = placePoses().find(label);
  if (it == placePoses().end()) {
    std::cerr << "warning: no placement spot defined for color: " << label
              << "\n";
    return false;
  }
  const double x = world_xy.first;
  const double y = world_xy.second;
  const auto& place = it->second;
  try {
    // Pick: above -> open -> descend -> grasp -> lift.
    moveTo(driver, x, y, kGraspZ + kApproachLift, params);
    driver.setGripper(1.0);
    moveTo(driver, x, y, kGraspZ, params);
    driver.setGripper(0.0);
    moveTo(driver, x, y, kGraspZ + kApproachLift, params);
    // Step boundary between the pick and place phases.
    if (interruptRequested()) throw InterruptedError();
    // Place: above the spot -> descend -> release -> retreat.
    moveTo(driver, place[0], place[1], place[2] + kApproachLift, params);
    moveTo(driver, place[0], place[1], place[2], params);
    driver.setGripper(1.0);
    moveTo(driver, place[0], place[1], place[2] + kApproachLift, params);
  } catch (const UnreachableError& e) {
    std::cerr << "warning: unreachable, skipping (" << label << " @ " << x
              << ", " << y << "): " << e.what() << "\n";
    return false;
  }
  std::cout << "done: " << label << " from (" << x << ", " << y
            << ") to its placement spot\n";
  return true;
}

// Run the sorting for one set of detections; returns the number of
// objects processed.
int runSorting(const std::vector<Detection>& detections,
               const PlaneCalibration& calib, ArmDriver& driver,
               const ArmParams& params) {
  std::cout << detections.size() << " object(s) detected\n";
  int done = 0;
  for (const Detection& det : detections) {
    if (interruptRequested()) throw InterruptedError();
    std::pair<double, double> world_xy;
    try {
      world_xy = calib.pixelToWorld(det.centroid_px.x, det.centroid_px.y);
    } catch (const std::exception& e) {
      std::cerr << "warning: invalid detection, skipping (" << det.label
                << "): " << e.what() << "\n";
      continue;
    }
    std::cout << "detected: " << det.label << " @ px(" << det.centroid_px.x
              << ", " << det.centroid_px.y << ") -> mm(" << world_xy.first
              << ", " << world_xy.second << ")\n";
    if (pickAndPlace(driver, det.label, world_xy, params)) ++done;
  }
  return done;
}

int runSortingCycles(int cycles, const DetectionProvider& provider,
                     const PlaneCalibration& calib, ArmDriver& driver,
                     const ArmParams& params) {
  if (cycles <= 0) throw std::invalid_argument("cycles must be positive");
  int done = 0;
  for (int i = 0; i < cycles; ++i) {
    if (interruptRequested()) throw InterruptedError();
    const auto detections = provider();
    if (interruptRequested()) throw InterruptedError();
    done += runSorting(detections, calib, driver, params);
  }
  return done;
}

}  // namespace arm
