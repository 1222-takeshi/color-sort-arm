// The color-sort sequence: IK -> driver commands for each detected
// object. Depends only on the ArmDriver interface.
//
// Interrupts: the flag in app/interrupt.h is checked before each cycle,
// before each object and between the pick and place phases; when set,
// arm::InterruptedError is thrown (the caller owns the shutdown).
#pragma once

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

// Work-plane placement spot (x, y) [mm] for a known color label, or
// std::nullopt if no placement spot is defined for that color.
std::optional<std::pair<double, double>> placePosition(
    const std::string& label);

// Pick one object and carry it to the placement spot for its color.
// Returns true on success. Warns and returns false for unknown colors,
// invalid IK input, or unreachable targets. Throws InterruptedError.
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

// Run a fixed number of cycles, each sorting a new set of detections from
// the provider; returns the total number of objects processed. After a
// successful place, detections of that color within
// kPlacedExclusionRadiusMm of its placement spot are excluded in later
// cycles of the same run. Throws std::invalid_argument if cycles <= 0,
// InterruptedError, and whatever the provider throws.
int runSortingCycles(int cycles, const DetectionProvider& provider,
                     const PlaneCalibration& calib, ArmDriver& driver,
                     const ArmParams& params = kDefaultParams);

}  // namespace arm
