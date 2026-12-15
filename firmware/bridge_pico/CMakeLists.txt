cmake_minimum_required(VERSION 3.13)

# Build with the Pico SDK: set PICO_SDK_PATH to the SDK checkout, e.g.
#   PICO_SDK_PATH=~/pico/pico-sdk cmake -S . -B build && cmake --build build
if(NOT DEFINED ENV{PICO_SDK_PATH})
  message(FATAL_ERROR "Set PICO_SDK_PATH to the Pico SDK checkout")
endif()
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(bridge_pico C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()

add_executable(bridge_pico main.cpp)
target_include_directories(bridge_pico PRIVATE
  ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/../..)
target_link_libraries(bridge_pico pico_stdlib hardware_uart)
# The host link is USB CDC. The SDK default routes stdio to UART0 (GP0/GP1),
# which is the servo-bus UART: getchar/putchar_raw would then read and write
# the bus instead of the host. Keep stdio off UART0 (guarded by
# firmware/bridge/test_bridge_pico_config.cmake).
pico_enable_stdio_usb(bridge_pico 1)
pico_enable_stdio_uart(bridge_pico 0)
pico_add_extra_outputs(bridge_pico)
