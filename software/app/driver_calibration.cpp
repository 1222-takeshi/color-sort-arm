#include "app/driver_calibration.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <string>

#include "app/sts3215_driver.h"
#include "core/strict_json.h"

namespace arm {
namespace {

class CalibrationParser : private detail::StrictJson {
 public:
  explicit CalibrationParser(std::string_view json)
      : StrictJson(json, "Driver calibration") {}

  DriverCalibration parse() {
    DriverCalibration result{};
    object({"joints", "gripper", "arm_params", "profile_version"},
           [&](std::size_t field) {
      switch (field) {
        case 0: readJoints(result.joints); break;
        case 1:
          object({"closed_steps", "open_steps"}, [&](std::size_t endpoint) {
            (endpoint == 0 ? result.closed_steps : result.open_steps) =
                integer(0, kStepsPerRevolution - 1);
          });
          if (result.closed_steps == result.open_steps)
            fail("gripper closed_steps and open_steps must differ");
          break;
        case 2: readArmParams(result.arm_params); break;
        case 3:
          result.profile_version =
              readProfileVersion(kCalibrationProfileVersion);
          break;
      }
    }, 3);
    finish();
    return result;
  }

 private:
  int integer(int min, int max) {
    const int value = readNumber<int>("expected an integer without fraction or exponent");
    if (value < min || value > max)
      fail("integer outside " + std::to_string(min) + ".." + std::to_string(max));
    return value;
  }

  bool boolean() {
    whitespace();
    const auto tail = json_.substr(pos_);
    if (tail.substr(0, 4) == "true") {
      pos_ += 4;
      return true;
    }
    if (tail.substr(0, 5) == "false") {
      pos_ += 5;
      return false;
    }
    fail("expected true or false");
  }

  void readJoints(std::array<JointCalibration, 5>& joints) {
    constexpr std::string_view names[] = {"base", "shoulder", "elbow",
                                          "wrist_pitch", "wrist_roll"};
    expect('[');
    for (std::size_t i = 0; i < joints.size(); ++i) {
      if (i != 0) expect(',');
      const int id = static_cast<int>(i) + 1;
      object({"id", "joint", "reference_steps", "sign_flip"}, [&](std::size_t field) {
        switch (field) {
          case 0:
            if (integer(1, 5) != id) fail("expected joint id " + std::to_string(id));
            break;
          case 1:
            if (readString() != names[i])
              fail("expected joint '" + std::string(names[i]) + "'");
            break;
          case 2: joints[i].reference_steps = integer(0, kStepsPerRevolution - 1); break;
          case 3: joints[i].sign_flip = boolean(); break;
        }
      });
    }
    expect(']');
  }

  void readArmParams(ArmParams& params) {
    double* const values[] = {&params.link1, &params.link2, &params.link3,
                              &params.shoulder_z, &params.shoulder_offset};
    object({"link1", "link2", "link3", "shoulder_z", "shoulder_offset"},
           [&](std::size_t field) {
      const double value = readNumber<double>("expected a representable arm parameter");
      if (!std::isfinite(value)) fail("arm parameter must be finite");
      if (field < 4 && value <= 0) fail("link lengths and shoulder_z must be positive");
      *values[field] = value;
    });
  }
};

}  // namespace

DriverCalibration parseDriverCalibration(std::string_view json) {
  return CalibrationParser(json).parse();
}

DriverCalibration loadDriverCalibration(const std::filesystem::path& path) {
  return parseDriverCalibration(detail::readJsonFile(path, "driver calibration"));
}

void applyDriverCalibration(Sts3215ArmDriver& driver,
                            const DriverCalibration& calibration) {
  std::array<JointCalibration, 6> joints{};  // ID 6 keeps its default.
  std::copy(calibration.joints.begin(), calibration.joints.end(), joints.begin());
  driver.setCalibration(joints);
  driver.setGripperEndpoints(calibration.closed_steps, calibration.open_steps);
}

}  // namespace arm
