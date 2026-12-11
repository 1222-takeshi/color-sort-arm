#include "app/http_response.h"

#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

void check(bool condition, const char* message) {
  if (!condition) throw std::runtime_error(message);
}

void rejects(std::string_view response, bool eof = false) {
  arm::HttpResponseParser parser;
  try {
    parser.parse(response, eof);
  } catch (const std::runtime_error&) {
    return;
  }
  throw std::runtime_error("expected rejection: " + std::string(response));
}

void checkCompletion() {
  const std::string binary("\xff\0\r\n\r\n\xd9", 7);
  const std::string response =
      "HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\nCache-Control: no-store\r\n"
      "cOnTeNt-LeNgTh: \t007 \t\r\n\r\n" + binary;
  arm::HttpResponseParser parser;
  for (std::size_t size = 0; size < response.size(); ++size) {
    check(!parser.parse(std::string_view(response).substr(0, size), false),
          "partial response must wait");
  }
  check(parser.parse(response, false) == binary, "exact binary body");

  arm::HttpResponseParser excess;
  const std::string with_excess = response + "extra";
  check(excess.parse(with_excess, false) == binary, "ignore bytes after body");
  rejects(std::string_view(response).substr(0, response.size() - 1), true);

  arm::HttpResponseParser close_delimited;
  const std::string without_length = "HTTP/1.0 200 OK\r\n\r\n" + binary;
  check(!close_delimited.parse(without_length, false), "wait for EOF");
  check(close_delimited.parse(without_length, true) == binary, "body at EOF");
}

void checkInvalidResponses() {
  for (const auto* status : {"HTTP/1.1 503 Service Unavailable", "HTTP/1.1 2000 OK",
                             "HTTP/1.1 200OK", "HTTP/1.1 20 OK", "HTTP/1.1  200 OK",
                             "HTTP/1.1 +200 OK", "HTTP/1.1 200", "HTTP/2.0 200 OK",
                             "HTTP/foo 200 OK", "HTTP/1.10 200 OK",
                             "HTTP/1.1 200 OK\nInjected"}) {
    rejects(std::string(status) + "\r\nContent-Length: 1\r\n\r\nx");
  }
  for (const auto* headers : {
           "Content-Length: 1\r\ncontent-length: 1",
           "Content-Length: 1\r\nContent-Length: 2",
           "Content-Length: +1", "Content-Length: -1", "Content-Length: 1x",
           "Content-Length: 1, 1", "Content-Length: 1 0", "Content-Length: ",
           "Content-Length: 99999999999999999999999999999999999999",
           "Content-Length : 1", " Content-Length: 1", "Content-Length: 0",
           "Broken header", ": empty name", "Bad(Name: value", "X: a\nb",
           "X: a\x7f", "X: value\r\n\tfolded",
           "tRaNsFeR-eNcOdInG: chunked",
           "Transfer-Encoding: identity\r\nContent-Length: 1",
       }) {
    rejects(std::string("HTTP/1.1 200 OK\r\n") + headers + "\r\n\r\nx");
  }
  rejects("HTTP/1.1 200 OK\r\nContent-Length: 1\r\n", true);
  rejects("HTTP/1.1 200 OK\nContent-Length: 1\n\nx", true);
  rejects("HTTP/1.1 200 OK\r\n\r\n", true);
  constexpr char nul_header[] = "HTTP/1.1 200 OK\r\nX: a\0b\r\n\r\nx";
  rejects(std::string_view(nul_header, sizeof(nul_header) - 1));
}

}  // namespace

int main() {
  try {
    checkCompletion();
    checkInvalidResponses();
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
  }
}
