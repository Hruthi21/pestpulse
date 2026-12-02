/*
 * PestPulse – ESP32-CAM trap node  ->  PestPulse Cloud  (Team Prime Minds, CHIP TO CROP PS1)
 *
 * Every cycle the node:
 *   1. lights the WS2812 LED ring white and photographs the trap card
 *   2. reads temperature + humidity (DHT11 or DHT22 - set DHT_TYPE)
 *   3. uploads photo + readings over HTTPS to the cloud  (POST /api/v1/ingest, header X-Device-Key)
 *   4. shows the AI count + risk from the cloud's reply on the OLED
 *   5. takes the next photo after the interval the cloud sends back (change it from the app)
 * If Wi-Fi or the cloud is down it retries 3 times, then waits a short time and tries again.
 *
 * Arduino IDE:  Board "AI Thinker ESP32-CAM" (esp32 by Espressif, core 3.x), PSRAM enabled.
 * Libraries:    DHT sensor library + Adafruit Unified Sensor, Adafruit SSD1306 + Adafruit GFX, ArduinoJson v7, Adafruit NeoPixel
 * Wiring:       DHT11 VCC -> 3V3, DATA -> IO13, GND -> GND  (bare 4-leg sensor: +10k DATA->3V3)
 *               Power: 3.7 V Li-ion -> TP4056 -> switch -> MT3608 set to 5.0 V -> ESP32-CAM 5V/GND,
 *               WS2812 ring: DIN -> 330R -> IO12 (+10k IO12->GND), 5V -> boost 5V, GND -> GND.
 *               680 uF across 5V/GND. Solar 6 V -> TP4056 IN. Optional: OLED SDA IO15 / SCL IO14.
 *               Upload with CP2102: TX->U0R, RX->U0T, 5V, GND, IO0->GND jumper while uploading.
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Wire.h>
#include "esp_camera.h"
#include "img_converters.h"                       // software JPEG for GC2145 cameras
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
#include <DHT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>
#include <Adafruit_NeoPixel.h>

// ============================ EDIT THESE ============================
const char* WIFI_SSID     = "YOUR_WIFI_NAME";        // farm Wi-Fi or a phone hotspot
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* CLOUD_URL     = "https://your-app.onrender.com";   // your cloud address, no slash at the end
const char* DEVICE_KEY    = "change-me-device-key";            // = PP_DEVICE_KEY on the cloud
const char* NODE_ID       = "trap1";                 // unique per node: trap1, trap2, trap3 ...
const char* TRAP_TYPE     = "sticky_yellow";         // sticky_yellow | pheromone | tuta_delta | lirio_sticky
const bool  USE_DEEP_SLEEP = false;                   // sleep between photos (saves battery). false = stay awake (faster demo)
const bool  HAS_OLED = false;                        // true if a 0.96" OLED is wired (SDA IO15, SCL IO14)
const bool  HAS_DHT  = true;
#define DHT_TYPE DHT11                               // DHT11 (blue) or DHT22 (white) - match your sensor
const bool  HAS_RING = true;                         // WS2812 RGB LED ring on IO12 (lights the card for the photo)
#define RING_LEDS 8                                  // number of LEDs on your ring (8, 12 or 16)
#define RING_BRIGHT 90                               // 0-255; 90 = enough light, ~150 mA for 8 LEDs
// ====================================================================
#define FW_VERSION "1.2.0"
const uint32_t FIRST_INTERVAL_S = 60;                // photo every 30 min (1800 s); the app can change it per trap
const uint32_t RETRY_INTERVAL_S = 120;               // after a failed upload

// AI-Thinker ESP32-CAM camera pins (do not change)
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
// our pins
#define DHT_PIN 13
#define OLED_SDA 15
#define OLED_SCL 14
#define LED_RING_PIN 12
#define FLASH_LED_PIN 4

DHT dht(DHT_PIN, DHT_TYPE);
Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool oledOk = false;

RTC_DATA_ATTR uint32_t seq = 0;                      // survive deep sleep
RTC_DATA_ATTR uint32_t intervalS = FIRST_INTERVAL_S;
RTC_DATA_ATTR uint32_t fails = 0;

void oled(const String& a, const String& b = "", const String& c = "", const String& d = "") {
  if (!oledOk) return;
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1); display.setCursor(0, 0);  display.println(a);
  display.setTextSize(2); display.setCursor(0, 14); display.println(b);
  display.setCursor(0, 32); display.println(c);
  display.setTextSize(1); display.setCursor(0, 54); display.println(d);
  display.display();
}

bool initCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0; c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM; c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM; c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000; c.pixel_format = PIXFORMAT_JPEG; c.grab_mode = CAMERA_GRAB_LATEST;
  if (psramFound()) { c.frame_size = FRAMESIZE_SXGA; c.jpeg_quality = 10; c.fb_count = 2; c.fb_location = CAMERA_FB_IN_PSRAM; }
  else              { c.frame_size = FRAMESIZE_VGA;  c.jpeg_quality = 12; c.fb_count = 1; c.fb_location = CAMERA_FB_IN_DRAM; }
  if (esp_camera_init(&c) != ESP_OK) {
    // OV2640 makes JPEG itself. GC2145 ("RHYX M21-45" on the ribbon) cannot: take RGB565 and convert in software.
    esp_camera_deinit();
    c.pixel_format = PIXFORMAT_RGB565; c.frame_size = psramFound() ? FRAMESIZE_VGA : FRAMESIZE_QVGA;
    c.xclk_freq_hz = 10000000; c.fb_count = 2; c.grab_mode = CAMERA_GRAB_WHEN_EMPTY;   // slower clock = complete frames
    if (esp_camera_init(&c) != ESP_OK) { Serial.println("Camera init failed"); return false; }
    Serial.println("Camera: no hardware JPEG (GC2145?) - using RGB565 + software JPEG");
  }
  sensor_t* s = esp_camera_sensor_get();
  Serial.printf("Camera sensor PID 0x%04X\n", s->id.PID);
  s->set_whitebal(s, 1); s->set_awb_gain(s, 1); s->set_exposure_ctrl(s, 1); s->set_gain_ctrl(s, 1);
  // s->set_vflip(s, 1);   // uncomment if the photo is upside down
  return true;
}

bool connectWiFi(uint32_t timeoutMs = 20000) {
  if (WiFi.status() == WL_CONNECTED) return true;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < timeoutMs) { delay(400); Serial.print("."); }
  Serial.println();
  if (WiFi.status() != WL_CONNECTED) { Serial.println("WiFi failed"); return false; }
  Serial.println("WiFi IP " + WiFi.localIP().toString() + "  RSSI " + String(WiFi.RSSI()));
  return true;
}

Adafruit_NeoPixel ring(RING_LEDS, LED_RING_PIN, NEO_GRB + NEO_KHZ800);

void ringOn()  { if (HAS_RING) { ring.setBrightness(RING_BRIGHT); ring.fill(ring.Color(255, 255, 255)); ring.show(); } }
void ringOff() { if (HAS_RING) { ring.clear(); ring.show(); } }

camera_fb_t* capture() {
  ringOn();
  delay(300);                                        // light + auto-exposure settle
  camera_fb_t* fb = nullptr;
  sensor_t* s = esp_camera_sensor_get();
  for (int tries = 0; tries < 8 && !fb; tries++) {
    for (int i = 0; i < 2; i++) { camera_fb_t* f = esp_camera_fb_get(); if (f) esp_camera_fb_return(f); }
    fb = esp_camera_fb_get();
    // incomplete raw frames (GC2145): step down the photo size and try again
    if (!fb && tries >= 2 && s && s->pixformat != PIXFORMAT_JPEG && s->status.framesize > FRAMESIZE_QVGA) {
      s->set_framesize(s, (framesize_t)(s->status.framesize - 1));
      Serial.printf("Camera: smaller photo size %d\n", s->status.framesize);
      delay(200);
    }
  }
  ringOff();
  return fb;
}

// Uploads one photo. Returns true when the cloud answered 200 and updates the OLED + interval.
bool upload(const uint8_t* jpg, size_t jpgLen, float t, float h) {
  String url = String(CLOUD_URL) + "/api/v1/ingest?node=" + NODE_ID + "&trap=" + TRAP_TYPE +
               "&seq=" + String(seq) + "&rssi=" + String(WiFi.RSSI()) + "&fw=" FW_VERSION +
               "&uptime=" + String(millis() / 1000) + "&iv=" + String(FIRST_INTERVAL_S);
  if (!isnan(t)) url += "&temp=" + String(t, 1) + "&hum=" + String(h, 1);

  WiFiClientSecure tls;
  tls.setInsecure();      // encrypts traffic but skips certificate checks; for production add tls.setCACert(rootCA)
  WiFiClient plain;
  HTTPClient http;
  bool https = String(CLOUD_URL).startsWith("https");
  if (https) http.begin(tls, url); else http.begin(plain, url);   // http:// works for a laptop on the same Wi-Fi
  http.setTimeout(45000);                            // a sleeping free cloud server can take ~30 s to wake
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int code = http.POST((uint8_t*)jpg, jpgLen);
  String body = code > 0 ? http.getString() : "";
  http.end();
  Serial.printf("Cloud HTTP %d  %s\n", code, body.c_str());
  if (code != 200) {
    oled(String(NODE_ID) + " cloud err", code == 401 ? "BAD KEY" : "ERR " + String(code));
    return false;
  }
  JsonDocument doc;
  if (deserializeJson(doc, body) == DeserializationError::Ok) {
    uint32_t iv = doc["interval_s"] | intervalS;
    if (iv >= 30 && iv <= 6 * 3600) intervalS = iv;
    String l1 = doc["oled"][0] | "Count: ?";
    String l2 = doc["oled"][1] | "";
    String risk = doc["risk"] | "?";
    oled(String(NODE_ID) + "  risk " + risk, l1, l2,
         (isnan(t) ? String("") : String(t, 1) + "C " + String(h, 0) + "%  ") + "next " + String(intervalS / 60) + "m");
  }
  return true;
}

void cycle() {
  seq++;
  float t = NAN, h = NAN;
  if (HAS_DHT) { h = dht.readHumidity(); t = dht.readTemperature(); }
  if (isnan(t) || isnan(h)) Serial.println("DHT read failed (check wiring, DHT_TYPE, pull-up)");
  oled(String(NODE_ID) + " capturing", "", "", "seq " + String(seq));

  camera_fb_t* fb = capture();
  if (!fb) { oled(NODE_ID, "CAM ERR"); fails++; return; }
  uint8_t* jpg = fb->buf; size_t jpgLen = fb->len; bool converted = false;
  if (fb->format != PIXFORMAT_JPEG) {                // GC2145: convert the raw photo to JPEG here
    converted = frame2jpg(fb, 95, &jpg, &jpgLen);   // 95: keep tiny whiteflies sharp for the AI
    if (!converted) { esp_camera_fb_return(fb); oled(NODE_ID, "JPEG ERR"); fails++; return; }
  }
  Serial.printf("Photo %ux%u, %u bytes JPEG\n", fb->width, fb->height, jpgLen);

  bool ok = false;
  for (int attempt = 1; attempt <= 3 && !ok; attempt++) {
    if (!connectWiFi()) { oled(NODE_ID, "NO WIFI", String(attempt) + "/3"); delay(3000); continue; }
    ok = upload(jpg, jpgLen, t, h);
    if (!ok) delay(4000);
  }
  if (converted) free(jpg);
  esp_camera_fb_return(fb);
  fails = ok ? 0 : fails + 1;
  if (fails >= 6) { Serial.println("Too many failures, restarting"); delay(500); ESP.restart(); }
}

uint32_t nextWaitS() { return fails ? RETRY_INTERVAL_S : intervalS; }

void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);         // avoid brown-out resets when Wi-Fi starts
  Serial.begin(115200);
  delay(200);
  pinMode(FLASH_LED_PIN, OUTPUT); digitalWrite(FLASH_LED_PIN, LOW);
  if (HAS_RING) { ring.begin(); ringOff(); }
  if (!initCamera()) { delay(3000); ESP.restart(); }
  if (HAS_DHT) dht.begin();
  if (HAS_OLED) { Wire.begin(OLED_SDA, OLED_SCL); oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C); }
  oled("PestPulse " FW_VERSION, NODE_ID, "", "connecting...");
  if (USE_DEEP_SLEEP) {
    cycle();
    uint32_t w = nextWaitS();
    Serial.printf("Deep sleep %u s\n", w);
    WiFi.disconnect(true);
    esp_sleep_enable_timer_wakeup((uint64_t)w * 1000000ULL);
    esp_deep_sleep_start();
  }
}

void loop() {
  static uint32_t last = 0;
  static bool first = true;
  if (first || millis() - last >= nextWaitS() * 1000UL) {
    first = false;
    last = millis();
    cycle();
  }
  delay(50);
}
