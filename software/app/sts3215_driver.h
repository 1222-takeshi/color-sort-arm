// Real ArmDriver for the STS3215 bus, over an abstract byte transport.
//
// The transport is whatever connects the host to the servo bus: the
// Pico bridge (USB serial, firmware side is issue #5) or a Waveshare
// bus adapter directly. This class owns the protocol-level behavior
// fixed in docs/pico_bridge_design.md:
//   - torque stays OFF after connect; it is enabled together with the
//     first goal write, and disabled again on disconnect.
//   - goals go out as one SYNC_WRITE starting at ACC (7 bytes per
//     servo: ACC, goal position, goal time 0, goal speed 0).
//   - every goal call returns only after the commanded joints are
//     within tolerance of their targets; on timeout it throws.
//     Exception: a closing setGripper also returns when the gripper
//     stalls short of its target (position steady), as when it holds an
//     object, but only after it has moved at least 1 degree.
//   - feedback is one SYNC_READ of 6 bytes from PRESENT_POSITION
//     (position, speed, load), decoded with the sign-magnitude rules.
// Joint angle <-> step conversion uses angleToSteps() / stepsToAngle()
// with the per-joint calibration, set from the #4 session record.
// Gripper open_fraction uses measured endpoints once set via
// setGripperEndpoints(), otherwise the provisional 0..90 deg mapping.
#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <optional>
#include <vector>

#include "app/arm_driver.h"
#include "app/interrupt.h"
#include "proto/sts3215.h"

namespace arm {

// Byte stream to the servo bus. readSome returns whatever arrived
// within the timeout (possibly empty); framing is the caller's job
// (see sts::StreamParser).
class ByteTransport {
 public:
  virtual ~ByteTransport() = default;
  virtual void write(const std::vector<uint8_t>& bytes) = 0;
  virtual std::vector<uint8_t> readSome(int timeout_ms) = 0;
  // Discard unread bytes already queued on the receive side.
  virtual void flushInput() = 0;
};

class Sts3215ArmDriver : public ArmDriver {
 public:
  // Arrival tolerance must be finite and non-negative. Timeout and poll
  // intervals must be positive, and poll must be at most timeout because
  // the sleep uses the full poll interval even near the deadline.
  // Invalid settings throw std::invalid_argument before transport use.
  // If `interrupted` returns true during the wait, it throws
  // InterruptedError (default: never).
  explicit Sts3215ArmDriver(ByteTransport& transport,
                            double tolerance_deg = 2.0, int timeout_ms = 6000,
                            int poll_ms = 20,
                            std::function<bool()> interrupted = nullptr);

  // Per-joint calibration, indexed by servo ID - 1. Throws
  // std::invalid_argument, changing nothing, if any reference_steps is
  // outside 0..4095.
  // reference_steps means logical 0 degrees. A reference-pose reading is
  // that only for a joint whose angle in the pose is 0: not wrist_pitch
  // (tool straight down is -90) nor the gripper (posed half open, while
  // the provisional gripper mapping puts 0 degrees at closed).
  void setCalibration(const std::array<JointCalibration, 6>& calibration);

  // Measured gripper endpoints (raw steps at closed and open), from the #4
  // range-finding table. Both must be in 0..4095 and distinct; otherwise
  // throws std::invalid_argument and leaves the driver unchanged. Until
  // set, setGripper() and readState() use the provisional 0..90 deg map.
  void setGripperEndpoints(int closed_steps, int open_steps);

  void connect() override;
  void disconnect() override;
  void moveJoints(const JointAngles& angles) override;
  void setWristRoll(double angle_deg) override;
  void setGripper(double open_fraction) override;
  std::optional<GripperCloseOutcome> lastGripperCloseOutcome() const override;
  ArmState readState() override;

 private:
  enum class ArrivalOutcome {
    kReachedGoal,
    kStalled,
  };

  // Send the request, then collect status packets carrying `param_len`
  // bytes until `expect` arrive or the deadline passes. Other packets
  // (such as WRITE acknowledgements) are dropped. A positive
  // `reply_idle_ms` keeps reading after `expect` to catch trailing replies
  // split across transport reads, within the original deadline.
  std::vector<sts::StatusPacket> transact(
      const std::vector<uint8_t>& request, size_t expect, size_t param_len,
      int timeout_ms, int reply_idle_ms = 0);
  // Writes all goals (enabling torque on the first call), then waits
  // for the `commanded` servo IDs to arrive. `stall_from_deg` is for a
  // closing gripper alone: its position at the start of the call. If
  // set, a steady position after moving away from it also ends the wait.
  ArrivalOutcome sendGoals(const std::vector<int>& commanded,
                           const double* stall_from_deg = nullptr);
  ArrivalOutcome waitForArrival(const std::vector<int>& ids,
                                const double* stall_from_deg);
  int goalSteps(int id) const { return goals_[id - 1]; }
  void setGoal(int id, double angle_deg) {
    goals_[id - 1] = angleToSteps(angle_deg, calibration_[id - 1]);
  }

  ByteTransport& transport_;
  double tolerance_deg_;
  int move_timeout_ms_;
  int poll_ms_;
  std::function<bool()> interrupted_;
  std::array<JointCalibration, 6> calibration_{};
  struct GripperEndpoints {
    int closed_steps;
    int open_steps;
  };
  std::optional<GripperEndpoints> gripper_endpoints_;
  std::array<int, 6> goals_{2048, 2048, 2048, 2048, 2048, 2048};
  std::optional<GripperCloseOutcome> last_gripper_close_outcome_;
  bool connected_ = false;
  bool torque_on_ = false;
};

}  // namespace arm
