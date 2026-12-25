#include "app/sort_sequence.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <thread>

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

struct PickAndPlacePlan {
  JointAngles pick_approach;
  JointAngles pick_grasp;
  JointAngles place_above;
  JointAngles place_drop;
  std::pair<double, double> place_xy;
};

// Solve one waypoint (tool pointing straight down).
// Treat invalid IK input as an unreachable target for the sequence.
JointAngles solvePose(const char* phase, double x, double y, double z,
                      const ArmParams& params) {
  try {
    return solveIk(x, y, z, kToolDown, ElbowMode::kUp, params);
  } catch (const UnreachableError& e) {
    throw UnreachableError(std::string(phase) + ": " + e.what());
  } catch (const std::invalid_argument& e) {
    throw UnreachableError(std::string(phase) + ": " + e.what());
  }
}

// Pre-solve all pick and place IK waypoints before issuing any motion.
PickAndPlacePlan planPickAndPlace(const std::pair<double, double>& world_xy,
                                  const std::array<double, 3>& place,
                                  const ArmParams& params) {
  const double x = world_xy.first;
  const double y = world_xy.second;
  PickAndPlacePlan plan;
  plan.pick_approach =
      solvePose("pick approach", x, y, kGraspZ + kApproachLift, params);
  plan.pick_grasp = solvePose("pick grasp", x, y, kGraspZ, params);
  plan.place_above = solvePose("place approach", place[0], place[1],
                               place[2] + kApproachLift, params);
  plan.place_drop =
      solvePose("place drop", place[0], place[1], place[2], params);
  plan.place_xy = {place[0], place[1]};
  return plan;
}

bool pickAndPlaceImpl(ArmDriver& driver, const std::string& label,
                      const std::pair<double, double>& world_xy,
                      const ArmParams& params, int cycle,
                      std::pair<double, double>* placed_xy,
                      bool* motion_started,
                      std::optional<std::string>* unreachable_reason,
                      std::optional<GripperCloseOutcome>* grasp_outcome) {
  const auto it = placePoses().find(label);
  if (it == placePoses().end()) {
    std::cerr << "warning: no placement spot defined for color: " << label
              << "\n";
    return false;
  }
  const double x = world_xy.first;
  const double y = world_xy.second;
  const auto& place = it->second;
  PickAndPlacePlan plan;
  try {
    plan = planPickAndPlace(world_xy, place, params);
  } catch (const UnreachableError& e) {
    std::cerr << "warning: unreachable, skipping (" << label << " @ " << x
              << ", " << y << "): " << e.what() << "\n";
    if (unreachable_reason) *unreachable_reason = e.what();
    return false;
  }
  try {
    // Pick: above -> open -> descend -> grasp -> lift.
    if (motion_started) *motion_started = true;
    driver.moveJoints(plan.pick_approach);
    driver.setGripper(1.0);
    driver.moveJoints(plan.pick_grasp);
    driver.setGripper(0.0);
    if (const auto outcome = driver.lastGripperCloseOutcome()) {
      if (grasp_outcome) *grasp_outcome = *outcome;
      if (cycle > 0) std::cout << "cycle " << cycle << " ";
      std::cout << "grasp: " << label << " @ mm(" << x << ", " << y
                << "): " << gripperCloseOutcomeName(*outcome) << "\n";
    }
    driver.moveJoints(plan.pick_approach);
    // Step boundary between the pick and place phases.
    if (interruptRequested()) throw InterruptedError();
    // Place: above the spot -> descend -> release -> retreat.
    driver.moveJoints(plan.place_above);
    driver.moveJoints(plan.place_drop);
    driver.setGripper(1.0);
    driver.moveJoints(plan.place_above);
  } catch (const UnreachableError& e) {
    std::cerr << "warning: motion failed (" << label << " @ " << x << ", "
              << y << "): " << e.what() << "\n";
    return false;
  }
  std::cout << "done: " << label << " from (" << x << ", " << y
            << ") to its placement spot\n";
  if (placed_xy) *placed_xy = plan.place_xy;
  return true;
}

struct CycleOutcome {
  int done = 0;
  bool had_sortable = false;
};

