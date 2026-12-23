// Tests for the sort sequence (pick/place command order) using a
// RecordingDriver that logs every ArmDriver call in order.
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "app/sort_sequence.h"

namespace {
int g_checks = 0;
int g_failures = 0;
void report(bool ok, const char* expr, int line) {
  ++g_checks;
  if (!ok) {
    ++g_failures;
    std::printf("FAIL (line %d): %s\n", line, expr);
  }
}
#define CHECK(cond) report(static_cast<bool>(cond), #cond, __LINE__)

struct Call {
  std::string kind;  // "moveJoints", "setGripper", ...
  arm::JointAngles angles;
  double value = 0.0;
};

class RecordingDriver : public arm::ArmDriver {
 public:
  std::vector<Call> calls;
  void connect() override { calls.push_back({"connect", {}, 0}); }
  void disconnect() override { calls.push_back({"disconnect", {}, 0}); }
  void moveJoints(const arm::JointAngles& a) override {
    calls.push_back({"moveJoints", a, 0});
  }
  void setWristRoll(double v) override { calls.push_back({"setWristRoll", {}, v}); }
  void setGripper(double v) override { calls.push_back({"setGripper", {}, v}); }
  arm::ArmState readState() override { return arm::ArmState(); }
};

// Expected call pattern for one full pick-and-place.
const char* kFullSequence[] = {"moveJoints", "setGripper", "moveJoints",
                               "setGripper", "moveJoints", "moveJoints",
                               "moveJoints", "setGripper", "moveJoints"};
const double kGripperValues[] = {1.0, 0.0, 1.0};

bool isFullSequence(const std::vector<Call>& calls, size_t offset) {
  if (calls.size() < offset + 9) return false;
  int g = 0;
  for (size_t i = 0; i < 9; ++i) {
    const Call& c = calls[offset + i];
    if (c.kind != kFullSequence[i]) return false;
    if (c.kind == "setGripper" && c.value != kGripperValues[g++]) return false;
  }
  return true;
}

// Same synthetic geometry as main.cpp: work area x 80..280, y -100..100.
arm::PlaneCalibration makeCalib() {
  return arm::PlaneCalibration::compute(
      {{40.0, 440.0}, {600.0, 440.0}, {600.0, 40.0}, {40.0, 40.0}},
      {{80.0, -100.0}, {280.0, -100.0}, {280.0, 100.0}, {80.0, 100.0}});
}

arm::Detection detectionAt(const arm::PlaneCalibration& calib,
                           const std::string& label, double x, double y) {
  const auto px = calib.worldToPixel(x, y);
  arm::Detection det;
  det.label = label;
  det.centroid_px = {px.first, px.second};
  det.area_px = 1500.0;
  det.bbox = {0, 0, 44, 44};
  return det;
}

void testOneObjectOrder() {
  RecordingDriver d;
  CHECK(arm::pickAndPlace(d, "red", {170.0, -40.0}));
  CHECK(d.calls.size() == 9);
  CHECK(isFullSequence(d.calls, 0));
  // Approach and descend share x/y; the lift returns to the approach.
  CHECK(d.calls[0].angles.shoulder != d.calls[2].angles.shoulder);
  CHECK(std::fabs(d.calls[0].angles.base - d.calls[2].angles.base) < 1e-9);
  CHECK(std::fabs(d.calls[0].angles.elbow - d.calls[4].angles.elbow) < 1e-9);
  // Place approach and retreat are the same pose.
  CHECK(std::fabs(d.calls[5].angles.shoulder - d.calls[8].angles.shoulder) < 1e-9);
}

void testUnknownColor() {
  RecordingDriver d;
  CHECK(!arm::placePosition("purple").has_value());
  CHECK(!arm::pickAndPlace(d, "purple", {170.0, -40.0}));
  CHECK(d.calls.empty());
}

void testUnreachable() {
  RecordingDriver d;
  CHECK(!arm::pickAndPlace(d, "red", {600.0, 0.0}));
  CHECK(d.calls.empty());
  // Through the loop: skipped, not counted, and the next object still runs.
  const auto calib = makeCalib();
  std::vector<arm::Detection> dets = {detectionAt(calib, "red", 600.0, 0.0),
                                      detectionAt(calib, "blue", 185.0, 25.0)};
  RecordingDriver d2;
  CHECK(arm::runSorting(dets, calib, d2) == 1);
  CHECK(d2.calls.size() == 9);
}

void testInvalidPickInput() {
  RecordingDriver d;
  const double nan = std::numeric_limits<double>::quiet_NaN();
  CHECK(!arm::pickAndPlace(d, "red", {nan, -40.0}));
  arm::ArmParams params;
  params.link3 = 0.0;
  CHECK(!arm::pickAndPlace(d, "red", {170.0, -40.0}, params));
  CHECK(d.calls.empty());

  const auto calib = makeCalib();
  auto invalid = detectionAt(calib, "red", 170.0, -40.0);
  invalid.centroid_px.x = nan;
  const auto valid = detectionAt(calib, "blue", 185.0, 25.0);
  CHECK(arm::runSorting({invalid, valid}, calib, d) == 1);
  CHECK(d.calls.size() == 9);
  CHECK(isFullSequence(d.calls, 0));
}

void testTwoObjectsInOrder() {
  const auto calib = makeCalib();
  std::vector<arm::Detection> dets = {detectionAt(calib, "red", 170.0, -40.0),
                                      detectionAt(calib, "blue", 185.0, 25.0)};
  RecordingDriver d;
  CHECK(arm::runSorting(dets, calib, d) == 2);
  CHECK(d.calls.size() == 18);
  CHECK(isFullSequence(d.calls, 0));
  CHECK(isFullSequence(d.calls, 9));
  // Order: the second sequence picks the second object (different base).
  CHECK(std::fabs(d.calls[0].angles.base - d.calls[9].angles.base) > 1.0);
  // Red's place spot is on the -y side, blue's on +y.
  CHECK(d.calls[5].angles.base < d.calls[14].angles.base);
}

void testCustomArmParams() {
  const auto calib = makeCalib();
  const std::vector<arm::Detection> dets = {
      detectionAt(calib, "red", 170.0, -40.0)};
  RecordingDriver defaults;
  CHECK(arm::runSorting(dets, calib, defaults) == 1);
  CHECK(isFullSequence(defaults.calls, 0));

  arm::ArmParams shorter = arm::kDefaultParams;
  shorter.link1 = shorter.link2 = 80.0;
  RecordingDriver custom;
  CHECK(arm::runSorting(dets, calib, custom, shorter) == 0);
  CHECK(custom.calls.empty());
}

void testInterrupt() {
  const auto calib = makeCalib();
  std::vector<arm::Detection> dets = {detectionAt(calib, "red", 170.0, -40.0)};
  arm::clearInterrupt();
  arm::requestInterrupt();
  RecordingDriver d;
  bool thrown = false;
  try {
    arm::runSorting(dets, calib, d);
  } catch (const arm::InterruptedError&) {
    thrown = true;
  }
  arm::clearInterrupt();
  CHECK(thrown);
  CHECK(d.calls.empty());
}

void testCyclesUseFreshDetections() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0),
       detectionAt(calib, "blue", 185.0, 25.0)},
      {},
      {detectionAt(calib, "blue", 185.0, 25.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib,
                              d) == 3);
  CHECK(fetched == 3);
  CHECK(d.calls.size() == 27);
  CHECK(isFullSequence(d.calls, 18));
  // The last cycle picked its own detection, not the first frame's.
  CHECK(std::fabs(d.calls[18].angles.base - d.calls[9].angles.base) < 1e-9);
  CHECK(std::fabs(d.calls[18].angles.base - d.calls[0].angles.base) > 1.0);
}

