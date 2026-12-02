#pragma once
#include <stdint.h>

// Maximum ESP-NOW payload is 250 bytes per struct.
// __attribute__((packed)) prevents compiler padding mismatches between boards.

typedef struct __attribute__((packed)) {
  uint32_t packetId;
  uint16_t x;        // 0 - 4095
  uint16_t y;        // 0 - 4095
  uint8_t  pressed;  // 1 = pressed, 0 = released
} JoystickPacket;

typedef struct __attribute__((packed)) {
  uint32_t packetId;
  float    distanceCm; // -1.0 if out of range / timeout
} UltrasonicPacket;

typedef struct __attribute__((packed)) {
  uint32_t packetId;
  uint8_t  btn1; // 1 = pressed, 0 = released
  uint8_t  btn2;
  uint8_t  btn3;
  uint8_t  btn4;
} ButtonsPacket;

typedef struct __attribute__((packed)) {
  uint32_t packetId;
  uint16_t value;   // 0 - 4095
  uint8_t  pressed; // 1 = pressed, 0 = released
} PotPacket;

typedef struct __attribute__((packed)) {
  uint32_t packetId;
  uint8_t  pressed; // 1 = pressed, 0 = released
} BigSwitchPacket;