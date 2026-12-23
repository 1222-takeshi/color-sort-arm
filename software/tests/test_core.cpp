// Unit tests for the dependency-free core library.
// Single assert-style binary with no external test framework; exits with
// a non-zero status if any check fails.
//
// Coverage mirrors the reference test suite: IK/FK round trips, tool
// pitch handling, base-angle quadrants, unreachable targets (too far /
// too close), custom geometry parameters, homography corner exactness,
// both conversion directions, batch conversion, and save/load.
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "core/aim.h"
#include "core/calibration.h"
#include "core/ik.h"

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

bool near(double a, double b, double tol) { return std::abs(a - b) <= tol; }

#define CHECK(cond) report(static_cast<bool>(cond), #cond, __LINE__)
#define CHECK_NEAR(a, b, tol) \
  report(near((a), (b), (tol)), #a " ~= " #b, __LINE__)
#define CHECK_THROWS_AS(expr, type)                              \
  do {                                                           \
    bool caught = false;                                         \
    try {                                                        \
      expr;                                                      \
    } catch (const type&) {                                      \
      caught = true;                                             \
    } catch (...) {                                              \
    }                                                            \
    report(caught, #expr " throws " #type, __LINE__);            \
  } while (0)

// ---------------------------------------------------------------- IK --
void testIkFkRoundtrip() {
  const double targets[][3] = {
      {170.0, -40.0, 20.0}, {185.0, 25.0, 20.0}, {150.0, 55.0, 60.0},
      {120.0, 0.0, 120.0},  {200.0, -80.0, 40.0}, {100.0, 100.0, 80.0},
  };
  for (const auto& t : targets) {
    for (const arm::ElbowMode mode :
         {arm::ElbowMode::kUp, arm::ElbowMode::kDown}) {
      const arm::JointAngles angles =
          arm::solveIk(t[0], t[1], t[2], -90.0, mode);
      const arm::Pose pose = arm::forwardKinematics(angles);
      CHECK_NEAR(pose.x, t[0], 1e-6);
      CHECK_NEAR(pose.y, t[1], 1e-6);
      CHECK_NEAR(pose.z, t[2], 1e-6);
      CHECK_NEAR(pose.tool_pitch, -90.0, 1e-6);
    }
  }
}

void testToolPitchRespected() {
  for (const double pitch : {-90.0, -60.0, -45.0, 0.0}) {
    const arm::JointAngles angles = arm::solveIk(160.0, 30.0, 90.0, pitch);
    const arm::Pose pose = arm::forwardKinematics(angles);
    CHECK_NEAR(pose.tool_pitch, pitch, 1e-6);
    CHECK_NEAR(pose.x, 160.0, 1e-6);
    CHECK_NEAR(pose.y, 30.0, 1e-6);
    CHECK_NEAR(pose.z, 90.0, 1e-6);
  }
}

void testFkIkRoundtripFromAngles() {
  arm::JointAngles original;
  original.base = 30.0;
  original.shoulder = 40.0;
  original.elbow = -70.0;
  original.wrist = -60.0;
  const arm::Pose pose = arm::forwardKinematics(original);
  const arm::JointAngles solved = arm::solveIk(
      pose.x, pose.y, pose.z, pose.tool_pitch, arm::ElbowMode::kUp);
  const arm::Pose back = arm::forwardKinematics(solved);
  CHECK_NEAR(back.x, pose.x, 1e-6);
  CHECK_NEAR(back.y, pose.y, 1e-6);
  CHECK_NEAR(back.z, pose.z, 1e-6);
}

void testBaseAngleQuadrants() {
  const double targets[][2] = {{-150.0, 50.0}, {-120.0, -80.0}, {0.0, 180.0}};
  for (const auto& t : targets) {
    const arm::JointAngles angles = arm::solveIk(t[0], t[1], 60.0);
    const double expected =
        std::atan2(t[1], t[0]) * 180.0 / 3.14159265358979323846;
    CHECK_NEAR(angles.base, expected, 1e-9);
  }
}

void testUnreachableTooFar() {
  CHECK_THROWS_AS(arm::solveIk(1000.0, 0.0, 0.0), arm::UnreachableError);
  CHECK(!arm::isReachable(1000.0, 0.0, 0.0));
}

void testUnreachableTooClose() {
  // With |L1 - L2| = 90 mm there is an inner unreachable region; with
  // tool_pitch = -90 the wrist center sits 90 mm above the tip, so the
  // tip (30, 0, 5) puts the wrist center 30 mm from the shoulder.
  arm::ArmParams params;
  params.link1 = 150.0;
  params.link2 = 60.0;
  params.link3 = 90.0;
  params.shoulder_z = 95.0;
  params.shoulder_offset = 0.0;
  CHECK_THROWS_AS(arm::solveIk(30.0, 0.0, 5.0, -90.0, arm::ElbowMode::kUp,
                               params),
                  arm::UnreachableError);
  CHECK(!arm::isReachable(30.0, 0.0, 5.0, -90.0, params));
}

void testReachableTrue() { CHECK(arm::isReachable(170.0, -40.0, 20.0)); }

void testCustomParamsChangeReach() {
  arm::ArmParams small;
  small.link1 = 50.0;
  small.link2 = 50.0;
  small.link3 = 30.0;
  small.shoulder_z = 40.0;
  small.shoulder_offset = 0.0;
  CHECK(!arm::isReachable(170.0, 0.0, 20.0, -90.0, small));
  const arm::JointAngles angles =
      arm::solveIk(70.0, 0.0, 20.0, -90.0, arm::ElbowMode::kUp, small);
  const arm::Pose pose = arm::forwardKinematics(angles, small);
  CHECK_NEAR(pose.x, 70.0, 1e-6);
  CHECK_NEAR(pose.y, 0.0, 1e-6);
  CHECK_NEAR(pose.z, 20.0, 1e-6);
}

void testInvalidIkInput() {
  const double inf = std::numeric_limits<double>::infinity();
  const auto check_target = [](double x, double y, double z, double pitch,
                               const arm::ArmParams& params) {
    CHECK_THROWS_AS(arm::solveIk(x, y, z, pitch, arm::ElbowMode::kUp, params),
                    std::invalid_argument);
    CHECK(!arm::isReachable(x, y, z, pitch, params));
  };
  for (double bad : {std::numeric_limits<double>::quiet_NaN(), inf, -inf}) {
    check_target(bad, -40, 20, -90, arm::kDefaultParams);
    check_target(170, bad, 20, -90, arm::kDefaultParams);
    check_target(170, -40, bad, -90, arm::kDefaultParams);
    check_target(170, -40, 20, bad, arm::kDefaultParams);
  }
  for (auto field : {&arm::ArmParams::link1, &arm::ArmParams::link2,
                     &arm::ArmParams::link3, &arm::ArmParams::shoulder_z,
                     &arm::ArmParams::shoulder_offset}) {
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), inf, -inf,
                       0.0, -1.0}) {
      if (field == &arm::ArmParams::shoulder_offset && std::isfinite(bad))
        continue;
      arm::ArmParams params;
      params.*field = bad;
      check_target(170, -40, 20, -90, params);
    }
  }
}

