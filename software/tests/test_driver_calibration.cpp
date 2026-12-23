#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>

#include "app/driver_calibration.h"

namespace {

int checks = 0;
int failures = 0;
void check(bool ok, const char* label) {
  ++checks;
  if (!ok) {
    ++failures;
    std::printf("FAIL: %s\n", label);
  }
}
#define CHECK(expr) check((expr), #expr)

const std::string kJson = R"({
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 0, "sign_flip": true},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2049, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 3072, "sign_flip": true},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 4095, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 4095, "open_steps": 0},
  "arm_params": {
    "link1": 115.25, "link2": 115.10000000000000000001, "link3": 90,
    "shoulder_z": 95.5, "shoulder_offset": -0.3
  }
})";

const std::string kVersionedJson = R"({
  "profile_version": 1,
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 0, "sign_flip": true},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2049, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 3072, "sign_flip": true},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 4095, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 4095, "open_steps": 0},
  "arm_params": {
    "link1": 115.25, "link2": 115.10000000000000000001, "link3": 90,
    "shoulder_z": 95.5, "shoulder_offset": -0.3
  }
})";

void verify(const arm::DriverCalibration& calibration, double expected_link2,
            double expected_offset, std::optional<int> expected_version) {
  CHECK(calibration.profile_version == expected_version);
  CHECK(arm::formatProfileVersion(calibration.profile_version) ==
        (expected_version ? std::to_string(*expected_version) : "unversioned"));
  const int steps[] = {0, 2048, 2049, 3072, 4095};
  for (std::size_t i = 0; i < calibration.joints.size(); ++i) {
    CHECK(calibration.joints[i].reference_steps == steps[i]);
    CHECK(calibration.joints[i].sign_flip == (i == 0 || i == 3));
  }
  CHECK(calibration.closed_steps == 4095);
  CHECK(calibration.open_steps == 0);
  const auto& p = calibration.arm_params;
  CHECK(p.link1 == 115.25);
  CHECK(std::abs(p.link2 - expected_link2) < 1e-12);
  CHECK(p.link3 == 90);
  CHECK(p.shoulder_z == 95.5);
  CHECK(std::abs(p.shoulder_offset - expected_offset) < 1e-12);
}

template <typename Read>
void rejects(Read read, const char* label) {
  try {
    read();
    check(false, label);
  } catch (const std::runtime_error& error) {
    check(*error.what() != '\0', label);
  }
}

std::string replaceOnce(std::string text, std::string_view from,
                        std::string_view to) {
  const auto pos = text.find(from);
  CHECK(pos != std::string::npos);
  if (pos != std::string::npos) text.replace(pos, from.size(), to);
  return text;
}

}  // namespace

