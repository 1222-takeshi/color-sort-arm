#include "vision/hsv_ranges.h"

#include <cstdio>
#include <cstring>
#include <fstream>
#include <optional>
#include <stdexcept>
#include <string>

namespace {

const std::string kJson = R"({
  "yellow": [{"upper": [35,255,255], "lower": [20,90,80]}],
  "blue": [{"lower": [95,90,60], "upper": [130,255,255]}],
  "red": [{"lower": [170,90,70], "upper": [179,255,255]},
          {"lower": [0,0,0], "upper": [0,0,0]}],
  "green": [{"lower": [40,70,60], "upper": [85,255,255]}]
})";

const std::string kVersionedJson = R"({
  "profile_version": 1,
  "yellow": [{"upper": [35,255,255], "lower": [20,90,80]}],
  "blue": [{"lower": [95,90,60], "upper": [130,255,255]}],
  "red": [{"lower": [170,90,70], "upper": [179,255,255]},
          {"lower": [0,0,0], "upper": [0,0,0]}],
  "green": [{"lower": [40,70,60], "upper": [85,255,255]}]
})";

int failures = 0;

void check(bool passed, const char* description) {
  if (!passed) {
    ++failures;
    std::fprintf(stderr, "FAIL: %s\n", description);
  }
}

#define CHECK(expr) check((expr), #expr)

template <typename Read>
void rejects(Read read, const char* description) {
  try {
    read();
    check(false, description);
  } catch (const std::runtime_error& error) {
    check(*error.what() != '\0', description);
  }
}

void rejectsReplacement(std::string_view before, std::string_view after) {
  auto json = kJson;
  const auto pos = json.find(before);
  CHECK(pos != std::string::npos);
  if (pos == std::string::npos) return;
  json.replace(pos, before.size(), after);
  rejects([&] { arm::parseHsvRanges(json); }, json.c_str());
}

void verify(const std::vector<arm::ColorRange>& colors) {
  auto expected = arm::defaultColors();
  expected[0].ranges = {{{170, 90, 70}, {179, 255, 255}}, {{0, 0, 0}, {0, 0, 0}}};
  CHECK(colors.size() == expected.size());
  if (colors.size() != expected.size()) return;
  for (std::size_t color = 0; color < colors.size(); ++color) {
    const auto& actual = colors[color];
    const auto& wanted = expected[color];
    CHECK(actual.name == wanted.name);
    CHECK(actual.ranges.size() == wanted.ranges.size());
    if (actual.ranges.size() != wanted.ranges.size()) continue;
    for (std::size_t i = 0; i < actual.ranges.size(); ++i) {
      CHECK(actual.ranges[i].lower == wanted.ranges[i].lower);
      CHECK(actual.ranges[i].upper == wanted.ranges[i].upper);
    }
  }
}

}  // namespace

