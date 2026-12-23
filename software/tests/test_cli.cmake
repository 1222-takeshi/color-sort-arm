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
               --cycles --hsv-ranges)
  set(value /nonexistent/input)
  if(option STREQUAL "--camera-url")
    set(value http://camera.invalid/capture)
  elseif(option STREQUAL "--cycles")
    set(value 1)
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
expect(0 "sorting complete: 4 object" --synthetic)
expect(0 "sorting complete: 4 object" --synthetic --cycles 1)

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
  expect(0 "detected: red" --image "${image}" --calibration "${plane}")
  expect(0 "detected: green" --image "${image}" --calibration "${plane}"
         --hsv-ranges "${ranges}")
  set(empty_image "${CMAKE_CURRENT_BINARY_DIR}/cli-empty.ppm")
  string(REPEAT "0 0 0 " 24 empty_pixels)
  string(REPEAT "${empty_pixels}\n" 24 empty_rows)
  file(WRITE "${empty_image}" "P3\n24 24\n255\n${empty_rows}")
  expect(0 "0 object\\(s\\) detected.*cycle 1: no sortable objects; stopping.*sorting complete: 0 object\\(s\\) \\(stopped after cycle 1: no sortable objects\\)"
         --image "${empty_image}" --calibration "${plane}")
  file(REMOVE "${image}" "${empty_image}" "${plane}" "${ranges}")
endif()
