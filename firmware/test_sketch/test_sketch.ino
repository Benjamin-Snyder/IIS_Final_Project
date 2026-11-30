// Modular Grid: ESP32 TEST SKETCH (no nodes needed)
//
// Checks the USB link and the PC app before any real node is wired up. It
// speaks the real protocol (PROTOCOL.md, firmware/MESSAGE_FORMAT.md) and
// pretends four nodes are plugged in:
//
//   slot 0  buttons4    the board's BOOT button presses △ (control 0)
//   slot 1  joystick    circles for 6 s, rests for 6 s; unplugged 25-30 s of every 30 s
//   slot 2  switch      flips on/off every 5 s
//   slot 3  ultrasonic  a "hand" comes in from 60 cm to 5 cm and back, then leaves
//
// Set MOVE_FAKE_NODES to 0 to keep everything still (only BOOT does anything).
// Run the app with --dry-run while this is running: with the example profile
// the fake movement would otherwise hold W/A/S/D and Space on your computer.
//
// Upload: Arduino IDE, board "ESP32 Dev Module" (or yours), then close the
// IDE's Serial Monitor before starting the app (only one program can use the
// port). See firmware/README.md.

#include <Arduino.h>
#include <math.h>

#define MOVE_FAKE_NODES 1

static const char *FW = "test-0.1";
static const int SLOTS = 4;
static const int BOOT_BUTTON_PIN = 0;  // the BOOT button on most ESP32 dev boards (LOW = pressed)

// ---- the fake grid: the values last SENT to the PC ----------------------------
static int buttons[4] = {0, 0, 0, 0};
static float joy[2] = {0.0f, 0.0f};
static int joyClick = 0;
static bool joystickIn = true;
static int switchOn = 0;
static float distanceCm = 400.0f;  // 400.0 = nothing in front of the sensor

static const float AXIS_ENDS[] = {-1.0f, 0.0f, 1.0f};
static const float DISTANCE_ENDS[] = {2.0f, 400.0f};

// ---- sending: one JSON object per line, ending in "\n" ------------------------
static void sendLine(const String &s) {
  Serial.print(s);
  Serial.print('\n');
}

static String num(float v) { return String(v, 3); }  // 3 decimals, e.g. -0.600

static String nodeFields(int slot) {  // "slot":..,"node":..,"controls":..,"values":[..]
  switch (slot) {
    case 0:
      return String("\"slot\":0,\"node\":\"buttons4\",\"controls\":4,\"values\":[") + buttons[0] + "," +
             buttons[1] + "," + buttons[2] + "," + buttons[3] + "]";
    case 1:
      return String("\"slot\":1,\"node\":\"joystick\",\"controls\":3,\"values\":[") + num(joy[0]) + "," +
             num(joy[1]) + "," + joyClick + "]";
    case 2:
      return String("\"slot\":2,\"node\":\"switch\",\"controls\":1,\"values\":[") + switchOn + "]";
    default:
      return String("\"slot\":3,\"node\":\"ultrasonic\",\"controls\":1,\"values\":[") + num(distanceCm) + "]";
  }
}

static bool present(int slot) { return slot != 1 || joystickIn; }

static void sendHello() { sendLine(String("{\"t\":\"hello\",\"fw\":\"") + FW + "\",\"slots\":" + SLOTS + "}"); }

static void sendState() {
  String s = "{\"t\":\"state\",\"nodes\":[";
  bool first = true;
  for (int slot = 0; slot < SLOTS; slot++) {
    if (!present(slot)) continue;
    if (!first) s += ",";
    s += "{" + nodeFields(slot) + "}";
    first = false;
  }
  sendLine(s + "]}");
}

static void sendAdded(int slot) { sendLine("{\"t\":\"added\"," + nodeFields(slot) + "}"); }

static void sendRemoved(int slot) { sendLine(String("{\"t\":\"removed\",\"slot\":") + slot + "}"); }

static void sendInput(int slot, int control, const char *kind, const String &value) {
  sendLine(String("{\"t\":\"input\",\"slot\":") + slot + ",\"control\":" + control + ",\"kind\":\"" + kind +
           "\",\"value\":" + value + "}");
}

