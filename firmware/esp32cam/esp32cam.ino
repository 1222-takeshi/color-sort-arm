// ESP32-CAM frame server for color-sort-arm.
//
// GET /capture  one JPEG frame (host color detection)
// GET /stream   MJPEG stream (human view check)
// GET /status   JSON: framesize, rssi, uptime_ms
//
// Setup, flashing and caveats: README.md in this folder.

#include <Arduino.h>
#include <WiFi.h>
#include <atomic>

#include "esp_camera.h"
#include "esp_http_server.h"
#include "esp_timer.h"
#include "wifi_config.h"  // copy from wifi_config.example.h

// ---------------- Camera pin map ----------------
// UNVERIFIED ON HARDWARE. The board in hand is a measured variant
// (36 x 39 mm PCB, not the 27 x 40.5 mm AI-Thinker nominal). The pin
// map below is the AI-Thinker one until verified on hardware - this is
// the #7 acceptance check.
#define CAMERA_MODEL_AI_THINKER

#define PWDN_GPIO_NUM 32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM 0
#define SIOD_GPIO_NUM 26
#define SIOC_GPIO_NUM 27
#define Y9_GPIO_NUM 35
#define Y8_GPIO_NUM 34
#define Y7_GPIO_NUM 39
#define Y6_GPIO_NUM 36
#define Y5_GPIO_NUM 21
#define Y4_GPIO_NUM 19
#define Y3_GPIO_NUM 18
#define Y2_GPIO_NUM 5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM 23
#define PCLK_GPIO_NUM 22

// ---------------- Settings ----------------
static const uint32_t WIFI_RETRY_MS = 10000;
static const int CAPTURE_MAX_STALE_FRAMES = 3;

#define STREAM_BOUNDARY "frame"
static const char *STREAM_CONTENT_TYPE =
    "multipart/x-mixed-replace;boundary=" STREAM_BOUNDARY;

static httpd_handle_t server = nullptr;
static bool cameraReady = false;
static std::atomic<bool> streamBusy{false};

// ---------------- Camera ----------------
static bool initCamera() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;  // 640x480
  config.jpeg_quality = 12;
  config.fb_count = 2;
  // Keep overwriting old frames so readers get a recent one.
  config.grab_mode = CAMERA_GRAB_LATEST;

  if (psramFound()) {
    config.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    Serial.println("WARNING: no PSRAM, frame buffers go to internal RAM");
    config.fb_location = CAMERA_FB_IN_DRAM;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", err);
    return false;
  }
  return true;
}

// ---------------- HTTP handlers ----------------
static esp_err_t sendUnavailable(httpd_req_t *req, const char *reason) {
  httpd_resp_set_status(req, "503 Service Unavailable");
  httpd_resp_set_type(req, "text/plain");
  return httpd_resp_sendstr(req, reason);
}

static esp_err_t captureHandler(httpd_req_t *req) {
  if (!cameraReady) return sendUnavailable(req, "camera not initialized");

  // The camera may be on a mount that has just moved, so skip buffered
  // frames that started before this request. Bounded: after a few tries
  // the newest frame is sent anyway.
  const int64_t requestUs = esp_timer_get_time();
  camera_fb_t *fb = esp_camera_fb_get();
  for (int i = 0; fb && i < CAPTURE_MAX_STALE_FRAMES; ++i) {
    const int64_t frameUs =
        (int64_t)fb->timestamp.tv_sec * 1000000 + fb->timestamp.tv_usec;
    if (frameUs >= requestUs) break;
    esp_camera_fb_return(fb);
    fb = esp_camera_fb_get();
  }
  if (!fb) return sendUnavailable(req, "frame capture failed");

  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  esp_err_t res = httpd_resp_send(req, (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
  return res;
}

// Runs in its own task so a viewer does not block /capture and /status.
static void streamTask(void *arg) {
  httpd_req_t *req = static_cast<httpd_req_t *>(arg);
  const int sockfd = httpd_req_to_sockfd(req);
  httpd_resp_set_type(req, STREAM_CONTENT_TYPE);
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");

  esp_err_t res = ESP_OK;
  while (res == ESP_OK) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
      Serial.println("Stream: frame capture failed");
      break;
    }
    char header[96];
    const int n = snprintf(header, sizeof(header),
                           "\r\n--" STREAM_BOUNDARY
                           "\r\nContent-Type: image/jpeg\r\n"
                           "Content-Length: %u\r\n\r\n",
                           (unsigned)fb->len);
    res = httpd_resp_send_chunk(req, header, n);
    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
    }
    esp_camera_fb_return(fb);
    delay(1);  // let other tasks run
  }

  // The viewer left or an error occurred: drop the connection.
  httpd_req_async_handler_complete(req);
  httpd_sess_trigger_close(server, sockfd);
  streamBusy = false;
  vTaskDelete(nullptr);
}

