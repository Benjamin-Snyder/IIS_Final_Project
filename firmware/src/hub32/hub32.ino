#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <ArduinoJson.h>
#include "../headers/packets.h"

const uint8_t BUTTONS_MAC[6]    = { 0x44, 0xBD, 0x8D, 0x75, 0xFA, 0xEC };  // "a" 4 buttons
const uint8_t BIG_SWITCH_MAC[6] = { 0x44, 0xBD, 0x8D, 0x71, 0x24, 0xB0 };  // "b" big_switch
const uint8_t JOYSTICK_MAC[6]   = { 0x44, 0xBD, 0x8D, 0x75, 0xEB, 0x9C };  // "c" joystick
const uint8_t ULTRASONIC_MAC[6] = { 0x44, 0xBD, 0x8D, 0x75, 0xFE, 0xA0 };  // "d" ultrasonic

JoystickPacket joyData;
volatile bool hasNewJoyData = false;

UltrasonicPacket ultraData;
volatile bool hasNewUltraData = false;

ButtonsPacket btnData;
volatile bool hasNewBtnData = false;

BigSwitchPacket bigSwitchData;
volatile bool hasNewBigSwitchData = false;

// ESP32 Arduino Core v3.x callback signature
void OnDataRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
  const uint8_t *mac = info->src_addr;

  if (memcmp(mac, JOYSTICK_MAC, 6) == 0 && len == sizeof(JoystickPacket)) {
    memcpy(&joyData, incomingData, sizeof(JoystickPacket));
    hasNewJoyData = true;
  } else if (memcmp(mac, ULTRASONIC_MAC, 6) == 0 && len == sizeof(UltrasonicPacket)) {
    memcpy(&ultraData, incomingData, sizeof(UltrasonicPacket));
    hasNewUltraData = true;
  } else if (memcmp(mac, BUTTONS_MAC, 6) == 0 && len == sizeof(ButtonsPacket)) {
    memcpy(&btnData, incomingData, sizeof(ButtonsPacket));
    hasNewBtnData = true;
  } else if (memcmp(mac, BIG_SWITCH_MAC, 6) == 0 && len == sizeof(BigSwitchPacket)) {
    memcpy(&bigSwitchData, incomingData, sizeof(BigSwitchPacket));
    hasNewBigSwitchData = true;
  }
}

static float normalizeAxis(int raw, int center) {
  float norm = 0.0f;
  if (raw < center) {
    float span = (center > 0) ? (float)center : 1.0f;
    norm = (float)(raw - center) / span;
  } else if (raw > center) {
    float span = (center < 4095) ? (float)(4095 - center) : 1.0f;
    norm = (float)(raw - center) / span;
  }

  if (fabsf(norm) < 0.03f) norm = 0.0f;  // ±3% deadzone
  if (norm < -1.0f) norm = -1.0f;
  if (norm > 1.0f) norm = 1.0f;

  norm = roundf(norm * 1000.0f) / 1000.0f;
  return (norm == 0.0f) ? 0.0f : norm;   // avoid -0.0
}

// joystick example jsons
// {"t":"input","slot":2,"control":0,"kind":"axis","value":-0.6}
// {"t":"input","slot":2,"control":1,"kind":"axis","value":1.0}
// {"t":"input","slot":2,"control":2,"kind":"button","value":1}
void printJoyJSON(const JoystickPacket &pkt) {
  static bool calibrated = false;
  static int centerX = 2048;
  static int centerY = 2048;
  static float lastAxis[2] = {0.0f, 0.0f};
  static int lastBtn = 0;

  // Calibrate resting center from the first packet
  if (!calibrated) {
    centerX = pkt.x;
    centerY = pkt.y;
    calibrated = true;
  }

  float axes[2] = {
    -normalizeAxis(pkt.x, centerX),
    -normalizeAxis(pkt.y, centerY)
  };

  for (int i = 0; i < 2; i++) {
    if (axes[i] == 0.0f) axes[i] = 0.0f;  // avoid -0.0
    bool isEndpoint = (axes[i] == -1.0f || axes[i] == 0.0f || axes[i] == 1.0f);
    if (fabsf(axes[i] - lastAxis[i]) >= 0.01f || (isEndpoint && axes[i] != lastAxis[i])) {
      lastAxis[i] = axes[i];

      JsonDocument doc;
      doc["t"] = "input";
      doc["slot"] = 2;
      doc["control"] = i;
      doc["kind"] = "axis";
      doc["value"] = axes[i];

      serializeJson(doc, Serial);
      Serial.println();
    }
  }

  int btn = pkt.pressed ? 1 : 0;
  if (btn != lastBtn) {
    lastBtn = btn;

    JsonDocument doc;
    doc["t"] = "input";
    doc["slot"] = 2;
    doc["control"] = 2;
    doc["kind"] = "button";
    doc["value"] = btn;

    serializeJson(doc, Serial);
    Serial.println();
  }
}