// PROTOCOL.md Rule 1 for analog values: send when the value moved at least
// `threshold` from the last SENT value, or exactly reached an end value.
static void updateAnalog(int slot, int control, const char *kind, float value, float &sent, float threshold,
                         const float *ends, int endCount) {
  value = roundf(value * 1000.0f) / 1000.0f;
  bool reachedEnd = false;
  for (int i = 0; i < endCount; i++) {
    if (value == ends[i] && sent != ends[i]) reachedEnd = true;
  }
  if (reachedEnd || fabsf(value - sent) >= threshold) {
    sent = value;
    sendInput(slot, control, kind, num(value));
  }
}

// ---- receiving: get_state and ping --------------------------------------------
static String inbox;

static void readFromPc() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (inbox.indexOf("\"get_state\"") >= 0) {
        sendState();
      } else if (inbox.indexOf("\"ping\"") >= 0) {
        sendLine("{\"t\":\"pong\"}");
      }  // anything else: ignored (PROTOCOL.md Rule 3)
      inbox = "";
    } else if (c != '\r' && inbox.length() < 200) {
      inbox += c;
    }
  }
}

// ---- the BOOT button as △ (debounced) ------------------------------------------
static int bootReading = 0;
static unsigned long bootChangedAt = 0;

static void pollBootButton() {
  int pressed = digitalRead(BOOT_BUTTON_PIN) == LOW ? 1 : 0;
  if (pressed != bootReading) {
    bootReading = pressed;
    bootChangedAt = millis();
  }
  if (millis() - bootChangedAt > 25 && pressed != buttons[0]) {
    buttons[0] = pressed;
    sendInput(0, 0, "button", String(pressed));
  }
}

// ---- fake movement -----------------------------------------------------------------
static void moveFakeNodes(unsigned long t) {
  // Joystick: unplugged 25-30 s of every 30 s (hot-swap test).
  bool shouldBeIn = (t % 30000UL) < 25000UL;
  if (shouldBeIn != joystickIn) {
    joystickIn = shouldBeIn;
    if (joystickIn) {
      joy[0] = joy[1] = 0.0f;
      joyClick = 0;
      sendAdded(1);  // starting values go in "added"; no input follows
    } else {
      sendRemoved(1);  // only "removed": no release first (Rule 5)
    }
  }
  if (joystickIn) {
    unsigned long p = t % 12000UL;
    float x = 0.0f, y = 0.0f;
    if (p < 6000UL) {  // two turns, radius 0 -> 1 -> 0
      float phase = p / 6000.0f;
      float r = sinf(PI * phase);
      x = r * cosf(4.0f * PI * phase);
      y = r * sinf(4.0f * PI * phase);
    }
    if (fabsf(x) < 0.03f) x = 0.0f;  // the firmware's small resting deadzone
    if (fabsf(y) < 0.03f) y = 0.0f;
    updateAnalog(1, 0, "axis", x, joy[0], 0.01f, AXIS_ENDS, 3);
    updateAnalog(1, 1, "axis", y, joy[1], 0.01f, AXIS_ENDS, 3);
  }

  // Switch: flips every 5 s; it stays where it is in between.
  int on = (int)((t / 5000UL) % 2UL);
  if (on != switchOn) {
    switchOn = on;
    sendInput(2, 0, "switch", String(on));
  }

  // Ultrasonic: no hand for 3 s, then 60 -> 5 -> 60 cm over 8 s, then gone.
  unsigned long q = t % 11000UL;
  float cm = 400.0f;
  if (q >= 3000UL) {
    float phase = (q - 3000UL) / 8000.0f;                    // 0..1
    float closeness = phase < 0.5f ? phase * 2 : (1 - phase) * 2;  // 0..1..0
    cm = 60.0f - 55.0f * closeness;
  }
  updateAnalog(3, 0, "distance", cm, distanceCm, 0.5f, DISTANCE_ENDS, 2);
}

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BUTTON_PIN, INPUT_PULLUP);
  delay(100);
  sendHello();  // the PC answers with get_state; the fake nodes go out in "state"
}

void loop() {
  readFromPc();
  pollBootButton();
#if MOVE_FAKE_NODES
  static unsigned long lastMove = 0;
  unsigned long now = millis();
  if (now - lastMove >= 20) {
    lastMove = now;
    moveFakeNodes(now);
  }
#endif
}
