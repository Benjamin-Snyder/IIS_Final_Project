#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include "../headers/packets.h"

uint8_t mainBoardMac[6] = {0x68, 0x09, 0x47, 0xB3, 0xE1, 0x4C}; // main esp32

const int POT_PIN          = D0; // GPIO1 (ADC1)
const int SWITCH_PIN       = D1; // GPIO2 (supports internal INPUT_PULLUP)
const int CHANGE_THRESHOLD = 20;
const int EDGE_MARGIN      = 15; // Snaps readings within 15 of 0 or 4095 to the exact limit
const int POLL_INTERVAL_MS = 10;

PotPacket potPacket;
uint32_t packetCounter = 0;

// Track last sent states (initial values force a boot packet)
int     lastValue  = -1000;
uint8_t lastSwitch = 255;

void setup() {
  Serial.begin(115200);
  delay(200);

  // Sensor & button setup
  analogReadResolution(12); // 0 to 4095
  pinMode(SWITCH_PIN, INPUT_PULLUP);

  // ESP-NOW setup
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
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

  Serial.print("Potentiometer XIAO MAC: ");
  Serial.println(WiFi.macAddress());
}

void loop() {
  int currentValue = analogRead(POT_PIN);

  // Snap near-rail values so ESP32 ADC noise doesn't stop at 4088 or 8
  if (currentValue <= EDGE_MARGIN) {
    currentValue = 0;
  } else if (currentValue >= 4095 - EDGE_MARGIN) {
    currentValue = 4095;
  }

  uint8_t currentSwitch = (digitalRead(SWITCH_PIN) == LOW) ? 1 : 0;

  bool passedThreshold = (abs(currentValue - lastValue) > CHANGE_THRESHOLD);
  bool hitEndpoint     = ((currentValue == 0 || currentValue == 4095) && currentValue != lastValue);
  bool switchChanged   = (currentSwitch != lastSwitch);

  if (passedThreshold || hitEndpoint || switchChanged) {
    potPacket.packetId = ++packetCounter;
    potPacket.value    = currentValue;
    potPacket.pressed  = currentSwitch;

    esp_now_send(mainBoardMac, (uint8_t *)&potPacket, sizeof(potPacket));

    lastValue  = currentValue;
    lastSwitch = currentSwitch;
  }

  delay(POLL_INTERVAL_MS);
}