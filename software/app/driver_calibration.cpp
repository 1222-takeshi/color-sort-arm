#include "app/driver_calibration.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <fstream>
#include <initializer_list>
#include <stdexcept>
#include <string>

#include "app/sts3215_driver.h"

namespace arm {
namespace {

class CalibrationParser {
 public:
  explicit CalibrationParser(std::string_view json) : json_(json) {}

  DriverCalibration parse() {
    DriverCalibration result{};
    object({"joints", "gripper", "arm_params"}, [&](std::size_t field) {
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
      }
    });
    whitespace();
    if (pos_ != json_.size()) fail("unexpected trailing data");
    return result;
  }

 private:
  [[noreturn]] void fail(const std::string& message) const {
    throw std::runtime_error("Driver calibration at byte " +
                             std::to_string(pos_) + ": " + message);
  }

  char peek() const { return pos_ < json_.size() ? json_[pos_] : '\0'; }

  void whitespace() {
    while (peek() == ' ' || peek() == '\t' || peek() == '\r' || peek() == '\n')
      ++pos_;
  }

  bool take(char ch) {
    if (peek() != ch) return false;
    ++pos_;
    return true;
  }

  void expect(char ch) {
    whitespace();
    if (!take(ch)) fail(std::string("expected '") + ch + "'");
  }

  std::string_view readString() {
    expect('"');
    const auto start = pos_;
    // Schema keys and joint names are emitted as literal ASCII identifiers.
    while (pos_ < json_.size()) {
      const auto ch = static_cast<unsigned char>(json_[pos_]);
      if (ch == '"') {
        const auto text = json_.substr(start, pos_ - start);
        ++pos_;
        return text;
      }
      if (ch == '\\') fail("escape sequences are not supported in strings");
      if (ch < 0x20 || ch == 0x7F) fail("control character in string");
      if (ch >= 0x80) fail("non-ASCII byte in string");
      ++pos_;
    }
    fail("unterminated string");
  }

  template <typename ReadField>
  void object(std::initializer_list<std::string_view> keys, ReadField read) {
    expect('{');
    unsigned seen = 0;
    whitespace();
    if (!take('}')) {
      while (true) {
        const auto key = readString();
        const auto found = std::find(keys.begin(), keys.end(), key);
        if (found == keys.end()) fail("unknown key '" + std::string(key) + "'");
        const auto index = found - keys.begin();
        const unsigned bit = 1u << index;
        if (seen & bit) fail("duplicate key '" + std::string(key) + "'");
        seen |= bit;
        expect(':');
        read(index);
        whitespace();
        if (take('}')) break;
        expect(',');
      }
    }
    for (std::size_t i = 0; i < keys.size(); ++i) {
      if (!(seen & (1u << i)))
        fail("missing key '" + std::string(keys.begin()[i]) + "'");
    }
  }

  bool digit() const { return peek() >= '0' && peek() <= '9'; }

  void digits() {
    if (!digit()) fail("expected a digit in number");
    while (digit()) ++pos_;
  }

  std::string_view number() {
    whitespace();
    const auto start = pos_;
    take('-');
    if (take('0')) {
      if (digit()) fail("leading zero in number");
    } else {
      digits();
    }
    if (take('.')) digits();
    if (take('e') || take('E')) {
      if (!take('+')) take('-');
      digits();
    }
    return json_.substr(start, pos_ - start);
  }

  template <typename T>
  T readNumber(const char* error) {
    const auto token = number();
    const auto end = token.data() + token.size();
    T value{};
    const auto parsed = std::from_chars(token.data(), end, value);
    if (parsed.ec == std::errc::result_out_of_range) fail("number out of range");
    if (parsed.ec != std::errc{} || parsed.ptr != end) fail(error);
    return value;
  }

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

  std::string_view json_;
  std::size_t pos_ = 0;
};

}  // namespace

DriverCalibration parseDriverCalibration(std::string_view json) {
  return CalibrationParser(json).parse();
}

DriverCalibration loadDriverCalibration(const std::filesystem::path& path) {
  std::ifstream input(path, std::ios::binary);
  if (!input) throw std::runtime_error("Cannot open driver calibration: " + path.string());

  std::string json;
  char buffer[4096];
  while (input.read(buffer, sizeof(buffer))) json.append(buffer, sizeof(buffer));
  if (input.bad() || !input.eof())
    throw std::runtime_error("Cannot read driver calibration: " + path.string());
  json.append(buffer, static_cast<std::size_t>(input.gcount()));
  return parseDriverCalibration(json);
}

void applyDriverCalibration(Sts3215ArmDriver& driver,
                            const DriverCalibration& calibration) {
  std::array<JointCalibration, 6> joints{};  // ID 6 keeps its default.
  std::copy(calibration.joints.begin(), calibration.joints.end(), joints.begin());
  driver.setCalibration(joints);
  driver.setGripperEndpoints(calibration.closed_steps, calibration.open_steps);
}

}  // namespace arm
