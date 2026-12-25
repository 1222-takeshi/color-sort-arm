# CLI exit-code tests: cmake -DCOLOR_SORT=<binary> -P test_cli.cmake
# No network or hardware: the paths, host and device below do not exist.

# Run color_sort with the remaining arguments; check exit code and output.
function(expect code pattern)
  execute_process(COMMAND "${COLOR_SORT}" ${ARGN} TIMEOUT 10
                  RESULT_VARIABLE result OUTPUT_VARIABLE out ERROR_VARIABLE err)
  if(NOT result STREQUAL code OR NOT "${out}${err}" MATCHES "${pattern}")
    message(SEND_ERROR "color_sort ${ARGN}: expected exit ${code} and "
                       "'${pattern}', got exit ${result}:\n${out}${err}")
  endif()
endfunction()

expect(2 "duplicate option: --synthetic" --synthetic --synthetic)
foreach(option --image --camera-url --calibration --arm-calibration --port
               --cycles --settle-ms --hsv-ranges)
  set(value /nonexistent/input)
  if(option STREQUAL "--camera-url")
    set(value http://camera.invalid/capture)
  elseif(option STREQUAL "--cycles")
    set(value 1)
  elseif(option STREQUAL "--settle-ms")
    set(value 0)
  endif()
  expect(2 "duplicate option: ${option}" ${option} ${value} ${option} ${value})
  # A repeated option is reported even when its value is missing.
  expect(2 "duplicate option: ${option}" ${option} ${value} ${option})
  # A missing value is still a usage error.
  expect(2 "usage:" ${option})
endforeach()

# Rejected before the arm calibration file or serial device is opened.
expect(2 "duplicate option: --synthetic"
       --arm-calibration /nonexistent/arm.json --port /nonexistent/tty
       --synthetic --synthetic)

expect(2 "usage:" --unknown)
expect(2 "usage:" --synthetic --unknown)
expect(0 "cycle 1 grasp: red @ mm.*: reached_closed.*sorting complete: 4 object\\(s\\) \\[grasp: 0 stopped_short, 4 reached_closed\\]"
       --synthetic)
expect(0 "sorting complete: 4 object" --synthetic --cycles 1)
expect(0 "sorting complete: 4 object" --synthetic --settle-ms 0)
expect(0 "sorting complete: 4 object" --synthetic --settle-ms 300)
foreach(bad_settle -1 -0 abc 10ms)
  expect(2 "--settle-ms requires a non-negative integer"
         --synthetic --settle-ms "${bad_settle}")
endforeach()
execute_process(COMMAND "${COLOR_SORT}" --synthetic
                        --calibration /nonexistent/plane.txt
                TIMEOUT 10 RESULT_VARIABLE result OUTPUT_VARIABLE out)
if(NOT result STREQUAL "0" OR NOT out MATCHES "sorting complete: 4 object" OR
   out MATCHES "plane calibration profile version:")
  message(SEND_ERROR "Synthetic run with an unused plane file exited ${result}:\n${out}")
endif()

# Unreachable targets in a synthetic run: mixed skips only unreachable objects
# and completes the rest; all-unreachable stops cleanly like an empty scene.
set(mixed_arm "${CMAKE_CURRENT_BINARY_DIR}/cli-mixed-arm.json")
file(WRITE "${mixed_arm}" [=[
{
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 2048, "sign_flip": false},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2048, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 2048, "sign_flip": false},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 2048, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 2048, "open_steps": 2500},
  "arm_params": {
    "link1": 105.0, "link2": 105.0, "link3": 90.0,
    "shoulder_z": 95.0, "shoulder_offset": 0.0
  }
}
]=])
expect(0 "arm calibration profile version: unversioned.*sorting complete: 3 object\\(s\\), 1 unreachable skipped.*warning: unreachable, skipping \\(yellow @"
       --synthetic --arm-calibration "${mixed_arm}")

set(versioned_arm "${CMAKE_CURRENT_BINARY_DIR}/cli-versioned-arm.json")
file(WRITE "${versioned_arm}" [=[
{
  "profile_version": 1,
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 2048, "sign_flip": false},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2048, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 2048, "sign_flip": false},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 2048, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 2048, "open_steps": 2500},
  "arm_params": {
    "link1": 115.0, "link2": 115.0, "link3": 90.0,
    "shoulder_z": 95.0, "shoulder_offset": 0.0
  }
}
]=])
expect(0 "arm calibration profile version: 1.*sorting complete: 4 object"
       --synthetic --arm-calibration "${versioned_arm}")

set(bad_version_arm "${CMAKE_CURRENT_BINARY_DIR}/cli-bad-version-arm.json")
file(WRITE "${bad_version_arm}" [=[
{
  "profile_version": 2,
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 2048, "sign_flip": false},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2048, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 2048, "sign_flip": false},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 2048, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 2048, "open_steps": 2500},
  "arm_params": {
    "link1": 115.0, "link2": 115.0, "link3": 90.0,
    "shoulder_z": 95.0, "shoulder_offset": 0.0
  }
}
]=])
expect(1 "--arm-calibration.*unsupported profile_version"
       --synthetic --arm-calibration "${bad_version_arm}")

