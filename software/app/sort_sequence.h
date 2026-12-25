// The color-sort sequence: IK -> driver commands for each detected
// object. Depends only on the ArmDriver interface.
//
// Interrupts: the flag in app/interrupt.h is checked before each cycle,
// during inter-cycle settle waits, before each object and between the
// pick and place phases; when set, arm::InterruptedError is thrown (the
// caller owns the shutdown).
#pragma once

#include <chrono>
#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "app/arm_driver.h"
#include "app/interrupt.h"
#include "core/calibration.h"
#include "core/ik.h"
#include "vision/detection.h"

namespace arm {

// Exclusion radius [mm] around a successfully placed position in later
// cycles of the same runSortingCycles() call.
inline constexpr double kPlacedExclusionRadiusMm = 20.0;

// Provisional default settle wait after retreating above the placement
// spot and before each subsequent fresh capture in multi-cycle runs.
// This is a default starting point to tune on real hardware, not an
// acceptance criterion.
inline constexpr std::chrono::milliseconds kDefaultCycleSettleWait{300};

// Maximum sleep slice while polling interruptRequested() during a settle
// wait (matches Sts3215ArmDriver's 20 ms arrival-poll interval).
inline constexpr std::chrono::milliseconds kDefaultCycleSettlePoll{20};

// Clock/sleep hooks for settle waits in runSortingCycles(). When left
// empty, std::chrono::steady_clock::now and std::this_thread::sleep_for
// are used. When overriding for tests, provide both callbacks so fake
// time and real time cannot be mixed.
struct CycleClock {
  using TimePoint = std::chrono::steady_clock::time_point;
  std::function<TimePoint()> now;
  std::function<void(std::chrono::milliseconds)> sleep_for;
};

// Timing options for runSortingCycles().
struct SortingCycleOptions {
  // Settle wait after retreat and before each subsequent fresh capture.
  // 0 disables the wait; negative values throw std::invalid_argument.
  // The 300 ms default is provisional and not an acceptance criterion.
  std::chrono::milliseconds settle_wait = kDefaultCycleSettleWait;
  // Maximum sleep slice while polling interruptRequested() during the
  // settle wait; must be positive.
  std::chrono::milliseconds settle_poll = kDefaultCycleSettlePoll;
  CycleClock clock{};
};

// Work-plane placement spot (x, y) [mm] for a known color label, or
// std::nullopt if no placement spot is defined for that color.
std::optional<std::pair<double, double>> placePosition(
    const std::string& label);

// Pick one object and carry it to the placement spot for its color.
// Solves all pick and place IK waypoints before issuing any driver
// commands so an unreachable target is never commanded. Returns true on
// success. Warns and returns false for unknown colors, invalid IK input,
// or unreachable targets. Throws InterruptedError.
bool pickAndPlace(ArmDriver& driver, const std::string& label,
                  const std::pair<double, double>& world_xy,
                  const ArmParams& params = kDefaultParams);

// Run the sorting for one set of detections; returns the number of
// objects processed. Throws InterruptedError.
int runSorting(const std::vector<Detection>& detections,
               const PlaneCalibration& calib, ArmDriver& driver,
               const ArmParams& params = kDefaultParams);

// Returns the detections currently in view.
using DetectionProvider = std::function<std::vector<Detection>()>;

// Why a bounded runSortingCycles() call stopped.
enum class CycleStopReason {
  kCycleLimitReached,
  kNoSortableObjects,
};

// Record of a detected target skipped because IK had no solution.
struct SkippedTarget {
  int cycle = 0;                         // 1-based cycle index
  std::string label;
  std::pair<double, double> world_xy{};  // work-plane position [mm]
  std::string reason;
};

// Record-only observation of how the gripper close ended during a pick.
struct GraspObservation {
  int cycle = 0;                         // 1-based cycle index
  std::string label;
  std::pair<double, double> world_xy{};  // work-plane position [mm]
  GripperCloseOutcome outcome = GripperCloseOutcome::kReachedClosed;
};

// Summary reported by runSortingCycles() on normal return.
struct SortingRunReport {
  int cycles_run = 0;
  int objects_sorted = 0;
  CycleStopReason stop_reason = CycleStopReason::kCycleLimitReached;
  std::vector<SkippedTarget> skipped_unreachable{};
  std::vector<GraspObservation> grasp_observations{};
};

// Run up to `cycles` cycles, each sorting a fresh set of detections from
// the provider; returns the total number of objects processed. After a
// successful place, detections of that color within
// kPlacedExclusionRadiusMm of its placement spot are excluded in later
// cycles of the same run. Targets whose pick or place waypoints have no
// IK solution are skipped without commanding the driver, logged, and
// recorded in `report->skipped_unreachable` while remaining reachable
// detections continue. When the driver reports how a grasp close ended,
// the outcome is logged and recorded in `report->grasp_observations`
// without altering motion or sorting counts. When a fresh capture has no
// sortable objects (an empty scene, or only already-placed, unknown,
// invalid, or unreachable detections), the loop stops cleanly with no
// motion for that cycle instead of continuing or failing. After a cycle
// finishes moving (retreat) and before each subsequent fresh capture, the
// loop waits `options.settle_wait` (0 disables) while polling
// interruptRequested() every `options.settle_poll`. If `report` is non-null,
// it is populated on normal return. Throws std::invalid_argument if
// cycles <= 0 or `options` is invalid, InterruptedError, and whatever the
// provider throws.
int runSortingCycles(int cycles, const DetectionProvider& provider,
                     const PlaneCalibration& calib, ArmDriver& driver,
                     const ArmParams& params = kDefaultParams,
                     SortingRunReport* report = nullptr,
                     const SortingCycleOptions& options = {});

}  // namespace arm