void testInvalidCycleCount() {
  for (int cycles : {0, -1, std::numeric_limits<int>::min()}) {
    int fetched = 0;
    RecordingDriver d;
    bool thrown = false;
    try {
      arm::runSortingCycles(
          cycles,
          [&] {
            ++fetched;
            return std::vector<arm::Detection>();
          },
          makeCalib(), d);
    } catch (const std::invalid_argument&) {
      thrown = true;
    }
    CHECK(thrown);
    CHECK(fetched == 0);
    CHECK(d.calls.empty());
  }
}

void testProviderErrorPropagates() {
  const auto calib = makeCalib();
  int fetched = 0;
  RecordingDriver d;
  std::string error;
  try {
    arm::runSortingCycles(
        3,
        [&]() -> std::vector<arm::Detection> {
          if (++fetched == 2) throw std::runtime_error("capture failed");
          return {detectionAt(calib, "red", 170.0, -40.0)};
        },
        calib, d);
  } catch (const std::runtime_error& e) {
    error = e.what();
  }
  CHECK(error == "capture failed");
  CHECK(fetched == 2);
  CHECK(d.calls.size() == 9);
}

void testInterruptDuringEmptyFinalCapture() {
  int fetched = 0;
  RecordingDriver d;
  bool thrown = false;
  arm::clearInterrupt();
  try {
    arm::runSortingCycles(
        1,
        [&] {
          ++fetched;
          arm::requestInterrupt();
          return std::vector<arm::Detection>();
        },
        makeCalib(), d);
  } catch (const arm::InterruptedError&) {
    thrown = true;
  }
  arm::clearInterrupt();
  CHECK(thrown);
  CHECK(fetched == 1);
  CHECK(d.calls.empty());
}