CycleOutcome runSortingWithPlaced(
    int cycle, const std::vector<Detection>& detections,
    const PlaneCalibration& calib, ArmDriver& driver, const ArmParams& params,
    const std::vector<PlacedTarget>& excluded_placed,
    std::vector<PlacedTarget>* newly_placed,
    std::vector<SkippedTarget>* skipped_unreachable,
    std::vector<GraspObservation>* grasp_observations) {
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
    std::optional<std::string> unreachable_reason;
    std::optional<GripperCloseOutcome> grasp_outcome;
    const bool placed =
        pickAndPlaceImpl(driver, det.label, world_xy, params, cycle, &placed_xy,
                         &motion_started, &unreachable_reason, &grasp_outcome);
    if (unreachable_reason && skipped_unreachable) {
      skipped_unreachable->push_back(
          {cycle, det.label, world_xy, *unreachable_reason});
    }
    if (grasp_outcome && grasp_observations) {
      grasp_observations->push_back(
          {cycle, det.label, world_xy, *grasp_outcome});
    }
    if (placed || motion_started) outcome.had_sortable = true;
    if (placed) {
      ++outcome.done;
      if (newly_placed) recordPlacedTarget(*newly_placed, det.label, placed_xy);
    }
  }
  return outcome;
}

void validateCycleOptions(const SortingCycleOptions& options) {
  if (options.settle_wait < std::chrono::milliseconds{0}) {
    throw std::invalid_argument("settle_wait must be non-negative");
  }
  if (options.settle_poll <= std::chrono::milliseconds{0}) {
    throw std::invalid_argument("settle_poll must be positive");
  }
  if (static_cast<bool>(options.clock.now) !=
      static_cast<bool>(options.clock.sleep_for)) {
    throw std::invalid_argument(
        "CycleClock must provide both now and sleep_for, or neither");
  }
}

void waitForSettle(const SortingCycleOptions& options) {
  if (options.settle_wait == std::chrono::milliseconds{0}) return;
  if (interruptRequested()) throw InterruptedError();
  const auto now_fn = options.clock.now
                          ? options.clock.now
                          : [] { return std::chrono::steady_clock::now(); };
  const auto sleep_fn = options.clock.sleep_for
                            ? options.clock.sleep_for
                            : [](std::chrono::milliseconds d) {
                                std::this_thread::sleep_for(d);
                              };
  const auto deadline = now_fn() + options.settle_wait;
  for (;;) {
    if (interruptRequested()) throw InterruptedError();
    const auto now = now_fn();
    if (now >= deadline) return;
    const auto remaining =
        std::chrono::ceil<std::chrono::milliseconds>(deadline - now);
    const auto step = std::min(options.settle_poll, remaining);
    sleep_fn(step);
    if (interruptRequested()) throw InterruptedError();
  }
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
  return pickAndPlaceImpl(driver, label, world_xy, params, 0, nullptr, nullptr,
                          nullptr, nullptr);
}

// Run the sorting for one set of detections; returns the number of
// objects processed.
int runSorting(const std::vector<Detection>& detections,
               const PlaneCalibration& calib, ArmDriver& driver,
               const ArmParams& params) {
  return runSortingWithPlaced(1, detections, calib, driver, params, {}, nullptr,
                              nullptr, nullptr)
      .done;
}

int runSortingCycles(int cycles, const DetectionProvider& provider,
                     const PlaneCalibration& calib, ArmDriver& driver,
                     const ArmParams& params, SortingRunReport* report,
                     const SortingCycleOptions& options) {
  if (cycles <= 0) throw std::invalid_argument("cycles must be positive");
  validateCycleOptions(options);
  SortingRunReport result;
  std::vector<PlacedTarget> excluded_placed;
  for (int i = 0; i < cycles; ++i) {
    if (interruptRequested()) throw InterruptedError();
    if (i > 0) waitForSettle(options);
    const auto detections = provider();
    if (interruptRequested()) throw InterruptedError();
    ++result.cycles_run;
    std::vector<PlacedTarget> newly_placed;
    const CycleOutcome outcome = runSortingWithPlaced(
        result.cycles_run, detections, calib, driver, params, excluded_placed,
        &newly_placed, &result.skipped_unreachable,
        &result.grasp_observations);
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
