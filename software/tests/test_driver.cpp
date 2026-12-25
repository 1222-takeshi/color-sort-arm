// Tests for Sts3215ArmDriver over a fake transport that answers
// PING and SYNC_READ like a real bus. Assert-style, no dependencies.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

#include "app/driver_calibration.h"
#include "app/sts3215_driver.h"

namespace {
int g_checks = 0;
int g_failures = 0;
void report(bool ok, const char* expr, int line) {
  ++g_checks;
  if (!ok) {
    ++g_failures;
    std::printf("FAIL (line %d): %s\n", line, expr);
  }
}
#define CHECK(cond) report(static_cast<bool>(cond), #cond, __LINE__)
#define CHECK_NEAR(a, b) \
  report(std::fabs((a) - (b)) < 0.01, #a " ~= " #b, __LINE__)

std::vector<uint8_t> statusPacket(uint8_t id,
                                  const std::vector<uint8_t>& params,
                                  uint8_t error = 0) {
  std::vector<uint8_t> p = {0xFF, 0xFF, id,
                            static_cast<uint8_t>(params.size() + 2), error};
  p.insert(p.end(), params.begin(), params.end());
  p.push_back(sts::checksum(p.data() + 2, p.size() - 2));
  return p;
}

// Splits a byte stream into packets using the LEN field.
std::vector<std::vector<uint8_t>> splitPackets(
    const std::vector<uint8_t>& stream) {
  std::vector<std::vector<uint8_t>> out;
  size_t i = 0;
  while (i + 4 <= stream.size()) {
    const size_t total = static_cast<size_t>(stream[i + 3]) + 4;
    if (i + total > stream.size()) break;
    out.emplace_back(stream.begin() + i, stream.begin() + i + total);
    i += total;
  }
  return out;
}

class FakeTransport : public arm::ByteTransport {
 public:
  std::vector<uint8_t> written;
  std::map<int, int> positions;  // id -> present position steps
  std::set<int> silent;
  enum class GarbleMode { kNone, kBadChecksum, kTruncated, kGarbage };
  std::map<int, GarbleMode> garble;
  std::vector<uint8_t> feedback_ids;
  std::map<int, uint8_t> feedback_errors;
  size_t read_chunk_size = std::numeric_limits<size_t>::max();
  std::vector<std::pair<int, int>> torque_writes;  // (id, value)
  // Lagging-feedback mode: a scripted id reports the next entry on each
  // SYNC_READ and then holds the last one. Unscripted ids reach their
  // goal as soon as it is written, unless listed in `stuck`.
  std::map<int, std::vector<int>> script;
  std::set<int> stuck;
  bool ack_writes = false;  // reply to WRITE, as a real servo may
  int sync_reads = 0;

  void write(const std::vector<uint8_t>& bytes) override {
    written.insert(written.end(), bytes.begin(), bytes.end());
    for (const auto& pkt : splitPackets(bytes)) handle(pkt);
  }
  std::vector<uint8_t> readSome(int) override {
    const auto end = pending_.begin() + std::min(read_chunk_size, pending_.size());
    std::vector<uint8_t> out(pending_.begin(), end);
    pending_.erase(pending_.begin(), end);
    return out;
  }
  void flushInput() override { pending_.clear(); }

  // Enqueue bytes as soon as they arrive, independently of request writes.
  void reply(const std::vector<uint8_t>& pkt) {
    pending_.insert(pending_.end(), pkt.begin(), pkt.end());
  }

 private:
  std::vector<uint8_t> pending_;
  void sendReply(uint8_t id, const std::vector<uint8_t>& pkt) {
    const auto it = garble.find(id);
    if (it == garble.end() || it->second == GarbleMode::kNone) {
      reply(pkt);
      return;
    }
    std::vector<uint8_t> corrupt = pkt;
    if (it->second == GarbleMode::kBadChecksum) {
      corrupt.back() ^= 0xFF;
    } else if (it->second == GarbleMode::kTruncated) {
      corrupt.resize(std::max<size_t>(1, corrupt.size() / 2));
    } else if (it->second == GarbleMode::kGarbage) {
      for (size_t i = 0; i < corrupt.size(); ++i) {
        corrupt[i] = static_cast<uint8_t>((i * 37 + 0x55) & 0x7F);
      }
    }
    reply(corrupt);
  }
  void handle(const std::vector<uint8_t>& pkt) {
    if (pkt.size() < 5) return;
    const uint8_t id = pkt[2];
    const uint8_t inst = pkt[4];
    if (inst == sts::kInstPing && !silent.count(id)) {
      sendReply(id, statusPacket(id, {}));
    } else if (inst == sts::kInstWrite && pkt.size() >= 7 &&
               pkt[5] == sts::kRegTorqueEnable) {
      torque_writes.push_back({id, pkt[6]});
      if (ack_writes) reply(statusPacket(id, {}));
    } else if (inst == sts::kInstSyncWrite) {
      for (size_t i = 7; i + 7 < pkt.size(); i += 8) {
        const uint8_t sid = pkt[i];
        if (!stuck.count(sid)) positions[sid] = sts::decodeU16(&pkt[i + 2]);
      }
    } else if (inst == sts::kInstSyncRead) {
      ++sync_reads;
      const uint8_t len = pkt[6];
      const auto ids = feedback_ids.empty()
                           ? std::vector<uint8_t>(pkt.begin() + 7, pkt.end() - 1)
                           : feedback_ids;
      for (const uint8_t sid : ids) {
        if (silent.count(sid)) continue;
        std::vector<uint8_t> params(len, 0);
        auto& next = script[sid];
        if (!next.empty()) {
          positions[sid] = next.front();
          next.erase(next.begin());
        }
        uint8_t le[2];
        sts::encodeU16(static_cast<uint16_t>(positions[sid]), le);
        params[0] = le[0];
        params[1] = le[1];
        sendReply(sid, statusPacket(sid, params, feedback_errors[sid]));
      }
    }
  }
};

FakeTransport makeBus() {
  FakeTransport bus;
  for (int id = 1; id <= 6; ++id) bus.positions[id] = 2048;
  bus.positions[2] = 2048 + 512;  // shoulder at +45 degrees
  return bus;
}

// Extracts (id -> goal position) from the last SYNC_WRITE in the log.
std::map<int, int> lastSyncGoals(const std::vector<uint8_t>& written) {
  std::map<int, int> goals;
  for (const auto& pkt : splitPackets(written)) {
    if (pkt.size() < 5 || pkt[4] != sts::kInstSyncWrite) continue;
    goals.clear();
    size_t i = 7;  // after FF FF FE LEN 83 ADDR LEN
    while (i + 7 < pkt.size()) {
      const uint8_t id = pkt[i];
      goals[id] = sts::decodeU16(&pkt[i + 2]);  // skip ACC byte
      i += 8;
    }
  }
  return goals;
}

void testConnectAndReadState() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  driver.connect();
  CHECK(bus.torque_writes.empty());  // torque stays off after connect
  const arm::ArmState st = driver.readState();
  CHECK_NEAR(st.joints.at("shoulder"), 45.0);
  CHECK_NEAR(st.joints.at("base"), 0.0);
  CHECK_NEAR(st.gripper_open, 0.0);
}

void testMoveJointsAndTorque() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  driver.connect();
  arm::JointAngles a;
  a.base = 30;
  a.shoulder = 45;
  a.elbow = -30;
  a.wrist = 10;
  driver.moveJoints(a);
  CHECK(bus.torque_writes.size() == 6);
  for (const auto& tw : bus.torque_writes) CHECK(tw.second == 1);
  const auto goals = lastSyncGoals(bus.written);
  CHECK(goals.at(1) == arm::angleToSteps(30));
  CHECK(goals.at(2) == arm::angleToSteps(45));
  CHECK(goals.at(3) == arm::angleToSteps(-30));
  CHECK(goals.at(4) == arm::angleToSteps(10));
  CHECK(goals.at(5) == 2048);            // wrist roll untouched
  CHECK(goals.at(6) == 2048);            // gripper seeded from position
  driver.moveJoints(a);
  CHECK(bus.torque_writes.size() == 6);  // no re-enable on later moves
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == arm::angleToSteps(90));
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == arm::angleToSteps(0));
  driver.disconnect();
  CHECK(bus.torque_writes.size() == 12);
  for (size_t i = 6; i < bus.torque_writes.size(); ++i)
    CHECK(bus.torque_writes[i].second == 0);
}