int main(int argc, char** argv) {
  // Optional: verify an exported or legacy calibration file from CLI.
  if (argc == 2 || (argc == 3 && std::strcmp(argv[2], "--unversioned") == 0)) {
    const auto loaded = arm::loadDriverCalibration(argv[1]);
    const std::optional<int> expected =
        argc == 3 ? std::nullopt
                  : std::optional<int>(arm::kCalibrationProfileVersion);
    CHECK(loaded.profile_version == expected);
    CHECK(arm::formatProfileVersion(loaded.profile_version) ==
          (expected ? "1" : "unversioned"));
    return failures != 0;
  }
  const std::filesystem::path path = "synthetic_driver_calibration.json";
  {
    std::ofstream out(path, std::ios::binary);
    out << kJson;
    CHECK(static_cast<bool>(out));
  }
  try {
    // Legacy file without profile_version loads and reports as unversioned.
    verify(arm::loadDriverCalibration(path), 115.1, -0.3, std::nullopt);
    {
      std::ofstream out(path, std::ios::binary);
      out << kVersionedJson;
      CHECK(static_cast<bool>(out));
    }
    verify(arm::loadDriverCalibration(path), 115.1, -0.3, 1);
    const std::string reordered =
        "\r\n\t{"
        "\"arm_params\":{\"shoulder_offset\":0,\"shoulder_z\":95.5,"
        "\"link3\":90,\"link2\":1.15E+2,\"link1\":115.25},"
        "\"gripper\":{\"open_steps\":0,\"closed_steps\":4095},"
        "\"joints\":["
        "{\"sign_flip\":true,\"joint\"\t:\r\n\"base\",\"reference_steps\":0,\"id\":1},"
        "{\"id\":2,\"joint\":\"shoulder\",\"reference_steps\":2048,\"sign_flip\":false},"
        "{\"id\":3,\"joint\":\"elbow\",\"reference_steps\":2049,\"sign_flip\":false},"
        "{\"id\":4,\"joint\":\"wrist_pitch\",\"reference_steps\":3072,\"sign_flip\":true},"
        "{\"id\":5,\"joint\":\"wrist_roll\",\"reference_steps\":4095,\"sign_flip\":false}"
        "],\"profile_version\":1}\t\n";
    verify(arm::parseDriverCalibration(reordered), 115.0, 0.0, 1);
  } catch (const std::runtime_error& error) {
    check(false, error.what());
  }
  std::filesystem::remove(path);
  rejects([&] { arm::loadDriverCalibration(path); }, "missing file");
  rejects([] { arm::loadDriverCalibration("."); }, "directory path");

  const std::string j1 = R"({"id": 1, "joint": "base", "reference_steps": 0, "sign_flip": true})";
  const std::string j2 = R"({"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false})";
  const std::string j5 = R"({"id": 5, "joint": "wrist_roll", "reference_steps": 4095, "sign_flip": false})";

  const struct {
    const char* label;
    std::string original;
    std::string replacement;
  } cases[] = {
      {"duplicate joint key", "\"id\": 1", "\"id\": 1, \"id\": 1"},
      {"duplicate top key", "\"gripper\":", "\"gripper\": {\"closed_steps\": 1, \"open_steps\": 2}, \"gripper\":"},
      {"extra key", "\"id\": 1", "\"id\": 1, \"Extra-Key\": 1"},
      {"missing joint key", "\"id\": 1, ", ""},
      {"missing top key", "\"gripper\": {\"closed_steps\": 4095, \"open_steps\": 0},\n", ""},
      {"wrong joint id", "\"id\": 1", "\"id\": 2"},
      {"wrong joint name", "\"base\"", "\"shoulder\""},
      {"swapped joint order", j1 + ",\n    " + j2, j2 + ",\n    " + j1},
      {"too few joints", ",\n    " + j5, ""},
      {"too many joints", j5, j5 + ", " + j5},
      {"float reference_steps", "3072", "3072.0"},
      {"exponent reference_steps", "3072", "3072e0"},
      {"float id", "\"id\": 1", "\"id\": 1.0"},
      {"float open_steps", "\"open_steps\": 0", "\"open_steps\": 0.0"},
      {"steps above 4095", "3072", "4096"},
      {"negative steps", "3072", "-1"},
      {"integer overflow", "3072", "9999999999999999999999"},
      {"gripper above 4095", "\"closed_steps\": 4095", "\"closed_steps\": 4096"},
      {"negative gripper", "\"open_steps\": 0", "\"open_steps\": -1"},
      {"equal gripper endpoints", "4095, \"open_steps\": 0", "0, \"open_steps\": 0"},
      {"int sign_flip", "true", "1"},
      {"trailing chars after bool", "true", "truex"},
      {"zero link1", "115.25", "0"},
      {"negative link2", "115.10000000000000000001", "-1"},
      {"zero shoulder_z", "95.5", "0.0"},
      {"NaN", "115.25", "NaN"},
      {"Infinity", "115.25", "Infinity"},
      {"-Infinity", "-0.3", "-Infinity"},
      {"double overflow", "115.25", "1e9999"},
      {"double underflow", "-0.3", "1e-400"},
      {"leading zero", "115.25", "0115"},
      {"trailing dot", "115.25", "115."},
      {"leading dot", "115.25", ".5"},
      {"leading plus", "115.25", "+115"},
      {"incomplete exponent", "115.25", "1e+"},
      {"hex float offset", "-0.3", "0x1p1"},
      {"bad escape", "\"base\"", "\"ba\\qse\""},
      {"unicode escape", "\"base\"", "\"ba\\u0073e\""},
      {"bad unicode escape", "\"base\"", "\"ba\\u00x0se\""},
      {"newline in string", "\"base\"", "\"ba\nse\""},
      {"unterminated string", "\"base\"", "\"base"},
      {"non-json whitespace", "\"id\": 1", "\"id\":\x0b" "1"},
      {"trailing comma object", "-0.3\n  }", "-0.3,\n  }"},
      {"trailing comma array", "]", ",]"},
  };
  for (const auto& item : cases) {
    rejects([&] {
      arm::parseDriverCalibration(
          replaceOnce(kJson, item.original, item.replacement));
    }, item.label);
  }

  for (const char* bad_version :
       {"0", "-1", "2", "1.0", "1e0", "\"1\"", "true", "null",
        "9999999999999999999999"}) {
    rejects([&] {
      arm::parseDriverCalibration(replaceOnce(
          kVersionedJson, "\"profile_version\": 1",
          std::string("\"profile_version\": ") + bad_version));
    }, bad_version);
  }
  rejects([] {
    arm::parseDriverCalibration(replaceOnce(
        kVersionedJson, "\"profile_version\": 1",
        "\"profile_version\": 1, \"profile_version\": 1"));
  }, "duplicate profile_version");

  rejects([] { arm::parseDriverCalibration(replaceOnce(kJson, "base", std::string("ba\0se", 5))); },
          "embedded NUL in string");
  rejects([] { arm::parseDriverCalibration(kJson + std::string(1, '\0')); }, "trailing NUL");
  rejects([] { arm::parseDriverCalibration(kJson + "{}"); }, "trailing data");
  rejects([] { arm::parseDriverCalibration(kJson.substr(0, kJson.size() - 1)); },
          "truncated object");
  rejects([] { arm::parseDriverCalibration(""); }, "empty input");

  std::printf("%d checks, %d failure(s)\n", checks, failures);
  if (failures == 0) std::printf("ALL TESTS PASSED\n");
  return failures != 0;
}