int main(int argc, char** argv) {
  // Optional: verify an exported or legacy record file against the fixture ranges.
  if (argc == 2 || (argc == 3 && std::strcmp(argv[2], "--unversioned") == 0)) {
    const auto profile = arm::loadHsvRangesProfile(argv[1]);
    const std::optional<int> expected =
        argc == 3 ? std::nullopt
                  : std::optional<int>(arm::kCalibrationProfileVersion);
    CHECK(profile.profile_version == expected);
    CHECK(arm::formatProfileVersion(profile.profile_version) ==
          (expected ? "1" : "unversioned"));
    verify(profile.colors);
    return failures == 0 ? 0 : 1;
  }
  const std::filesystem::path path = "synthetic_hsv_ranges.json";
  {
    std::ofstream output(path, std::ios::binary);
    output << kJson;
    CHECK(static_cast<bool>(output));
  }
  const auto legacy_parsed = arm::parseHsvRangesProfile("\r\t " + kJson + "\n");
  CHECK(!legacy_parsed.profile_version.has_value());
  CHECK(arm::formatProfileVersion(legacy_parsed.profile_version) == "unversioned");
  verify(legacy_parsed.colors);
  verify(arm::parseHsvRanges("\r\t " + kJson + "\n"));
  const auto legacy_loaded = arm::loadHsvRangesProfile(path);
  CHECK(!legacy_loaded.profile_version.has_value());
  verify(legacy_loaded.colors);
  verify(arm::loadHsvRanges(path));

  {
    std::ofstream output(path, std::ios::binary);
    output << kVersionedJson;
    CHECK(static_cast<bool>(output));
  }
  const auto versioned_loaded = arm::loadHsvRangesProfile(path);
  CHECK(versioned_loaded.profile_version == 1);
  CHECK(arm::formatProfileVersion(versioned_loaded.profile_version) == "1");
  verify(versioned_loaded.colors);
  verify(arm::loadHsvRanges(path));

  auto reordered = kJson;
  reordered.replace(reordered.rfind('}'), 1, ", \"profile_version\": 1}");
  const auto reordered_parsed = arm::parseHsvRangesProfile(reordered);
  CHECK(reordered_parsed.profile_version == 1);
  verify(reordered_parsed.colors);

  std::filesystem::remove(path);
  rejects([&] { arm::loadHsvRanges(path); }, "missing file");
  rejects([] { arm::loadHsvRanges("."); }, "directory path");

  for (const char* bad_version :
       {"0", "-1", "2", "1.0", "1e0", "\"1\"", "true", "null",
        "9999999999999999999999"}) {
    auto json = kVersionedJson;
    const std::string target = "\"profile_version\": 1";
    json.replace(json.find(target), target.size(),
                 std::string("\"profile_version\": ") + bad_version);
    rejects([&] { arm::parseHsvRangesProfile(json); }, bad_version);
  }
  {
    auto dup = kVersionedJson;
    const std::string target = "\"profile_version\": 1";
    dup.replace(dup.find(target), target.size(),
                "\"profile_version\": 1, \"profile_version\": 1");
    rejects([&] { arm::parseHsvRangesProfile(dup); }, "duplicate profile_version");
  }

  for (const auto& json : {std::string{}, std::string("null"), std::string("[]"),
                           std::string("{}"), "{\"final_hsv_ranges\":" + kJson + "}",
                           kJson + " {}", kJson + '\0', kJson.substr(0, kJson.size() - 1)}) {
    rejects([&] { arm::parseHsvRanges(json); }, "invalid top-level JSON");
  }
  rejectsReplacement(R"("yellow")", R"("purple")");
  rejectsReplacement(R"("yellow")", R"("blue")");
  rejectsReplacement(R"("yellow")", R"("y\u0065llow")");
  rejectsReplacement(R"("yellow")", "\"yel\nlow\"");
  rejectsReplacement("{", "{\"purple\":[],");
  rejectsReplacement(R"("yellow": [{"upper": [35,255,255], "lower": [20,90,80]}],)", "");
  rejectsReplacement(R"([{"upper": [35,255,255], "lower": [20,90,80]}])", "[]");
  rejectsReplacement(R"([{"upper": [35,255,255], "lower": [20,90,80]}])", "{}");
  rejectsReplacement(R"(, "lower": [20,90,80])", "");
  rejectsReplacement(R"("lower": [20,90,80])", R"("upper": [20,90,80])");
  rejectsReplacement(R"("lower": [20,90,80])", R"("lower": [20,90,80], "extra": 0)");
  rejectsReplacement(R"({"lower": [0,0,0], "upper": [0,0,0]})",
                     R"({"upper": [179,255,255], "lower": [170,90,70]})");
  rejectsReplacement("]}]", "]},]");
  rejectsReplacement("]}]", "],}]");
  rejectsReplacement("\n}", ",\n}");
  for (const char* triplet : {"null", "\"20,90,80\"", "[20,90]", "[20,90,80,1]",
                             "[20,90,80,]", "[20.0,90,80]", "[2e1,90,80]",
                             "[+20,90,80]", "[020,90,80]", "[-00,90,80]", "[",
                             "[true,90,80]", "[\"20\",90,80]",
                             "[999999999999999999999,90,80]", "[-1,90,80]",
                             "[180,90,80]", "[20,256,80]", "[20,90,256]",
                             "[36,90,80]"}) {
    rejectsReplacement("[20,90,80]", triplet);
  }
  rejectsReplacement("[35,255,255]", "[35,89,255]");
  rejectsReplacement("[35,255,255]", "[35,255,79]");
  rejectsReplacement("[179,255,255]", "[180,255,255]");
  return failures == 0 ? 0 : 1;
}
