> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# firmware/

ESP32 firmware for the base grid.

| Path | What it is |
|---|---|
| [`MESSAGE_FORMAT.md`](MESSAGE_FORMAT.md) | The exact JSON lines the ESP32 sends and receives, with examples and common mistakes. Start here. |
| [`../PROTOCOL.md`](../PROTOCOL.md) | The full protocol: rules, and what the firmware is responsible for (debouncing, calibration, smoothing). |
| [`test_sketch/`](test_sketch/) | A test sketch that needs no nodes. It speaks the real protocol and fakes all four nodes, to check the USB link and the PC app first. |
| `src/` | The real firmware goes here. |

## Uploading the test sketch (Arduino IDE)

1. **Install the board support (once).**
   - In the Arduino IDE, open **Boards Manager**.
   - Search "esp32" and install **esp32 by Espressif Systems**. It was
     checked with version 3.3; any 3.x should work.
2. Open `firmware/test_sketch/test_sketch.ino`.
3. **Pick your board and port.**
   - Board: **Tools → Board → esp32 → ESP32 Dev Module**, or your exact board.
   - Port: **Tools → Port**: `/dev/cu.usbserial-…` or `/dev/cu.usbmodem-…`
     on a Mac, `COM3` (or similar) on Windows.
   - **ESP32-S3 / C3 boards using the native USB port:** set
     **Tools → USB CDC On Boot → Enabled**, or the messages go to the UART
     pins instead of USB.
4. **Upload.**
   - If it hangs at "Connecting...", hold the board's **BOOT** button until
     the upload starts.
5. **Optional check:** open the Serial Monitor at **115200** baud.
   - Press the board's **EN/RST** button: you should see
     `{"t":"hello","fw":"test-0.1","slots":4}`.
   - Type `{"t":"get_state"}` and press Enter: a `state` line comes back.
   - **Then close the Serial Monitor.** Only one program can use the port at
     a time, and the app needs it.
6. Run the app with **`--dry-run`** (see [HANDOFF.md](../HANDOFF.md)).
   The status should say **Connected**, and the four fake nodes appear and
   move.
   - With the example profile, the fake movement would otherwise hold
     W/A/S/D and Space on your computer.

**What the sketch fakes:**
- Slot 0: buttons4. The board's **BOOT** button is △.
- Slot 1: joystick. It circles, rests, and is unplugged for 5 s of every 30 s.
- Slot 2: switch. It flips every 5 s.
- Slot 3: ultrasonic. A hand comes in and goes away.

Set `MOVE_FAKE_NODES` to `0` at the top of the sketch to keep everything
still.

## Rules for the real firmware

- **Everything in MESSAGE_FORMAT.md.** In short: one JSON object per line,
  integers `0`/`1` for buttons and switches, `-1.0`…`1.0` for the joystick,
  `2.0`…`400.0` cm for distance, and send only on change.
- **Nothing else on the serial port:** no debug prints, because the PC
  rejects every non-JSON line. Use a second UART for debugging, or a
  compile-time switch.
- **No mapping logic.** The firmware reports *what happened*; the PC decides
  what it does (keyboard actions live in `node-engine/` and the profiles).
- **Keep slot detection behind a function or class of its own.** The way
  nodes attach and identify themselves may still change.
