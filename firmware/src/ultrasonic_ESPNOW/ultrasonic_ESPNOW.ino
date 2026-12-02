#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include "../headers/packets.h"

uint8_t mainBoardMac[6] = {0x68, 0x09, 0x47, 0xB3, 0xE1, 0x4C}; // main esp32

const int TRIG_PIN = D0;
const int ECHO_PIN = D1;

const unsigned long POLL_INTERVAL_MS = 60;    // HC-SR04 minimum recommended cycle
const unsigned long ECHO_TIMEOUT_US  = 25000; // ~428 cm max (protocol caps at 400 cm)

UltrasonicPacket ultraPacket;
uint32_t packetCounter = 0;
unsigned long lastPollMs = 0;

float readDistanceCm() {
  // Ensure a clean LOW pulse, then send a 10 us HIGH trigger pulse
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);

  if (duration == 0) {
    // Unstick HC-SR04 clones that latch ECHO HIGH after a missed echo
    pinMode(ECHO_PIN, OUTPUT);
    digitalWrite(ECHO_PIN, LOW);
    delay(10);
    pinMode(ECHO_PIN, INPUT);
    return -1.0f; // Out of range / no echo received
  }

  // Speed of sound ≈ 0.0343 cm/us, divided by 2 for round trip
  return (duration * 0.0343f) / 2.0f;
}

void setup() {
  Serial.begin(115200);
  delay(200);

  // Sensor setup
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);

  // ESP-NOW setup
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  WiFi.setSleep(false);
  WiFi.setTxPower(WIFI_POWER_8_5dBm);

  if (esp_now_init() != ESP_OK) {
    Serial.println("ESP-NOW init failed");
    return;
  }

  esp_now_peer_info_t peerInfo = {};
  memcpy(peerInfo.peer_addr, mainBoardMac, 6);
  peerInfo.channel = 0; // Default Channel 1
  peerInfo.encrypt = false;

  if (esp_now_add_peer(&peerInfo) != ESP_OK) {
    Serial.println("Failed to add Main ESP32 as peer");
    return;
  }

  Serial.print("Ultrasonic XIAO MAC: ");
  Serial.println(WiFi.macAddress());
}

void loop() {
  unsigned long now = millis();
  if (now - lastPollMs < POLL_INTERVAL_MS) {
    return;
  }
  lastPollMs = now;

  ultraPacket.packetId   = ++packetCounter;
  ultraPacket.distanceCm = readDistanceCm();

  esp_now_send(mainBoardMac, (uint8_t *)&ultraPacket, sizeof(ultraPacket));
}