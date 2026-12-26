// Tests for the sort sequence (pick/place command order) using a
// RecordingDriver that logs every ArmDriver call in order.
#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <iostream>
#include <limits>
#include <sstream>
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

class ScopedStreamCapture {
 public:
  explicit ScopedStreamCapture(std::streambuf* output = nullptr)
      : old_out_(std::cout.rdbuf(output ? output : out_.rdbuf())),
        old_err_(std::cerr.rdbuf(err_.rdbuf())) {}
  ~ScopedStreamCapture() {
    std::cout.rdbuf(old_out_);
    std::cerr.rdbuf(old_err_);
  }
  std::string out() const { return out_.str(); }
  std::string err() const { return err_.str(); }

 private:
  std::ostringstream out_;
  std::ostringstream err_;
  std::streambuf* old_out_;
  std::streambuf* old_err_;
};

void testCyclesUseFreshDetections() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0),
       detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "green", 150.0, 55.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  arm::SortingRunReport run_report;
  CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib, d,
                              arm::kDefaultParams, &run_report) == 4);
  CHECK(fetched == 3);
  CHECK(run_report.cycles_run == 3);
  CHECK(run_report.objects_sorted == 4);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kCycleLimitReached);
  CHECK(d.calls.size() == 36);
  CHECK(isFullSequence(d.calls, 27));
  // The last cycle picked its own detection, not the first frame's red.
  CHECK(std::fabs(d.calls[27].angles.base - d.calls[9].angles.base) < 1e-9);
  CHECK(std::fabs(d.calls[27].angles.base - d.calls[0].angles.base) > 1.0);
}

void testEmptyFirstFrameStopsCleanly() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {}, {detectionAt(calib, "red", 170.0, -40.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  arm::SortingRunReport run_report;
  std::string out;
  std::string err;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib,
                                d, arm::kDefaultParams, &run_report) == 0);
    out = capture.out();
    err = capture.err();
  }
  CHECK(fetched == 1);
  CHECK(d.calls.empty());
  CHECK(run_report.cycles_run == 1);
  CHECK(run_report.objects_sorted == 0);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(out.find("0 object(s) detected") != std::string::npos);
  CHECK(out.find("cycle 1: no sortable objects; stopping") !=
        std::string::npos);
  CHECK(err.empty());

  // Single-cycle empty capture also stops cleanly with zero motion.
  size_t single_fetched = 0;
  RecordingDriver single_driver;
  arm::SortingRunReport single_report;
  CHECK(arm::runSortingCycles(
            1,
            [&] {
              ++single_fetched;
              return std::vector<arm::Detection>();
            },
            calib, single_driver, arm::kDefaultParams, &single_report) == 0);
  CHECK(single_fetched == 1);
  CHECK(single_driver.calls.empty());
  CHECK(single_report.cycles_run == 1);
  CHECK(single_report.objects_sorted == 0);
  CHECK(single_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
}

void testEmptyAfterSomeCyclesStopsCleanly() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)},
      {},
      {detectionAt(calib, "green", 150.0, 55.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  arm::SortingRunReport run_report;
  std::string out;
  std::string err;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(5, [&] { return frames.at(fetched++); }, calib,
                                d, arm::kDefaultParams, &run_report) == 2);
    out = capture.out();
    err = capture.err();
  }
  CHECK(fetched == 3);
  CHECK(d.calls.size() == 18);
  CHECK(isFullSequence(d.calls, 0));
  CHECK(isFullSequence(d.calls, 9));
  CHECK(run_report.cycles_run == 3);
  CHECK(run_report.objects_sorted == 2);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(out.find("cycle 3: no sortable objects; stopping") !=
        std::string::npos);
  CHECK(err.empty());
}