template <typename Command>
bool rejectsCommand(Command command) {
  try {
    command();
  } catch (const std::invalid_argument&) {
    return true;
  }
  return false;
}

void testInvalidArrivalWaitParameters() {
  FakeTransport bus = makeBus();
  const auto reject = [&](double tolerance, int timeout, int poll) {
    CHECK(rejectsCommand([&] {
      arm::Sts3215ArmDriver driver(bus, tolerance, timeout, poll);
    }));
    CHECK(bus.written.empty());
  };
  const double inf = std::numeric_limits<double>::infinity();
  for (double bad : {std::numeric_limits<double>::quiet_NaN(), inf, -inf, -1.0}) {
    reject(bad, 6000, 20);
  }
  for (int bad : {0, -1}) {
    reject(2.0, bad, 20);
    reject(2.0, 6000, bad);
  }
  reject(2.0, 1, 2);
}

void testArrivalWaitParameterBoundaries() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, 0.0, 1, 1);
  driver.connect();
  driver.setWristRoll(45);
  CHECK(bus.positions.at(5) == arm::angleToSteps(45));
}

void testNonFiniteCommands() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  driver.connect();
  driver.setGripper(1.5);  // finite fraction still clamps to fully open
  driver.setWristRoll(45);
  const auto expected = lastSyncGoals(bus.written);
  CHECK(expected.at(5) == 2560);
  CHECK(expected.at(6) == 3072);
  arm::StubArmDriver stub;
  const auto state = stub.readState();

  const auto reject = [&](auto command) {
    bus.written.clear();
    CHECK(rejectsCommand([&] { command(driver); }));
    CHECK(bus.written.empty());
    CHECK(rejectsCommand([&] { command(stub); }));
    CHECK(stub.command_log.empty());
    CHECK(stub.readState().joints == state.joints);
    CHECK(stub.readState().gripper_open == state.gripper_open);
  };
  const double inf = std::numeric_limits<double>::infinity();
  for (double bad : {std::numeric_limits<double>::quiet_NaN(), inf, -inf}) {
    for (auto field : {&arm::JointAngles::base, &arm::JointAngles::shoulder,
                       &arm::JointAngles::elbow, &arm::JointAngles::wrist}) {
      arm::JointAngles angles{30, 20, -30, 10};
      angles.*field = bad;
      reject([&](arm::ArmDriver& arm) { arm.moveJoints(angles); });
      // Wrist roll resends the cached goals for the four rejected joints.
      driver.setWristRoll(45);
      CHECK(lastSyncGoals(bus.written) == expected);
    }
    reject([&](arm::ArmDriver& arm) { arm.setWristRoll(bad); });
    driver.setGripper(1.5);
    CHECK(lastSyncGoals(bus.written) == expected);
    reject([&](arm::ArmDriver& arm) { arm.setGripper(bad); });
    driver.setWristRoll(45);
    CHECK(lastSyncGoals(bus.written) == expected);
  }
}