// buttons4 example jsons
// {"t":"input","slot":0,"control":0,"kind":"button","value":1}
// {"t":"input","slot":0,"control":0,"kind":"button","value":0}
void printButtonsJSON(const ButtonsPacket &pkt) {
  static int prev[4] = {0, 0, 0, 0};
  // prevents conversion bool in json
  int curr[4] = {
    pkt.btn4 ? 1 : 0,  // 0: triangle
    pkt.btn2 ? 1 : 0,  // 1: circle
    pkt.btn1 ? 1 : 0,  // 2: x
    pkt.btn3 ? 1 : 0   // 3: square
  };

  for (int i = 0; i < 4; i++) {
    if (curr[i] != prev[i]) {
      prev[i] = curr[i];

      JsonDocument doc;
      doc["t"] = "input";
      doc["slot"] = 0;
      doc["control"] = i;
      doc["kind"] = "button";
      doc["value"] = curr[i];

      serializeJson(doc, Serial);
      Serial.println();
    }
  }
}
// ultrasonic example jsons
// {"t":"input","slot":1,"control":0,"kind":"distance","value":23.5}
// {"t":"input","slot":1,"control":0,"kind":"distance","value":400.0}
void printUltraJSON(const UltrasonicPacket &pkt) {
  static float buf[5] = {400.0f, 400.0f, 400.0f, 400.0f, 400.0f};
  static int idx = 0;
  static float lastSent = 400.0f;

  // Sanitize & clamp before buffering
  float sample = pkt.distanceCm;
  if (isnan(sample) || isinf(sample) || sample <= 0.0f || sample > 400.0f) {
    sample = 400.0f;
  } else if (sample < 2.0f) {
    sample = 2.0f;
  }

  buf[idx] = sample;
  idx = (idx + 1) % 5;

  // Median of last 5 samples
  float sorted[5];
  memcpy(sorted, buf, sizeof(buf));
  for (int i = 1; i < 5; i++) {
    float key = sorted[i];
    int j = i - 1;
    while (j >= 0 && sorted[j] > key) {
      sorted[j + 1] = sorted[j];
      j--;
    }
    sorted[j + 1] = key;
  }

  float dist = roundf(sorted[2] * 1000.0f) / 1000.0f;
  bool isEndpoint = (dist == 2.0f || dist == 400.0f);

  if (fabsf(dist - lastSent) >= 0.5f || (isEndpoint && dist != lastSent)) {
    lastSent = dist;

    JsonDocument doc;
    doc["t"] = "input";
    doc["slot"] = 1;
    doc["control"] = 0;
    doc["kind"] = "distance";
    doc["value"] = dist;

    serializeJson(doc, Serial);
    Serial.println();
  }
}

// switch example jsons
// {"t":"input","slot":3,"control":0,"kind":"switch","value":1}
// {"t":"input","slot":3,"control":0,"kind":"switch","value":0}
void printBigSwitchJSON(const BigSwitchPacket &pkt) {
  JsonDocument doc;
  doc["t"] = "input";
  doc["slot"] = 3;
  doc["control"] = 0;
  doc["kind"] = "switch";
  doc["value"] = pkt.pressed;  // 1 = pressed, 0 = released

  serializeJson(doc, Serial);
  Serial.println();
}

void printHelloJSON() {
  JsonDocument doc;
  doc["t"] = "hello";
  doc["fw"] = "0.1";
  doc["slots"] = 4;

  serializeJson(doc, Serial);
  Serial.println();
}

// hard code -- slots dont detect -- state assumes all inputs off
void printStateJSON() {
  Serial.println(F(R"({"t":"state","nodes":[{"slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]},{"slot":1,"node":"ultrasonic","controls":1,"values":[400.0]},{"slot":2,"node":"joystick","controls":3,"values":[0.0,0.0,0]},{"slot":3,"node":"switch","controls":1,"values":[0]}]})"));
}

void setup() {
  Serial.begin(115200);
  delay(500);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();

  if (esp_now_init() != ESP_OK) {
    Serial.println("{\"error\":\"ESP-NOW init failed\"}");
    return;
  }

  esp_now_register_recv_cb(OnDataRecv);

  delay(3000);
  printHelloJSON(); 
  delay(1000);
  printStateJSON();
}

void loop() {
  if (hasNewJoyData) {
    JoystickPacket localCopy;
    noInterrupts();
    localCopy = joyData;
    hasNewJoyData = false;
    interrupts();

    printJoyJSON(localCopy);
  }

  if (hasNewUltraData) {
    UltrasonicPacket localCopy;
    noInterrupts();
    localCopy = ultraData;
    hasNewUltraData = false;
    interrupts();

    printUltraJSON(localCopy);
  }

  if (hasNewBtnData) {
    ButtonsPacket localCopy;
    noInterrupts();
    localCopy = btnData;
    hasNewBtnData = false;
    interrupts();

    printButtonsJSON(localCopy);
  }

  if (hasNewBigSwitchData) {
    BigSwitchPacket localCopy;
    noInterrupts();
    localCopy = bigSwitchData;
    hasNewBigSwitchData = false;
    interrupts();

    printBigSwitchJSON(localCopy);
  }
}