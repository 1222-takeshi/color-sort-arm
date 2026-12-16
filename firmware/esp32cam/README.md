# ESP32-CAM firmware (frame server)

Arduino sketch that serves the pan-tilt camera over Wi-Fi: single JPEG
frames for the host's color detection and an MJPEG stream for a human
view check. VGA (640x480), JPEG quality 12, two frame buffers (PSRAM
when present). Needs only the ESP32 Arduino core (compiled with
`esp32:esp32` 4.0.0).

## Pin map: not yet verified on hardware

The board in hand is a measured variant (36 x 39 mm PCB, see
`../../docs/esp32cam_case.md`). The sketch uses the AI-Thinker pin map
until it is verified on that board; this is the issue #7 acceptance
check. If the serial log shows `Camera init failed`, check the ribbon
cable and power first, then suspect the pin map.

## Wi-Fi credentials

```sh
cp wifi_config.example.h wifi_config.h
# edit wifi_config.h
```

`wifi_config.h` is git-ignored. The ESP32 only joins 2.4 GHz networks.

## Build and flash

Run from this folder. Find the port with `arduino-cli board list`
(for example `/dev/ttyUSB0`).

```sh
arduino-cli compile --fqbn esp32:esp32:esp32cam .
arduino-cli upload --fqbn esp32:esp32:esp32cam -p /dev/ttyUSB0 .
arduino-cli monitor -p /dev/ttyUSB0 -c baudrate=115200,dtr=off,rts=off
```

In the Arduino IDE, select the board "AI Thinker ESP32-CAM".

### With the ESP32-CAM-MB programmer

Seat the board on the MB, connect USB and upload. If the upload cannot
connect, hold the IO0 button while pressing and releasing RST (or while
plugging in USB), then upload again. Press RST afterwards to run.

### With an FTDI (USB-serial) adapter

| Adapter | ESP32-CAM |
|---|---|
| 5V | 5V |
| GND | GND |
| TX | U0R (GPIO3) |
| RX | U0T (GPIO1) |

Use 3.3 V logic levels on TX/RX.

1. Connect **GPIO0 to GND** (download mode), then reset or power-cycle.
2. Upload.
3. Remove the GPIO0-GND jumper and reset to run the sketch.

## Run

Open the serial monitor at 115200 and press RST. The assigned address
is printed as `WiFi connected, IP: ...`. If Wi-Fi is unavailable or
drops, the sketch retries every 10 s without rebooting.

## Endpoints

HTTP on port 80.

| Request | Response |
|---|---|
| `GET /capture` | One JPEG frame (`image/jpeg`) |
| `GET /stream` | MJPEG stream (`multipart/x-mixed-replace`), one viewer at a time |
| `GET /status` | `{"framesize":"VGA","rssi":<int>,"uptime_ms":<int>}` |

`/capture` and `/stream` answer `503` if the camera did not initialize
or a frame cannot be taken; `/stream` also answers `503` while another
viewer is connected.

If camera initialization fails, setup still starts Wi-Fi and attempts
to start the HTTP server. When the server is reachable, `/status`
answers `200` with the usual JSON and a hard-coded `framesize` of
`VGA`. `/capture` and `/stream` answer `503` with the plain-text body
`camera not initialized`. The serial log (115200) shows
`Camera init failed: 0x<err>` once at boot, followed by
`Camera not initialized; check ribbon cable and pin map` about every
10 seconds. Camera initialization runs once at boot. Fix the cause and
reset the board.

```sh
curl -o frame.jpg http://<ip>/capture
curl http://<ip>/status
```

There is no authentication or encryption: use it on a trusted LAN only
and do not forward the port to the internet.

## Host usage

The host program does not fetch from the camera yet. The plan (issue #7
and "To replace when the hardware arrives" in `../../software/README.md`)
is for it to request `/capture` each time it needs a frame, decode the
JPEG and run color detection on it. `/capture` tries to return a frame
started after the request arrived, but it cannot know whether the mount
has settled: wait for motion to finish before requesting.

Close the stream while measuring: it shares the camera and Wi-Fi
bandwidth, so it can slow `/capture` down.
