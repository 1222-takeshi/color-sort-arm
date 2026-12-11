#include "app/camera_url.h"

#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

void accepts(std::string_view url, std::string_view host, std::string_view port,
             std::string_view authority, std::string_view target) {
  const arm::CameraUrl got = arm::parseCameraUrl(url);
  if (got.host != host || got.port != port || got.authority != authority ||
      got.target != target) {
    throw std::runtime_error("wrong parse: " + std::string(url));
  }
}

void rejects(std::string_view url) {
  try {
    arm::parseCameraUrl(url);
  } catch (const std::invalid_argument& e) {
    // The input may hold secrets or control bytes: never echo it.
    if (std::string_view(e.what()).find("secret") != std::string_view::npos) {
      throw std::runtime_error("error message echoes the URL");
    }
    return;
  }
  throw std::runtime_error("expected rejection: " + std::string(url));
}

void checkValid() {
  accepts("http://192.168.1.50/capture", "192.168.1.50", "80", "192.168.1.50",
          "/capture");
  accepts("http://esp32cam", "esp32cam", "80", "esp32cam", "/");
  accepts("http://esp32cam/", "esp32cam", "80", "esp32cam", "/");
  accepts("http://esp32-cam.local./capture", "esp32-cam.local.", "80",
          "esp32-cam.local.", "/capture");
  accepts("http://my_cam:8080/status", "my_cam", "8080", "my_cam:8080",
          "/status");
  accepts("http://Cam:1/", "Cam", "1", "Cam:1", "/");
  accepts("http://cam:65535", "cam", "65535", "cam:65535", "/");
  accepts("http://cam:00080/x", "cam", "00080", "cam:00080", "/x");
  accepts("http://127.0.0.1:81/stream", "127.0.0.1", "81", "127.0.0.1:81",
          "/stream");
  accepts("http://cam/capture?size=VGA&t=1", "cam", "80", "cam",
          "/capture?size=VGA&t=1");
  accepts("http://cam/?", "cam", "80", "cam", "/?");
  accepts("http://cam//a/../b", "cam", "80", "cam", "//a/../b");
  accepts("http://cam/a:b@c[1]?u=http://x/", "cam", "80", "cam",
          "/a:b@c[1]?u=http://x/");
  accepts("http://cam/my%20image.jpg?q=%0d%0A%fF", "cam", "80", "cam",
          "/my%20image.jpg?q=%0d%0A%fF");
  accepts("http://cam/\xc3\xa9", "cam", "80", "cam", "/\xc3\xa9");
  // Fragments are never sent, so their content does not matter.
  accepts("http://cam/capture#top", "cam", "80", "cam", "/capture");
  accepts("http://cam#/path", "cam", "80", "cam", "/");
  accepts("http://cam:81#", "cam", "81", "cam:81", "/");
  accepts("http://cam/a#%zz#", "cam", "80", "cam", "/a");
}

void checkInvalid() {
  for (const auto* url : {
           // Scheme.
           "", "cam/capture", "//cam/", "https://cam/", "ftp://cam/",
           "file:///etc/passwd", "HTTP://cam/", "http:/cam/", "http:cam",
           " http://cam/",
           // Empty host.
           "http://", "http:///capture", "http://:80/", "http://?q",
           "http://#f",
           // Authentication.
           "http://user@cam/", "http://user:secret@cam/", "http://@cam/",
           "http://cam:80@secret/",
           // IPv6 literals.
           "http://[::1]/", "http://[fe80::1]:80/", "http://::1/",
           "http://cam]/",
           // Other characters that cannot be part of a host name.
           "http://ca%6d/", "http://cam\\path", "http://a,b/", "http://a;b/",
           "http://\xc3\xa9/", "http://cam?q=1", "http://cam:80?q=1",
           // Ports.
           "http://cam:/", "http://cam:", "http://cam:0/", "http://cam:00000/",
           "http://cam:65536/", "http://cam:99999/", "http://cam:000080/",
           "http://cam:4294967376/", "http://cam:99999999999999999999/",
           "http://cam:-1/", "http://cam:+80/", "http://cam:80a/",
           "http://cam:0x50/", "http://cam:80:80/",
           // Whitespace and control bytes, anywhere.
           "http://cam/ ", "http://ca m/", "http://cam/a b", "http://cam/\t",
           "http://cam/\n", "http://cam\r\n/", "http://cam:80\r/",
           "http://cam/ HTTP/1.1\r\nX-Injected: 1", "http://cam/#a\r\nb",
           "http://cam/\x01", "http://cam/\x1f", "http://cam/\x7f",
           // Malformed percent escapes in the path or query.
           "http://cam/%", "http://cam/%2", "http://cam/%zz", "http://cam/%2g",
           "http://cam/%%20", "http://cam/?q=%", "http://cam/%2#0",
       }) {
    rejects(url);
  }
  using namespace std::string_view_literals;
  rejects("http://cam/a\0b"sv);
  rejects("http://cam\0.example/"sv);
  // A view that ends inside an escape must not read past its end.
  rejects(std::string_view("http://cam/%20", 13));
}

}  // namespace

int main() {
  try {
    checkValid();
    checkInvalid();
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
  }
}