void testConnectFailure() {
  FakeTransport bus = makeBus();
  bus.silent.insert(3);
  arm::Sts3215ArmDriver driver(bus);
  bool threw = false;
  try {
    driver.connect();
  } catch (const std::runtime_error&) {
    threw = true;
  }
  CHECK(threw);
}
// Runs `move` and returns the error message, or "" if it did not throw.
template <typename F>
std::string errorOf(F move) {
  try {
    move();
  } catch (const std::runtime_error& e) {
    return e.what();
  }
  return "";
}

bool contains(const std::string& text, const char* part) {
  return text.find(part) != std::string::npos;
}

void testInvalidPositionRepliesPreventStartupMotion() {
  const auto check = [](std::vector<uint8_t> ids, const char* diagnostic,
                        size_t chunk_size, uint8_t status_error = 0) {
    FakeTransport bus = makeBus();
    bus.positions[6] = 2560;
    bus.feedback_ids = std::move(ids);
    bus.feedback_errors[6] = status_error;
    bus.read_chunk_size = chunk_size;
    arm::Sts3215ArmDriver driver(bus);

    CHECK(contains(errorOf([&] { driver.connect(); }), diagnostic));
    CHECK(bus.torque_writes.empty());
    CHECK(lastSyncGoals(bus.written).empty());
    bus.written.clear();
    CHECK(contains(errorOf([&] { driver.setWristRoll(45); }), "not connected"));
    CHECK(bus.written.empty());

    bus.feedback_ids = {6, 5, 4, 3, 2, 1};
    bus.feedback_errors.clear();
    driver.connect();
    driver.setWristRoll(45);
    CHECK(lastSyncGoals(bus.written).at(6) == 2560);
  };
  check({1, 2, 3, 4, 5, 5}, "duplicate reply from servo id 5", 72);
  check({1, 2, 3, 4, 5, 6, 5}, "duplicate reply from servo id 5", 72);
  check({1, 2, 3, 4, 5}, "missing reply from servo id 6", 72);
  check({1, 2, 3, 4, 5, 7}, "unexpected reply from servo id 7", 72);
  check({1, 2, 3, 4, 5, 6}, "error status from servo id 6", 72, 1);
}

void testDelayedPositionReplyCannotFillMissingServo() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  driver.connect();
  CHECK_NEAR(driver.readState().joints.at("gripper"), 0.0);

  // The duplicate arrives after the previous read's idle window, while
  // the bus is between requests. It remains queued until read or flushed.
  bus.reply(statusPacket(6, {0, 8, 0, 0, 0, 0}));  // 2048 steps
  bus.silent.insert(6);
  CHECK(contains(errorOf([&] { driver.readState(); }),
                 "missing reply from servo id 6"));

  bus.silent.erase(6);
  bus.positions[6] = 2560;
  CHECK_NEAR(driver.readState().joints.at("gripper"), 45.0);
}

// True if every packet after the last SYNC_WRITE is a SYNC_READ.
bool onlyReadsAfterSyncWrite(const std::vector<uint8_t>& written) {
  bool seen = false, ok = true;
  for (const auto& pkt : splitPackets(written)) {
    if (pkt[4] == sts::kInstSyncWrite) {
      seen = true;
      ok = true;
    } else if (pkt[4] != sts::kInstSyncRead) {
      ok = false;
    }
  }
  return seen && ok;
}

// Short timeout and poll interval so the failing cases finish quickly.
constexpr double kTol = 2.0;
constexpr int kTimeout = 200;
constexpr int kPoll = 1;

// Alternates between two positions far from closed, for longer than
// kTimeout at one read per kPoll: neither arrived nor stalled.
std::vector<int> restlessGripper() {
  std::vector<int> steps;
  for (int i = 0; i < 1000; ++i) steps.push_back(i % 2 ? 2500 : 2600);
  return steps;
}

