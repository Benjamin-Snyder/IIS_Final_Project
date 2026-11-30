# Handoff

## Setup (once)

You need Python 3.11 or newer. The Python built into macOS (3.9) is too old.
Node.js isn't needed: the GUI comes prebuilt.

```
git clone https://github.com/Benjamin-Snyder/IIS_Final_Project.git
cd IIS_Final_Project
git switch gui
python3 -m venv node-engine/.venv
node-engine/.venv/bin/python -m pip install -r node-engine/requirements.txt
```

On Windows, use `py -3` instead of `python3`, and
`node-engine\.venv\Scripts\python` instead of `node-engine/.venv/bin/python`
(here and in every command below).

## Run it

Run these from the repo folder. The GUI opens in your browser at
http://127.0.0.1:8737.

| Command | What it does |
|---|---|
| `node-engine/.venv/bin/python -m app --sim --dry-run` | Fake grid, no hardware. Type `add 0 buttons4`, `press 0 1`, `release 0 1`, or `help` at the `grid>` prompt. |
| `node-engine/.venv/bin/python -m app --dry-run` | Real grid, found automatically |
| `node-engine/.venv/bin/python -m app --port COM3 --dry-run` | Real grid on a specific port |

Leave out `--dry-run` to press real keys. Stop with `quit` or Ctrl+C;
every held key is released.

To change what a control does, click it in the GUI. It saves by itself.

## Good to know

- **`--dry-run` presses no keys.** Use it until you're sure things work. The
  example profile takes screenshots, opens Spotlight and holds W/A/S/D.
- **Close the Arduino Serial Monitor** before starting the app. Only one
  program can use the port.
- **The firmware must only send JSON lines on the serial port.** No debug
  prints. The exact format is in
  [firmware/MESSAGE_FORMAT.md](firmware/MESSAGE_FORMAT.md).
- **The test sketch:** [firmware/test_sketch](firmware/test_sketch) fakes all
  four nodes. Use it to check the USB connection before real nodes are
  wired up (see [firmware/README.md](firmware/README.md)).
- **Profiles** are saved in `~/.modular-grid/` (Windows:
  `%APPDATA%\modular-grid\`).
- **Real keys on a Mac:** turn on the terminal app you use (Terminal, iTerm
  or VS Code) under System Settings → Privacy & Security → Accessibility.
  Then quit it with Cmd+Q and reopen it. Without that, no keys are sent; the
  app prints a warning when this happens.
- **If a key gets stuck,** press **Panic** in the GUI.
- **Feel settings** (joystick deadzone, distance zones) were tuned on the
  simulator. Change them per control in the GUI if real hardware feels off.
- **Windows hasn't been tested yet.**

## When something goes wrong

Run with a log, then send the file with a short note on what you did, what
you expected, and what happened:

```
node-engine/.venv/bin/python -m app --dry-run --raw-log logs/problem.txt
```

The log shows every line the ESP32 sent and every key the app pressed.

| Problem | Fix |
|---|---|
| "no ESP32 found" | Use a USB **data** cable. On Windows, install the CP210x or CH340 driver. |
| "found 2 boards…" | Unplug one, or use `--port` |
| "in use by another program" | Close the Arduino Serial Monitor |
| "Failed building wheel for pyobjc-core" during install | Python is too old. Install 3.11+, delete `node-engine/.venv`, and redo setup. |
| Nothing happens when you press a node | Check the log. Lines marked "rejected" are wrong JSON; compare them with MESSAGE_FORMAT.md. |
