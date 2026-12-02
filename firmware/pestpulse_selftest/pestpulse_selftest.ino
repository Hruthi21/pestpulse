/*
 * PestPulse — HARDWARE SELF-TEST  (Team Prime Minds)
 * ---------------------------------------------------
 * Upload this BEFORE the main firmware. It checks every part of the trap
 * one by one and prints PASS / FAIL with a fix hint:
 *
 *   1. Power + reset reason (catches brown-outs from a weak boost converter)
 *   2. PSRAM
 *   3. OLED SSD1306  (I2C scan; if not found on IO15/IO14 it searches other pins)
 *   4. DHT22         (if no reading on IO13 it searches other pins)
 *   6. Camera OV2640 (init + capture one photo)
 *   7. Flash LED     (IO4)
 *   8. Wi-Fi scan + connect + cloud /api/v1/health   (optional)
 *
 * After the tests it runs a LIVE MONITOR (OLED + Serial every 2 s).
 * Serial commands (115200 baud, "Newline"):  r = rerun all tests,
 *   c = take photo, f = flash blink, w = Wi-Fi + cloud test, h = help
 *
 * Board: "AI Thinker ESP32-CAM"   Libraries: DHT sensor library (Adafruit),
 *        Adafruit SSD1306, Adafruit GFX       (all already used by the main firmware)
 *
 * Wiring this sketch expects (same as PestPulse main firmware):
 *   DHT22  DATA -> IO13      VCC -> 3V3   GND -> GND
 *   OLED   SDA  -> IO15      SCL -> IO14  VCC -> 3V3  GND -> GND
 *   MT3608 OUT+ -> 5V        OUT- -> GND  (set to 5.0 V BEFORE connecting!)
 */
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include "esp_camera.h"
#include "esp_system.h"
#include <DHT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ---------- EDIT (only needed for the Wi-Fi / cloud test) ----------
const char* WIFI_SSID     = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* CLOUD_URL     = "";          // e.g. "https://your-app.onrender.com"  (empty = skip)

// ---------- which parts are fitted ----------
#define DHT_TYPE  DHT11          // DHT11 or DHT22
const bool HAS_OLED = false;     // true if a 0.96" OLED is wired

// ---------- our pins ----------
#define DHT_PIN   13
#define OLED_SDA  15
#define OLED_SCL  14
#define FLASH_LED 4
#define OLED_ADDR 0x3C

// pins that are free on the ESP32-CAM header (used for auto-search)
const int FREE_PINS[] = {2, 12, 13, 14, 15};
const int N_FREE = 5;

// AI-Thinker camera pins (fixed)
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

Adafruit_SSD1306 oled(128, 64, &Wire, -1);
DHT* dht = nullptr;

int  dhtPin = DHT_PIN, sdaPin = OLED_SDA, sclPin = OLED_SCL;
bool okPower, okPsram, okOled, okDht, okCam, okWifi;
bool camReady = false;
int  passCount = 0, testCount = 0;

// ---------------- helpers ----------------
void result(const char* name, bool ok, const String& info, const String& fix = "") {
  testCount++; if (ok) passCount++;
  Serial.printf("  [%s] %-12s %s\n", ok ? "PASS" : "FAIL", name, info.c_str());
  if (!ok && fix.length()) Serial.printf("         FIX: %s\n", fix.c_str());
  if (okOled) {
    oled.clearDisplay(); oled.setTextSize(1); oled.setCursor(0, 0);
    oled.printf("Test %d: %s\n\n", testCount, name);
    oled.setTextSize(2); oled.println(ok ? "PASS" : "FAIL");
    oled.setTextSize(1); oled.println(info.substring(0, 42));
    oled.display(); delay(900);
  }
}

const char* resetName(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "power-on";
    case ESP_RST_BROWNOUT: return "BROWN-OUT (voltage dropped!)";
    case ESP_RST_PANIC:    return "crash/panic";
    case ESP_RST_SW:       return "software restart";
    case ESP_RST_EXT:      return "reset button";
    case ESP_RST_WDT: case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: return "watchdog";
    case ESP_RST_DEEPSLEEP: return "deep-sleep wake";
    default: return "other";
  }
}

bool i2cHasDevice(int sda, int scl, uint8_t addr) {
  Wire.end();
  if (!Wire.begin(sda, scl, 100000)) return false;
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

String i2cScan() {
  String found;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) found += "0x" + String(a, HEX) + " ";
  }
  return found.length() ? found : "none";
}

// ---------------- tests ----------------
void testPower() {
  esp_reset_reason_t r = esp_reset_reason();
  okPower = (r != ESP_RST_BROWNOUT);
  result("Power", okPower, String("last reset: ") + resetName(r),
         "Brown-out = 5 V too weak. Set MT3608 to 5.0 V, charge the 18650, add the 470-1000uF capacitor across 5V/GND, use short thick wires.");
}