// ------------------------------------------------------- calibration --
const std::vector<std::pair<double, double>> kWorldCorners = {
    {80.0, -100.0}, {280.0, -100.0}, {280.0, 100.0}, {80.0, 100.0}};
// Trapezoid-distorted pixel positions, to look perspective-like.
const std::vector<std::pair<double, double>> kPixelCorners = {
    {60.0, 430.0}, {590.0, 450.0}, {560.0, 60.0}, {90.0, 40.0}};

void testCornersMapExactly() {
  const arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kPixelCorners, kWorldCorners);
  for (std::size_t i = 0; i < 4; ++i) {
    const auto w = calib.pixelToWorld(kPixelCorners[i].first,
                                      kPixelCorners[i].second);
    CHECK_NEAR(w.first, kWorldCorners[i].first, 1e-4);
    CHECK_NEAR(w.second, kWorldCorners[i].second, 1e-4);
    const auto p = calib.worldToPixel(kWorldCorners[i].first,
                                      kWorldCorners[i].second);
    CHECK_NEAR(p.first, kPixelCorners[i].first, 1e-4);
    CHECK_NEAR(p.second, kPixelCorners[i].second, 1e-4);
  }
}

void testWorldPixelRoundtrip() {
  const arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kPixelCorners, kWorldCorners);
  std::mt19937 rng(42);
  std::uniform_real_distribution<double> dx(90.0, 270.0);
  std::uniform_real_distribution<double> dy(-90.0, 90.0);
  for (int i = 0; i < 50; ++i) {
    const double x = dx(rng);
    const double y = dy(rng);
    const auto px = calib.worldToPixel(x, y);
    const auto back = calib.pixelToWorld(px.first, px.second);
    CHECK_NEAR(back.first, x, 1e-6);
    CHECK_NEAR(back.second, y, 1e-6);
  }
}

