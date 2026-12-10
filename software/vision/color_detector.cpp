#include "vision/color_detector.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <tuple>
#include <unordered_set>

#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>
#if CV_VERSION_MAJOR >= 5
// OpenCV 5 moved contourArea / moments / boundingRect into the
// geometry module; OpenCV 4 declares them via imgproc.hpp.
#include <opencv2/geometry/2d.hpp>
#endif

namespace arm {

std::vector<Detection> detectColors(const cv::Mat& frame_bgr,
                                    const std::vector<ColorRange>& colors,
                                    double min_area_px) {
  if (frame_bgr.empty()) {
    throw std::invalid_argument("empty frame passed to detectColors");
  }
  if (frame_bgr.dims != 2 || frame_bgr.type() != CV_8UC3) {
    throw std::invalid_argument("detectColors requires a 2D CV_8UC3 BGR frame");
  }
  if (!std::isfinite(min_area_px) || min_area_px <= 0.0) {
    throw std::invalid_argument("min_area_px must be finite and positive");
  }
  if (colors.empty()) {
    throw std::invalid_argument("color list must contain at least one color");
  }

  std::unordered_set<std::string> labels;
  constexpr int kMaxHsv[] = {179, 255, 255};
  constexpr const char* kChannels[] = {"H", "S", "V"};
  for (const ColorRange& color : colors) {
    if (color.name.empty()) {
      throw std::invalid_argument("empty color label");
    }
    if (!labels.insert(color.name).second) {
      throw std::invalid_argument("duplicate color label: " + color.name);
    }
    if (color.ranges.empty()) {
      throw std::invalid_argument("no HSV intervals for color: " + color.name);
    }
    for (const HsvRange& range : color.ranges) {
      for (int channel = 0; channel < 3; ++channel) {
        const int lower = range.lower[channel];
        const int upper = range.upper[channel];
        if (lower < 0 || lower > kMaxHsv[channel] ||
            upper < 0 || upper > kMaxHsv[channel]) {
          throw std::invalid_argument(color.name + ": " + kChannels[channel] +
                                      " bounds out of range (0-" +
                                      std::to_string(kMaxHsv[channel]) + ")");
        }
        if (lower > upper) {
          throw std::invalid_argument(color.name + ": " + kChannels[channel] +
                                      " lower exceeds upper");
        }
      }
    }
  }

  cv::Mat hsv;
  cv::cvtColor(frame_bgr, hsv, cv::COLOR_BGR2HSV);
  const cv::Mat kernel =
      cv::getStructuringElement(cv::MORPH_RECT, cv::Size(5, 5));
  std::vector<Detection> detections;

  for (const ColorRange& color : colors) {
    cv::Mat mask = cv::Mat::zeros(hsv.rows, hsv.cols, CV_8UC1);
    for (const HsvRange& range : color.ranges) {
      cv::Mat part;
      cv::inRange(hsv, cv::Scalar(range.lower[0], range.lower[1], range.lower[2]),
                  cv::Scalar(range.upper[0], range.upper[1], range.upper[2]),
                  part);
      cv::bitwise_or(mask, part, mask);
    }
    // Drop small noise and fill holes.
    cv::morphologyEx(mask, mask, cv::MORPH_OPEN, kernel);
    cv::morphologyEx(mask, mask, cv::MORPH_CLOSE, kernel);

    std::vector<std::vector<cv::Point>> contours;
    cv::findContours(mask, contours, cv::RETR_EXTERNAL,
                     cv::CHAIN_APPROX_SIMPLE);
    for (const auto& contour : contours) {
      const double area = cv::contourArea(contour);
      if (area < min_area_px) continue;
      const cv::Moments moments = cv::moments(contour);
      if (moments.m00 == 0.0) continue;
      const cv::Rect rect = cv::boundingRect(contour);
      Detection det;
      det.label = color.name;
      det.centroid_px = {moments.m10 / moments.m00, moments.m01 / moments.m00};
      det.area_px = area;
      det.bbox = {rect.x, rect.y, rect.width, rect.height};
      detections.push_back(det);
    }
  }

  const auto sort_key = [](const Detection& det) {
    return std::tie(det.label, det.centroid_px.x, det.centroid_px.y,
                    det.bbox.x, det.bbox.y, det.bbox.w, det.bbox.h);
  };
  std::sort(detections.begin(), detections.end(),
            [&](const Detection& a, const Detection& b) {
              if (a.area_px != b.area_px) return a.area_px > b.area_px;
              return sort_key(a) < sort_key(b);
            });
  return detections;
}

cv::Mat loadImage(const std::string& path) {
  cv::Mat img = cv::imread(path);
  if (img.empty()) {
    throw std::runtime_error("could not read image: " + path);
  }
  return img;
}

std::vector<Detection> detectInImage(const std::string& path,
                                     const std::vector<ColorRange>& colors,
                                     double min_area_px) {
  return detectColors(loadImage(path), colors, min_area_px);
}

}  // namespace arm
