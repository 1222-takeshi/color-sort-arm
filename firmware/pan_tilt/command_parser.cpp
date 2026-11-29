#include "firmware/pan_tilt/command_parser.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace pantilt {
namespace {

constexpr int kMaxTokens = 3;  // longest command: POSE <pan> <tilt>

bool isBlank(char c) { return c == ' ' || c == '\t'; }

struct Token {
  const char* begin;
  std::size_t size;

  bool is(const char* word) const {
    return size == std::strlen(word) && std::memcmp(begin, word, size) == 0;
  }
};

// Parse a whole token as a finite decimal number. The character check
// keeps out the nan, inf and hex forms that strtod also accepts.
bool parseAngle(const Token& token, double* value) {
  for (std::size_t i = 0; i < token.size; ++i) {
    const char c = token.begin[i];
    if (c == '\0' || std::strchr("0123456789+-.eE", c) == nullptr) return false;
  }
  char* end = nullptr;
  const double parsed = std::strtod(token.begin, &end);
  if (end != token.begin + token.size || !std::isfinite(parsed)) return false;
  *value = parsed;
  return true;
}

Command parseTokens(const Token* tokens, int count) {
  const Token& name = tokens[0];
  Command command;  // kError until a form matches completely
  if (name.is("POSE") && count == 3) {
    if (parseAngle(tokens[1], &command.pan) &&
        parseAngle(tokens[2], &command.tilt)) {
      command.type = CommandType::kSetPose;
    }
  } else if (name.is("PAN") && count == 2) {
    if (parseAngle(tokens[1], &command.pan)) {
      command.type = CommandType::kSetPan;
    }
  } else if (name.is("TILT") && count == 2) {
    if (parseAngle(tokens[1], &command.tilt)) {
      command.type = CommandType::kSetTilt;
    }
  } else if (name.is("HOME") && count == 1) {
    command.type = CommandType::kHome;
  } else if (name.is("SWEEP") && count == 2) {
    if (tokens[1].is("ON") || tokens[1].is("OFF")) {
      command.type = CommandType::kSweep;
      command.sweep_on = tokens[1].is("ON");
    }
  } else if (name.is("GET") && count == 1) {
    command.type = CommandType::kGetPose;
  }
  return command;
}

}  // namespace

bool CommandParser::feed(char c, Command* out) {
  if (c == '\r') return false;
  if (c != '\n') {
    if (length_ < kMaxLineLength) {
      line_[length_++] = c;
    } else {
      overflow_ = true;
    }
    return false;
  }

  const std::size_t length = length_;
  const bool overflow = overflow_;
  length_ = 0;
  overflow_ = false;
  line_[length] = '\0';  // stops strtod at the end of this line
  if (overflow) {
    *out = Command{};
    return true;
  }

  Token tokens[kMaxTokens] = {};
  int count = 0;
  std::size_t i = 0;
  while (i < length) {
    if (isBlank(line_[i])) {
      ++i;
      continue;
    }
    const std::size_t start = i;
    while (i < length && !isBlank(line_[i])) ++i;
    if (count == kMaxTokens) {  // too many arguments for any command
      *out = Command{};
      return true;
    }
    tokens[count++] = Token{line_ + start, i - start};
  }
  if (count == 0) return false;  // blank line
  *out = parseTokens(tokens, count);
  return true;
}

}  // namespace pantilt
