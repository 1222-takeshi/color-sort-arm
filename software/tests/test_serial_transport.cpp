#include "app/serial_transport.h"

#include <fcntl.h>
#include <sys/select.h>
#include <unistd.h>

#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

void check(bool ok, const char* message) {
  if (!ok) throw std::runtime_error(message);
}

template <class Exception, class Action>
void expectThrow(Action action, const char* message) {
  try {
    action();
  } catch (const Exception&) {
    return;
  }
  throw std::runtime_error(message);
}

void checkSetupFailure() {
  char path[] = "serial-test-XXXXXX";
  const int fd = mkstemp(path);
  check(fd >= 0, "create named regular file");
  ::close(fd);
  try {
    std::string error;
    try {
      arm::SerialTransport serial(path);
    } catch (const std::runtime_error& e) {
      error = e.what();
    }
    check(error.find(std::strerror(ENOTTY)) != std::string::npos,
          "failed termios setup must report its errno");
    // open() reuses the lowest free descriptor in this single-threaded test.
    check(::fcntl(fd, F_GETFD) == -1 && errno == EBADF,
          "failed setup must release its descriptor");
  } catch (...) {
    ::unlink(path);
    throw;
  }
  ::unlink(path);
}

void checkPty() {
  const int master = posix_openpt(O_RDWR | O_NOCTTY);
  check(master >= 0, "open PTY master");
  check(grantpt(master) == 0 && unlockpt(master) == 0, "prepare PTY slave");
  const char* slave = ptsname(master);
  check(slave != nullptr, "get PTY slave path");
  arm::SerialTransport serial(slave, 115200);

  const uint8_t byte = 0xA5;
  check(::write(master, &byte, 1) == 1, "send byte from PTY master");
  check(serial.readSome(1000) == std::vector<uint8_t>{byte}, "read byte from PTY");
  check(serial.readSome(10).empty(), "read timeout must be empty");
  check(serial.readSome(0).empty(), "zero timeout must be valid");
  check(::write(master, &byte, 1) == 1, "queue byte for zero-timeout read");
  check(serial.readSome(0) == std::vector<uint8_t>{byte},
        "zero timeout can read ready data");
  serial.write({byte});
  fd_set readable;
  FD_ZERO(&readable);
  FD_SET(master, &readable);
  timeval timeout{1, 0};
  check(::select(master + 1, &readable, nullptr, nullptr, &timeout) == 1,
        "wait for transport output");
  uint8_t received = 0;
  check(::read(master, &received, 1) == 1 && received == byte, "write byte to PTY");
  expectThrow<std::invalid_argument>([&] { serial.readSome(-1); },
                                     "negative timeout must be rejected");
  check(::close(master) == 0, "close PTY master");
  // A closed peer reads as EOF (0) or EIO, depending on the platform.
  expectThrow<std::runtime_error>([&] { serial.readSome(1000); },
                                  "closed peer must not look like a timeout");
}

}  // namespace

int main() {
  try {
    checkPty();
    for (int baud : {0, -1}) {
      expectThrow<std::invalid_argument>([&] { arm::SerialTransport serial("", baud); },
                                         "invalid baud must be rejected before open");
    }
    checkSetupFailure();
    // Forcing open() to return FD_SETSIZE requires occupying every lower slot
    // and depends on the host's descriptor limit, so CTest omits that case.
  } catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
