// Host-side unit tests for the pan-tilt command parser. Assert-style
// binary, same pattern as test_pan_tilt.cpp.
#include <cstdio>
#include <string>
#include <vector>

#include "firmware/pan_tilt/command_parser.h"

namespace {
using pantilt::Command;
using pantilt::CommandParser;
using pantilt::CommandType;

int g_checks = 0;
int g_failures = 0;
void report(bool ok, const std::string& what, int line) {
  ++g_checks;
  if (!ok) {
    ++g_failures;
    std::printf("FAIL (line %d): %s\n", line, what.c_str());
  }
}
#define CHECK(cond) report(static_cast<bool>(cond), #cond, __LINE__)

std::vector<Command> feedAll(CommandParser& parser, const std::string& text) {
  std::vector<Command> results;
  Command command;
  for (char c : text) {
    if (parser.feed(c, &command)) results.push_back(command);
  }
  return results;
}

// Parse text that must yield exactly one result.
Command one(const std::string& text) {
  CommandParser parser;
  const std::vector<Command> results = feedAll(parser, text);
  report(results.size() == 1, "one result for: " + text, __LINE__);
  return results.empty() ? Command{} : results.front();
}

void testCommands() {
  const Command pose = one("POSE 10.5 -30\n");
  CHECK(pose.type == CommandType::kSetPose);
  CHECK(pose.pan == 10.5 && pose.tilt == -30.0);
  const Command pan = one("PAN -12.25\n");
  CHECK(pan.type == CommandType::kSetPan && pan.pan == -12.25);
  const Command tilt = one("TILT +20\n");
  CHECK(tilt.type == CommandType::kSetTilt && tilt.tilt == 20.0);
  CHECK(one("HOME\n").type == CommandType::kHome);
  const Command on = one("SWEEP ON\n");
  CHECK(on.type == CommandType::kSweep && on.sweep_on);
  const Command off = one("SWEEP OFF\n");
  CHECK(off.type == CommandType::kSweep && !off.sweep_on);
  CHECK(one("GET\n").type == CommandType::kGetPose);
}

void testRawValues() {
  // Out-of-range angles are reported as sent; clamping is not done here.
  const Command pose = one("POSE 500 -1e3\n");
  CHECK(pose.pan == 500.0 && pose.tilt == -1000.0);
}

void testWhitespace() {
  const Command pose = one("  \tPOSE \t 1   2  \t\r\n");
  CHECK(pose.type == CommandType::kSetPose);
  CHECK(pose.pan == 1.0 && pose.tilt == 2.0);
  CHECK(one("GET\r\n").type == CommandType::kGetPose);
  CommandParser parser;
  CHECK(feedAll(parser, "\n\r\n   \t\n").empty());  // blank lines
}

void testErrors() {
  const char* const bad[] = {
      // lowercase and mixed case (commands are uppercase-only)
      "pose 1 2", "home", "get", "Sweep ON", "SWEEP on",
      // unknown or garbage
      "JUMP", "HOMEX", "POSE1 2", "!@#$%", "SWEEP", "SWEEP MAYBE",
      // wrong argument counts
      "POSE", "POSE 1", "POSE 1 2 3", "PAN", "PAN 1 2", "TILT",
      "TILT 1 2", "HOME 1", "GET 1", "SWEEP ON OFF",
      // non-numeric or non-finite angles
      "PAN x", "PAN 1x", "PAN 1,5", "PAN --1", "PAN 1.2.3", "PAN .",
      "PAN 1e", "PAN nan", "PAN inf", "PAN 1e999", "PAN 0x10",
      "POSE 1 y", "POSE y 1", "TILT 4 5deg"};
  for (const char* line : bad) {
    const Command result = one(std::string(line) + "\n");
    report(result.type == CommandType::kError,
           std::string("error for: ") + line, __LINE__);
  }
  // An embedded NUL must not truncate the line into a valid command.
  CHECK(one(std::string("HOME\0junk\n", 10)).type == CommandType::kError);
}

void testSplitFeed() {
  CommandParser parser;
  Command command;
  command.pan = 99.0;
  for (char c : std::string("PAN 7")) CHECK(!parser.feed(c, &command));
  CHECK(command.pan == 99.0);  // untouched until the line completes
  CHECK(parser.feed('\n', &command));
  CHECK(command.type == CommandType::kSetPan && command.pan == 7.0);
  const std::vector<Command> two = feedAll(parser, "HOME\nGET\n");
  CHECK(two.size() == 2);
  CHECK(two.size() == 2 && two[1].type == CommandType::kGetPose);
}

void testOverlong() {
  // Exactly 64 characters is still accepted.
  const std::string longest = "PAN" + std::string(60, ' ') + "5";
  CHECK(longest.size() == 64);
  CHECK(one(longest + "\n").type == CommandType::kSetPan);
  CHECK(one(longest + "\r\n").type == CommandType::kSetPan);
  CHECK(one(longest + " \n").type == CommandType::kError);
  // The tail of an overlong line is dropped, and the next line parses.
  CommandParser parser;
  const std::vector<Command> results =
      feedAll(parser, std::string(200, 'A') + " HOME\nGET\n");
  CHECK(results.size() == 2);
  CHECK(results.size() == 2 && results[0].type == CommandType::kError);
  CHECK(results.size() == 2 && results[1].type == CommandType::kGetPose);
}
}  // namespace

int main() {
  testCommands();
  testRawValues();
  testWhitespace();
  testErrors();
  testSplitFeed();
  testOverlong();
  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) std::printf("ALL TESTS PASSED\n");
  return g_failures == 0 ? 0 : 1;
}
