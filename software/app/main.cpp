// Color-sorting pick-and-place sequence.
//
// Connects detection (vision) -> coordinate conversion (calibration) ->
// IK (ik) -> driving (arm_driver). The stub driver is the default:
//
//   color_sort --synthetic        synthetic detections + stub driver
//   color_sort --image photo.jpg --calibration calib.txt
//                                 (only when built with OpenCV)
//   color_sort --camera-url http://<host>/capture --calibration calib.txt
//                                 one frame over HTTP (OpenCV only);
//                                 --cycles <n> repeats capture and sort
//
// --port <device> selects the STS3215 driver over POSIX serial.
// --arm-calibration <file> loads measured IK geometry and servo settings.
// The servo settings apply when using the STS3215 driver.
#include <charconv>
#include <chrono>
#include <cstring>
#include <exception>
#include <iostream>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "app/arm_driver.h"
#include "app/camera_url.h"
#include "app/driver_calibration.h"
#include "app/interrupt.h"
#include "app/serial_transport.h"
#include "app/sort_sequence.h"
#include "app/sts3215_driver.h"
#include "core/calibration.h"
#include "vision/detection.h"
#include "vision/hsv_ranges.h"

#ifdef COLOR_SORT_WITH_OPENCV
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

#include <cerrno>

#include <opencv2/imgcodecs.hpp>

#include "app/http_response.h"
#include "vision/color_detector.h"
#endif

