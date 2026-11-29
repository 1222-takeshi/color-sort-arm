#pragma once
// Line-based serial command parser for the pan-tilt mount. Dependency-free
// so it is unit-tested on the host; the Pico firmware feeds it from stdio.
//
// A line ends at '\n'; '\r' is ignored. Tokens are separated by spaces or
// tabs. Commands are uppercase-only:
//   POSE <pan> <tilt> | PAN <deg> | TILT <deg> | HOME
//   SWEEP ON | SWEEP OFF | GET
// Angles are plain or exponent-form decimals (no nan, inf or hex) and are
// reported as sent: range clamping is left to the caller.
#include <cstddef>

namespace pantilt {

inline constexpr std::size_t kMaxLineLength = 64;

enum class CommandType {
  kSetPose,  // pan, tilt
  kSetPan,   // pan
  kSetTilt,  // tilt
  kHome,
  kSweep,    // sweep_on
  kGetPose,
  kError,
};

// Only the fields listed for the type above are meaningful.
struct Command {
  CommandType type = CommandType::kError;
  double pan = 0.0;
  double tilt = 0.0;
  bool sweep_on = false;
};

class CommandParser {
 public:
  // Feed one character. Returns true when it completes a line, with the
  // result in *out; otherwise *out is untouched. Blank lines return
  // nothing. A line longer than kMaxLineLength is discarded and yields a
  // single kError at its newline.
  bool feed(char c, Command* out);

 private:
  char line_[kMaxLineLength + 1] = {};  // +1 for the terminator
  std::size_t length_ = 0;
  bool overflow_ = false;
};

}  // namespace pantilt
