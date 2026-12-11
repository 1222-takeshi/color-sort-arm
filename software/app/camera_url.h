#pragma once

#include <string>
#include <string_view>

namespace arm {

struct CameraUrl {
  std::string host;       // host name or IPv4 address
  std::string port;       // decimal, 1..65535; "80" if omitted
  std::string authority;  // host[:port] as written, for the Host header
  std::string target;     // path and query; "/" if omitted
};

// Parses http://host[:port][/path[?query]][#fragment]; the fragment is
// dropped. Throws std::invalid_argument, without echoing the input, on any
// other scheme, authentication, IPv6 literals, an empty or malformed host or
// port, whitespace or control bytes, or a bad percent escape in the target.
CameraUrl parseCameraUrl(std::string_view url);

}  // namespace arm
