#include "app/camera_url.h"

#include <charconv>
#include <stdexcept>

namespace arm {
namespace {

[[noreturn]] void fail(const char* reason) {
  throw std::invalid_argument(
      std::string("invalid camera URL (need http://host[:port]/path): ") +
      reason);
}

bool isDigit(char c) { return c >= '0' && c <= '9'; }

bool isAlpha(char c) {
  return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

bool isHex(char c) {
  return isDigit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

bool isHostChar(char c) {
  return isAlpha(c) || isDigit(c) || c == '-' || c == '.' || c == '_';
}

}  // namespace

CameraUrl parseCameraUrl(std::string_view url) {
  // Checked over the whole input, so nothing can split the request line
  // or the Host header.
  for (const char c : url) {
    if (static_cast<unsigned char>(c) <= ' ' || c == '\x7f') {
      fail("whitespace or control character");
    }
  }
  constexpr std::string_view kScheme = "http://";
  if (url.substr(0, kScheme.size()) != kScheme) fail("scheme must be http://");
  url.remove_prefix(kScheme.size());
  url = url.substr(0, url.find('#'));

  const std::size_t slash = url.find('/');
  const std::string_view authority = url.substr(0, slash);
  const std::string_view target =
      slash == std::string_view::npos ? "/" : url.substr(slash);
  if (authority.find('@') != std::string_view::npos) {
    fail("authentication is not supported");
  }
  if (authority.find_first_of("[]") != std::string_view::npos) {
    fail("IPv6 literals are not supported");
  }

  const std::size_t colon = authority.find(':');
  const std::string_view host = authority.substr(0, colon);
  if (host.empty()) fail("empty host");
  for (const char c : host) {
    if (!isHostChar(c)) fail("invalid character in host");
  }
  const std::string_view port =
      colon == std::string_view::npos ? "80" : authority.substr(colon + 1);
  unsigned value = 0;
  const char* end = port.data() + port.size();
  const auto parsed = std::from_chars(port.data(), end, value);
  if (port.size() > 5 || parsed.ec != std::errc() || parsed.ptr != end ||
      value < 1 || value > 65535) {
    fail("port must be a number from 1 to 65535");
  }

  for (std::size_t i = 0; i < target.size(); ++i) {
    if (target[i] == '%' && (i + 2 >= target.size() || !isHex(target[i + 1]) ||
                             !isHex(target[i + 2]))) {
      fail("malformed percent escape");
    }
  }
  return {std::string(host), std::string(port), std::string(authority),
          std::string(target)};
}

}  // namespace arm
