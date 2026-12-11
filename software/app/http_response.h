#pragma once

#include <cstddef>
#include <optional>
#include <string_view>

namespace arm {

// Parses one response from a growing buffer. Pass the entire accumulated
// response each time, and set eof only after the peer closes the connection.
class HttpResponseParser {
 public:
  // Returns a view into the supplied buffer when the nonempty body is
  // complete, or nullopt while waiting. Malformed or incomplete-at-EOF
  // responses throw std::runtime_error. Stop calling after success or error.
  std::optional<std::string_view> parse(std::string_view response, bool eof);

 private:
  std::size_t header_search_start_ = 0;
  std::size_t body_start_ = 0;
  std::optional<std::size_t> content_length_;
};

}  // namespace arm