void testPsram() {
  okPsram = psramFound();
  result("PSRAM", okPsram, okPsram ? String(ESP.getPsramSize() / 1024) + " KB" : "not found",
         "Tools > Board must be 'AI Thinker ESP32-CAM' (PSRAM enabled).");
}

void testOled() {
  okOled = false;
  sdaPin = OLED_SDA; sclPin = OLED_SCL;
  if (i2cHasDevice(sdaPin, sclPin, OLED_ADDR) || i2cHasDevice(sdaPin, sclPin, 0x3D)) {
    okOled = true;
  } else {
    // search: maybe SDA/SCL swapped or on another pin
    for (int i = 0; i < N_FREE && !okOled; i++)
      for (int j = 0; j < N_FREE && !okOled; j++) {
        if (i == j) continue;
        if (i2cHasDevice(FREE_PINS[i], FREE_PINS[j], OLED_ADDR) ||
            i2cHasDevice(FREE_PINS[i], FREE_PINS[j], 0x3D)) {
          sdaPin = FREE_PINS[i]; sclPin = FREE_PINS[j]; okOled = true;
        }
      }
  }
  Wire.end(); Wire.begin(sdaPin, sclPin, 400000);
  String devices = i2cScan();
  if (okOled) {
    uint8_t addr = i2cHasDevice(sdaPin, sclPin, OLED_ADDR) ? OLED_ADDR : 0x3D;
    Wire.end(); Wire.begin(sdaPin, sclPin, 400000);
    okOled = oled.begin(SSD1306_SWITCHCAPVCC, addr);
    if (okOled) { oled.clearDisplay(); oled.setTextColor(SSD1306_WHITE); oled.display(); }
  }
  String info = "SDA=IO" + String(sdaPin) + " SCL=IO" + String(sclPin) + " found: " + devices;
  if (okOled && (sdaPin != OLED_SDA || sclPin != OLED_SCL))
    info += "  <-- NOT our pins! move wires to SDA=IO15, SCL=IO14";
  result("OLED", okOled, okOled ? info : "no I2C device on any free pin",
         "Check OLED VCC->3V3, GND->GND, SDA->IO15, SCL->IO14. Pins must be soldered/firmly in.");
}

bool readDhtOn(int pin, float& t, float& h) {
  if (dht) { delete dht; dht = nullptr; }
  dht = new DHT(pin, DHT_TYPE);
  dht->begin();
  delay(2200);                               // DHT22 needs 2 s between reads
  t = dht->readTemperature(); h = dht->readHumidity();
  return !(isnan(t) || isnan(h));
}

void testDht() {
  float t, h;
  dhtPin = DHT_PIN;
  okDht = readDhtOn(dhtPin, t, h);
  if (!okDht) {
    for (int i = 0; i < N_FREE && !okDht; i++) {
      int p = FREE_PINS[i];
      if (p == DHT_PIN || p == sdaPin || p == sclPin) continue;
      if (readDhtOn(p, t, h)) { dhtPin = p; okDht = true; }
    }
    if (!okDht) readDhtOn(DHT_PIN, t, h);    // keep our pin for the live monitor
  }
  String info = okDht ? String(t, 1) + " C, " + String(h, 0) + " %RH on IO" + String(dhtPin) : "no reading";
  if (okDht && dhtPin != DHT_PIN) info += "  <-- move DATA wire to IO13";
  if (okDht && (t < -10 || t > 70 || h <= 0 || h > 100)) { okDht = false; info += " (values impossible)"; }
  result("DHT", okDht, info,
         "DHT: + -> 3V3, - -> GND, OUT -> IO13. Bare 4-pin sensor needs 10k between DATA and 3V3.");
}


bool initCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0; c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM; c.pin_vsync = VSYNC_GPIO_NUM;
  c.pin_href = HREF_GPIO_NUM; c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000; c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = psramFound() ? FRAMESIZE_SVGA : FRAMESIZE_VGA;
  c.jpeg_quality = 12; c.fb_count = 1;
  c.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;
  c.sccb_i2c_port = 1;                         // keep the OLED on I2C port 0
  return esp_camera_init(&c) == ESP_OK;
}

void testCamera() {
  if (!camReady) camReady = initCamera();
  okCam = false; String info = "init failed";
  if (camReady) {
    for (int i = 0; i < 2; i++) { camera_fb_t* f = esp_camera_fb_get(); if (f) esp_camera_fb_return(f); }
    camera_fb_t* fb = esp_camera_fb_get();
    if (fb) {
      okCam = fb->len > 5000;
      info = String(fb->width) + "x" + String(fb->height) + " JPEG " + String(fb->len / 1024) + " KB";
      if (!okCam) info += " (too small - lens cap on / dark?)";
      esp_camera_fb_return(fb);
    } else info = "capture failed";
  }
  result("Camera", okCam, info,
         "Re-seat the camera ribbon (lift the black latch, push cable fully in, close). Weak 5 V also causes this.");
}

