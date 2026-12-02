#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <driver/gpio.h>
#include "../headers/packets.h"

uint8_t mainBoardMac[6] = {0x68, 0x09, 0x47, 0xB3, 0xE1, 0x4C}; // main esp32

const gpio_num_t SWITCH_GPIO = GPIO_NUM_2; // D1 on XIAO ESP32S3
const int DEBOUNCE_MS        = 20;

BigSwitchPacket switchPacket;
uint32_t packetCounter = 0;

volatile bool txDone = false;

void OnDataSent(const wifi_tx_info_t *info, esp_now_send_status_t status) {
  txDone = true;
}

void sendSwitchPacket(uint8_t state) {
  // Start Wi-Fi & ESP-NOW for the transmission
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  WiFi.setTxPower(WIFI_POWER_8_5dBm);

  if (esp_now_init() == ESP_OK) {
    esp_now_register_send_cb(OnDataSent);

    esp_now_peer_info_t peerInfo = {};
    memcpy(peerInfo.peer_addr, mainBoardMac, 6);
    peerInfo.channel = 0; // Default Channel 1
    peerInfo.encrypt = false;

    if (esp_now_add_peer(&peerInfo) == ESP_OK) {
      txDone = false;
      switchPacket.packetId = ++packetCounter;
      switchPacket.pressed  = state;

      esp_now_send(mainBoardMac, (uint8_t *)&switchPacket, sizeof(switchPacket));

      // Wait until the radio finishes transmitting (max 15 ms safety timeout)
      unsigned long start = millis();
      while (!txDone && (millis() - start < 15)) {
        delay(1);
      }
    }
    esp_now_deinit();
  }

  // Stop Wi-Fi cleanly before entering Light Sleep
  esp_wifi_stop();
  WiFi.mode(WIFI_OFF);
}

void enterLightSleep(uint8_t currentSwitch) {
  // Wake on the OPPOSITE level: if pressed (LOW), wake on HIGH; if released (HIGH), wake on LOW
  gpio_int_type_t wakeType = (currentSwitch == 1) ? GPIO_INTR_HIGH_LEVEL : GPIO_INTR_LOW_LEVEL;

  gpio_wakeup_enable(SWITCH_GPIO, wakeType);
  esp_sleep_enable_gpio_wakeup();

  esp_light_sleep_start();

  // Disable wakeup immediately after waking so we can debounce cleanly
  gpio_wakeup_disable(SWITCH_GPIO);
}

void setup() {
  setCpuFrequencyMhz(80);
  pinMode(SWITCH_GPIO, INPUT_PULLUP);

  // Send initial state on boot, then immediately sleep
  uint8_t initialSwitch = (digitalRead(SWITCH_GPIO) == LOW) ? 1 : 0;
  sendSwitchPacket(initialSwitch);
  enterLightSleep(initialSwitch);
}

void loop() {
  // Execution resumes right here after waking from Light Sleep
  delay(DEBOUNCE_MS); // Let mechanical switch bounce settle

  uint8_t currentSwitch = (digitalRead(SWITCH_GPIO) == LOW) ? 1 : 0;
  sendSwitchPacket(currentSwitch);

  // Go right back to Light Sleep until the next state change
  enterLightSleep(currentSwitch);
}