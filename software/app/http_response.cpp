#include "app/http_response.h"

#include <algorithm>
#include <charconv>
#include <stdexcept>
#include <string>

namespace arm {
namespace {

bool isTokenChar(char c) {
  return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
         (c >= '0' && c <= '9') ||
         std::string_view("!#$%&'*+-.^`_|~").find(c) != std::string_view::npos;
}

bool isFieldText(std::string_view value) {
  return std::none_of(value.begin(), value.end(), [](unsigned char c) {
    return (c < ' ' && c != '\t') || c == 0x7f;
  });
}

bool headerIs(std::string_view name, std::string_view lowercase) {
  return std::equal(name.begin(), name.end(), lowercase.begin(), lowercase.end(),
                    [](char a, char b) {
                      return (a >= 'A' && a <= 'Z' ? a - 'A' + 'a' : a) == b;
                    });
}

std::optional<std::size_t> parseHeaders(std::string_view headers) {
  const auto status_end = headers.find("\r\n");
  const auto status = headers.substr(0, status_end);
  const auto version = status.substr(0, 8);
  if ((version != "HTTP/1.0" && version != "HTTP/1.1") ||
      status.size() < 13 || status[8] != ' ' || status[12] != ' ' ||
      status.substr(9, 3).find_first_not_of("0123456789") != std::string_view::npos ||
      !isFieldText(status.substr(13))) {
    throw std::runtime_error("malformed HTTP status line");
  }
  if (status.substr(9, 3) != "200") {
    throw std::runtime_error("HTTP request failed (" + std::string(status) + ")");
  }

  std::optional<std::size_t> length;
  auto line_end = status_end;
  while (line_end != std::string_view::npos) {
    headers.remove_prefix(line_end + 2);
    line_end = headers.find("\r\n");
    const auto line = headers.substr(0, line_end);
    const auto colon = line.find(':');
    const auto name = line.substr(0, colon);
    if (colon == std::string_view::npos || name.empty() ||
        !std::all_of(name.begin(), name.end(), isTokenChar)) {
      throw std::runtime_error("malformed HTTP header name");
    }
    auto value = line.substr(colon + 1);
    if (!isFieldText(value)) {
      throw std::runtime_error("malformed HTTP header value");
    }
    if (headerIs(name, "transfer-encoding")) {
      throw std::runtime_error("unsupported Transfer-Encoding");
    }
    if (headerIs(name, "content-length")) {
      if (length) throw std::runtime_error("duplicate Content-Length");
      const auto first = value.find_first_not_of(" \t");
      if (first == std::string_view::npos) {
        throw std::runtime_error("invalid Content-Length");
      }
      value = value.substr(first, value.find_last_not_of(" \t") - first + 1);
      std::size_t bytes = 0;
      const auto end = value.data() + value.size();
      const auto result = std::from_chars(value.data(), end, bytes);
      if (result.ec != std::errc() || result.ptr != end) {
        throw std::runtime_error("invalid Content-Length");
      }
      length = bytes;
    }
  }
  return length;
}

}  // namespace

std::optional<std::string_view> HttpResponseParser::parse(
    std::string_view response, bool eof) {
  if (body_start_ == 0) {
    const auto header_end = response.find("\r\n\r\n", header_search_start_);
    if (header_end == std::string_view::npos) {
      if (eof) throw std::runtime_error("incomplete HTTP response headers");
      // Keep the last three bytes in the next search for a split terminator.
      header_search_start_ = response.size() > 3 ? response.size() - 3 : 0;
      return std::nullopt;
    }
    content_length_ = parseHeaders(response.substr(0, header_end));
    body_start_ = header_end + 4;
  }
  const auto body = response.substr(body_start_);
  if (content_length_ && body.size() < *content_length_) {
    if (eof) throw std::runtime_error("truncated response body");
    return std::nullopt;
  }
  if (!content_length_ && !eof) return std::nullopt;

  const auto length = content_length_.value_or(body.size());
  if (length == 0) throw std::runtime_error("empty response body");
  return body.substr(0, length);
}

}  // namespace arm