void testOnlyPlacedOrUnsortableDetectionsStopCleanly() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  // Cycle 2 sees only the already-placed object: no motion and stop early.
  const std::vector<std::vector<arm::Detection>> placed_only_frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second)},
      {detectionAt(calib, "blue", 185.0, 25.0)}};
  size_t placed_fetched = 0;
  RecordingDriver placed_driver;
  arm::SortingRunReport placed_report;
  std::string out;
  std::string err;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              4, [&] { return placed_only_frames.at(placed_fetched++); }, calib,
              placed_driver, arm::kDefaultParams, &placed_report) == 1);
    out = capture.out();
    err = capture.err();
  }
  CHECK(placed_fetched == 2);
  CHECK(placed_driver.calls.size() == 9);
  CHECK(placed_report.cycles_run == 2);
  CHECK(placed_report.objects_sorted == 1);
  CHECK(placed_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(out.find("cycle 2: no sortable objects; stopping") !=
        std::string::npos);
  CHECK(err.empty());

  // First frame with only unknown/unreachable objects: no motion and stop.
  const std::vector<std::vector<arm::Detection>> unsortable_frames = {
      {detectionAt(calib, "purple", 170.0, -40.0),
       detectionAt(calib, "red", 600.0, 0.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)}};
  size_t unsortable_fetched = 0;
  RecordingDriver unsortable_driver;
  arm::SortingRunReport unsortable_report;
  CHECK(arm::runSortingCycles(
            3, [&] { return unsortable_frames.at(unsortable_fetched++); },
            calib, unsortable_driver, arm::kDefaultParams,
            &unsortable_report) == 0);
  CHECK(unsortable_fetched == 1);
  CHECK(unsortable_driver.calls.empty());
  CHECK(unsortable_report.cycles_run == 1);
  CHECK(unsortable_report.objects_sorted == 0);
  CHECK(unsortable_report.stop_reason ==
        arm::CycleStopReason::kNoSortableObjects);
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

void testInterruptWhileProcessingEmptyFrame() {
  class InterruptOnOutput : public std::stringbuf {
   protected:
    std::streamsize xsputn(const char* text, std::streamsize count) override {
      // An interrupt after capture, while the detection count is printed.
      arm::requestInterrupt();
      return std::stringbuf::xsputn(text, count);
    }
  } output;

  const auto calib = makeCalib();
  int fetched = 0;
  RecordingDriver d;
  bool thrown = false;
  {
    ScopedStreamCapture capture(&output);
    try {
      arm::runSortingCycles(
          2,
          [&] {
            ++fetched;
            return std::vector<arm::Detection>();
          },
          calib, d);
    } catch (const arm::InterruptedError&) {
      thrown = true;
    }
  }
  arm::clearInterrupt();
  CHECK(thrown);
  CHECK(fetched == 1);
  CHECK(d.calls.empty());
  CHECK(output.str().find("no sortable objects") == std::string::npos);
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
  arm::SortingRunReport run_report;
  CHECK(arm::runSortingCycles(2, [&] { return frames.at(fetched++); }, calib,
                              d, arm::kDefaultParams, &run_report) == 1);
  CHECK(fetched == 2);
  CHECK(d.calls.size() == 16);
  CHECK(isFullSequence(d.calls, 7));
  CHECK(run_report.skipped_unreachable.empty());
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

void testMixedReachableAndUnreachableInCycles() {
  const auto calib = makeCalib();
  const auto blue_place = arm::placePosition("blue");
  CHECK(blue_place.has_value());
  if (!blue_place) return;

  // Cycle 1: unreachable red before reachable blue -> red skipped with zero
  // motion, blue completes. Cycle 2: unreachable red + already-placed blue ->
  // stops cleanly without fetching cycle 3.
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 600.0, 0.0),
       detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "red", 600.0, 0.0),
       detectionAt(calib, "blue", blue_place->first, blue_place->second)},
      {detectionAt(calib, "green", 150.0, 55.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  arm::SortingRunReport run_report;
  std::string out;
  std::string err;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib,
                                d, arm::kDefaultParams, &run_report) == 1);
    out = capture.out();
    err = capture.err();
  }
  CHECK(fetched == 2);
  CHECK(d.calls.size() == 9);
  CHECK(isFullSequence(d.calls, 0));
  // Only blue (positive y -> positive base angle) was commanded.
  CHECK(d.calls[0].angles.base > 0.0);
  CHECK(run_report.cycles_run == 2);
  CHECK(run_report.objects_sorted == 1);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(run_report.skipped_unreachable.size() == 2);
  if (run_report.skipped_unreachable.size() == 2) {
    const auto& s0 = run_report.skipped_unreachable[0];
    CHECK(s0.cycle == 1);
    CHECK(s0.label == "red");
    CHECK(std::fabs(s0.world_xy.first - 600.0) < 1e-6);
    CHECK(std::fabs(s0.world_xy.second - 0.0) < 1e-6);
    CHECK(s0.reason.find("pick approach") != std::string::npos);

    const auto& s1 = run_report.skipped_unreachable[1];
    CHECK(s1.cycle == 2);
    CHECK(s1.label == "red");
    CHECK(!s1.reason.empty());
  }
  CHECK(err.find("warning: unreachable, skipping (red @ 600, 0):") !=
        std::string::npos);
  CHECK(out.find("done: blue") != std::string::npos);
  CHECK(out.find("cycle 2: no sortable objects; stopping") !=
        std::string::npos);

  // Single-cycle mixed scene completes the reachable object and reports the
  // skipped unreachable target with kCycleLimitReached.
  size_t single_fetched = 0;
  RecordingDriver single_driver;
  arm::SortingRunReport single_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              1,
              [&] {
                ++single_fetched;
                return frames[0];
              },
              calib, single_driver, arm::kDefaultParams, &single_report) == 1);
  }
  CHECK(single_fetched == 1);
  CHECK(single_driver.calls.size() == 9);
  CHECK(isFullSequence(single_driver.calls, 0));
  CHECK(single_report.cycles_run == 1);
  CHECK(single_report.objects_sorted == 1);
  CHECK(single_report.stop_reason == arm::CycleStopReason::kCycleLimitReached);
  CHECK(single_report.skipped_unreachable.size() == 1);
}

