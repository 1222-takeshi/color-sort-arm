#include "vision/color_detector.h"

#include <cstdio>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

int checks = 0;
int failures = 0;

void check(bool ok, const char* description, int line) {
  ++checks;
  if (!ok) {
    ++failures;
    std::printf("FAIL (line %d): %s\n", line, description);
  }
}

#define CHECK(expr) check((expr), #expr, __LINE__)

void expectInvalid(const cv::Mat& frame,
                   const std::vector<arm::ColorRange>& colors,
                   double min_area, const char* message) {
  try {
    arm::detectColors(frame, colors, min_area);
  } catch (const std::invalid_argument& error) {
    check(std::string(error.what()).find(message) != std::string::npos,
          error.what(), __LINE__);
    return;
  } catch (const std::exception& error) {
    check(false, error.what(), __LINE__);
    return;
  }
  check(false, message, __LINE__);
}

void testInvalidInputs() {
  const cv::Mat frame = cv::Mat::zeros(16, 16, CV_8UC3);
  const auto& defaults = arm::defaultColors();
  expectInvalid({}, defaults, 1, "empty frame");
  expectInvalid(cv::Mat::zeros(16, 16, CV_8UC1), defaults, 1, "CV_8UC3");
  expectInvalid(cv::Mat::zeros(16, 16, CV_32FC3), defaults, 1, "CV_8UC3");
  const int sizes[] = {2, 3, 4};
  expectInvalid(cv::Mat::zeros(3, sizes, CV_8UC3), defaults, 1, "2D");

  for (double area : {0.0, -1.0, std::numeric_limits<double>::infinity(),
                      std::numeric_limits<double>::quiet_NaN()}) {
    expectInvalid(frame, defaults, area, "min_area_px");
  }

  expectInvalid(frame, {}, 1, "color list");
  const arm::HsvRange valid{{0, 0, 0}, {179, 255, 255}};
  expectInvalid(frame, {{"", {valid}}}, 1, "empty color label");
  expectInvalid(frame, {{"red", {valid}}, {"red", {valid}}}, 1,
                "duplicate color label");
  expectInvalid(frame, {{"red", {}}}, 1, "no HSV intervals");

  for (int channel = 0; channel < 3; ++channel) {
    arm::HsvRange invalid = valid;
    invalid.lower[channel] = -1;
    expectInvalid(frame, {{"red", {valid, invalid}}}, 1, "out of range");
    invalid = valid;
    ++invalid.upper[channel];
    expectInvalid(frame, {{"red", {invalid}}}, 1, "out of range");
    invalid = valid;
    invalid.lower[channel] = 2;
    invalid.upper[channel] = 1;
    expectInvalid(frame, {{"red", {invalid}}}, 1, "lower exceeds upper");
  }
}

void testSyntheticBlobs() {
  cv::Mat frame = cv::Mat::zeros(120, 140, CV_8UC3);
  frame(cv::Rect(10, 10, 25, 25)).setTo(cv::Scalar(0, 255, 255));
  frame(cv::Rect(50, 10, 20, 20)).setTo(cv::Scalar(0, 0, 255));
  frame(cv::Rect(10, 55, 20, 20)).setTo(cv::Scalar(255, 0, 0));
  frame(cv::Rect(90, 75, 20, 20)).setTo(cv::Scalar(255, 0, 0));
  frame(cv::Rect(50, 55, 10, 10)).setTo(cv::Scalar(0, 255, 0));

  const auto detections = arm::detectColors(frame);
  CHECK(detections.size() == 4);
  if (detections.size() != 4) return;
  CHECK(detections[0].label == "yellow");
  CHECK(detections[0].area_px == 576.0);
  CHECK(detections[0].centroid_px.x == 22.0);
  CHECK(detections[0].centroid_px.y == 22.0);
  const auto& bbox = detections[0].bbox;
  CHECK(bbox.x == 10 && bbox.y == 10 && bbox.w == 25 && bbox.h == 25);
  CHECK(detections[1].label == "blue" && detections[1].centroid_px.x == 19.5);
  CHECK(detections[2].label == "blue" && detections[2].centroid_px.x == 99.5);
  CHECK(detections[3].label == "red");
  for (std::size_t i = 1; i < detections.size(); ++i) {
    CHECK(detections[i].area_px == 361.0);
  }
  CHECK(arm::detectColors(frame, arm::defaultColors(), 361.0).size() == 4);
  CHECK(arm::detectColors(frame, arm::defaultColors(), 362.0).size() == 1);
}

}  // namespace

int main() {
  testInvalidInputs();
  testSyntheticBlobs();
  std::printf("%d checks, %d failures\n", checks, failures);
  return failures == 0 ? 0 : 1;
}