void testPixelWorldRoundtrip() {
  const arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kPixelCorners, kWorldCorners);
  std::mt19937 rng(7);
  std::uniform_real_distribution<double> du(100.0, 550.0);
  std::uniform_real_distribution<double> dv(80.0, 420.0);
  for (int i = 0; i < 50; ++i) {
    const double u = du(rng);
    const double v = dv(rng);
    const auto w = calib.pixelToWorld(u, v);
    const auto back = calib.worldToPixel(w.first, w.second);
    CHECK_NEAR(back.first, u, 1e-6);
    CHECK_NEAR(back.second, v, 1e-6);
  }
}

void testSaveLoadRoundtrip() {
  const arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kPixelCorners, kWorldCorners);
  CHECK(calib.profile_version == arm::kCalibrationProfileVersion);
  const std::filesystem::path path =
      std::filesystem::temp_directory_path() / "color_sort_test_calib.txt";
  calib.save(path.string());
  {
    std::ifstream saved(path);
    std::string text((std::istreambuf_iterator<char>(saved)),
                     std::istreambuf_iterator<char>());
    CHECK(text.find("profile_version 1\n") != std::string::npos);
  }
  const arm::PlaneCalibration loaded =
      arm::PlaneCalibration::load(path.string());
  CHECK(loaded.profile_version == arm::kCalibrationProfileVersion);
  CHECK(arm::formatProfileVersion(loaded.profile_version) == "1");
  for (int r = 0; r < 3; ++r)
    for (int c = 0; c < 3; ++c)
      CHECK_NEAR(loaded.homography[r][c], calib.homography[r][c], 1e-9);
  const auto a = calib.pixelToWorld(320.0, 240.0);
  const auto b = loaded.pixelToWorld(320.0, 240.0);
  CHECK_NEAR(b.first, a.first, 1e-9);
  CHECK_NEAR(b.second, a.second, 1e-9);
  CHECK(loaded.pixel_points == kPixelCorners);
  CHECK(loaded.world_points == kWorldCorners);
  std::filesystem::remove(path);
}

void testRequiresFourPoints() {
  const std::vector<std::pair<double, double>> three_px(kPixelCorners.begin(),
                                                        kPixelCorners.begin() + 3);
  const std::vector<std::pair<double, double>> three_w(kWorldCorners.begin(),
                                                       kWorldCorners.begin() + 3);
  CHECK_THROWS_AS(arm::PlaneCalibration::compute(three_px, three_w),
                  std::invalid_argument);
}

void testBatchConversion() {
  const arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kPixelCorners, kWorldCorners);
  const std::vector<std::pair<double, double>> pts = {
      {100.0, 100.0}, {320.0, 240.0}, {500.0, 400.0}};
  const auto out = calib.pixelsToWorld(pts);
  CHECK(out.size() == 3);
  for (std::size_t i = 0; i < pts.size(); ++i) {
    const auto single = calib.pixelToWorld(pts[i].first, pts[i].second);
    CHECK(out[i] == single);
  }
}

struct TempCalibFile {
  std::filesystem::path path;
  explicit TempCalibFile(const std::string& content)
      : path(std::filesystem::temp_directory_path() /
             "color_sort_test_calib_case.txt") {
    std::ofstream out(path, std::ios::binary);
    out.write(content.data(), static_cast<std::streamsize>(content.size()));
  }
  ~TempCalibFile() { std::filesystem::remove(path); }
};

arm::PlaneCalibration loadCalibrationText(const std::string& content) {
  TempCalibFile file(content);
  return arm::PlaneCalibration::load(file.path.string());
}

