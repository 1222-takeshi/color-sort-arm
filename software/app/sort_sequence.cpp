#include "app/sort_sequence.h"

#include <array>
#include <cmath>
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

struct PlacedTarget {
  std::string label;
  std::pair<double, double> world_xy;
};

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

bool isPlacedTarget(const std::vector<PlacedTarget>& placed,
                    const std::string& label,
                    const std::pair<double, double>& world_xy) {
  for (const PlacedTarget& target : placed) {
    if (target.label != label) continue;
    const double dx = world_xy.first - target.world_xy.first;
    const double dy = world_xy.second - target.world_xy.second;
    if (std::hypot(dx, dy) <= kPlacedExclusionRadiusMm) return true;
  }
  return false;
}

void recordPlacedTarget(std::vector<PlacedTarget>& placed,
                        const std::string& label,
                        const std::pair<double, double>& world_xy) {
  for (const PlacedTarget& target : placed) {
    if (target.label == label && target.world_xy == world_xy) return;
  }
  placed.push_back({label, world_xy});
}

// Move the tip to a position (tool pointing straight down).
// Treat invalid IK input as an unreachable target for the sequence.
void moveTo(ArmDriver& driver, double x, double y, double z,
            const ArmParams& params, bool* motion_started = nullptr) {
  JointAngles angles;
  try {
    angles = solveIk(x, y, z, kToolDown, ElbowMode::kUp, params);
  } catch (const std::invalid_argument& e) {
    throw UnreachableError(e.what());
  }
  if (motion_started) *motion_started = true;
  driver.moveJoints(angles);
}

bool pickAndPlaceImpl(ArmDriver& driver, const std::string& label,
                      const std::pair<double, double>& world_xy,
                      const ArmParams& params,
                      std::pair<double, double>* placed_xy,
                      bool* motion_started) {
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
    moveTo(driver, x, y, kGraspZ + kApproachLift, params, motion_started);
    driver.setGripper(1.0);
    moveTo(driver, x, y, kGraspZ, params, motion_started);
    driver.setGripper(0.0);
    moveTo(driver, x, y, kGraspZ + kApproachLift, params, motion_started);
    // Step boundary between the pick and place phases.
    if (interruptRequested()) throw InterruptedError();
    // Place: above the spot -> descend -> release -> retreat.
    moveTo(driver, place[0], place[1], place[2] + kApproachLift, params,
           motion_started);
    moveTo(driver, place[0], place[1], place[2], params, motion_started);
    driver.setGripper(1.0);
    moveTo(driver, place[0], place[1], place[2] + kApproachLift, params,
           motion_started);
  } catch (const UnreachableError& e) {
    std::cerr << "warning: unreachable, skipping (" << label << " @ " << x
              << ", " << y << "): " << e.what() << "\n";
    return false;
  }
  std::cout << "done: " << label << " from (" << x << ", " << y
            << ") to its placement spot\n";
  if (placed_xy) *placed_xy = {place[0], place[1]};
  return true;
}

struct CycleOutcome {
  int done = 0;
  bool had_sortable = false;
};

CycleOutcome runSortingWithPlaced(
    const std::vector<Detection>& detections, const PlaneCalibration& calib,
    ArmDriver& driver, const ArmParams& params,
    const std::vector<PlacedTarget>& excluded_placed,
    std::vector<PlacedTarget>* newly_placed) {
  std::cout << detections.size() << " object(s) detected\n";
  CycleOutcome outcome;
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
    if (isPlacedTarget(excluded_placed, det.label, world_xy)) {
      std::cout << "skipping placed: " << det.label << " @ mm("
                << world_xy.first << ", " << world_xy.second << ")\n";
      continue;
    }
    std::pair<double, double> placed_xy;
    bool motion_started = false;
    const bool placed = pickAndPlaceImpl(driver, det.label, world_xy, params,
                                         &placed_xy, &motion_started);
    if (placed || motion_started) outcome.had_sortable = true;
    if (placed) {
      ++outcome.done;
      if (newly_placed) recordPlacedTarget(*newly_placed, det.label, placed_xy);
    }
  }
  return outcome;
}

}  // namespace

std::optional<std::pair<double, double>> placePosition(
    const std::string& label) {
  const auto it = placePoses().find(label);
  if (it == placePoses().end()) return std::nullopt;
  return std::pair<double, double>{it->second[0], it->second[1]};
}

// Pick one object and carry it to the placement spot for its color.
// Returns true on success.
bool pickAndPlace(ArmDriver& driver, const std::string& label,
                  const std::pair<double, double>& world_xy,
                  const ArmParams& params) {
  return pickAndPlaceImpl(driver, label, world_xy, params, nullptr, nullptr);
}

// Run the sorting for one set of detections; returns the number of
// objects processed.
int runSorting(const std::vector<Detection>& detections,
               const PlaneCalibration& calib, ArmDriver& driver,
               const ArmParams& params) {
  return runSortingWithPlaced(detections, calib, driver, params, {}, nullptr)
      .done;
}

int runSortingCycles(int cycles, const DetectionProvider& provider,
                     const PlaneCalibration& calib, ArmDriver& driver,
                     const ArmParams& params, SortingRunReport* report) {
  if (cycles <= 0) throw std::invalid_argument("cycles must be positive");
  SortingRunReport result;
  std::vector<PlacedTarget> excluded_placed;
  for (int i = 0; i < cycles; ++i) {
    if (interruptRequested()) throw InterruptedError();
    const auto detections = provider();
    if (interruptRequested()) throw InterruptedError();
    ++result.cycles_run;
    std::vector<PlacedTarget> newly_placed;
    const CycleOutcome outcome = runSortingWithPlaced(
        detections, calib, driver, params, excluded_placed, &newly_placed);
    if (interruptRequested()) throw InterruptedError();
    result.objects_sorted += outcome.done;
    for (const PlacedTarget& target : newly_placed) {
      recordPlacedTarget(excluded_placed, target.label, target.world_xy);
    }
    if (!outcome.had_sortable) {
      result.stop_reason = CycleStopReason::kNoSortableObjects;
      std::cout << "cycle " << result.cycles_run
                << ": no sortable objects; stopping\n";
      break;
    }
  }
  if (report) *report = result;
  return result.objects_sorted;
}

}  // namespace arm
