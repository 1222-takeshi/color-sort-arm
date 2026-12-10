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
               --cycles)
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