void testLoadValidVariations() {
  const auto legacy = loadCalibrationText(
      "# header\r\n"
      "world_points 4 # reordered section\r\n1 2 3 4 5 6 7 8\r\n"
      "homography\r\n+1 0 0\r\n0 1 0\r\n0 0 1\r\n"
      "pixel_points 4\r\n1 2 3 4 5 6 7 8\r\n# trailing comment");
  const std::vector<std::pair<double, double>> points = {
      {1, 2}, {3, 4}, {5, 6}, {7, 8}};
  CHECK(!legacy.profile_version.has_value());
  CHECK(arm::formatProfileVersion(legacy.profile_version) == "unversioned");
  CHECK(legacy.world_points == points);
  CHECK(legacy.pixel_points == points);
  CHECK_NEAR(legacy.pixelToWorld(2, 3).first, 2, 1e-9);
  CHECK_NEAR(legacy.pixelToWorld(2, 3).second, 3, 1e-9);

  const auto versioned = loadCalibrationText(
      "# header\n"
      "world_points 4 1 2 3 4 5 6 7 8\n"
      "profile_version 1 # inline comment\n"
      "homography 1 0 0 0 1 0 0 0 1\n"
      "pixel_points 4 1 2 3 4 5 6 7 8\n");
  CHECK(versioned.profile_version == 1);
  CHECK(arm::formatProfileVersion(versioned.profile_version) == "1");
}

void testLoadRejectsInvalidFiles() {
  const std::string h = "homography 1 0 0 0 1 0 0 0 1\n";
  const std::string p = "pixel_points 4 1 2 3 4 5 6 7 8\n";
  const std::string w = "world_points 4 1 2 3 4 5 6 7 8\n";
  const std::string complete = h + p + w;
  const std::string invalid[] = {
      "", "# only comments", p + w, h + w, h + p,
      complete + h, complete + p, complete + w,
      "profile_version 1\n" + complete + "profile_version 1\n",
      "profile_version\n" + complete,
      "profile_version 0\n" + complete,
      "profile_version -1\n" + complete,
      "profile_version 2\n" + complete,
      "profile_version 1.0\n" + complete,
      "profile_version v1\n" + complete,
      "profile_version 99999999999999999999999\n" + complete,
      "homography 1 0 0 0 1 0 0 0",
      "homography nan 0 0 0 1 0 0 0 1\n" + p + w,
      "homography 1x 0 0 0 1 0 0 0 1\n" + p + w,
      "homography 1 2 3 1 2 3 4 5 6\n" + p + w,
      h + "pixel_points\n" + w,
      h + "pixel_points 4.0 1 2 3 4 5 6 7 8\n" + w,
      h + "pixel_points -1\n" + w,
      h + "pixel_points 99999999999999999999999\n" + w,
      h + "pixel_points 1000000000\n" + w,
      h + "pixel_points 1 1 2\n" + w,
      h + "pixel_points 4 1 2 3 4 5 6 7\n" + w,
      h + p + "world_points 4 1 2 3 4 5 6 7",
      h + p + "world_points 4 1 2 3 4 5 6 7 -inf",
      complete + "extra", complete + '\0',
  };
  for (const auto& content : invalid) {
    CHECK_THROWS_AS(loadCalibrationText(content), std::runtime_error);
  }
}

void testHomographyRejectsInvalidProjection() {
  arm::PlaneCalibration calibration;
  // The forward and inverse denominators are u + 1 and 1 - x.
  calibration.homography = {{{1, 0, 0}, {0, 1, 0}, {1, 0, 1}}};
  const double nan = std::numeric_limits<double>::quiet_NaN();
  const double inf = std::numeric_limits<double>::infinity();
  CHECK_THROWS_AS(calibration.pixelToWorld(nan, 0), std::invalid_argument);
  CHECK_THROWS_AS(calibration.worldToPixel(0, inf), std::invalid_argument);
  CHECK_THROWS_AS(calibration.pixelToWorld(std::nextafter(-1.0, 0.0), 0),
                  std::runtime_error);
  CHECK_THROWS_AS(calibration.worldToPixel(std::nextafter(1.0, 0.0), 0),
                  std::runtime_error);
}

