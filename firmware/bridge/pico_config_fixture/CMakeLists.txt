cmake_minimum_required(VERSION 3.16)
project(bridge_pico_config_test LANGUAGES NONE)

# Model the SDK's per-target stdio flags and optional USB stdio library.
set(sdk_path "${CMAKE_CURRENT_BINARY_DIR}/sdk")
file(WRITE "${sdk_path}/external/pico_sdk_import.cmake" [=[
function(pico_sdk_init)
  add_library(pico_stdlib INTERFACE)
  add_library(hardware_uart INTERFACE)
  if(BRIDGE_PICO_TEST_USB)
    add_library(pico_stdio_usb INTERFACE)
  endif()
endfunction()

function(pico_enable_stdio_usb target enabled)
  set_target_properties("${target}" PROPERTIES PICO_TARGET_STDIO_USB "${enabled}")
endfunction()

function(pico_enable_stdio_uart target enabled)
  set_target_properties("${target}" PROPERTIES PICO_TARGET_STDIO_UART "${enabled}")
endfunction()

function(pico_add_extra_outputs target)
endfunction()
]=])
set(ENV{PICO_SDK_PATH} "${sdk_path}")
add_subdirectory("${BRIDGE_PICO_SOURCE_DIR}" bridge_pico)

get_property(stdio_usb TARGET bridge_pico PROPERTY PICO_TARGET_STDIO_USB)
get_property(stdio_uart TARGET bridge_pico PROPERTY PICO_TARGET_STDIO_UART)
if(NOT stdio_usb)
  message(FATAL_ERROR "bridge_pico must enable USB stdio")
endif()
if(stdio_uart OR "${stdio_uart}" STREQUAL "")
  message(FATAL_ERROR "bridge_pico must disable UART stdio")
endif()
