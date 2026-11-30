> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# Modular Grid: a modular macro controller

A modular input device built around a base grid driven by an ESP32. The grid
has 4 slots that take swappable input nodes: 4 buttons, a joystick, a switch
and an ultrasonic distance sensor. The ESP32 detects which node is in which
slot and streams what happens to a PC over USB. A desktop app turns that
into keyboard actions, and its GUI shows the grid live and lets you change
what every control does.

**New here? Start with [HANDOFF.md](HANDOFF.md):** setup, the first run, and
the first hardware test.

## Status

**Works (tested with the simulator and automated tests):**
- **The engine** (`node-engine/`):
  - the protocol;
  - mapping to keyboard actions: tap, hold, type text, macros, joystick
    directions, distance zones and steps;
  - every safety path that releases held keys (unplugging, disconnecting,
    switching profiles, quitting, panic).
- **The one-command app** (`python -m app`): the engine, a local server and
  the GUI together.
- **The GUI:**
  - a live view of the grid, with hot-swapping;
  - click any control to assign its action; changes save automatically and
    are checked by the engine.
- **The simulator** (`--sim`): a fake grid you drive from the terminal.
- **Tests:** 762 engine/server tests, 109 GUI tests, 2 end-to-end tests.

**Written but not yet tried on real hardware:**
- The USB serial connection: auto-detect, reconnecting, releasing keys when
  the cable is pulled. It has been tested against simulated serial ports
  only.
- The ESP32 test sketch (`firmware/test_sketch/`). It compiles for the
  ESP32, but hasn't been run on a board yet.
- Windows support. The code and docs cover it, but it hasn't been run.

**Not done yet:**
- The real node firmware (`firmware/src/`).
- A Settings screen and profile manager in the GUI.
- See [HANDOFF.md, "Known limitations"](HANDOFF.md#8-known-limitations).

**Stretch goal:** MIDI output, alongside keyboard output.

## Getting started

From the repo root, with Python 3.11+:

```
python3 -m venv node-engine/.venv
node-engine/.venv/bin/python -m pip install -r node-engine/requirements.txt
node-engine/.venv/bin/python -m app --sim --dry-run
```

The GUI opens in your browser. At the `grid>` prompt, type `add 0 buttons4`.
For Windows commands and the full walkthrough, see [HANDOFF.md](HANDOFF.md).

## Repository layout

| Folder | Purpose |
| --- | --- |
| [`firmware/`](firmware/) | ESP32 code: a test sketch now, the real firmware later. [MESSAGE_FORMAT.md](firmware/MESSAGE_FORMAT.md) has the exact JSON lines. |
| [`node-engine/`](node-engine/) | The engine, with no UI: receives events, tracks slots, remaps to keyboard actions, and serves the local API for the GUI. Also has the simulator. |
| [`gui/`](gui/) | The GUI (React). It ships prebuilt in `gui/prebuilt/`, so Node.js is only needed to change it. |
| [`app/`](app/) | `python -m app`: starts the engine, server and GUI together. |
| [`profiles/`](profiles/) | The example profile, copied to your profiles folder on first run. |
| [`hardware/`](hardware/) | CAD files, schematics, wiring diagrams and the bill of materials (to come). |
| [`PROTOCOL.md`](PROTOCOL.md) | The ESP32 ↔ PC protocol. |

## Data flow

```
 +-----------+     +------------------+   USB    +------------------+
 |   Nodes   | --> |  Grid / ESP32    | -------> |   node-engine    |
 | (buttons, |     |  (firmware/)     |  JSON    |  slot state,     |
 |  joystick,|     |  slot detection, |  lines   |  remapping,      |
 |  switch,  |     |  input reading   |          |  local server    |
 |  distance)|     +------------------+          +------------------+
 +-----------+                                      |            |
                                                    v            v
                                              +----------+  +----------+
                                              | keyboard |  |   GUI    |
                                              |  output  |  | (gui/)   |
                                              +----------+  +----------+
```

## Dependency rule

`gui` depends on `node-engine`. **`node-engine` must never depend on `gui`.**
The engine must be fully usable on its own (headless). The GUI only
displays state and edits profiles; it never sends keystrokes itself.
