#include "vision/hsv_ranges.h"

#include <set>
#include <utility>

#include "core/strict_json.h"

namespace arm {
namespace {

class HsvParser : private detail::StrictJson {
 public:
  explicit HsvParser(std::string_view json) : StrictJson(json, "HSV ranges") {}

  std::vector<ColorRange> parse() {
    // Use the same label order as defaultColors(), regardless of JSON order.
    std::vector<ColorRange> colors = {{"red", {}}, {"green", {}},
                                      {"blue", {}}, {"yellow", {}}};
    object({colors[0].name, colors[1].name, colors[2].name, colors[3].name},
           [&](std::size_t label) {
      expect('[');
      std::set<std::pair<std::array<int, 3>, std::array<int, 3>>> seen;
      do {
        HsvRange range{};
        object({"lower", "upper"}, [&](std::size_t bound) {
          (bound == 0 ? range.lower : range.upper) = triplet();
        });
        for (std::size_t i = 0; i < range.lower.size(); ++i) {
          if (range.lower[i] > range.upper[i])
            fail(colors[label].name + ": lower exceeds upper");
        }
        if (!seen.emplace(range.lower, range.upper).second)
          fail(colors[label].name + ": duplicate HSV interval");
        colors[label].ranges.push_back(range);
        whitespace();
      } while (take(','));
      expect(']');
    });
    finish();
    return colors;
  }

 private:
  std::array<int, 3> triplet() {
    expect('[');
    const int maxima[] = {179, 255, 255};
    std::array<int, 3> values{};
    for (std::size_t i = 0; i < values.size(); ++i) {
      if (i != 0) expect(',');
      values[i] = readNumber<int>("expected an HSV integer without fraction or exponent");
      if (values[i] < 0 || values[i] > maxima[i])
        fail("HSV channel outside 0.." + std::to_string(maxima[i]));
    }
    expect(']');
    return values;
  }
};

}  // namespace

std::vector<ColorRange> parseHsvRanges(std::string_view json) {
  return HsvParser(json).parse();
}

std::vector<ColorRange> loadHsvRanges(const std::filesystem::path& path) {
  return parseHsvRanges(detail::readJsonFile(path, "HSV ranges"));
}

}  // namespace arm