void testInterruptBeforeCapture() {
  int fetched = 0;
  RecordingDriver d;
  bool thrown = false;
  arm::requestInterrupt();
  try {
    arm::runSortingCycles(
        1,
        [&] {
          ++fetched;
          return std::vector<arm::Detection>();
        },
        makeCalib(), d);
  } catch (const arm::InterruptedError&) {
    thrown = true;
  }
  arm::clearInterrupt();
  CHECK(thrown);
  CHECK(fetched == 0);
  CHECK(d.calls.empty());
}

void testPlacedPositionExcludedInLaterCycle() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  const auto blue_place = arm::placePosition("blue");
  CHECK(red_place.has_value());
  CHECK(blue_place.has_value());
  if (!red_place || !blue_place) return;

  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second),
       detectionAt(calib, "red", red_place->first + 8.0,
                   red_place->second - 6.0),
       detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second),
       detectionAt(calib, "blue", blue_place->first, blue_place->second),
       detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second),
       detectionAt(calib, "blue", blue_place->first, blue_place->second)}};
  size_t fetched = 0;
  RecordingDriver d;
  CHECK(arm::runSortingCycles(4, [&] { return frames.at(fetched++); }, calib,
                              d) == 3);
  CHECK(fetched == 4);
  CHECK(d.calls.size() == 27);
  CHECK(isFullSequence(d.calls, 0));
  CHECK(isFullSequence(d.calls, 9));
  CHECK(isFullSequence(d.calls, 18));
  // Cycle 2 picked fresh blue (+y), not placed red (-y).
  CHECK(d.calls[9].angles.base > 0.0);
  // Cycle 3 picked fresh red at (170, -40), matching cycle 1's pick pose.
  CHECK(std::fabs(d.calls[18].angles.base - d.calls[0].angles.base) < 1e-9);
}

void testFreshTargetOutsideRadiusAndOtherColorNotExcluded() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  const double outside_x = red_place->first + arm::kPlacedExclusionRadiusMm + 5.0;
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", outside_x, red_place->second),
       detectionAt(calib, "blue", red_place->first, red_place->second)}};
  size_t fetched = 0;
  RecordingDriver d;
  CHECK(arm::runSortingCycles(2, [&] { return frames.at(fetched++); }, calib,
                              d) == 3);
  CHECK(fetched == 2);
  CHECK(d.calls.size() == 27);
  CHECK(isFullSequence(d.calls, 9));
  CHECK(isFullSequence(d.calls, 18));
}

void testFailedPlaceDoesNotExcludePosition() {
  class FailFirstPlaceDriver : public RecordingDriver {
   public:
    void moveJoints(const arm::JointAngles& angles) override {
      RecordingDriver::moveJoints(angles);
      // Fail on the first placement descent, before releasing the object.
      if (calls.size() == 7) throw arm::UnreachableError("place unreachable");
    }
  };

  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second)}};
  size_t fetched = 0;
  FailFirstPlaceDriver d;
  CHECK(arm::runSortingCycles(2, [&] { return frames.at(fetched++); }, calib,
                              d) == 1);
  CHECK(fetched == 2);
  CHECK(d.calls.size() == 16);
  CHECK(isFullSequence(d.calls, 7));
}

void testPlacedExclusionDoesNotLeakAcrossRuns() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  RecordingDriver first_run;
  CHECK(arm::runSortingCycles(
            1,
            [&] {
              return std::vector<arm::Detection>{
                  detectionAt(calib, "red", 170.0, -40.0)};
            },
            calib, first_run) == 1);

  RecordingDriver second_run;
  CHECK(arm::runSortingCycles(
            1,
            [&] {
              return std::vector<arm::Detection>{
                  detectionAt(calib, "red", red_place->first,
                              red_place->second)};
            },
            calib, second_run) == 1);
  CHECK(second_run.calls.size() == 9);
  CHECK(isFullSequence(second_run.calls, 0));
}
}  // namespace

int main() {
  testInvalidPickInput();
  testOneObjectOrder();
  testUnknownColor();
  testUnreachable();
  testTwoObjectsInOrder();
  testCustomArmParams();
  testInterrupt();
  testCyclesUseFreshDetections();
  testInvalidCycleCount();
  testProviderErrorPropagates();
  testInterruptDuringEmptyFinalCapture();
  testInterruptBeforeCapture();
  testPlacedPositionExcludedInLaterCycle();
  testFreshTargetOutsideRadiusAndOtherColorNotExcluded();
  testFailedPlaceDoesNotExcludePosition();
  testPlacedExclusionDoesNotLeakAcrossRuns();
  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) std::printf("ALL TESTS PASSED\n");
  return g_failures == 0 ? 0 : 1;
}