void testAllUnreachableStopsCleanlyLikeEmpty() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 600.0, 0.0),
       detectionAt(calib, "blue", 0.0, 600.0)},
      {detectionAt(calib, "green", 150.0, 55.0)}};
  size_t fetched = 0;
  RecordingDriver d;
  arm::SortingRunReport run_report;
  std::string out;
  std::string err;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib,
                                d, arm::kDefaultParams, &run_report) == 0);
    out = capture.out();
    err = capture.err();
  }
  CHECK(fetched == 1);
  CHECK(d.calls.empty());
  CHECK(run_report.cycles_run == 1);
  CHECK(run_report.objects_sorted == 0);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(run_report.skipped_unreachable.size() == 2);
  if (run_report.skipped_unreachable.size() == 2) {
    CHECK(run_report.skipped_unreachable[0].cycle == 1);
    CHECK(run_report.skipped_unreachable[0].label == "red");
    CHECK(!run_report.skipped_unreachable[0].reason.empty());
    CHECK(run_report.skipped_unreachable[1].cycle == 1);
    CHECK(run_report.skipped_unreachable[1].label == "blue");
    CHECK(!run_report.skipped_unreachable[1].reason.empty());
  }
  CHECK(err.find("warning: unreachable, skipping (red @") != std::string::npos);
  CHECK(err.find("warning: unreachable, skipping (blue @") != std::string::npos);
  CHECK(out.find("cycle 1: no sortable objects; stopping") !=
        std::string::npos);
}

void testPartiallyUnreachableNeverCommanded() {
  const auto calib = makeCalib();

  // Case 1: pick approach is reachable, but pick grasp is not.
  arm::ArmParams high_shoulder = arm::kDefaultParams;
  high_shoulder.shoulder_z = 160.0;
  CHECK(arm::isReachable(227.0, 0.0, 80.0, -90.0, high_shoulder));
  CHECK(!arm::isReachable(227.0, 0.0, 20.0, -90.0, high_shoulder));

  RecordingDriver grasp_mixed_driver;
  arm::SortingRunReport grasp_mixed_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              1,
              [&] {
                return std::vector<arm::Detection>{
                    detectionAt(calib, "red", 227.0, 0.0),
                    detectionAt(calib, "blue", 185.0, 25.0)};
              },
              calib, grasp_mixed_driver, high_shoulder,
              &grasp_mixed_report) == 1);
  }
  CHECK(grasp_mixed_driver.calls.size() == 9);
  CHECK(isFullSequence(grasp_mixed_driver.calls, 0));
  CHECK(grasp_mixed_driver.calls[0].angles.base > 0.0);
  CHECK(grasp_mixed_report.skipped_unreachable.size() == 1);
  if (!grasp_mixed_report.skipped_unreachable.empty()) {
    CHECK(grasp_mixed_report.skipped_unreachable[0].label == "red");
    CHECK(grasp_mixed_report.skipped_unreachable[0].reason.find(
              "pick grasp") != std::string::npos);
  }

  size_t grasp_all_fetched = 0;
  RecordingDriver grasp_all_driver;
  arm::SortingRunReport grasp_all_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              3,
              [&] {
                ++grasp_all_fetched;
                return std::vector<arm::Detection>{
                    detectionAt(calib, "red", 227.0, 0.0)};
              },
              calib, grasp_all_driver, high_shoulder, &grasp_all_report) == 0);
  }
  CHECK(grasp_all_fetched == 1);
  CHECK(grasp_all_driver.calls.empty());
  CHECK(grasp_all_report.stop_reason ==
        arm::CycleStopReason::kNoSortableObjects);
  CHECK(grasp_all_report.skipped_unreachable.size() == 1);

  // Case 2: pick poses are reachable, but the color's place approach is not.
  arm::ArmParams short_arm = arm::kDefaultParams;
  short_arm.link1 = short_arm.link2 = 95.0;
  const auto red_place = arm::placePosition("red");
  const auto green_place = arm::placePosition("green");
  CHECK(red_place.has_value() && green_place.has_value());
  if (!red_place || !green_place) return;
  CHECK(arm::isReachable(140.0, 0.0, 80.0, -90.0, short_arm));
  CHECK(arm::isReachable(140.0, 0.0, 20.0, -90.0, short_arm));
  CHECK(!arm::isReachable(red_place->first, red_place->second, 105.0, -90.0,
                          short_arm));
  CHECK(arm::isReachable(green_place->first, green_place->second, 105.0, -90.0,
                         short_arm));

  RecordingDriver place_mixed_driver;
  arm::SortingRunReport place_mixed_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              1,
              [&] {
                return std::vector<arm::Detection>{
                    detectionAt(calib, "red", 140.0, 0.0),
                    detectionAt(calib, "green", 140.0, 0.0)};
              },
              calib, place_mixed_driver, short_arm, &place_mixed_report) == 1);
  }
  CHECK(place_mixed_driver.calls.size() == 9);
  CHECK(isFullSequence(place_mixed_driver.calls, 0));
  CHECK(place_mixed_report.skipped_unreachable.size() == 1);
  if (!place_mixed_report.skipped_unreachable.empty()) {
    CHECK(place_mixed_report.skipped_unreachable[0].label == "red");
    CHECK(place_mixed_report.skipped_unreachable[0].reason.find(
              "place approach") != std::string::npos);
  }

  size_t place_all_fetched = 0;
  RecordingDriver place_all_driver;
  arm::SortingRunReport place_all_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              3,
              [&] {
                ++place_all_fetched;
                return std::vector<arm::Detection>{
                    detectionAt(calib, "red", 140.0, 0.0)};
              },
              calib, place_all_driver, short_arm, &place_all_report) == 0);
  }
  CHECK(place_all_fetched == 1);
  CHECK(place_all_driver.calls.empty());
  CHECK(place_all_report.stop_reason ==
        arm::CycleStopReason::kNoSortableObjects);
  CHECK(place_all_report.skipped_unreachable.size() == 1);
}
class FakeGraspDriver : public RecordingDriver {
 public:
  explicit FakeGraspDriver(std::vector<arm::GripperCloseOutcome> outcomes)
      : outcomes_(std::move(outcomes)) {}

