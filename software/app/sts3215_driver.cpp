#include "app/sts3215_driver.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <deque>
#include <stdexcept>
#include <thread>
#include <utility>

namespace arm {
namespace {

constexpr int kTimeoutMs = 100;
constexpr int kPositionReplyIdleMs = 5;
constexpr uint8_t kPositionReplyBytes = 6;
constexpr uint8_t kGoalAcc = 20;  // provisional acceleration (register units)
// Gripper stall: this many consecutive polls, spanning at least this
// long, with the position staying within this range.
constexpr size_t kStallPolls = 5;
constexpr std::chrono::milliseconds kStallSpan{100};
constexpr double kStallRangeDeg = 0.5;
// No stall counts until the gripper has moved this far in this call.
constexpr double kStallMinTravelDeg = 1.0;

std::vector<uint8_t> idList() { return {1, 2, 3, 4, 5, 6}; }

}  // namespace

Sts3215ArmDriver::Sts3215ArmDriver(ByteTransport& transport,
                                   double tolerance_deg, int timeout_ms,
                                   int poll_ms,
                                   std::function<bool()> interrupted)
    : transport_(transport),
      tolerance_deg_(tolerance_deg),
      move_timeout_ms_(timeout_ms),
      poll_ms_(poll_ms),
      interrupted_(std::move(interrupted)) {
  if (!std::isfinite(tolerance_deg) || tolerance_deg < 0.0) {
    throw std::invalid_argument(
        "STS3215 tolerance_deg must be finite and non-negative");
  }
  if (timeout_ms <= 0) {
    throw std::invalid_argument("STS3215 timeout_ms must be positive");
  }
  if (poll_ms <= 0 || poll_ms > timeout_ms) {
    throw std::invalid_argument("STS3215 poll_ms must be in 1..timeout_ms");
  }
}

void Sts3215ArmDriver::setCalibration(
    const std::array<JointCalibration, 6>& calibration) {
  for (size_t i = 0; i < calibration.size(); ++i) {
    const int steps = calibration[i].reference_steps;
    if (steps < 0 || steps >= kStepsPerRevolution) {
      throw std::invalid_argument(
          "STS3215 calibration: servo id " + std::to_string(i + 1) +
          " reference_steps " + std::to_string(steps) + " outside 0..4095");
    }
  }
  calibration_ = calibration;
}

void Sts3215ArmDriver::setGripperEndpoints(int closed_steps, int open_steps) {
  if (closed_steps < 0 || closed_steps >= kStepsPerRevolution) {
    throw std::invalid_argument("STS3215 gripper endpoints: closed_steps " +
                                std::to_string(closed_steps) +
                                " outside 0..4095");
  }
  if (open_steps < 0 || open_steps >= kStepsPerRevolution) {
    throw std::invalid_argument("STS3215 gripper endpoints: open_steps " +
                                std::to_string(open_steps) +
                                " outside 0..4095");
  }
  if (closed_steps == open_steps) {
    throw std::invalid_argument(
        "STS3215 gripper endpoints: closed_steps and open_steps must differ (" +
        std::to_string(closed_steps) + ")");
  }
  gripper_endpoints_ = GripperEndpoints{closed_steps, open_steps};
}

std::vector<sts::StatusPacket> Sts3215ArmDriver::transact(
    const std::vector<uint8_t>& request, size_t expect, size_t param_len,
    int timeout_ms, int reply_idle_ms) {
  transport_.flushInput();
  transport_.write(request);
  sts::StreamParser parser;
  std::vector<sts::StatusPacket> out;
  const auto deadline =
      std::chrono::steady_clock::now() + std::chrono::milliseconds(timeout_ms);
  while (out.size() < expect || (out.size() == expect && reply_idle_ms > 0)) {
    const auto now = std::chrono::steady_clock::now();
    if (now >= deadline) break;
    const int remain = static_cast<int>(
        std::chrono::duration_cast<std::chrono::milliseconds>(deadline - now)
            .count());
    const bool complete = out.size() == expect;
    const int wait_ms = complete ? std::min(remain, reply_idle_ms) : remain;
    const auto chunk = transport_.readSome(std::max(1, wait_ms));
    if (chunk.empty() && complete) break;
    for (auto& packet : parser.feed(chunk)) {
      if (packet.params.size() == param_len) out.push_back(std::move(packet));
    }
  }
  return out;
}

void Sts3215ArmDriver::connect() {
  std::vector<int> missing;
  for (const auto& entry : jointIds()) {
    const int id = entry.second;
    const auto replies = transact(sts::pingPacket(id), 1, 0, kTimeoutMs);
    if (replies.empty() || replies[0].id != id) missing.push_back(id);
  }
  if (!missing.empty()) {
    throw std::runtime_error("STS3215 connect: no PING reply from servo id " +
                             std::to_string(missing.front()));
  }
  // Seed the goal cache from the real positions so the first goal
  // write cannot jump. Torque stays off until the first goal.
  const ArmState now = readState();
  for (const auto& entry : jointIds()) {
    setGoal(entry.second, now.joints.at(entry.first));
  }
  connected_ = true;
  torque_on_ = false;
  last_gripper_close_outcome_.reset();
}

void Sts3215ArmDriver::disconnect() {
  last_gripper_close_outcome_.reset();
  if (!connected_) return;
  for (const auto& entry : jointIds()) {
    transport_.write(
        sts::writePacket(entry.second, sts::kRegTorqueEnable, {0}));
  }
  torque_on_ = false;
  connected_ = false;
}

Sts3215ArmDriver::ArrivalOutcome Sts3215ArmDriver::sendGoals(
    const std::vector<int>& commanded, const double* stall_from_deg) {
  if (!connected_) throw std::runtime_error("STS3215 driver not connected");
  if (!torque_on_) {
    for (const auto& entry : jointIds()) {
      transport_.write(
          sts::writePacket(entry.second, sts::kRegTorqueEnable, {1}));
    }
    torque_on_ = true;
  }
  std::vector<std::pair<uint8_t, std::vector<uint8_t>>> items;
  for (const uint8_t id : idList()) {
    uint8_t le[2];
    sts::encodeU16(static_cast<uint16_t>(goals_[id - 1]), le);
    items.push_back({id, {kGoalAcc, le[0], le[1], 0, 0, 0, 0}});
  }
  transport_.write(sts::syncWritePacket(sts::kRegAcc, 7, items));
  return waitForArrival(commanded, stall_from_deg);
}

Sts3215ArmDriver::ArrivalOutcome Sts3215ArmDriver::waitForArrival(
    const std::vector<int>& ids, const double* stall_from_deg) {
  const auto deadline = std::chrono::steady_clock::now() +
                        std::chrono::milliseconds(move_timeout_ms_);
  // Gripper positions since it started moving, for stall acceptance.
  bool moved = false;
  std::deque<std::pair<std::chrono::steady_clock::time_point, double>> recent;
  for (;;) {
    if (interrupted_ && interrupted_()) throw InterruptedError();
    const ArmState state = readState();
    const auto now = std::chrono::steady_clock::now();
    std::string lagging;
    for (const auto& entry : jointIds()) {
      const int id = entry.second;
      if (std::find(ids.begin(), ids.end(), id) == ids.end()) continue;
      // Compare with the step goal actually sent, which may be clamped.
      const double error =
          std::fabs(stepsToAngle(goalSteps(id), calibration_[id - 1]) -
                    state.joints.at(entry.first));
      if (error <= tolerance_deg_) continue;
      char text[64];
      std::snprintf(text, sizeof(text), " %s (%.1f deg remaining)",
                    entry.first.c_str(), error);
      lagging += text;
    }
    if (lagging.empty()) return ArrivalOutcome::kReachedGoal;
    if (stall_from_deg) {
      const double position = state.joints.at("gripper");
      moved = moved ||
              std::fabs(position - *stall_from_deg) >= kStallMinTravelDeg;
      // Samples from before the motion earn no stall credit.
      if (moved) recent.emplace_back(now, position);
      // Keep the shortest tail that is still long enough to judge.
      while (recent.size() > kStallPolls &&
             now - recent[1].first >= kStallSpan) {
        recent.pop_front();
      }
      if (recent.size() >= kStallPolls &&
          now - recent.front().first >= kStallSpan) {
        const auto range = std::minmax_element(
            recent.begin(), recent.end(),
            [](const auto& a, const auto& b) { return a.second < b.second; });
        if (range.second->second - range.first->second <= kStallRangeDeg) {
          return ArrivalOutcome::kStalled;
        }
      }
    }
    if (std::chrono::steady_clock::now() >= deadline) {
      throw std::runtime_error("STS3215 move timed out after " +
                               std::to_string(move_timeout_ms_) +
                               " ms, not arrived:" + lagging);
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(poll_ms_));
  }
}

void Sts3215ArmDriver::moveJoints(const JointAngles& angles) {
  validateJointAngles(angles);
  setGoal(1, angles.base);
  setGoal(2, angles.shoulder);
  setGoal(3, angles.elbow);
  setGoal(4, angles.wrist);
  sendGoals({1, 2, 3, 4});
}

void Sts3215ArmDriver::setWristRoll(double angle_deg) {
  if (!std::isfinite(angle_deg)) {
    throw std::invalid_argument("setWristRoll angle must be finite");
  }
  setGoal(5, angle_deg);
  sendGoals({5});
}

void Sts3215ArmDriver::setGripper(double open_fraction) {
  if (!std::isfinite(open_fraction)) {
    throw std::invalid_argument("setGripper open fraction must be finite");
  }
  open_fraction = std::max(0.0, std::min(1.0, open_fraction));
  if (!connected_) throw std::runtime_error("STS3215 driver not connected");
  last_gripper_close_outcome_.reset();
  // Where this call starts from: gives the direction and the travel.
  const ArmState start = readState();
  if (gripper_endpoints_) {
    const int closed = gripper_endpoints_->closed_steps;
    const int open = gripper_endpoints_->open_steps;
    goals_[5] = static_cast<int>(
        std::lround(closed + open_fraction * (open - closed)));
  } else {
    // Provisional mapping, same convention as the stub (0..90 degrees),
    // used until setGripperEndpoints() is called.
    setGoal(6, open_fraction * 90.0);
  }
  // A gripper closing on an object stops short of its target by design.
  // A jam while opening must not pass, or the object is carried away.
  const bool closing = open_fraction < start.gripper_open;
  const double start_deg = start.joints.at("gripper");
  const ArrivalOutcome outcome =
      sendGoals({6}, closing ? &start_deg : nullptr);
  if (closing || open_fraction == 0.0) {
    last_gripper_close_outcome_ = outcome == ArrivalOutcome::kStalled
                                      ? GripperCloseOutcome::kStoppedShort
                                      : GripperCloseOutcome::kReachedClosed;
  }
}

std::optional<GripperCloseOutcome> Sts3215ArmDriver::lastGripperCloseOutcome()
    const {
  return last_gripper_close_outcome_;
}

ArmState Sts3215ArmDriver::readState() {
  const auto ids = idList();
  const auto replies = transact(
      sts::syncReadPacket(sts::kRegPresentPosition, kPositionReplyBytes, ids),
      ids.size(), kPositionReplyBytes, kTimeoutMs * 2, kPositionReplyIdleMs);
  std::array<std::optional<int>, 6> positions;
  for (const auto& st : replies) {
    const auto servo = " from servo id " + std::to_string(st.id);
    if (std::find(ids.begin(), ids.end(), st.id) == ids.end()) {
      throw std::runtime_error("STS3215 readState: unexpected reply" + servo);
    }
    auto& position = positions[st.id - 1];
    if (position.has_value()) {
      throw std::runtime_error("STS3215 readState: duplicate reply" + servo);
    }
    if (st.error != 0) {
      throw std::runtime_error("STS3215 readState: error status" + servo);
    }
    position =
        sts::decodeSignedMagnitude(sts::decodeU16(st.params.data()), 15);
  }
  ArmState state;
  for (const auto& entry : jointIds()) {
    const int id = entry.second;
    const auto& position = positions[id - 1];
    if (!position.has_value()) {
      throw std::runtime_error("STS3215 readState: missing reply from servo id " +
                               std::to_string(id));
    }
    state.joints[entry.first] =
        stepsToAngle(*position, calibration_[id - 1]);
  }
  double raw_open = state.joints["gripper"] / 90.0;
  if (gripper_endpoints_) {
    const double closed = gripper_endpoints_->closed_steps;
    const double open = gripper_endpoints_->open_steps;
    raw_open = (*positions[5] - closed) / (open - closed);
  }
  state.gripper_open = std::max(0.0, std::min(1.0, raw_open));
  return state;
}

}  // namespace arm