void testMoveWaitsForArrival() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  const int goal = arm::angleToSteps(30);
  // 22 steps = 1.93 deg (inside tolerance), 23 steps = 2.02 deg.
  bus.script[1] = {2048, 2200, goal - 23, goal - 22, goal};
  arm::JointAngles a;
  a.base = 30;
  a.shoulder = 45;
  bus.sync_reads = 0;
  driver.moveJoints(a);
  CHECK(bus.sync_reads == 4);
  CHECK(bus.script[1].size() == 1);
  CHECK(onlyReadsAfterSyncWrite(bus.written));
}

void testMoveTimeout() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  bus.stuck.insert(3);  // elbow stays at 0 deg
  arm::JointAngles a;
  a.shoulder = 45;
  a.elbow = -30;
  const std::string error = errorOf([&] { driver.moveJoints(a); });
  CHECK(contains(error, "elbow"));
  CHECK(contains(error, "30.0 deg"));
  CHECK(!contains(error, "shoulder"));
  CHECK(onlyReadsAfterSyncWrite(bus.written));
}

void testGripperAndWristRollWait() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  bus.stuck.insert(1);  // not commanded below, so never waited on
  bus.positions[1] = 3000;

  bus.script[6] = {2048, 2500, arm::angleToSteps(90)};
  bus.sync_reads = 0;
  driver.setGripper(1.0);
  CHECK(bus.sync_reads == 3);

  bus.script[5] = {2048, 2300, arm::angleToSteps(45)};
  bus.sync_reads = 0;
  driver.setWristRoll(45);
  CHECK(bus.sync_reads == 3);

  bus.stuck.insert(5);
  // Keeps moving: neither arrived nor stalled.
  bus.script[6] = restlessGripper();
  CHECK(contains(errorOf([&] { driver.setGripper(0.0); }), "gripper"));
  CHECK(contains(errorOf([&] { driver.setWristRoll(-45); }), "wrist_roll"));
}

void testWriteAcksAreNotFeedback() {
  FakeTransport bus = makeBus();
  bus.ack_writes = true;
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  arm::JointAngles a;
  a.base = -180;  // 0 steps: what an ack misread as feedback would report
  bus.stuck.insert(1);
  CHECK(contains(errorOf([&] { driver.moveJoints(a); }), "base"));
}

void testGripperStallIsSuccess() {
  FakeTransport bus = makeBus();
  constexpr int kLongTimeout = 2000;
  arm::Sts3215ArmDriver driver(bus, kTol, kLongTimeout, kPoll);
  bus.positions[6] = arm::angleToSteps(90);
  driver.connect();
  bus.stuck.insert(6);
  // Closes partway, then holds 2300 steps (22 deg) on an object.
  bus.script[6] = {3072, 2800, 2500, 2300};
  const auto start = std::chrono::steady_clock::now();
  const std::string error = errorOf([&] { driver.setGripper(0.0); });
  const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                           std::chrono::steady_clock::now() - start)
                           .count();
  CHECK(error.empty());
  CHECK(bus.script[6].empty());  // did not give up while still closing
  CHECK(elapsed >= 100);         // steady for the whole stall span
  CHECK(elapsed < kLongTimeout / 2);
}

// Closes the gripper from 90 deg with scripted feedback that then holds
// its last value; returns the error message, or "" on success.
std::string closeFromOpen(const std::vector<int>& feedback,
                          int timeout_ms = kTimeout) {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, timeout_ms, kPoll);
  bus.positions[6] = arm::angleToSteps(90);
  driver.connect();
  bus.stuck.insert(6);
  bus.script[6] = feedback;
  return errorOf([&] { driver.setGripper(0.0); });
}

void testMotionlessGripperTimesOut() {
  const std::string error = closeFromOpen({});
  CHECK(contains(error, "timed out"));
  CHECK(contains(error, "gripper"));
  // 11 steps = 0.97 deg: not enough travel to count as moving.
  CHECK(contains(closeFromOpen({3072, 3061}), "timed out"));
  // 12 steps = 1.05 deg: moved, then stalled.
  CHECK(closeFromOpen({3072, 3060}).empty());
}

void testSlowStartIsNotAStall() {
  // Still for longer than the stall span, then closes and holds.
  std::vector<int> feedback(150, 3072);
  feedback.push_back(2800);
  feedback.push_back(2300);
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, 2000, kPoll);
  bus.positions[6] = arm::angleToSteps(90);
  driver.connect();
  bus.stuck.insert(6);
  bus.script[6] = feedback;
  CHECK(errorOf([&] { driver.setGripper(0.0); }).empty());
  CHECK(bus.script[6].empty());
}

void testOpeningStallTimesOut() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();  // gripper at 0 deg (closed)
  bus.stuck.insert(6);
  bus.script[6] = {2048, 2300, 2500, 2600};  // jams short of 90 deg
  const std::string error = errorOf([&] { driver.setGripper(1.0); });
  CHECK(contains(error, "timed out"));
  CHECK(contains(error, "gripper"));
  CHECK(bus.script[6].empty());
}

void testRestlessGripperTimesOut() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  bus.stuck.insert(6);
  bus.script[6] = restlessGripper();
  const std::string error = errorOf([&] { driver.setGripper(0.0); });
  CHECK(contains(error, "timed out"));
  CHECK(contains(error, "gripper"));
}