  void setGripper(double v) override {
    RecordingDriver::setGripper(v);
    if (v <= 0.0) {
      if (next_ < outcomes_.size()) {
        last_outcome_ = outcomes_[next_++];
      } else {
        last_outcome_ = arm::GripperCloseOutcome::kReachedClosed;
      }
    } else {
      last_outcome_.reset();
    }
  }

  std::optional<arm::GripperCloseOutcome> lastGripperCloseOutcome()
      const override {
    return last_outcome_;
  }

 private:
  std::vector<arm::GripperCloseOutcome> outcomes_;
  size_t next_ = 0;
  std::optional<arm::GripperCloseOutcome> last_outcome_;
};

void testGraspObservationBothOutcomesPreserveBehavior() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second),
       detectionAt(calib, "blue", 185.0, 25.0)}};

  auto run_with = [&](arm::GripperCloseOutcome outcome,
                      arm::SortingRunReport& run_report, std::string& out,
                      std::string& err, std::vector<Call>& calls) {
    size_t fetched = 0;
    FakeGraspDriver driver({outcome, outcome});
    ScopedStreamCapture capture;
    const int sorted = arm::runSortingCycles(
        2, [&] { return frames.at(fetched++); }, calib, driver,
        arm::kDefaultParams, &run_report);
    out = capture.out();
    err = capture.err();
    calls = driver.calls;
    return sorted;
  };

  arm::SortingRunReport stopped_report;
  std::string stopped_out, stopped_err;
  std::vector<Call> stopped_calls;
  const int stopped_sorted =
      run_with(arm::GripperCloseOutcome::kStoppedShort, stopped_report,
               stopped_out, stopped_err, stopped_calls);

  arm::SortingRunReport reached_report;
  std::string reached_out, reached_err;
  std::vector<Call> reached_calls;
  const int reached_sorted =
      run_with(arm::GripperCloseOutcome::kReachedClosed, reached_report,
               reached_out, reached_err, reached_calls);

  // Sorted counts, cycles, stop reason, and every motion command are identical
  // for both grasp outcomes (purely record-only).
  CHECK(stopped_sorted == 2);
  CHECK(reached_sorted == 2);
  CHECK(stopped_report.cycles_run == 2);
  CHECK(reached_report.cycles_run == 2);
  CHECK(stopped_report.objects_sorted == 2);
  CHECK(reached_report.objects_sorted == 2);
  CHECK(stopped_report.stop_reason == arm::CycleStopReason::kCycleLimitReached);
  CHECK(reached_report.stop_reason == arm::CycleStopReason::kCycleLimitReached);
  CHECK(stopped_err.empty());
  CHECK(reached_err.empty());
  CHECK(stopped_calls.size() == 18);
  CHECK(reached_calls.size() == 18);
  for (size_t i = 0; i < stopped_calls.size(); ++i) {
    CHECK(stopped_calls[i].kind == reached_calls[i].kind);
    CHECK(stopped_calls[i].value == reached_calls[i].value);
    CHECK(std::fabs(stopped_calls[i].angles.base -
                    reached_calls[i].angles.base) < 1e-9);
    CHECK(std::fabs(stopped_calls[i].angles.shoulder -
                    reached_calls[i].angles.shoulder) < 1e-9);
    CHECK(std::fabs(stopped_calls[i].angles.elbow -
                    reached_calls[i].angles.elbow) < 1e-9);
    CHECK(std::fabs(stopped_calls[i].angles.wrist -
                    reached_calls[i].angles.wrist) < 1e-9);
  }

  // Report records per-cycle outcomes accurately.
  CHECK(stopped_report.grasp_observations.size() == 2);
  if (stopped_report.grasp_observations.size() == 2) {
    CHECK(stopped_report.grasp_observations[0].cycle == 1);
    CHECK(stopped_report.grasp_observations[0].label == "red");
    CHECK(stopped_report.grasp_observations[0].outcome ==
          arm::GripperCloseOutcome::kStoppedShort);
    CHECK(stopped_report.grasp_observations[1].cycle == 2);
    CHECK(stopped_report.grasp_observations[1].label == "blue");
    CHECK(stopped_report.grasp_observations[1].outcome ==
          arm::GripperCloseOutcome::kStoppedShort);
  }
  CHECK(reached_report.grasp_observations.size() == 2);
  if (reached_report.grasp_observations.size() == 2) {
    CHECK(reached_report.grasp_observations[0].cycle == 1);
    CHECK(reached_report.grasp_observations[0].label == "red");
    CHECK(reached_report.grasp_observations[0].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);
    CHECK(reached_report.grasp_observations[1].cycle == 2);
    CHECK(reached_report.grasp_observations[1].label == "blue");
    CHECK(reached_report.grasp_observations[1].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);
  }

  // Logs record per-cycle outcomes.
  CHECK(stopped_out.find("cycle 1 grasp: red @ mm(170, -40): stopped_short") !=
        std::string::npos);
  CHECK(stopped_out.find("cycle 2 grasp: blue @ mm(185, 25): stopped_short") !=
        std::string::npos);
  CHECK(reached_out.find("cycle 1 grasp: red @ mm(170, -40): reached_closed") !=
        std::string::npos);
  CHECK(reached_out.find("cycle 2 grasp: blue @ mm(185, 25): reached_closed") !=
        std::string::npos);
}

