// Ctrl-C (SIGINT) support: a flag set by the signal handler and polled
// at step boundaries. The handler does nothing but set the flag.
#pragma once

#include <atomic>
#include <csignal>
#include <stdexcept>

namespace arm {

// Thrown at a step boundary when an interrupt was requested.
class InterruptedError : public std::runtime_error {
 public:
  InterruptedError() : std::runtime_error("interrupted") {}
};

inline std::atomic<bool>& interruptFlag() {
  static std::atomic<bool> flag{false};
  return flag;
}

inline bool interruptRequested() { return interruptFlag().load(); }
inline void requestInterrupt() { interruptFlag().store(true); }
inline void clearInterrupt() { interruptFlag().store(false); }

namespace detail {
extern "C" inline void onSigint(int) { interruptFlag().store(true); }
}  // namespace detail

// Register the SIGINT handler. No SA_RESTART, so blocking calls return
// early instead of resuming.
inline void installInterruptHandler() {
  struct sigaction sa {};
  sa.sa_handler = detail::onSigint;
  sigemptyset(&sa.sa_mask);
  sa.sa_flags = 0;
  sigaction(SIGINT, &sa, nullptr);
}

}  // namespace arm