void testArmStallStillThrows() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.connect();
  bus.stuck.insert(1);
  bus.script[1] = {2048, 2150, 2200};  // then holds, short of 30 deg
  arm::JointAngles a;
  a.base = 30;
  a.shoulder = 45;
  const std::string error = errorOf([&] { driver.moveJoints(a); });
  CHECK(contains(error, "timed out"));
  CHECK(contains(error, "base"));
}
// base: positive offset (+100 steps). shoulder: offset -100, sign flipped.
std::array<arm::JointCalibration, 6> testCalibration() {
  std::array<arm::JointCalibration, 6> cal{};
  cal[0] = {2148, false};
  cal[1] = {1948, true};
  return cal;
}

void testApplyDriverCalibration() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  arm::DriverCalibration calibration;
  calibration.joints = {{{2100, true}, {2200, false}, {2300, false},
                         {2400, false}, {2500, false}}};
  calibration.closed_steps = 2600;
  calibration.open_steps = 1800;

  arm::applyDriverCalibration(driver, calibration);
  CHECK(bus.written.empty());
  driver.connect();
  arm::JointAngles angles;
  angles.base = 45;
  driver.moveJoints(angles);
  driver.setWristRoll(0);
  driver.setGripper(1.0);
  const std::map<int, int> expected = {
      {1, 2100 - 512}, {2, 2200}, {3, 2300}, {4, 2400}, {5, 2500}, {6, 1800}};
  CHECK(lastSyncGoals(bus.written) == expected);
  const auto state = driver.readState();
  CHECK_NEAR(state.joints.at("gripper"), (1800 - 2048) * 360.0 / 4096);
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 2600);
}

void testCalibratedGoals() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.setCalibration(testCalibration());
  driver.connect();
  driver.setWristRoll(0);  // uncommanded joints keep their seeded steps
  CHECK(lastSyncGoals(bus.written).at(1) == 2048);
  CHECK(lastSyncGoals(bus.written).at(2) == 2560);
  arm::JointAngles a;
  driver.moveJoints(a);  // logical 0 is exactly the reference steps
  CHECK(lastSyncGoals(bus.written).at(1) == 2148);
  CHECK(lastSyncGoals(bus.written).at(2) == 1948);
  a.base = 45;
  a.shoulder = 45;
  driver.moveJoints(a);
  CHECK(lastSyncGoals(bus.written).at(1) == 2148 + 512);
  CHECK(lastSyncGoals(bus.written).at(2) == 1948 - 512);
}

void testCalibratedFeedback() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  driver.setCalibration(testCalibration());
  bus.positions[1] = 2148 + 512;
  bus.positions[2] = 1948 + 512;
  driver.connect();
  const arm::ArmState st = driver.readState();
  CHECK_NEAR(st.joints.at("base"), 45.0);
  CHECK_NEAR(st.joints.at("shoulder"), -45.0);
}

void testCalibratedGoalsClamp() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  std::array<arm::JointCalibration, 6> cal{};
  cal[0] = {4000, false};
  cal[1] = {100, true};
  driver.setCalibration(cal);
  driver.connect();
  arm::JointAngles a;
  a.base = 90;
  a.shoulder = 90;
  // Returning at all shows arrival is judged against the clamped goal.
  driver.moveJoints(a);
  CHECK(lastSyncGoals(bus.written).at(1) == 4095);
  CHECK(lastSyncGoals(bus.written).at(2) == 0);
  // Feedback is not limited to the angle that was asked for.
  CHECK_NEAR(driver.readState().joints.at("base"), 95 * 360.0 / 4096);
  CHECK_NEAR(driver.readState().joints.at("shoulder"), 100 * 360.0 / 4096);
}

void testInvalidCalibrationIsRejectedWhole() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.setCalibration(testCalibration());
  for (const int bad : {-1, 4096}) {
    std::array<arm::JointCalibration, 6> cal{};
    cal[5].reference_steps = bad;  // last entry: the others are valid
    bool threw = false;
    try {
      driver.setCalibration(cal);
    } catch (const std::invalid_argument&) {
      threw = true;
    }
    CHECK(threw);
  }
  driver.connect();
  driver.moveJoints(arm::JointAngles{});
  CHECK(lastSyncGoals(bus.written).at(1) == 2148);
  CHECK(lastSyncGoals(bus.written).at(2) == 1948);
  std::array<arm::JointCalibration, 6> limits{};
  limits[0].reference_steps = 0;
  limits[1].reference_steps = 4095;
  driver.setCalibration(limits);
  driver.moveJoints(arm::JointAngles{});
  CHECK(lastSyncGoals(bus.written).at(1) == 0);
  CHECK(lastSyncGoals(bus.written).at(2) == 4095);
}

bool rejectsEndpoints(arm::Sts3215ArmDriver& driver, int closed, int open) {
  try {
    driver.setGripperEndpoints(closed, open);
  } catch (const std::invalid_argument&) {
    return true;
  }
  return false;
}