void testGraspObservationMixedAcrossCyclesAndSkips() {
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  const auto blue_place = arm::placePosition("blue");
  CHECK(red_place.has_value() && blue_place.has_value());
  if (!red_place || !blue_place) return;

  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0),
       detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "red", red_place->first, red_place->second),
       detectionAt(calib, "blue", blue_place->first, blue_place->second),
       detectionAt(calib, "green", 150.0, 55.0)},
      {detectionAt(calib, "red", 600.0, 0.0),
       detectionAt(calib, "yellow", 205.0, -60.0)}};
  size_t fetched = 0;
  FakeGraspDriver driver({arm::GripperCloseOutcome::kStoppedShort,
                          arm::GripperCloseOutcome::kReachedClosed,
                          arm::GripperCloseOutcome::kStoppedShort,
                          arm::GripperCloseOutcome::kReachedClosed});
  arm::SortingRunReport run_report;
  std::string out;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(3, [&] { return frames.at(fetched++); }, calib,
                                driver, arm::kDefaultParams, &run_report) == 4);
    out = capture.out();
  }
  CHECK(run_report.cycles_run == 3);
  CHECK(run_report.objects_sorted == 4);
  CHECK(run_report.skipped_unreachable.size() == 1);
  CHECK(run_report.grasp_observations.size() == 4);
  if (run_report.grasp_observations.size() == 4) {
    CHECK(run_report.grasp_observations[0].cycle == 1);
    CHECK(run_report.grasp_observations[0].label == "red");
    CHECK(std::fabs(run_report.grasp_observations[0].world_xy.first - 170.0) <
          1e-6);
    CHECK(std::fabs(run_report.grasp_observations[0].world_xy.second - (-40.0)) <
          1e-6);
    CHECK(run_report.grasp_observations[0].outcome ==
          arm::GripperCloseOutcome::kStoppedShort);

    CHECK(run_report.grasp_observations[1].cycle == 1);
    CHECK(run_report.grasp_observations[1].label == "blue");
    CHECK(run_report.grasp_observations[1].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);

    CHECK(run_report.grasp_observations[2].cycle == 2);
    CHECK(run_report.grasp_observations[2].label == "green");
    CHECK(run_report.grasp_observations[2].outcome ==
          arm::GripperCloseOutcome::kStoppedShort);

    CHECK(run_report.grasp_observations[3].cycle == 3);
    CHECK(run_report.grasp_observations[3].label == "yellow");
    CHECK(run_report.grasp_observations[3].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);
  }
  CHECK(out.find("cycle 1 grasp: red @ mm(170, -40): stopped_short") !=
        std::string::npos);
  CHECK(out.find("cycle 1 grasp: blue @ mm(185, 25): reached_closed") !=
        std::string::npos);
  CHECK(out.find("cycle 2 grasp: green @ mm(150, 55): stopped_short") !=
        std::string::npos);
  CHECK(out.find("cycle 3 grasp: yellow @ mm(205, -60): reached_closed") !=
        std::string::npos);
  // Skipped unreachable red in cycle 3 was not grasped.
  CHECK(out.find("cycle 3 grasp: red") == std::string::npos);

  // Driver without grasp reporting leaves grasp_observations empty.
  RecordingDriver silent_driver;
  arm::SortingRunReport silent_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              1, [&] { return frames[0]; }, calib, silent_driver,
              arm::kDefaultParams, &silent_report) == 2);
  }
  CHECK(silent_report.grasp_observations.empty());

  // StubArmDriver records reached_closed for each pick.
  arm::StubArmDriver stub;
  stub.connect();
  arm::SortingRunReport stub_report;
  {
    ScopedStreamCapture capture;
    CHECK(arm::runSortingCycles(
              1, [&] { return frames[0]; }, calib, stub, arm::kDefaultParams,
              &stub_report) == 2);
  }
  CHECK(stub_report.grasp_observations.size() == 2);
  if (stub_report.grasp_observations.size() == 2) {
    CHECK(stub_report.grasp_observations[0].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);
    CHECK(stub_report.grasp_observations[1].outcome ==
          arm::GripperCloseOutcome::kReachedClosed);
  }
}

struct FakeClock {
  arm::CycleClock::TimePoint current{};
  std::vector<std::chrono::milliseconds> sleeps;
  size_t now_calls = 0;
  std::vector<std::string>* events = nullptr;
  std::function<void(std::chrono::milliseconds)> on_sleep;

  std::chrono::milliseconds elapsed() const {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        current - arm::CycleClock::TimePoint{});
  }

  arm::CycleClock clock() {
    return {
        [this] {
          ++now_calls;
          return current;
        },
        [this](std::chrono::milliseconds dt) {
          sleeps.push_back(dt);
          current += dt;
          if (events) {
            events->push_back("sleep:" + std::to_string(dt.count()));
          }
          if (on_sleep) on_sleep(dt);
        },
    };
  }
};

