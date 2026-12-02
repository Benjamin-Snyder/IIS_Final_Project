#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include "../headers/packets.h"

uint8_t mainBoardMac[6] = {0x68, 0x09, 0x47, 0xB3, 0xE1, 0x4C}; // main esp32

const int BTN1_PIN = D0; // GPIO1
const int BTN2_PIN = D1; // GPIO2
const int BTN3_PIN = D3; // GPIO4
const int BTN4_PIN = D4; // GPIO5

const int POLL_INTERVAL_MS = 10;

ButtonsPacket btnPacket;
uint32_t packetCounter = 0;

// Track last sent states (255 forces an initial packet on boot)
uint8_t lastBtn1 = 255;
uint8_t lastBtn2 = 255;
uint8_t lastBtn3 = 255;
uint8_t lastBtn4 = 255;

void setup() {
  Serial.begin(115200);
  delay(200);

  // Button setup (internal pull-ups, no external resistors needed)
  pinMode(BTN1_PIN, INPUT_PULLUP);
  pinMode(BTN2_PIN, INPUT_PULLUP);
  pinMode(BTN3_PIN, INPUT_PULLUP);
  pinMode(BTN4_PIN, INPUT_PULLUP);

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

  Serial.print("Buttons XIAO MAC: ");
  Serial.println(WiFi.macAddress());
}

void loop() {
  uint8_t curBtn1 = (digitalRead(BTN1_PIN) == LOW) ? 1 : 0;
  uint8_t curBtn2 = (digitalRead(BTN2_PIN) == LOW) ? 1 : 0;
  uint8_t curBtn3 = (digitalRead(BTN3_PIN) == LOW) ? 1 : 0;
  uint8_t curBtn4 = (digitalRead(BTN4_PIN) == LOW) ? 1 : 0;

  bool changed = (curBtn1 != lastBtn1) ||
                 (curBtn2 != lastBtn2) ||
                 (curBtn3 != lastBtn3) ||
                 (curBtn4 != lastBtn4);

  if (changed) {
    btnPacket.packetId = ++packetCounter;
    btnPacket.btn1     = curBtn1;
    btnPacket.btn2     = curBtn2;
    btnPacket.btn3     = curBtn3;
    btnPacket.btn4     = curBtn4;

    esp_now_send(mainBoardMac, (uint8_t *)&btnPacket, sizeof(btnPacket));

    lastBtn1 = curBtn1;
    lastBtn2 = curBtn2;
    lastBtn3 = curBtn3;
    lastBtn4 = curBtn4;
  }

  delay(POLL_INTERVAL_MS);
}