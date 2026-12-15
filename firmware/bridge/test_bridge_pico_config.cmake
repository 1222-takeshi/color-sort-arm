# cmake -DBRIDGE_PICO_CMAKE=<path> -P test_bridge_pico_config.cmake
# bridge_pico's main.cpp uses getchar/putchar_raw for the USB host link and
# uart0 for the servo bus. With the SDK default (stdio on UART0) both would
# hit the bus, so USB stdio must be on and UART stdio off.
file(READ "${BRIDGE_PICO_CMAKE}" content)
if(NOT content MATCHES "\n *pico_enable_stdio_usb\\(bridge_pico 1\\)")
  message(SEND_ERROR "bridge_pico must call pico_enable_stdio_usb(bridge_pico 1)")
endif()
if(NOT content MATCHES "\n *pico_enable_stdio_uart\\(bridge_pico 0\\)")
  message(SEND_ERROR "bridge_pico must call pico_enable_stdio_uart(bridge_pico 0)")
endif()