void testLongRunMixedSortingCycles() {
  constexpr int kActiveCycles = 32;
  constexpr int kEmptyCycle = kActiveCycles + 1;
  const auto calib = makeCalib();
  const auto red_place = arm::placePosition("red");
  CHECK(red_place.has_value());
  if (!red_place) return;

  const auto placed_red =
      detectionAt(calib, "red", red_place->first, red_place->second);
  std::vector<std::vector<arm::Detection>> frames;
  std::vector<arm::GripperCloseOutcome> outcomes;
  std::ostringstream expected_log;
  for (int i = 0; i < kActiveCycles; ++i) {
    const bool red_pick = i % 2 == 0;
    std::vector<arm::Detection> frame;
    // Keep the first placed red object visible throughout the run.
    if (i > 0) frame.push_back(placed_red);
    frame.push_back(detectionAt(calib, "red", 600.0, i));
    frame.push_back(detectionAt(calib, red_pick ? "red" : "blue", 170.0 + i,
                                red_pick ? -40.0 : 25.0));
    frames.push_back(std::move(frame));
    outcomes.push_back(red_pick ? arm::GripperCloseOutcome::kStoppedShort
                                : arm::GripperCloseOutcome::kReachedClosed);
    expected_log << (i == 0 ? 2 : 3) << " object(s) detected\n";
    if (i > 0) expected_log << "skipping placed: red\n";
  }
  frames.emplace_back();
  expected_log << "0 object(s) detected\ncycle " << kEmptyCycle
               << ": no sortable objects; stopping\n";

  size_t fetched = 0;
  FakeGraspDriver driver(outcomes);
  FakeClock clock;
  arm::SortingCycleOptions options;
  options.clock = clock.clock();
  arm::SortingRunReport run_report;
  ScopedStreamCapture capture;
  CHECK(arm::runSortingCycles(
            kEmptyCycle + 1,
            [&] {
              CHECK(driver.calls.size() == fetched * 9);
              return frames.at(fetched++);
            },
            calib, driver, arm::kDefaultParams, &run_report, options) ==
        kActiveCycles);
  CHECK(fetched == kEmptyCycle);
  CHECK(run_report.cycles_run == kEmptyCycle);
  CHECK(run_report.objects_sorted == kActiveCycles);
  CHECK(run_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(driver.calls.size() == kActiveCycles * 9);

  std::istringstream output(capture.out());
  std::ostringstream cycle_log;
  for (std::string line; std::getline(output, line);) {
    if (line.find("skipping placed: ") == 0) {
      cycle_log << line.substr(0, line.find(" @")) << '\n';
    } else if (line.find(" object(s) detected") != std::string::npos ||
               line.find(": no sortable objects; stopping") !=
                   std::string::npos) {
      cycle_log << line << '\n';
    }
  }
  CHECK(cycle_log.str() == expected_log.str());

  CHECK(run_report.skipped_unreachable.size() == kActiveCycles);
  CHECK(run_report.grasp_observations.size() == kActiveCycles);
  if (run_report.skipped_unreachable.size() != kActiveCycles ||
      run_report.grasp_observations.size() != kActiveCycles) return;
  for (int i = 0; i < kActiveCycles; ++i) {
    CHECK(isFullSequence(driver.calls, i * 9));
    const auto& skipped = run_report.skipped_unreachable[i];
    CHECK(skipped.cycle == i + 1);
    CHECK(skipped.label == "red");
    CHECK(std::fabs(skipped.world_xy.first - 600.0) < 1e-6);
    CHECK(std::fabs(skipped.world_xy.second - i) < 1e-6);
    CHECK(skipped.reason.find("pick approach") != std::string::npos);

    const auto& grasp = run_report.grasp_observations[i];
    CHECK(grasp.cycle == i + 1);
    CHECK(grasp.label == (i % 2 == 0 ? "red" : "blue"));
    CHECK(std::fabs(grasp.world_xy.first - (170.0 + i)) < 1e-6);
    CHECK(std::fabs(grasp.world_xy.second - (i % 2 == 0 ? -40.0 : 25.0)) <
          1e-6);
    CHECK(grasp.outcome == outcomes[i]);
  }
}

class TimelineDriver : public RecordingDriver {
 public:
  explicit TimelineDriver(std::vector<std::string>& events) : events_(events) {}
  void moveJoints(const arm::JointAngles& a) override {
    RecordingDriver::moveJoints(a);
    events_.push_back("moveJoints");
  }
  void setGripper(double v) override {
    RecordingDriver::setGripper(v);
    events_.push_back("setGripper");
  }

 private:
  std::vector<std::string>& events_;
};

void testSettleWaitOccursAfterRetreatAndBeforeCapture() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "green", 150.0, 55.0)}};

  // Default 300 ms settle wait across 3 cycles: no wait before cycle 1,
  // 300 ms after cycle 1 retreat before cycle 2 capture, 300 ms after
  // cycle 2 retreat before cycle 3 capture, and no trailing wait after
  // cycle 3.
  std::vector<std::string> events;
  FakeClock fake_clock;
  fake_clock.events = &events;
  TimelineDriver d(events);
  arm::SortingCycleOptions opts;
  CHECK(opts.settle_wait == arm::kDefaultCycleSettleWait);
  CHECK(opts.settle_wait == std::chrono::milliseconds{300});
  opts.clock = fake_clock.clock();

  size_t fetched = 0;
  std::vector<std::chrono::milliseconds> capture_times;
  arm::SortingRunReport run_report;
  CHECK(arm::runSortingCycles(
            3,
            [&] {
              capture_times.push_back(fake_clock.elapsed());
              events.push_back("capture:" + std::to_string(fetched + 1));
              return frames.at(fetched++);
            },
            calib, d, arm::kDefaultParams, &run_report, opts) == 3);
  CHECK(fetched == 3);
  CHECK(run_report.cycles_run == 3);
  CHECK(run_report.objects_sorted == 3);
  CHECK(d.calls.size() == 27);
  CHECK(capture_times.size() == 3);
  if (capture_times.size() == 3) {
    CHECK(capture_times[0] == std::chrono::milliseconds{0});
    CHECK(capture_times[1] == std::chrono::milliseconds{300});
    CHECK(capture_times[2] == std::chrono::milliseconds{600});
  }
  CHECK(fake_clock.elapsed() == std::chrono::milliseconds{600});

  // Verify exact ordering in the timeline:
  // capture:1 -> 9 driver ops (ending in retreat moveJoints) -> 15x sleep:20 ->
  // capture:2 -> 9 driver ops -> 15x sleep:20 -> capture:3 -> 9 driver ops.
  CHECK(events.size() == 1 + 9 + 15 + 1 + 9 + 15 + 1 + 9);
  if (events.size() == 60) {
    CHECK(events[0] == "capture:1");
    CHECK(events[9] == "moveJoints");
    CHECK(events[10] == "sleep:20");
    CHECK(events[24] == "sleep:20");
    CHECK(events[25] == "capture:2");
    CHECK(events[34] == "moveJoints");
    CHECK(events[35] == "sleep:20");
    CHECK(events[49] == "sleep:20");
    CHECK(events[50] == "capture:3");
    CHECK(events[59] == "moveJoints");
  }

  // Non-multiple-of-poll duration sleeps exact remainder (20 + 20 + 15 = 55 ms).
  FakeClock partial_clock;
  arm::SortingCycleOptions partial_opts;
  partial_opts.settle_wait = std::chrono::milliseconds{55};
  partial_opts.settle_poll = std::chrono::milliseconds{20};
  partial_opts.clock = partial_clock.clock();
  RecordingDriver partial_driver;
  size_t partial_fetched = 0;
  CHECK(arm::runSortingCycles(
            2, [&] { return frames.at(partial_fetched++); }, calib,
            partial_driver, arm::kDefaultParams, nullptr, partial_opts) == 2);
  CHECK(partial_clock.elapsed() == std::chrono::milliseconds{55});
  CHECK(partial_clock.sleeps.size() == 3);
  if (partial_clock.sleeps.size() == 3) {
    CHECK(partial_clock.sleeps[0] == std::chrono::milliseconds{20});
    CHECK(partial_clock.sleeps[1] == std::chrono::milliseconds{20});
    CHECK(partial_clock.sleeps[2] == std::chrono::milliseconds{15});
  }

  // Single-cycle run has no retreat-to-capture boundary, so zero settle wait.
  FakeClock single_clock;
  arm::SortingCycleOptions single_opts;
  single_opts.clock = single_clock.clock();
  RecordingDriver single_driver;
  CHECK(arm::runSortingCycles(
            1, [&] { return frames[0]; }, calib, single_driver,
            arm::kDefaultParams, nullptr, single_opts) == 1);
  CHECK(single_clock.sleeps.empty());
  CHECK(single_clock.elapsed() == std::chrono::milliseconds{0});

  // Early stop on empty cycle 2: waits before capture 2, no wait after cycle 2.
  const std::vector<std::vector<arm::Detection>> stop_frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {},
      {detectionAt(calib, "blue", 185.0, 25.0)}};
  FakeClock stop_clock;
  arm::SortingCycleOptions stop_opts;
  stop_opts.clock = stop_clock.clock();
  RecordingDriver stop_driver;
  size_t stop_fetched = 0;
  arm::SortingRunReport stop_report;
  CHECK(arm::runSortingCycles(
            3, [&] { return stop_frames.at(stop_fetched++); }, calib,
            stop_driver, arm::kDefaultParams, &stop_report, stop_opts) == 1);
  CHECK(stop_fetched == 2);
  CHECK(stop_report.stop_reason == arm::CycleStopReason::kNoSortableObjects);
  CHECK(stop_clock.elapsed() == std::chrono::milliseconds{300});
}