static esp_err_t streamHandler(httpd_req_t *req) {
  if (!cameraReady) return sendUnavailable(req, "camera not initialized");
  // One viewer at a time: there are only two frame buffers.
  if (streamBusy.exchange(true)) {
    return sendUnavailable(req, "stream already in use");
  }

  httpd_req_t *asyncReq = nullptr;
  if (httpd_req_async_handler_begin(req, &asyncReq) != ESP_OK) {
    streamBusy = false;
    return sendUnavailable(req, "cannot start stream");
  }
  if (xTaskCreate(streamTask, "mjpeg", 4096, asyncReq, tskIDLE_PRIORITY + 4,
                  nullptr) != pdPASS) {
    sendUnavailable(asyncReq, "cannot start stream");
    httpd_req_async_handler_complete(asyncReq);
    streamBusy = false;
  }
  return ESP_OK;
}

static esp_err_t statusHandler(httpd_req_t *req) {
  char json[96];
  // rssi is 0 while not associated; uptime_ms is 64-bit, so no wrap.
  snprintf(json, sizeof(json),
           "{\"framesize\":\"VGA\",\"rssi\":%d,\"uptime_ms\":%lld}",
           (int)WiFi.RSSI(), (long long)(esp_timer_get_time() / 1000));
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_sendstr(req, json);
}

static void startServer() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.lru_purge_enable = true;  // stale clients cannot use up sockets

  if (httpd_start(&server, &config) != ESP_OK) {
    Serial.println("HTTP server start failed");
    return;
  }

  const httpd_uri_t routes[] = {
      {.uri = "/capture", .method = HTTP_GET, .handler = captureHandler},
      {.uri = "/stream", .method = HTTP_GET, .handler = streamHandler},
      {.uri = "/status", .method = HTTP_GET, .handler = statusHandler},
  };
  for (const httpd_uri_t &route : routes) {
    httpd_register_uri_handler(server, &route);
  }
}

// ---------------- Wi-Fi ----------------
// Called from loop(): reports changes and retries while disconnected.
// Never blocks for long and never reboots.
static void maintainWifi() {
  static bool wasConnected = false;
  static uint32_t lastAttemptMs = 0;  // setup() makes the first attempt

  const bool connected = WiFi.status() == WL_CONNECTED;
  if (connected != wasConnected) {
    wasConnected = connected;
    if (connected) {
      Serial.print("WiFi connected, IP: ");
      Serial.println(WiFi.localIP());
    } else {
      Serial.println("WiFi disconnected");
      lastAttemptMs = millis();
    }
  }

  if (!connected && millis() - lastAttemptMs >= WIFI_RETRY_MS) {
    lastAttemptMs = millis();
    Serial.println("WiFi retrying...");
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println();

  cameraReady = initCamera();

  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);  // maintainWifi() owns retries
  WiFi.setSleep(false);          // lower request latency
  Serial.println("WiFi connecting...");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  // Listens on all interfaces, so it can start before the link is up.
  startServer();
}

void loop() {
  maintainWifi();

  // Repeat the failure so it is visible if the monitor was opened late.
  static uint32_t lastWarnMs = 0;
  if (!cameraReady && millis() - lastWarnMs >= 10000) {
    lastWarnMs = millis();
    Serial.println("Camera not initialized; check ribbon cable and pin map");
  }
  delay(100);
}