set(short_arm "${CMAKE_CURRENT_BINARY_DIR}/cli-short-arm.json")
file(WRITE "${short_arm}" [=[
{
  "joints": [
    {"id": 1, "joint": "base", "reference_steps": 2048, "sign_flip": false},
    {"id": 2, "joint": "shoulder", "reference_steps": 2048, "sign_flip": false},
    {"id": 3, "joint": "elbow", "reference_steps": 2048, "sign_flip": false},
    {"id": 4, "joint": "wrist_pitch", "reference_steps": 2048, "sign_flip": false},
    {"id": 5, "joint": "wrist_roll", "reference_steps": 2048, "sign_flip": false}
  ],
  "gripper": {"closed_steps": 2048, "open_steps": 2500},
  "arm_params": {
    "link1": 50.0, "link2": 50.0, "link3": 90.0,
    "shoulder_z": 95.0, "shoulder_offset": 0.0
  }
}
]=])
expect(0 "cycle 1: no sortable objects; stopping.*sorting complete: 0 object\\(s\\), 4 unreachable skipped \\(stopped after cycle 1: no sortable objects\\).*warning: unreachable, skipping \\(red @"
       --synthetic --arm-calibration "${short_arm}")
file(REMOVE "${mixed_arm}" "${versioned_arm}" "${bad_version_arm}" "${short_arm}")

expect(2 "--hsv-ranges requires --image or --camera-url"
       --synthetic --hsv-ranges /nonexistent/hsv.json --port /nonexistent/tty)

set(invalid_hsv "${CMAKE_CURRENT_BINARY_DIR}/cli-invalid-hsv.json")
file(WRITE "${invalid_hsv}" "{}")
expect(1 "--hsv-ranges.*missing key"
       --camera-url http://camera.invalid/capture --calibration /nonexistent/plane
       --hsv-ranges "${invalid_hsv}" --port /nonexistent/tty)
expect(1 "--hsv-ranges.*Cannot open"
       --image /nonexistent/image --calibration /nonexistent/plane
       --hsv-ranges /nonexistent/hsv.json --port /nonexistent/tty)
file(REMOVE "${invalid_hsv}")

# A bad camera URL is a usage error, reported before any file or serial
# device is opened (none of these exist) and before any network access.
foreach(url https://camera.invalid/capture camera.invalid/capture http://
            http://user@camera.invalid/ http://[::1]/capture
            http://camera.invalid:0/ http://camera.invalid:65536/
            "http://camera.invalid/a b"
            "http://camera.invalid/\r\nX-Injected:1"
            http://camera.invalid/%zz)
  expect(2 "^error: --camera-url: invalid camera URL"
         --camera-url "${url}" --calibration /nonexistent/plane
         --arm-calibration /nonexistent/arm.json
         --hsv-ranges /nonexistent/hsv.json --port /nonexistent/tty)
endforeach()

if(WITH_OPENCV)
  set(image "${CMAKE_CURRENT_BINARY_DIR}/cli-hsv.ppm")
  set(plane "${CMAKE_CURRENT_BINARY_DIR}/cli-hsv-plane.txt")
  set(ranges "${CMAKE_CURRENT_BINARY_DIR}/cli-hsv-ranges.json")
  string(REPEAT "255 0 0 " 24 pixels)
  string(REPEAT "${pixels}\n" 24 rows)
  file(WRITE "${image}" "P3\n24 24\n255\n${rows}")
  file(WRITE "${plane}" [=[
homography 1 0 140 0 1 -12 0 0 1
pixel_points 4 0 0 23 0 23 23 0 23
world_points 4 140 -12 163 -12 163 11 140 11
]=])
  file(WRITE "${ranges}" [=[
{
  "red": [{"lower":[40,70,60],"upper":[85,255,255]}],
  "green": [{"lower":[0,255,255],"upper":[0,255,255]}],
  "blue": [{"lower":[95,90,60],"upper":[130,255,255]}],
  "yellow": [{"lower":[20,90,80],"upper":[35,255,255]}]
}
]=])
  expect(0 "plane calibration profile version: unversioned.*detected: red"
         --image "${image}" --calibration "${plane}")
  expect(0 "plane calibration profile version: unversioned.*hsv ranges profile version: unversioned.*detected: green"
         --image "${image}" --calibration "${plane}" --hsv-ranges "${ranges}")
  set(versioned_plane "${CMAKE_CURRENT_BINARY_DIR}/cli-hsv-plane-v1.txt")
  set(versioned_ranges "${CMAKE_CURRENT_BINARY_DIR}/cli-hsv-ranges-v1.json")
  file(WRITE "${versioned_plane}" [=[
# color-sort-arm plane calibration
profile_version 1
homography 1 0 140 0 1 -12 0 0 1
pixel_points 4 0 0 23 0 23 23 0 23
world_points 4 140 -12 163 -12 163 11 140 11
]=])
  file(WRITE "${versioned_ranges}" [=[
{
  "profile_version": 1,
  "red": [{"lower":[40,70,60],"upper":[85,255,255]}],
  "green": [{"lower":[0,255,255],"upper":[0,255,255]}],
  "blue": [{"lower":[95,90,60],"upper":[130,255,255]}],
  "yellow": [{"lower":[20,90,80],"upper":[35,255,255]}]
}
]=])
  expect(0 "plane calibration profile version: 1.*hsv ranges profile version: 1.*detected: green"
         --image "${image}" --calibration "${versioned_plane}"
         --hsv-ranges "${versioned_ranges}")
  set(empty_image "${CMAKE_CURRENT_BINARY_DIR}/cli-empty.ppm")
  string(REPEAT "0 0 0 " 24 empty_pixels)
  string(REPEAT "${empty_pixels}\n" 24 empty_rows)
  file(WRITE "${empty_image}" "P3\n24 24\n255\n${empty_rows}")
  expect(0 "0 object\\(s\\) detected.*cycle 1: no sortable objects; stopping.*sorting complete: 0 object\\(s\\) \\(stopped after cycle 1: no sortable objects\\)"
         --image "${empty_image}" --calibration "${plane}")
  file(REMOVE "${image}" "${empty_image}" "${plane}" "${ranges}"
       "${versioned_plane}" "${versioned_ranges}")
endif()