void testInterruptDuringSettleWaitStopsPromptly() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)}};

  // Interrupt arrives during the 2nd sleep slice of a long 5000 ms settle wait.
  FakeClock fake_clock;
  fake_clock.on_sleep = [&](std::chrono::milliseconds) {
    if (fake_clock.sleeps.size() == 2) arm::requestInterrupt();
  };
  arm::SortingCycleOptions opts;
  opts.settle_wait = std::chrono::milliseconds{5000};
  opts.settle_poll = std::chrono::milliseconds{20};
  opts.clock = fake_clock.clock();

  RecordingDriver d;
  size_t fetched = 0;
  bool thrown = false;
  arm::clearInterrupt();
  try {
    arm::runSortingCycles(2, [&] { return frames.at(fetched++); }, calib, d,
                          arm::kDefaultParams, nullptr, opts);
  } catch (const arm::InterruptedError&) {
    thrown = true;
  }
  arm::clearInterrupt();
  CHECK(thrown);
  CHECK(fetched == 1);
  CHECK(d.calls.size() == 9);
  CHECK(fake_clock.sleeps.size() == 2);
  CHECK(fake_clock.elapsed() == std::chrono::milliseconds{40});

  // Interrupt requested on the final retreat move of cycle 1 skips the wait.
  class InterruptOnRetreatDriver : public RecordingDriver {
   public:
    void moveJoints(const arm::JointAngles& a) override {
      RecordingDriver::moveJoints(a);
      if (calls.size() == 9) arm::requestInterrupt();
    }
  };
  FakeClock skipped_clock;
  arm::SortingCycleOptions skipped_opts;
  skipped_opts.settle_wait = std::chrono::milliseconds{5000};
  skipped_opts.clock = skipped_clock.clock();
  InterruptOnRetreatDriver retreat_driver;
  size_t retreat_fetched = 0;
  bool retreat_thrown = false;
  arm::clearInterrupt();
  try {
    arm::runSortingCycles(2, [&] { return frames.at(retreat_fetched++); },
                          calib, retreat_driver, arm::kDefaultParams, nullptr,
                          skipped_opts);
  } catch (const arm::InterruptedError&) {
    retreat_thrown = true;
  }
  arm::clearInterrupt();
  CHECK(retreat_thrown);
  CHECK(retreat_fetched == 1);
  CHECK(skipped_clock.sleeps.empty());
  CHECK(skipped_clock.elapsed() == std::chrono::milliseconds{0});
}