namespace {

// --- Synthetic scene for dry runs -------------------------------------
// The camera is assumed to view the work area x: 80..280, y: -100..100
// [mm]; the 4 correspondences below define that geometry.
const std::vector<std::pair<double, double>> kSynthWorldCorners = {
    {80.0, -100.0}, {280.0, -100.0}, {280.0, 100.0}, {80.0, 100.0}};
const std::vector<std::pair<double, double>> kSynthPixelCorners = {
    {40.0, 440.0}, {600.0, 440.0}, {600.0, 40.0}, {40.0, 40.0}};
// Objects in the synthetic scene: (color label, work-plane position [mm]).
const std::vector<std::pair<std::string, std::pair<double, double>>>
    kSynthObjects = {
        {"red", {170.0, -40.0}},
        {"blue", {185.0, 25.0}},
        {"green", {150.0, 55.0}},
        {"yellow", {205.0, -60.0}},
};

// Build the synthetic calibration and detection list directly, without
// rendering or processing any image (so this path needs no OpenCV).
std::pair<std::vector<arm::Detection>, arm::PlaneCalibration>
buildSyntheticScene() {
  arm::PlaneCalibration calib =
      arm::PlaneCalibration::compute(kSynthPixelCorners, kSynthWorldCorners);
  std::vector<arm::Detection> detections;
  for (const auto& obj : kSynthObjects) {
    const std::pair<double, double> px =
        calib.worldToPixel(obj.second.first, obj.second.second);
    arm::Detection det;
    det.label = obj.first;
    det.centroid_px = {px.first, px.second};
    det.area_px = 1500.0;  // nominal value; unused in the dry run
    det.bbox = {static_cast<int>(px.first) - 22,
                static_cast<int>(px.second) - 22, 44, 44};
    detections.push_back(det);
  }
  return {detections, calib};
}

#ifdef COLOR_SORT_WITH_OPENCV
// --- One-shot HTTP fetch for --camera-url -----------------------------
constexpr int kHttpTimeoutMs = 10000;  // shared deadline for socket waits
constexpr std::size_t kHttpMaxBytes = 16 * 1024 * 1024;

using Deadline = std::chrono::steady_clock::time_point;

// Closes the socket on every exit path.
struct Socket {
  int fd = -1;
  ~Socket() {
    if (fd >= 0) ::close(fd);
  }
};

// Wait until fd is ready for the given poll events. Returns false, with
// errno set, on timeout or failure.
bool waitFor(int fd, short events, Deadline deadline) {
  for (;;) {
    const auto left = std::chrono::duration_cast<std::chrono::milliseconds>(
                          deadline - std::chrono::steady_clock::now())
                          .count();
    pollfd p{fd, events, 0};
    const int n = left > 0 ? ::poll(&p, 1, static_cast<int>(left)) : 0;
    if (n > 0) return true;
    if (n == 0) {
      errno = ETIMEDOUT;
      return false;
    }
    if (errno != EINTR) return false;
  }
}

// Open a TCP connection to host:port, trying each resolved address.
// The socket is left non-blocking.
void connectTo(Socket& sock, const std::string& host, const std::string& port,
               Deadline deadline) {
  addrinfo hints{};
  hints.ai_family = AF_UNSPEC;
  hints.ai_socktype = SOCK_STREAM;
  addrinfo* list = nullptr;
  const int rc = ::getaddrinfo(host.c_str(), port.c_str(), &hints, &list);
  if (rc != 0) {
    throw std::runtime_error("resolve " + host + ": " + ::gai_strerror(rc));
  }
  const std::unique_ptr<addrinfo, void (*)(addrinfo*)> guard(list,
                                                             ::freeaddrinfo);
  int error = 0;
  for (const addrinfo* ai = list; ai != nullptr; ai = ai->ai_next) {
    if (sock.fd >= 0) ::close(sock.fd);
    sock.fd = ::socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    if (sock.fd < 0 || ::fcntl(sock.fd, F_SETFL, O_NONBLOCK) != 0) {
      error = errno;
      continue;
    }
    if (::connect(sock.fd, ai->ai_addr, ai->ai_addrlen) == 0) return;
    if (errno != EINPROGRESS || !waitFor(sock.fd, POLLOUT, deadline)) {
      error = errno;
      continue;
    }
    socklen_t len = sizeof(error);
    if (::getsockopt(sock.fd, SOL_SOCKET, SO_ERROR, &error, &len) != 0) {
      error = errno;
    }
    if (error == 0) return;
  }
  throw std::runtime_error("connect " + host + ":" + port + ": " +
                           std::strerror(error));
}

// GET the parsed camera URL and return the response body; url is only
// used in error messages. When the server sends a Content-Length, the
// body is complete once that many bytes have arrived (the connection may
// stay open) and a shorter body at EOF is an error; without one, the body
// runs to EOF. Throws std::runtime_error on any failure.
std::string httpGet(const std::string& url, const arm::CameraUrl& camera) {
  const Deadline deadline = std::chrono::steady_clock::now() +
                            std::chrono::milliseconds(kHttpTimeoutMs);
  Socket sock;
  connectTo(sock, camera.host, camera.port, deadline);

#ifdef MSG_NOSIGNAL
  constexpr int kSendFlags = MSG_NOSIGNAL;  // no SIGPIPE if the peer left
#else
  constexpr int kSendFlags = 0;
#endif
  const std::string request = "GET " + camera.target + " HTTP/1.1\r\nHost: " +
                              camera.authority +
                              "\r\nConnection: close\r\n\r\n";
  std::size_t sent = 0;
  while (sent < request.size()) {
    if (!waitFor(sock.fd, POLLOUT, deadline)) {
      throw std::runtime_error(std::string("send: ") + std::strerror(errno));
    }
    const ssize_t n = ::send(sock.fd, request.data() + sent,
                             request.size() - sent, kSendFlags);
    if (n < 0) {
      if (errno == EAGAIN || errno == EINTR) continue;
      throw std::runtime_error(std::string("send: ") + std::strerror(errno));
    }
    sent += static_cast<std::size_t>(n);
  }

  std::string response;
  char buf[4096];
  arm::HttpResponseParser parser;
  for (;;) {
    if (!waitFor(sock.fd, POLLIN, deadline)) {
      throw std::runtime_error(std::string("receive: ") +
                               std::strerror(errno));
    }
    const ssize_t n = ::recv(sock.fd, buf, sizeof(buf), 0);
    if (n < 0) {
      if (errno == EAGAIN || errno == EINTR) continue;
      throw std::runtime_error(std::string("receive: ") +
                               std::strerror(errno));
    }
    response.append(buf, static_cast<std::size_t>(n));
    if (response.size() > kHttpMaxBytes) {
      throw std::runtime_error("response too large from " + url);
    }
    try {
      if (const auto body = parser.parse(response, n == 0)) {
        return std::string(*body);
      }
    } catch (const std::runtime_error& e) {
      throw std::runtime_error(std::string(e.what()) + " from " + url);
    }
  }
}

// Fetch one JPEG from the camera and decode it to a BGR frame.
cv::Mat fetchFrame(const std::string& url, const arm::CameraUrl& camera) {
  const std::string body = httpGet(url, camera);
  const std::vector<unsigned char> bytes(body.begin(), body.end());
  const cv::Mat frame = cv::imdecode(bytes, cv::IMREAD_COLOR);
  if (frame.empty()) {
    throw std::runtime_error("could not decode image from " + url);
  }
  return frame;
}
#endif

// Parse a whole string as an int >= min_value; empty on anything else.
std::optional<int> parseIntAtLeast(const char* text, int min_value) {
  if (min_value >= 0 && text[0] == '-') return std::nullopt;
  const char* end = text + std::strlen(text);
  int value = 0;
  const auto result = std::from_chars(text, end, value);
  if (result.ec != std::errc() || result.ptr != end || value < min_value) {
    return std::nullopt;
  }
  return value;
}

void printUsage(const char* argv0) {
  std::cerr << "usage: " << argv0 << " --synthetic [options]\n"
            << "       " << argv0
            << " --image <file> --calibration <file> [options]\n"
            << "       " << argv0
            << " --camera-url <url> --calibration <file> [options]\n"
            << "  --camera-url fetches one JPEG from http://host[:port]/path;\n"
            << "  it cannot be combined with --image.\n"
            << "  --cycles <n> captures and sorts up to n times (positive integer,\n"
            << "  default 1); stops cleanly when a capture has no sortable objects.\n"
            << "  Values above 1 require --camera-url.\n"
            << "  --settle-ms <ms> waits after arm retreat before each subsequent\n"
            << "  fresh capture (non-negative integer, default "
            << arm::kDefaultCycleSettleWait.count() << " ms; 0 disables).\n"
            << "  The default is provisional, not an acceptance criterion.\n"
            << "  --hsv-ranges <file> loads measured HSV JSON for image or camera.\n"
            << "  --arm-calibration <file> loads arm geometry and servo JSON.\n"
            << "  In stub mode it affects IK and validates servo settings,\n"
            << "  which only apply with --port.\n"
            << "  --port <device> selects the real STS3215 driver on that serial\n"
            << "  device (Pico bridge or bus adapter); without it, the\n"
            << "  stub driver is used and nothing moves.\n";
}

}  // namespace

