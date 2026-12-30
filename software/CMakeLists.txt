cmake_minimum_required(VERSION 3.16)
project(color_sort_arm CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

# Dependency-free core library.
add_library(arm_core core/ik.cpp core/calibration.cpp core/aim.cpp)
target_include_directories(arm_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(arm_core PRIVATE -Wall -Wextra)

# Vision library: the only part that needs OpenCV. Built only if found.
find_package(OpenCV QUIET)
if(OpenCV_FOUND)
  add_library(arm_vision vision/color_detector.cpp)
  target_include_directories(arm_vision PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
  target_link_libraries(arm_vision PUBLIC ${OpenCV_LIBS})
  target_compile_options(arm_vision PRIVATE -Wall -Wextra)
  message(STATUS "OpenCV found: building vision module")
else()
  message(STATUS "OpenCV not found: vision module, --image and --camera-url disabled")
endif()

# STS3215 packet protocol (dependency-free).
add_library(arm_proto proto/sts3215.cpp)
target_include_directories(arm_proto PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(arm_proto PRIVATE -Wall -Wextra)

# Driver boundary (stub implementation).
add_library(arm_app app/arm_driver.cpp app/sts3215_driver.cpp
            app/sort_sequence.cpp app/driver_calibration.cpp
            app/http_response.cpp app/camera_url.cpp vision/hsv_ranges.cpp)
if(UNIX)
  target_sources(arm_app PRIVATE app/serial_transport.cpp)
endif()
target_include_directories(arm_app PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(arm_app PUBLIC arm_core arm_proto)
target_compile_options(arm_app PRIVATE -Wall -Wextra)

# Main application.
add_executable(color_sort app/main.cpp)
target_link_libraries(color_sort PRIVATE arm_core arm_app)
target_compile_options(color_sort PRIVATE -Wall -Wextra)
if(OpenCV_FOUND)
  target_link_libraries(color_sort PRIVATE arm_vision)
  target_compile_definitions(color_sort PRIVATE COLOR_SORT_WITH_OPENCV)
endif()

# Driver for the geometric aiming harness.
add_executable(aim_demo ../tools/aim_harness/aim_demo.cpp)
target_link_libraries(aim_demo PRIVATE arm_core)
target_compile_options(aim_demo PRIVATE -Wall -Wextra)

# Unit tests (no external dependencies).
enable_testing()
add_subdirectory(../firmware/bridge firmware/bridge)
add_subdirectory(../firmware/pan_tilt firmware/pan_tilt)

add_executable(arm_tests tests/test_core.cpp)
target_link_libraries(arm_tests PRIVATE arm_core)
target_compile_options(arm_tests PRIVATE -Wall -Wextra)
add_test(NAME arm_tests COMMAND arm_tests)

add_executable(proto_tests tests/test_proto.cpp)
target_link_libraries(proto_tests PRIVATE arm_proto)
target_compile_options(proto_tests PRIVATE -Wall -Wextra)
add_test(NAME proto_tests COMMAND proto_tests)

add_executable(driver_tests tests/test_driver.cpp)
target_link_libraries(driver_tests PRIVATE arm_app arm_proto)
target_compile_options(driver_tests PRIVATE -Wall -Wextra)
add_test(NAME driver_tests COMMAND driver_tests)

add_executable(sequence_tests tests/test_sequence.cpp)
target_link_libraries(sequence_tests PRIVATE arm_app)
target_compile_options(sequence_tests PRIVATE -Wall -Wextra)
add_test(NAME sequence_tests COMMAND sequence_tests)

add_executable(driver_calibration_tests tests/test_driver_calibration.cpp)
target_link_libraries(driver_calibration_tests PRIVATE arm_app)
target_compile_options(driver_calibration_tests PRIVATE -Wall -Wextra)
add_test(NAME driver_calibration_tests COMMAND driver_calibration_tests)

if(UNIX)
  add_executable(serial_transport_tests tests/test_serial_transport.cpp)
  target_link_libraries(serial_transport_tests PRIVATE arm_app)
  target_compile_options(serial_transport_tests PRIVATE -Wall -Wextra)
  add_test(NAME serial_transport_tests COMMAND serial_transport_tests)
endif()

add_executable(http_response_tests tests/test_http_response.cpp)
target_link_libraries(http_response_tests PRIVATE arm_app)
target_compile_options(http_response_tests PRIVATE -Wall -Wextra)
add_test(NAME http_response_tests COMMAND http_response_tests)

add_executable(camera_url_tests tests/test_camera_url.cpp)
target_link_libraries(camera_url_tests PRIVATE arm_app)
target_compile_options(camera_url_tests PRIVATE -Wall -Wextra)
add_test(NAME camera_url_tests COMMAND camera_url_tests)

add_executable(hsv_ranges_tests tests/test_hsv_ranges.cpp)
target_link_libraries(hsv_ranges_tests PRIVATE arm_app)
target_compile_options(hsv_ranges_tests PRIVATE -Wall -Wextra)
add_test(NAME hsv_ranges_tests COMMAND hsv_ranges_tests)

add_test(NAME cli_tests
         COMMAND ${CMAKE_COMMAND} -DCOLOR_SORT=$<TARGET_FILE:color_sort>
                 -DWITH_OPENCV=${OpenCV_FOUND}
                 -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_cli.cmake)

option(ENABLE_BUS_HARNESSES "Register host-only STS3215 bus harnesses with CTest" OFF)
option(ENABLE_VISION_HARNESS
       "Register the synthetic vision-to-pick harness with CTest (needs OpenCV, NumPy, Pillow)" OFF)
if(ENABLE_VISION_HARNESS)
  if(NOT OpenCV_FOUND)
    message(FATAL_ERROR "ENABLE_VISION_HARNESS requires OpenCV development libraries "
                        "(color_sort must be built with --image support)")
  endif()
endif()
if(ENABLE_BUS_HARNESSES)
  if(NOT UNIX OR CMAKE_CROSSCOMPILING)
    message(FATAL_ERROR "ENABLE_BUS_HARNESSES requires a native Unix build with PTYs")
  endif()
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
elseif(ENABLE_VISION_HARNESS)
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
else()
  find_package(Python3 3.8 QUIET COMPONENTS Interpreter)
endif()
if(Python3_FOUND)
  add_test(NAME session_record_tests
           COMMAND Python3::Interpreter -m unittest discover -s tools/session_records
           WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/..")
  set_tests_properties(session_record_tests PROPERTIES
                       ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1;HSV_RANGES_TESTS=$<TARGET_FILE:hsv_ranges_tests>;DRIVER_CALIBRATION_TESTS=$<TARGET_FILE:driver_calibration_tests>")
  add_test(NAME aim_harness_tests
           COMMAND Python3::Interpreter
                   "${CMAKE_CURRENT_SOURCE_DIR}/../tools/aim_harness/grade.py"
                   $<TARGET_FILE:aim_demo>)
  add_test(NAME rehearsal_runner_tests
           COMMAND Python3::Interpreter -B -m unittest discover -s tools -p test_rehearsal.py
           WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/..")
  add_test(NAME rehearsal_trend_tests
           COMMAND Python3::Interpreter -B -m unittest discover -s tools -p test_rehearsal_trend.py
           WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/..")
endif()

if(ENABLE_VISION_HARNESS)
  foreach(module numpy PIL)
    execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import ${module}"
                    RESULT_VARIABLE module_status OUTPUT_QUIET ERROR_QUIET)
    if(NOT module_status EQUAL 0)
      message(FATAL_ERROR "ENABLE_VISION_HARNESS requires Python module '${module}' "
                          "for ${Python3_EXECUTABLE} (NumPy and Pillow; not installed automatically)")
    endif()
  endforeach()
  add_test(NAME vision_harness
           COMMAND ${CMAKE_COMMAND}
                   -DPYTHON=${Python3_EXECUTABLE}
                   -DCOLOR_SORT=$<TARGET_FILE:color_sort>
                   -DTOOLS_DIR=${CMAKE_CURRENT_SOURCE_DIR}/../tools/vision_harness
                   -DSCENES_DIR=${CMAKE_CURRENT_BINARY_DIR}/vision_harness_scenes
                   -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/run_vision_harness.cmake)
  set_tests_properties(vision_harness PROPERTIES
                       LABELS vision_harness RESOURCE_LOCK vision_harness TIMEOUT 900)
  add_test(NAME vision_harness_unit_tests
           COMMAND Python3::Interpreter -B -m unittest discover -s tools/vision_harness
           WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/..")
  set_tests_properties(vision_harness_unit_tests PROPERTIES LABELS vision_harness)
endif()

if(ENABLE_BUS_HARNESSES)
  set(bus_harness_dir "${CMAKE_CURRENT_SOURCE_DIR}/../tools/bus_emulator")
  add_test(NAME bus_pty_check_arguments
           COMMAND Python3::Interpreter -I -B "${bus_harness_dir}/test_pty_check.py")
  add_test(NAME bus_fault_injection_unit
           COMMAND Python3::Interpreter -I -B "${bus_harness_dir}/test_fault_injection.py")
  set_tests_properties(bus_pty_check_arguments bus_fault_injection_unit
                       PROPERTIES LABELS bus_harness)
  add_test(NAME bus_pty_check
           COMMAND Python3::Interpreter "${bus_harness_dir}/pty_check.py"
                   --bin $<TARGET_FILE:color_sort>)
  add_test(NAME bus_interrupt_check
           COMMAND Python3::Interpreter "${bus_harness_dir}/interrupt_check.py"
                   --bin $<TARGET_FILE:color_sort>)
  add_test(NAME bus_fault_check
           COMMAND Python3::Interpreter "${bus_harness_dir}/fault_check.py"
                   --bin $<TARGET_FILE:color_sort>)
  add_test(NAME bus_synthetic_rehearsal
           COMMAND Python3::Interpreter "${bus_harness_dir}/rehearsal.py"
                   --bin $<TARGET_FILE:color_sort> --synthetic)
  set_tests_properties(bus_pty_check bus_interrupt_check bus_fault_check
                       bus_synthetic_rehearsal
                       PROPERTIES LABELS bus_harness RESOURCE_LOCK bus_harness
                                  ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
  # The outer limits leave room for startup and cleanup after the relay limit.
  set_tests_properties(bus_pty_check bus_interrupt_check bus_fault_check
                       PROPERTIES TIMEOUT 75)
  # Rehearsal can spend another 60 seconds waiting for emulator shutdown.
  set_tests_properties(bus_synthetic_rehearsal PROPERTIES TIMEOUT 135)
  # Each entry script must start without its own directory on sys.path
  # (python -I or PYTHONSAFEPATH). --help exits before any PTY is opened.
  foreach(script pty_check interrupt_check fault_check rehearsal)
    add_test(NAME bus_${script}_isolated_start
             COMMAND Python3::Interpreter -I -B "${bus_harness_dir}/${script}.py" --help)
    set_tests_properties(bus_${script}_isolated_start PROPERTIES LABELS bus_harness)
  endforeach()
endif()

if(OpenCV_FOUND)
  add_executable(vision_tests tests/test_color_detector.cpp)
  target_link_libraries(vision_tests PRIVATE arm_vision)
  target_compile_options(vision_tests PRIVATE -Wall -Wextra)
  add_test(NAME vision_tests COMMAND vision_tests)
endif()