void testZeroSettleWaitDisablesWait() {
  const auto calib = makeCalib();
  const std::vector<std::vector<arm::Detection>> frames = {
      {detectionAt(calib, "red", 170.0, -40.0)},
      {detectionAt(calib, "blue", 185.0, 25.0)},
      {detectionAt(calib, "green", 150.0, 55.0)}};

  FakeClock fake_clock;
  arm::SortingCycleOptions opts;
  opts.settle_wait = std::chrono::milliseconds{0};
  opts.clock = fake_clock.clock();

  RecordingDriver d;
  size_t fetched = 0;
  arm::SortingRunReport run_report;
  CHECK(arm::runSortingCycles(
            3, [&] { return frames.at(fetched++); }, calib, d,
            arm::kDefaultParams, &run_report, opts) == 3);
  CHECK(fetched == 3);
  CHECK(run_report.cycles_run == 3);
  CHECK(run_report.objects_sorted == 3);
  CHECK(d.calls.size() == 27);
  CHECK(fake_clock.sleeps.empty());
  CHECK(fake_clock.now_calls == 0);
  CHECK(fake_clock.elapsed() == std::chrono::milliseconds{0});
}

void testInvalidSettleOptionsRejected() {
  const auto calib = makeCalib();
  const auto expectInvalid = [&](const arm::SortingCycleOptions& opts) {
    int fetched = 0;
    RecordingDriver d;
    bool thrown = false;
    try {
      arm::runSortingCycles(
          1,
          [&] {
            ++fetched;
            return std::vector<arm::Detection>();
          },
          calib, d, arm::kDefaultParams, nullptr, opts);
    } catch (const std::invalid_argument&) {
      thrown = true;
    }
    CHECK(thrown);
    CHECK(fetched == 0);
    CHECK(d.calls.empty());
  };

  arm::SortingCycleOptions neg_wait;
  neg_wait.settle_wait = std::chrono::milliseconds{-1};
  expectInvalid(neg_wait);

  arm::SortingCycleOptions zero_poll;
  zero_poll.settle_poll = std::chrono::milliseconds{0};
  expectInvalid(zero_poll);

  arm::SortingCycleOptions neg_poll;
  neg_poll.settle_poll = std::chrono::milliseconds{-5};
  expectInvalid(neg_poll);

  arm::SortingCycleOptions now_only;
  now_only.clock.now = [] { return arm::CycleClock::TimePoint{}; };
  expectInvalid(now_only);

  arm::SortingCycleOptions sleep_only;
  sleep_only.clock.sleep_for = [](std::chrono::milliseconds) {};
  expectInvalid(sleep_only);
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
  testEmptyFirstFrameStopsCleanly();
  testEmptyAfterSomeCyclesStopsCleanly();
  testOnlyPlacedOrUnsortableDetectionsStopCleanly();
  testInvalidCycleCount();
  testProviderErrorPropagates();
  testInterruptDuringEmptyFinalCapture();
  testInterruptWhileProcessingEmptyFrame();
  testInterruptBeforeCapture();
  testPlacedPositionExcludedInLaterCycle();
  testFreshTargetOutsideRadiusAndOtherColorNotExcluded();
  testFailedPlaceDoesNotExcludePosition();
  testPlacedExclusionDoesNotLeakAcrossRuns();
  testMixedReachableAndUnreachableInCycles();
  testAllUnreachableStopsCleanlyLikeEmpty();
  testPartiallyUnreachableNeverCommanded();
  testGraspObservationBothOutcomesPreserveBehavior();
  testGraspObservationMixedAcrossCyclesAndSkips();
  testLongRunMixedSortingCycles();
  testSettleWaitOccursAfterRetreatAndBeforeCapture();
  testInterruptDuringSettleWaitStopsPromptly();
  testZeroSettleWaitDisablesWait();
  testInvalidSettleOptionsRejected();
  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) std::printf("ALL TESTS PASSED\n");
  return g_failures == 0 ? 0 : 1;
}
