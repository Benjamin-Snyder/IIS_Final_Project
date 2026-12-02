#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include "../headers/packets.h"

// joystick is board c
uint8_t mainBoardMac[6] = {0x68, 0x09, 0x47, 0xB3, 0xE1, 0x4C}; // main esp32

const int X_PIN      = D0; // GPIO1 (ADC1)
const int Y_PIN      = D1; // GPIO2 (ADC1)
const int SWITCH_PIN = D3; // GPIO4

const int CHANGE_THRESHOLD = 30;
const int POLL_INTERVAL_MS = 10;

JoystickPacket joyPacket;
uint32_t packetCounter = 0;

// Track last sent values
int lastX = -1000;
int lastY = -1000;
uint8_t lastPressed = 255;

void setup() {
  Serial.begin(115200);
  delay(200);

  // Optional: uncomment to drop CPU clock to 80 MHz for lower idle power
  // setCpuFrequencyMhz(80);

  // Sensor setup
  analogReadResolution(12);
  pinMode(SWITCH_PIN, INPUT_PULLUP);

  // ESP-NOW setup
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();

  // Lower TX power for short-range (a few meters) to save battery & reduce voltage sag
  WiFi.setTxPower(WIFI_POWER_8_5dBm);

  if (esp_now_init() != ESP_OK) {
    Serial.println("ESP-NOW init failed");
    return;
  }

  esp_now_peer_info_t peerInfo = {};
  memcpy(peerInfo.peer_addr, mainBoardMac, 6);
  peerInfo.channel = 0;      // Default Channel 1
  peerInfo.encrypt = false;

  if (esp_now_add_peer(&peerInfo) != ESP_OK) {
    Serial.println("Failed to add Main ESP32 as peer");
    return;
  }

  Serial.print("Joystick XIAO MAC: ");
  Serial.println(WiFi.macAddress());
}

void loop() {
  int currentX = analogRead(X_PIN);
  int currentY = analogRead(Y_PIN);
  uint8_t currentPressed = (digitalRead(SWITCH_PIN) == LOW) ? 1 : 0;

  bool xChanged   = abs(currentX - lastX) > CHANGE_THRESHOLD;
  bool yChanged   = abs(currentY - lastY) > CHANGE_THRESHOLD;
  bool btnChanged = (currentPressed != lastPressed);

  if (xChanged || yChanged || btnChanged) {
    joyPacket.packetId = ++packetCounter;
    joyPacket.x        = currentX;
    joyPacket.y        = currentY;
    joyPacket.pressed  = currentPressed;

    esp_now_send(mainBoardMac, (uint8_t *)&joyPacket, sizeof(joyPacket));

    lastX       = currentX;
    lastY       = currentY;
    lastPressed = currentPressed;
  }

  delay(POLL_INTERVAL_MS);
}