void testGripperEndpointsNormal() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.setGripperEndpoints(1800, 2600);
  driver.connect();
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 1800);
  driver.setGripper(0.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 2200);
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 2600);
  driver.setGripper(-0.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 1800);
  driver.setGripper(1.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 2600);
  // Odd span checks rounding (1800 + 0.5 * 801 = 2200.5 -> 2201).
  driver.setGripperEndpoints(1800, 2601);
  driver.setGripper(0.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 2201);
}

void testGripperEndpointsReversed() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  driver.setGripperEndpoints(2600, 1800);
  driver.connect();
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 2600);
  driver.setGripper(0.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 2200);
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 1800);
  driver.setGripperEndpoints(2601, 1800);
  driver.setGripper(0.5);
  CHECK(lastSyncGoals(bus.written).at(6) == 2201);
}

void testGripperEndpointsFeedback() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus);
  std::array<arm::JointCalibration, 6> cal{};
  cal[5] = {2000, true};
  driver.setCalibration(cal);
  driver.setGripperEndpoints(1800, 2600);
  driver.connect();
  for (const auto& sample : std::array<std::pair<int, double>, 5>{
           {{1800, 0.0}, {2200, 0.5}, {2600, 1.0}, {1700, 0.0}, {2700, 1.0}}}) {
    bus.positions[6] = sample.first;
    const arm::ArmState st = driver.readState();
    CHECK_NEAR(st.gripper_open, sample.second);
    CHECK_NEAR(st.joints.at("gripper"), arm::stepsToAngle(sample.first, cal[5]));
  }
  driver.setGripperEndpoints(2600, 1800);
  for (const auto& sample : std::array<std::pair<int, double>, 5>{
           {{2600, 0.0}, {2200, 0.5}, {1800, 1.0}, {2700, 0.0}, {1700, 1.0}}}) {
    bus.positions[6] = sample.first;
    const arm::ArmState st = driver.readState();
    CHECK_NEAR(st.gripper_open, sample.second);
    CHECK_NEAR(st.joints.at("gripper"), arm::stepsToAngle(sample.first, cal[5]));
  }
}

void testInvalidGripperEndpointsRejected() {
  FakeTransport bus = makeBus();
  arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
  for (const auto& bad : std::array<std::pair<int, int>, 5>{
           {{-1, 2000}, {4096, 2000}, {2000, -1}, {2000, 4096}, {2048, 2048}}}) {
    CHECK(rejectsEndpoints(driver, bad.first, bad.second));
  }
  driver.connect();
  // Still unset: provisional 0..90 deg mapping applies.
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == arm::angleToSteps(90));
  driver.setGripperEndpoints(1800, 2600);
  for (const auto& bad : std::array<std::pair<int, int>, 3>{
           {{-1, 2500}, {1900, 4096}, {2200, 2200}}}) {
    CHECK(rejectsEndpoints(driver, bad.first, bad.second));
  }
  // Previous valid endpoints were not partially overwritten.
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 1800);
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 2600);
  // Boundary endpoints 0 and 4095 are valid in either order.
  driver.setGripperEndpoints(0, 4095);
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 0);
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 4095);
  driver.setGripperEndpoints(4095, 0);
  driver.setGripper(0.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 4095);
  driver.setGripper(1.0);
  CHECK(lastSyncGoals(bus.written).at(6) == 0);
}