int main(int argc, char** argv) {
  bool synthetic = false;
  std::string image_path;
  std::string camera_url;
  std::string calibration_path;
  const char* arm_calibration_path = nullptr;
  const char* hsv_ranges_path = nullptr;
  std::string port;
  int cycles = 1;
  int settle_ms = static_cast<int>(arm::kDefaultCycleSettleWait.count());
  std::set<std::string> seen;  // each option is allowed once
  for (int i = 1; i < argc; ++i) {
    // Option values are consumed below via ++i, and an unknown option
    // exits on first sight, so only a known option can repeat here.
    if (!seen.insert(argv[i]).second) {
      std::cerr << "duplicate option: " << argv[i] << "\n";
      return 2;
    }
    if (std::strcmp(argv[i], "--synthetic") == 0) {
      synthetic = true;
    } else if (std::strcmp(argv[i], "--image") == 0 && i + 1 < argc) {
      image_path = argv[++i];
    } else if (std::strcmp(argv[i], "--camera-url") == 0 && i + 1 < argc) {
      camera_url = argv[++i];
    } else if (std::strcmp(argv[i], "--calibration") == 0 && i + 1 < argc) {
      calibration_path = argv[++i];
    } else if (std::strcmp(argv[i], "--arm-calibration") == 0 &&
               i + 1 < argc) {
      arm_calibration_path = argv[++i];
    } else if (std::strcmp(argv[i], "--hsv-ranges") == 0 && i + 1 < argc) {
      hsv_ranges_path = argv[++i];
    } else if (std::strcmp(argv[i], "--port") == 0 && i + 1 < argc) {
      port = argv[++i];
    } else if (std::strcmp(argv[i], "--cycles") == 0 && i + 1 < argc) {
      const std::optional<int> value = parseIntAtLeast(argv[++i], 1);
      if (!value) {
        std::cerr << "--cycles requires a positive integer: " << argv[i]
                  << "\n";
        return 2;
      }
      cycles = *value;
    } else if (std::strcmp(argv[i], "--settle-ms") == 0 && i + 1 < argc) {
      const std::optional<int> value = parseIntAtLeast(argv[++i], 0);
      if (!value) {
        std::cerr << "--settle-ms requires a non-negative integer: " << argv[i]
                  << "\n";
        return 2;
      }
      settle_ms = *value;
    } else {
      printUsage(argv[0]);
      return 2;
    }
  }
  // Exactly one of --synthetic / --image / --camera-url is required.
  const int sources = static_cast<int>(synthetic) +
                      static_cast<int>(!image_path.empty()) +
                      static_cast<int>(!camera_url.empty());
  if (sources != 1) {
    printUsage(argv[0]);
    return 2;
  }
  if (cycles > 1 && camera_url.empty()) {
    std::cerr << "--cycles above 1 requires --camera-url\n";
    return 2;
  }

  if (synthetic && hsv_ranges_path) {
    std::cerr << "--hsv-ranges requires --image or --camera-url\n";
    return 2;
  }
  // Reject a bad URL before opening any file, socket or serial device.
  std::optional<arm::CameraUrl> camera;
  if (!camera_url.empty()) {
    try {
      camera = arm::parseCameraUrl(camera_url);
    } catch (const std::invalid_argument& e) {
      std::cerr << "error: --camera-url: " << e.what() << "\n";
      return 2;
    }
  }
  std::optional<arm::HsvRangesProfile> hsv_ranges;
  if (hsv_ranges_path) {
    try {
      hsv_ranges = arm::loadHsvRangesProfile(hsv_ranges_path);
    } catch (const std::exception& e) {
      std::cerr << "error: --hsv-ranges " << hsv_ranges_path << ": "
                << e.what() << "\n";
      return 1;
    }
  }
#ifdef COLOR_SORT_WITH_OPENCV
  const auto& colors = hsv_ranges ? hsv_ranges->colors : arm::defaultColors();
#endif

  std::optional<arm::DriverCalibration> arm_calibration;
  if (arm_calibration_path) {
    try {
      arm_calibration = arm::loadDriverCalibration(arm_calibration_path);
    } catch (const std::exception& e) {
      std::cerr << "error: --arm-calibration " << arm_calibration_path << ": "
                << e.what() << "\n";
      return 1;
    }
  }

  std::vector<arm::Detection> detections;
  arm::PlaneCalibration calib;
  try {
    if (synthetic) {
      auto scene = buildSyntheticScene();
      detections = scene.first;
      calib = scene.second;
    } else {
      if (calibration_path.empty()) {
        std::cerr << (camera_url.empty() ? "--image" : "--camera-url")
                  << " requires --calibration\n";
        return 2;
      }
#ifdef COLOR_SORT_WITH_OPENCV
      // Camera frames are captured per cycle, once the driver is up.
      if (camera_url.empty()) {
        detections = arm::detectColors(arm::loadImage(image_path), colors);
      }
      calib = arm::PlaneCalibration::load(calibration_path);
#else
      std::cerr << "this build has no OpenCV support; "
                << (camera_url.empty() ? "--image" : "--camera-url")
                << " is unavailable (use --synthetic)\n";
      return 1;
#endif
    }
  } catch (const std::exception& e) {
    std::cerr << "error: " << e.what() << "\n";
    return 1;
  }

  if (arm_calibration) {
    std::cout << "arm calibration profile version: "
              << arm::formatProfileVersion(arm_calibration->profile_version)
              << "\n";
  }
  if (!synthetic) {
    std::cout << "plane calibration profile version: "
              << arm::formatProfileVersion(calib.profile_version) << "\n";
  }
  if (hsv_ranges) {
    std::cout << "hsv ranges profile version: "
              << arm::formatProfileVersion(hsv_ranges->profile_version) << "\n";
  }

  // Called once per cycle. A camera run captures a new frame each time;
  // the other inputs have one fixed set and are limited to one cycle.
  const arm::DetectionProvider provider = [&] {
#ifdef COLOR_SORT_WITH_OPENCV
    if (!camera_url.empty())
      return arm::detectColors(fetchFrame(camera_url, *camera), colors);
#endif
    return detections;
  };

  arm::installInterruptHandler();
  // Without --port this is a dry run on the stub driver. With --port,
  // the real STS3215 driver talks to the bus on that device.
  std::unique_ptr<arm::ByteTransport> transport;
  std::unique_ptr<arm::ArmDriver> driver;
  int done = 0;
  arm::SortingRunReport report;
  try {
    if (port.empty()) {
      driver = std::make_unique<arm::StubArmDriver>();
    } else {
      transport = std::make_unique<arm::SerialTransport>(port);
      auto sts_driver = std::make_unique<arm::Sts3215ArmDriver>(
          *transport, 2.0, 6000, 20, arm::interruptRequested);
      if (arm_calibration) {
        arm::applyDriverCalibration(*sts_driver, *arm_calibration);
      }
      driver = std::move(sts_driver);
    }
    driver->connect();
    const auto& params =
        arm_calibration ? arm_calibration->arm_params : arm::kDefaultParams;
    arm::SortingCycleOptions cycle_options;
    cycle_options.settle_wait = std::chrono::milliseconds(settle_ms);
    done = arm::runSortingCycles(cycles, provider, calib, *driver, params,
                                 &report, cycle_options);
    driver->disconnect();
  } catch (const arm::InterruptedError&) {
    // Ctrl-C: torque off if possible, then exit 130.
    if (driver && !port.empty()) {
      try {
        driver->disconnect();
      } catch (...) {
        // Nothing more to do; the exit status says it all.
      }
    }
    std::cerr << "interrupted\n";
    return 130;
  } catch (const std::exception& e) {
    // Do not leave torque on against an obstruction. The stub has no
    // torque, so it is left alone.
    if (driver && !port.empty()) {
      try {
        driver->disconnect();
      } catch (...) {
        // The original error below is the one to report.
      }
    }
    std::cerr << "error: " << e.what() << "\n";
    return 1;
  }
  std::cout << "sorting complete: " << done << " object(s)";
  if (!report.skipped_unreachable.empty()) {
    std::cout << ", " << report.skipped_unreachable.size()
              << " unreachable skipped";
  }
  if (!report.grasp_observations.empty()) {
    std::size_t stopped_short = 0;
    std::size_t reached_closed = 0;
    for (const auto& obs : report.grasp_observations) {
      if (obs.outcome == arm::GripperCloseOutcome::kStoppedShort) {
        ++stopped_short;
      } else {
        ++reached_closed;
      }
    }
    std::cout << " [grasp: " << stopped_short << " stopped_short, "
              << reached_closed << " reached_closed]";
  }
  if (report.stop_reason == arm::CycleStopReason::kNoSortableObjects) {
    std::cout << " (stopped after cycle " << report.cycles_run
              << ": no sortable objects)";
  }
  std::cout << "\n";
  return 0;
}
