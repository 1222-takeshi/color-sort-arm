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

if(NOT TARGET pico_stdio_usb)
  message(FATAL_ERROR "bridge_pico requires USB stdio. Initialize the Pico SDK TinyUSB submodule or set PICO_TINYUSB_PATH.")
endif()

add_executable(bridge_pico main.cpp)
target_include_directories(bridge_pico PRIVATE
  ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/../..)
target_link_libraries(bridge_pico pico_stdlib hardware_uart)
# The host link is USB CDC. On the default Pico board, SDK stdio uses the
# servo-bus UART (UART0 on GP0/GP1) unless explicitly disabled.
pico_enable_stdio_usb(bridge_pico 1)
pico_enable_stdio_uart(bridge_pico 0)
pico_add_extra_outputs(bridge_pico)