void testGripperEndpointsStallAndDirection() {
  for (const auto& ep : std::array<std::pair<int, int>, 2>{
           {{1800, 2600}, {2600, 1800}}}) {
    const int closed = ep.first;
    const int open = ep.second;
    const int step = closed < open ? 200 : -200;
    {
      FakeTransport bus = makeBus();
      bus.positions[6] = open;
      arm::Sts3215ArmDriver driver(bus, kTol, 1000, kPoll);
      driver.setGripperEndpoints(closed, open);
      driver.connect();
      bus.stuck.insert(6);
      bus.script[6] = {open, open - step, open - 2 * step, open - 3 * step};
      CHECK(errorOf([&] { driver.setGripper(0.0); }).empty());
      CHECK(bus.script[6].empty());
    }
    {
      FakeTransport bus = makeBus();
      bus.positions[6] = closed;
      arm::Sts3215ArmDriver driver(bus, kTol, kTimeout, kPoll);
      driver.setGripperEndpoints(closed, open);
      driver.connect();
      bus.stuck.insert(6);
      bus.script[6] = {closed, closed + step, closed + 2 * step};
      const std::string err = errorOf([&] { driver.setGripper(1.0); });
      CHECK(contains(err, "timed out"));
      CHECK(contains(err, "gripper"));
      CHECK(bus.script[6].empty());
    }
  }
}
void testNoResponseAndGarbledFaultsFailSafely() {
  using Mode = FakeTransport::GarbleMode;
  constexpr int kLongMoveTimeout = 3000;
  constexpr int kBoundedReadMs = 1000;

  // Startup PING faults: no torque-enable, no SYNC_WRITE, bounded timeout.
  for (const Mode mode :
       {Mode::kNone, Mode::kBadChecksum, Mode::kTruncated, Mode::kGarbage}) {
    FakeTransport bus = makeBus();
    if (mode == Mode::kNone) {
      bus.silent.insert(3);
    } else {
      bus.garble[3] = mode;
    }
    arm::Sts3215ArmDriver driver(bus, kTol, kLongMoveTimeout, kPoll);
    const auto start = std::chrono::steady_clock::now();
    const std::string err = errorOf([&] { driver.connect(); });
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                             std::chrono::steady_clock::now() - start)
                             .count();
    CHECK(contains(err, "no PING reply from servo id 3"));
    CHECK(elapsed < kBoundedReadMs);
    CHECK(bus.torque_writes.empty());
    CHECK(lastSyncGoals(bus.written).empty());
    bus.written.clear();
    CHECK(contains(errorOf([&] { driver.moveJoints(arm::JointAngles{}); }),
                   "not connected"));
    CHECK(bus.written.empty());
  }

  // Pre-motion read fault in setGripper: no torque-enable and no SYNC_WRITE.
  for (const Mode mode :
       {Mode::kNone, Mode::kBadChecksum, Mode::kTruncated, Mode::kGarbage}) {
    FakeTransport bus = makeBus();
    arm::Sts3215ArmDriver driver(bus, kTol, kLongMoveTimeout, kPoll);
    driver.connect();
    bus.written.clear();
    if (mode == Mode::kNone) {
      bus.silent.insert(6);
    } else {
      bus.garble[6] = mode;
    }
    const auto start = std::chrono::steady_clock::now();
    const std::string err = errorOf([&] { driver.setGripper(1.0); });
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                             std::chrono::steady_clock::now() - start)
                             .count();
    CHECK(contains(err, "missing reply from servo id 6"));
    CHECK(elapsed < kBoundedReadMs);
    CHECK(bus.torque_writes.empty());
    CHECK(lastSyncGoals(bus.written).empty());
  }

  // Mid-move arrival-poll fault: aborts within bounded read timeout (not move
  // timeout), commands no further motion, and disconnect disables all torque.
  for (const Mode mode : {Mode::kNone, Mode::kBadChecksum, Mode::kGarbage}) {
    FakeTransport bus = makeBus();
    arm::Sts3215ArmDriver driver(bus, kTol, kLongMoveTimeout, kPoll);
    driver.connect();
    if (mode == Mode::kNone) {
      bus.silent.insert(5);
    } else {
      bus.garble[5] = mode;
    }
    const auto start = std::chrono::steady_clock::now();
    const std::string err =
        errorOf([&] { driver.moveJoints(arm::JointAngles{10, 0, 0, 0}); });
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                             std::chrono::steady_clock::now() - start)
                             .count();
    CHECK(contains(err, "missing reply from servo id 5"));
    CHECK(elapsed < kBoundedReadMs);
    CHECK(onlyReadsAfterSyncWrite(bus.written));
    driver.disconnect();
    CHECK(bus.torque_writes.size() == 12);
    for (size_t i = 6; i < bus.torque_writes.size(); ++i)
      CHECK(bus.torque_writes[i].second == 0);
  }
}

