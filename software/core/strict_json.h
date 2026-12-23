// Internal primitives for schema-specific JSON loaders.
#pragma once

#include <algorithm>
#include <charconv>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <stdexcept>
#include <string>
#include <string_view>

namespace arm::detail {

class StrictJson {
 protected:
  StrictJson(std::string_view json, std::string_view context)
      : json_(json), context_(context) {}

  void finish() {
    whitespace();
    if (pos_ != json_.size()) fail("unexpected trailing data");
  }

  [[noreturn]] void fail(const std::string& message) const {
    throw std::runtime_error(std::string(context_) + " at byte " +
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
    // Schema keys and identifiers are emitted as literal ASCII identifiers.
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
  void object(std::initializer_list<std::string_view> keys, ReadField read,
              std::size_t required_count) {
    expect('{');
    unsigned seen = 0;
    whitespace();
    if (!take('}')) {
      while (true) {
        const auto key = readString();
        const auto found = std::find(keys.begin(), keys.end(), key);
        if (found == keys.end()) fail("unknown key '" + std::string(key) + "'");
        const auto index = static_cast<std::size_t>(found - keys.begin());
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
    for (std::size_t i = 0; i < required_count; ++i) {
      if (!(seen & (1u << i)))
        fail("missing key '" + std::string(keys.begin()[i]) + "'");
    }
  }

  template <typename ReadField>
  void object(std::initializer_list<std::string_view> keys, ReadField read) {
    object(keys, read, keys.size());
  }

  int readProfileVersion(int expected) {
    const int value = readNumber<int>(
        "expected profile_version integer without fraction or exponent");
    if (value != expected) {
      fail("unsupported profile_version " + std::to_string(value) +
           " (expected " + std::to_string(expected) + ")");
    }
    return value;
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

  std::string_view json_;
  std::size_t pos_ = 0;

 private:
  std::string_view context_;
};

inline std::string readJsonFile(const std::filesystem::path& path,
                                const char* description) {
  std::ifstream input(path, std::ios::binary);
  if (!input)
    throw std::runtime_error(std::string("Cannot open ") + description +
                             ": " + path.string());

  std::string json;
  char buffer[4096];
  while (input.read(buffer, sizeof(buffer))) json.append(buffer, sizeof(buffer));
  if (input.bad() || !input.eof())
    throw std::runtime_error(std::string("Cannot read ") + description +
                             ": " + path.string());
  json.append(buffer, static_cast<std::size_t>(input.gcount()));
  return json;
}

}  // namespace arm::detail
