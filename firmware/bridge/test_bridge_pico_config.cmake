# Configure the real firmware CMake project with a host-only SDK fixture.
function(check_config case usb_available expected_error)
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      -S "${CMAKE_CURRENT_LIST_DIR}/pico_config_fixture"
      -B "${BRIDGE_PICO_TEST_DIR}/${case}"
      -G "${BRIDGE_PICO_TEST_GENERATOR}"
      "-DBRIDGE_PICO_SOURCE_DIR=${BRIDGE_PICO_SOURCE_DIR}"
      "-DBRIDGE_PICO_TEST_USB=${usb_available}"
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE errors)

  if(expected_error)
    if(result STREQUAL "0" OR NOT errors MATCHES "${expected_error}")
      message(FATAL_ERROR "${case} did not fail with '${expected_error}':\n${output}${errors}")
    endif()
  elseif(NOT result STREQUAL "0")
    message(FATAL_ERROR "${case} configure failed:\n${output}${errors}")
  endif()
endfunction()

check_config(usb ON "")
check_config(missing_usb OFF "bridge_pico requires USB stdio")