void testGripperCloseOutcomeReachedClosedAndStoppedShort() {
  CHECK(std::string(arm::gripperCloseOutcomeName(
            arm::GripperCloseOutcome::kReachedClosed)) == "reached_closed");
  CHECK(std::string(arm::gripperCloseOutcomeName(
            arm::GripperCloseOutcome::kStoppedShort)) == "stopped_short");

  FakeTransport bus = makeBus();
  bus.positions[6] = arm::angleToSteps(90);
  arm::Sts3215ArmDriver driver(bus, kTol, 1000, kPoll);
  CHECK(!driver.lastGripperCloseOutcome().has_value());
  driver.connect();
  CHECK(!driver.lastGripperCloseOutcome().has_value());

  // Opening does not record a close outcome.
  driver.setGripper(1.0);
  CHECK(!driver.lastGripperCloseOutcome().has_value());

  // Closing all the way to the commanded closed position (within tolerance).
  bus.stuck.insert(6);
  const int closed = arm::angleToSteps(0);
  bus.script[6] = {3072, 2600, closed + 22};  // 1.93 deg: inside kTol=2.0
  driver.setGripper(0.0);
  CHECK(driver.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);

  // Preserved across non-gripper motion commands.
  driver.moveJoints(arm::JointAngles{10, 45, 0, 0});
  driver.setWristRoll(15);
  CHECK(driver.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);

  // Opening clears the previous close outcome.
  bus.stuck.erase(6);
  driver.setGripper(1.0);
  CHECK(!driver.lastGripperCloseOutcome().has_value());

  // Closing that stalls short of the commanded closed position.
  bus.stuck.insert(6);
  bus.script[6] = {3072, 2800, 2500, 2300};
  driver.setGripper(0.0);
  CHECK(driver.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kStoppedShort);

  // Non-finite input throws without mutating the recorded outcome.
  CHECK(rejectsCommand(
      [&] { driver.setGripper(std::numeric_limits<double>::quiet_NaN()); }));
  CHECK(driver.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kStoppedShort);

  // A failed close (timeout) clears any previously recorded outcome.
  bus.script.clear();
  bus.stuck.erase(6);
  arm::Sts3215ArmDriver short_timeout(bus, kTol, kTimeout, kPoll);
  short_timeout.connect();
  short_timeout.setGripper(1.0);
  short_timeout.setGripper(0.0);
  CHECK(short_timeout.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  bus.stuck.insert(6);
  bus.script[6] = restlessGripper();
  CHECK(contains(errorOf([&] { short_timeout.setGripper(0.0); }), "timed out"));
  CHECK(!short_timeout.lastGripperCloseOutcome().has_value());

  // Commanding closed when already closed reports reached_closed; disconnect
  // clears the recorded outcome (including across a failed reconnect), and
  // reconnect also resets it.
  bus.script.clear();
  bus.stuck.erase(6);
  bus.positions[6] = arm::angleToSteps(0);
  short_timeout.setGripper(0.0);
  CHECK(short_timeout.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  short_timeout.disconnect();
  CHECK(!short_timeout.lastGripperCloseOutcome().has_value());
  bus.silent.insert(3);
  CHECK(contains(errorOf([&] { short_timeout.connect(); }),
                 "no PING reply from servo id 3"));
  CHECK(!short_timeout.lastGripperCloseOutcome().has_value());
  bus.silent.erase(3);
  short_timeout.connect();
  CHECK(!short_timeout.lastGripperCloseOutcome().has_value());
  short_timeout.setGripper(0.0);
  CHECK(short_timeout.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  short_timeout.connect();
  CHECK(!short_timeout.lastGripperCloseOutcome().has_value());
}

void testGripperCloseOutcomeWithCalibratedEndpoints() {
  for (const auto& ep : std::array<std::pair<int, int>, 2>{
           {{1800, 2600}, {2600, 1800}}}) {
    const int closed = ep.first;
    const int open = ep.second;
    const int step = closed < open ? 200 : -200;

    FakeTransport bus = makeBus();
    bus.positions[6] = open;
    arm::Sts3215ArmDriver driver(bus, kTol, 1000, kPoll);
    driver.setGripperEndpoints(closed, open);
    driver.connect();

    // Reached closed endpoint.
    driver.setGripper(0.0);
    CHECK(driver.lastGripperCloseOutcome() ==
          arm::GripperCloseOutcome::kReachedClosed);

    // Re-open clears outcome.
    driver.setGripper(1.0);
    CHECK(!driver.lastGripperCloseOutcome().has_value());

    // Stopped short of closed endpoint.
    bus.stuck.insert(6);
    bus.script[6] = {open, open - step, open - 2 * step};
    driver.setGripper(0.0);
    CHECK(driver.lastGripperCloseOutcome() ==
          arm::GripperCloseOutcome::kStoppedShort);
  }
}

void testStubGripperCloseOutcome() {
  arm::StubArmDriver stub;
  CHECK(!stub.lastGripperCloseOutcome().has_value());
  stub.connect();
  CHECK(!stub.lastGripperCloseOutcome().has_value());
  stub.setGripper(1.0);
  CHECK(!stub.lastGripperCloseOutcome().has_value());
  stub.setGripper(0.0);
  CHECK(stub.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  CHECK(rejectsCommand(
      [&] { stub.setGripper(std::numeric_limits<double>::quiet_NaN()); }));
  CHECK(stub.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  stub.setGripper(1.0);
  CHECK(!stub.lastGripperCloseOutcome().has_value());
  stub.setGripper(0.0);
  CHECK(stub.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  stub.disconnect();
  CHECK(!stub.lastGripperCloseOutcome().has_value());
  stub.setGripper(0.0);
  CHECK(stub.lastGripperCloseOutcome() ==
        arm::GripperCloseOutcome::kReachedClosed);
  stub.connect();
  CHECK(!stub.lastGripperCloseOutcome().has_value());
}

}  // namespace

int main() {
  testInvalidArrivalWaitParameters();
  testArrivalWaitParameterBoundaries();
  testNonFiniteCommands();
  testConnectAndReadState();
  testMoveJointsAndTorque();
  testConnectFailure();
  testInvalidPositionRepliesPreventStartupMotion();
  testDelayedPositionReplyCannotFillMissingServo();
  testMoveWaitsForArrival();
  testMoveTimeout();
  testGripperAndWristRollWait();
  testWriteAcksAreNotFeedback();
  testGripperStallIsSuccess();
  testMotionlessGripperTimesOut();
  testSlowStartIsNotAStall();
  testOpeningStallTimesOut();
  testRestlessGripperTimesOut();
  testArmStallStillThrows();
  testApplyDriverCalibration();
  testCalibratedGoals();
  testCalibratedFeedback();
  testCalibratedGoalsClamp();
  testInvalidCalibrationIsRejectedWhole();
  testGripperEndpointsNormal();
  testGripperEndpointsReversed();
  testGripperEndpointsFeedback();
  testInvalidGripperEndpointsRejected();
  testGripperEndpointsStallAndDirection();
  testNoResponseAndGarbledFaultsFailSafely();
  testGripperCloseOutcomeReachedClosedAndStoppedShort();
  testGripperCloseOutcomeWithCalibratedEndpoints();
  testStubGripperCloseOutcome();
  std::printf("%d checks, %d failure(s)\n", g_checks, g_failures);
  if (g_failures == 0) std::printf("ALL TESTS PASSED\n");
  return g_failures == 0 ? 0 : 1;
}
