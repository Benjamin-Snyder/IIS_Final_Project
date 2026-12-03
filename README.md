demo link: https://www.youtube.com/watch?v=vDF_Cr6IBWA 

# Modular Grid

A modular macro controller. You plug input nodes into a small grid and
choose what each one does on your computer, such as pressing a shortcut,
typing text or running a macro.

## What it is

The grid has **3 slots**. Each slot takes one of the following swappable node:

| Node | What you do with it |
|---|---|
| **Buttons** | Press any of 4 buttons (△ ○ ✕ □) |
| **Joystick** | Push in a direction, or click it |
| **Switch** | Flip it on or off |
| **Ultrasonic sensor** | Move your hand closer or farther away |

**Any node can go in any slot.** Plug a node in and it shows up in the GUI right
away. You can swap nodes while everything is running.

**How it works:**

1. An **ESP32** in the grid receives input from each node via ESP-NOW.
2. The nodes each contain a XIAO ESP32S3, with an antenna to commuicate wirelessly
3. Plugging a node into the hub provides power, alternatively some nodes may have their own battery, and pluggging them into the hub will charge them.
4. The main **ESP32** converts these raw inputs to JSON and sends these inputs to the computer over **USB**.
5. The **app** on the computer turns that into **key presses**, using a
   *profile* that says what each control does.
6. A **GUI** in your browser shows the grid live: nodes appear when you plug
   them in, and controls light up when you use them. Click any control to
   change what it does.

```
nodes → ESP32 → USB → app on your computer → key presses
                            ↕
                     GUI in your browser
```

**What a control can do:**
- tap a shortcut, like ⌘C;
- hold a key down while it's pressed;
- type text;
- run a macro: several steps in a row.

The joystick and the distance sensor can trigger different actions per
direction, or per distance zone.

## How to run it

You need **Python 3.11 or newer**. (The Python built into macOS is too old;
get a newer one from [python.org](https://www.python.org/downloads/).)

**1. Set up (once).** In the project folder:

```
python3 -m venv node-engine/.venv
node-engine/.venv/bin/python -m pip install -r node-engine/requirements.txt
```

**2. Start the app.**

With the grid plugged in over USB:

```
node-engine/.venv/bin/python -m app
```

Without hardware, using a simulated grid:

```
node-engine/.venv/bin/python -m app --sim
```

The GUI opens in your browser at **http://127.0.0.1:8737**. With `--sim`,
type commands in the terminal to fake the hardware: for example
`add 0 buttons4`, then `press 0 1`. Type `help` for all of them.

**3. Stop it** with `quit` or Ctrl+C. Any key the app is holding is released.

**Useful options:**

| Option | What it does |
|---|---|
| `--dry-run` | Shows actions in the GUI without pressing real keys (good for testing) |
| `--port COM3` | Use a specific USB port, if auto-detect doesn't find the grid |

**On Windows,** use `py -3` instead of `python3`, and
`node-engine\.venv\Scripts\python` instead of `node-engine/.venv/bin/python`.

**On a Mac,** the first time you use real keys, allow your terminal app (or
VS Code) under **System Settings → Privacy & Security → Accessibility**,
then restart it.

## Using it

- **Change a control:** click it in the GUI and pick an action. It saves by
  itself.
- **Profiles:**
  - Profiles are saved in `~/.modular-grid/` (Windows:
    `%APPDATA%\modular-grid\`).
  - Switch between them with the **Profile** menu.
  - To make a new one, copy a file in that folder and give it a new name.
- **Stuck key?** Press **Panic** in the GUI.

## Project folders

| Folder | What's in it |
|---|---|
| `firmware/` | ESP32 code, and the message format it uses |
| `node-engine/` | The app's engine: reads the grid and presses keys |
| `gui/` | The browser GUI (already built, so you don't need Node.js) |
| `app/` | Starts everything with one command |
| `profiles/` | The example profile |

**More detail:**
- [HANDOFF.md](HANDOFF.md): tips and troubleshooting.
- [PROTOCOL.md](PROTOCOL.md): how the ESP32 and the computer talk.
- [node-engine/README.md](node-engine/README.md): everything a profile can do.

## Photos

### GUI
| Example Grid | Empty Grid |
| :---: | :---: |
| <img width="400" alt="example grid" src="https://github.com/user-attachments/assets/c2025c11-0864-47e8-be9d-a69ed97dab94" /> | <img width="400" alt="empty grid" src="https://github.com/user-attachments/assets/7c82a37e-0a82-43b7-8abe-fd0c16c850d5" /> |

### Hub
<img width="550" alt="hub" src="https://github.com/user-attachments/assets/b163d7c7-111c-418f-91da-a79e0c3129d7" />

### Progress
| MagPogo Pressfit | Battery & Big Switch |
| :---: | :---: |
| <img width="400" alt="magpogo_pressfit" src="https://github.com/user-attachments/assets/14a25788-5e61-48e2-996e-ddf73a7a5d26" /> | <img width="400" alt="battery_bigswitch" src="https://github.com/user-attachments/assets/ed00ff65-a6d2-42dd-9436-f7eb3cd782bd" /> |

| USB-C Breakout | Connected (Unhoused) |
| :---: | :---: |
| <img height="320" alt="usbc_breakout" src="https://github.com/user-attachments/assets/b8a2c98a-95bf-43f9-9ecf-08673a05f10f" /> | <img height="320" alt="connected_unhoused" src="https://github.com/user-attachments/assets/9fea2e76-cfcc-4ca4-839c-7c2acb023fe8" /> |