void testFlash() {
  pinMode(FLASH_LED, OUTPUT);
  for (int i = 0; i < 3; i++) { digitalWrite(FLASH_LED, HIGH); delay(120); digitalWrite(FLASH_LED, LOW); delay(150); }
  result("Flash LED", true, "blinked 3x on IO4 - did you see it?", "");
}

void testWifi() {
  okWifi = false;
  WiFi.mode(WIFI_STA); WiFi.disconnect(); delay(100);
  int n = WiFi.scanNetworks();
  Serial.printf("  ...Wi-Fi scan: %d networks\n", n);
  for (int i = 0; i < n && i < 6; i++)
    Serial.printf("       %-24s %d dBm\n", WiFi.SSID(i).c_str(), WiFi.RSSI(i));
  if (String(WIFI_SSID) == "YOUR_WIFI_NAME") {
    result("Wi-Fi", n > 0, String(n) + " networks seen (set WIFI_SSID to test connect)",
           "0 networks = antenna problem. Check the small antenna jumper resistor / use the PCB antenna.");
    okWifi = n > 0; return;
  }
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) delay(300);
  if (WiFi.status() != WL_CONNECTED) {
    result("Wi-Fi", false, String("could not join ") + WIFI_SSID,
           "Check name/password (case-sensitive). Phone hotspot must be 2.4 GHz.");
    return;
  }
  String info = WiFi.localIP().toString() + "  " + String(WiFi.RSSI()) + " dBm";
  okWifi = true;
  if (strlen(CLOUD_URL)) {
    HTTPClient http; WiFiClientSecure sc; WiFiClient pc; sc.setInsecure();
    String url = String(CLOUD_URL) + "/api/v1/health";
    bool ok = url.startsWith("https") ? http.begin(sc, url) : http.begin(pc, url);
    http.setTimeout(30000);                    // Render free plan may take ~30 s to wake up
    int code = ok ? http.GET() : -1;
    http.end();
    info += "  cloud HTTP " + String(code);
    okWifi = (code == 200);
  }
  result("Wi-Fi+Cloud", okWifi, info, "Cloud not reached: check CLOUD_URL (no slash at end) and that the server is running.");
}

void runAll() {
  passCount = testCount = 0;
  Serial.println("\n========== PestPulse HARDWARE SELF-TEST ==========");
  testPower(); testPsram(); if (HAS_OLED) testOled(); testDht(); testCamera(); testFlash(); testWifi();
  Serial.printf("==================================================\n  RESULT: %d / %d PASSED %s\n",
                passCount, testCount, passCount == testCount ? " -> READY for main firmware" : " -> fix FAILs above");
  Serial.println("  Live monitor running. Commands: r=retest c=photo f=flash w=wifi h=help\n");
  if (okOled) {
    oled.clearDisplay(); oled.setTextSize(1); oled.setCursor(0, 0);
    oled.println("PestPulse self-test"); oled.setTextSize(2);
    oled.printf("%d/%d\n", passCount, testCount); oled.setTextSize(1);
    oled.printf("PWR %s PSR %s\n", okPower ? "ok" : "X", okPsram ? "ok" : "X");
    oled.printf("DHT %s\n", okDht ? "ok" : "X");
    oled.printf("CAM %s WIFI %s\n", okCam ? "ok" : "X", okWifi ? "ok" : "X");
    oled.display(); delay(3000);
  }
}

void setup() {
  Serial.begin(115200); delay(800);
  runAll();
}

void loop() {
  static uint32_t last = 0;
  if (Serial.available()) {
    char ch = Serial.read();
    if (ch == 'r') runAll();
    else if (ch == 'c') testCamera();
    else if (ch == 'f') testFlash();
    else if (ch == 'w') testWifi();
    else if (ch == 'h') Serial.println("r=retest all  c=photo  f=flash  w=wifi/cloud");
  }
  if (millis() - last < 2500) return;
  last = millis();
  float t = dht ? dht->readTemperature() : NAN, h = dht ? dht->readHumidity() : NAN;
  Serial.printf("LIVE  T=%s C  RH=%s %%  heap=%u\n",
                isnan(t) ? "--" : String(t, 1).c_str(), isnan(h) ? "--" : String(h, 0).c_str(),
                ESP.getFreeHeap());
  if (okOled) {
    oled.clearDisplay(); oled.setTextSize(1); oled.setCursor(0, 0);
    oled.println("PestPulse LIVE");
    oled.setTextSize(2);
    oled.printf("%sC\n", isnan(t) ? "--" : String(t, 1).c_str());
    oled.printf("%s%%RH\n", isnan(h) ? "--" : String(h, 0).c_str());
    oled.display();
  }
}