void testAimCardinalDirections() {
  const double headings[] = {0.0, 90.0, 180.0, 270.0};
  const double targets[][2] = {{110.0, 20.0}, {10.0, 120.0},
                               {-90.0, 20.0}, {10.0, -80.0}};
  for (int i = 0; i < 4; ++i) {
    const auto aim = arm::solveAim({10.0, 20.0, 100.0, headings[i]},
                                   targets[i][0], targets[i][1]);
    CHECK(aim.reachable);
    CHECK_NEAR(aim.pan_deg, 0.0, 1e-9);
    CHECK_NEAR(aim.tilt_deg, -45.0, 1e-9);
  }

  const auto left = arm::solveAim({0.0, 0.0, 50.0, 45.0}, 0.0, 100.0);
  const auto right = arm::solveAim({0.0, 0.0, 50.0, 45.0}, 100.0, 0.0);
  CHECK(left.reachable);
  CHECK(right.reachable);
  CHECK_NEAR(left.pan_deg, 45.0, 1e-9);
  CHECK_NEAR(right.pan_deg, -45.0, 1e-9);

  const auto wrapped = arm::solveAim({0.0, 0.0, 50.0, 170.0}, -100.0, -100.0);
  CHECK(wrapped.reachable);
  CHECK_NEAR(wrapped.pan_deg, 55.0, 1e-9);
}

void testAimHeightVariations() {
  const auto low = arm::solveAim({0.0, 0.0, 50.0, 0.0}, 100.0, 0.0);
  const auto high = arm::solveAim({0.0, 0.0, 200.0, 0.0}, 100.0, 0.0);
  const auto below = arm::solveAim({0.0, 0.0, -50.0, 0.0}, 100.0, 0.0);
  CHECK(low.reachable);
  CHECK(high.reachable);
  CHECK(below.reachable);
  CHECK_NEAR(low.tilt_deg, -26.565051177, 1e-9);
  CHECK_NEAR(high.tilt_deg, -63.434948823, 1e-9);
  CHECK_NEAR(below.tilt_deg, 26.565051177, 1e-9);
}

void testAimLimits() {
  const auto left = arm::solveAim({0.0, 0.0, 50.0, -86.0}, 100.0, 0.0);
  const auto right = arm::solveAim({0.0, 0.0, 50.0, 86.0}, 100.0, 0.0);
  const auto down = arm::solveAim({0.0, 0.0, 400.0, 0.0}, 100.0, 0.0);
  const auto up = arm::solveAim({0.0, 0.0, -100.0, 0.0}, 100.0, 0.0);
  CHECK(!left.reachable && left.pan_deg > 85.0);
  CHECK(!right.reachable && right.pan_deg < -85.0);
  CHECK(!down.reachable && down.tilt_deg < -75.0);
  CHECK(!up.reachable && up.tilt_deg > 35.0);
  CHECK(arm::solveAim({0.0, 0.0, 50.0, -85.0}, 100.0, 0.0).reachable);
  CHECK(arm::solveAim({0.0, 0.0, 50.0, 85.0}, 100.0, 0.0).reachable);
  CHECK(!arm::solveAim({10.0, 20.0, 50.0, 0.0}, 10.0, 20.0).reachable);
  CHECK(!arm::solveAim({10.0, 20.0, 0.0, 0.0}, 10.0, 20.0).reachable);
}

}  // namespace

int main() {
  testInvalidIkInput();
  testIkFkRoundtrip();
  testToolPitchRespected();
  testFkIkRoundtripFromAngles();
  testBaseAngleQuadrants();
  testUnreachableTooFar();
  testUnreachableTooClose();
  testReachableTrue();
  testCustomParamsChangeReach();

  testCornersMapExactly();
  testWorldPixelRoundtrip();
  testPixelWorldRoundtrip();
  testSaveLoadRoundtrip();
  testRequiresFourPoints();
  testBatchConversion();
  testLoadValidVariations();
  testLoadRejectsInvalidFiles();
  testHomographyRejectsInvalidProjection();

  testAimCardinalDirections();
  testAimHeightVariations();
  testAimLimits();

  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) {
    std::printf("ALL TESTS PASSED\n");
    return 0;
  }
  return 1;
}
