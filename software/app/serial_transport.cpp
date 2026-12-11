#include "app/serial_transport.h"

#include <fcntl.h>
#include <sys/select.h>
#include <termios.h>
#include <unistd.h>

#include <cerrno>
#include <chrono>
#include <cstring>
#include <stdexcept>
#include <string_view>

namespace arm {
namespace {
std::string sysError(std::string_view what, const std::string& device = {}) {
  const int error = errno;
  return std::string(what) + device + ": " + std::strerror(error);
}

// select rather than poll: macOS documents poll as unsupported on devices.
int waitFor(int fd, bool writable, timeval* timeout) {
  fd_set fds;
  FD_ZERO(&fds);
  FD_SET(fd, &fds);
  return ::select(fd + 1, writable ? nullptr : &fds,
                  writable ? &fds : nullptr, nullptr, timeout);
}
}  // namespace

SerialTransport::SerialTransport(const std::string& device, int baud) {
  if (baud <= 0) throw std::invalid_argument("serial baud must be positive");
  fd_ = ::open(device.c_str(), O_RDWR | O_NOCTTY | O_NONBLOCK);
  if (fd_ < 0) throw std::runtime_error(sysError("open ", device));
  try {
    if (fd_ >= FD_SETSIZE)
      throw std::runtime_error("serial descriptor for " + device +
                               " is outside the select FD_SETSIZE limit");
    termios tio{};
    if (tcgetattr(fd_, &tio) != 0)
      throw std::runtime_error(sysError("tcgetattr ", device));
    cfmakeraw(&tio);
    // 1 Mbps is a standard speed on Linux (B1000000) and macOS
    // (cfsetspeed maps it through the driver ioctl).
    if (cfsetspeed(&tio, baud) != 0)
      throw std::runtime_error(sysError("cfsetspeed"));
    tio.c_cflag |= (CLOCAL | CREAD);
    tio.c_cflag &= ~CRTSCTS;
    if (tcsetattr(fd_, TCSANOW, &tio) != 0)
      throw std::runtime_error(sysError("tcsetattr ", device));
    flushInput();
  } catch (...) {
    ::close(fd_);
    throw;
  }
}

SerialTransport::~SerialTransport() {
  if (fd_ >= 0) ::close(fd_);
}

void SerialTransport::write(const std::vector<uint8_t>& bytes) {
  size_t sent = 0;
  while (sent < bytes.size()) {
    const ssize_t n = ::write(fd_, bytes.data() + sent, bytes.size() - sent);
    if (n > 0) {
      sent += static_cast<size_t>(n);
      continue;
    }
    if (n == 0) throw std::runtime_error("serial write made no progress");
    if (errno == EINTR) continue;
    if (errno != EAGAIN && errno != EWOULDBLOCK)
      throw std::runtime_error(sysError("serial write"));

    while (waitFor(fd_, true, nullptr) < 0) {
      if (errno != EINTR)
        throw std::runtime_error(sysError("serial select for write"));
    }
  }
}

std::vector<uint8_t> SerialTransport::readSome(int timeout_ms) {
  if (timeout_ms < 0)
    throw std::invalid_argument("serial read timeout must be non-negative");
  using Clock = std::chrono::steady_clock;
  using std::chrono::microseconds;
  const auto deadline = Clock::now() + std::chrono::milliseconds(timeout_ms);
  auto remaining = microseconds(std::chrono::milliseconds(timeout_ms));
  uint8_t buf[512];
  for (;;) {
    timeval tv{};
    tv.tv_sec = remaining.count() / 1000000;
    tv.tv_usec = remaining.count() % 1000000;
    const int ready = waitFor(fd_, false, &tv);
    if (ready == 0) return {};
    if (ready < 0 && errno != EINTR)
      throw std::runtime_error(sysError("serial select for read"));
    if (ready > 0) {
      const ssize_t n = ::read(fd_, buf, sizeof(buf));
      if (n > 0) return std::vector<uint8_t>(buf, buf + n);
      if (n == 0)
        throw std::runtime_error("serial read: EOF (device disconnected)");
      if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK)
        throw std::runtime_error(sysError("serial read"));
    }
    remaining = std::chrono::ceil<microseconds>(deadline - Clock::now());
    if (remaining <= microseconds::zero()) return {};
  }
}

void SerialTransport::flushInput() {
  if (fd_ >= 0) tcflush(fd_, TCIFLUSH);
}

}  // namespace arm
