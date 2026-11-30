# Handoff: getting the Modular Grid running

This is for teammates seeing the code for the first time. It takes you from
a fresh clone to the app running on the simulator. It then walks through
plugging in the real hardware, one piece at a time.

**What it is:** an ESP32 "grid" with 4 slots. You plug input nodes into the
slots (4 buttons, a joystick, a switch, an ultrasonic distance sensor). The
ESP32 sends what happens over USB as JSON lines. The app on the PC turns that
into keyboard actions, and its GUI shows the grid live and lets you change
what each control does.

```
nodes → ESP32 (firmware/) → USB serial → engine (node-engine/) → keyboard
                                               ↕
                                    GUI in your browser (gui/)
```

**You don't need:** Node.js, npm, or a build step. The GUI comes prebuilt in
`gui/prebuilt/` and the app serves it.

**Contents:**

1. [Setup](#1-setup-once)
2. [First run, with the simulator](#2-first-run-with-the-simulator)
3. [Everyday use](#3-everyday-use)
4. [First hardware test](#4-first-hardware-test)
5. [Troubleshooting](#5-troubleshooting)
6. [Reporting a problem](#6-reporting-a-problem)
7. [Windows](#7-windows)
8. [Known limitations](#8-known-limitations)
9. [Where things are](#9-where-things-are)

---

## 1. Setup (once)

You need **Git** and **Python 3.11 or newer**. The Python check is
different per system:

| System | Check | If it's missing or older than 3.11 |
|---|---|---|
| macOS | `python3 --version` | Install 3.12 or newer from [python.org](https://www.python.org/downloads/), or run `brew install python@3.12` (then use `python3.12` below). The Python that comes with macOS is 3.9: too old. |
| Windows | `py --version` | Install from [python.org](https://www.python.org/downloads/). On the installer's first page, tick **"Add python.exe to PATH"**. |

### Get the code

```
git clone https://github.com/Benjamin-Snyder/IIS_Final_Project.git
cd IIS_Final_Project
git switch gui
```

`git switch gui` is only needed until the `gui` branch is merged into `main`.

### Install

Run this **from the repo root** (the `IIS_Final_Project` folder). It creates
the Python environment in `node-engine/.venv` and installs everything the
app needs.

**macOS / Linux:**

```
python3 -m venv node-engine/.venv
node-engine/.venv/bin/python -m pip install -r node-engine/requirements.txt
```

**Windows (PowerShell or Command Prompt):**

```
py -3 -m venv node-engine\.venv
node-engine\.venv\Scripts\python -m pip install -r node-engine\requirements.txt
```

- If `python3` on your Mac is older than 3.11, use `python3.12` (or
  whichever you installed) in the first command.
  - **Check it** with `node-engine/.venv/bin/python --version`: it must say
    3.11 or newer.
  - If not, delete `node-engine/.venv` and make it again with the newer
    Python.
- A pip notice like `A new release of pip is available` is harmless; ignore
  it.
- You never need to "activate" the environment. Every command in this file
  calls its Python directly.
- To run the test suite too (optional, about 30 s), install the test tools
  and run it:

  ```
  node-engine/.venv/bin/python -m pip install -r node-engine/requirements-dev.txt
  node-engine/.venv/bin/python -m pytest -q node-engine/tests
  ```

  It should end with `762 passed`. On Windows, use
  `node-engine\.venv\Scripts\python` in both commands.

---

## 2. First run, with the simulator

No hardware needed. From the repo root:

**macOS / Linux:**

```
node-engine/.venv/bin/python -m app --sim --dry-run
```

**Windows:**

```
node-engine\.venv\Scripts\python -m app --sim --dry-run
```

You should see:

```
Modular Grid
  open:     http://127.0.0.1:8737   (built GUI)
  profile:  Default (default.json)
  output:   DRY-RUN (no keys are pressed)
  grid:     simulated grid
  profiles and settings: /Users/you/.modular-grid
  Ctrl+C or quit to stop (every key is released)

Fake grid. Type 'help' for commands, 'quit' to exit.
grid>
```

- **The GUI opens in your browser by itself.** If it doesn't, open
  http://127.0.0.1:8737. The top bar should say **Simulated** with a green
  dot, and the grid is empty.
- **`--dry-run` means no real keys are pressed.** Actions only show in the
  GUI ("Last action" at the bottom) and in the terminal. Keep it on until
  section 4, step 5.

At the `grid>` prompt, type these one at a time and watch the browser:

| Type | You should see |
|---|---|
| `add 0 buttons4` | The Buttons node drops into slot 0, with labels like "Triangle: Tap ⌘⇧4" |
| `press 0 1` then `release 0 1` | ○ turns orange and dips; the bottom bar shows "Holding ⇧ Shift" until the release |
| `add 1 joystick` then `joy 1 0.8 0` | The stick moves right, and the right arrow and the "Right" row light up |
| `add 2 switch` then `switch 2 on` | The switch lever slides to On and stays there |
| `add 3 ultrasonic` then `dist sweep 3 60 5 2` | The distance gauge fills as the "hand" comes closer, and the matching zone row lights up |
| `remove 0` | The Buttons node lifts out; the slot says "Plug in a node" |
| `help` | Every command |

Now click any control, either on the drawing or its label. A panel opens on
the right where you can change what it does. It saves by itself; the panel's
footer says **Saved**.

Type `quit` (or press Ctrl+C) to stop. Every held key is released.

---

## 3. Everyday use

```
node-engine/.venv/bin/python -m app [options]      (Windows: node-engine\.venv\Scripts\python -m app [options])
```

| Option | What it does |
|---|---|
| *(none)* | Use the real grid, auto-detected. Works if exactly one ESP32 is plugged in. |
| `--port PORT` | Use the real grid on this port: `/dev/cu.usbserial-0001` (Mac), `COM3` (Windows) |
| `--sim` | The fake grid. You type its commands in the terminal. |
| `--dry-run` | Show actions but press no keys |
| `--raw-log [FILE]` | Log every line to and from the grid, with timestamps: in the terminal, or appended to FILE (for example `logs/session.txt`) |
| `--profile FILE` | Start with this profile (from the profiles folder) |
| `--profiles-dir DIR` | Keep profiles somewhere else |
| `--http-port N` | Serve the GUI on another port (default 8737) |
| `--no-browser` | Don't open the browser |

**Profiles** live in your profiles folder:
- macOS/Linux: `~/.modular-grid/`
- Windows: `%APPDATA%\modular-grid\`

The folder is created on the first run, with a copy of
`profiles/default.json`. The GUI edits the active profile and saves it there.
To make a second profile, copy `default.json` in that folder to a new name;
it then appears in the GUI's **Profile** menu. Everything a profile can do is
in [node-engine/README.md, "Profile format"](node-engine/README.md#profile-format).

**What the example profile does.** This matters once real keys are on.

| Control | Action |
|---|---|
| △ Triangle | Tap ⌘⇧4 (the macOS screenshot tool) |
| ○ Circle | Hold Shift while pressed |
| ✕ Cross | Type "Hello from the grid!" |
| □ Square | Macro: ⌘Space, wait, type "Terminal", Enter (opens Terminal on a Mac) |
| Joystick | Holds A/D (left/right) and W/S (up/down); click taps Space |
| Switch | Taps Mute when turned on, and again when turned off |
| Ultrasonic | Holds Space under 10 cm; taps Play/Pause between 10 and 30 cm |

**Panic** (top right) releases every key the app is holding.

---

## 4. First hardware test

Work through these **in order**. Each step adds a little more hardware, so
when something fails you know which piece did it.

**For every step:**
- **Start the app with a raw log.** If something goes wrong, the log is what
  shows what the board actually sent.

  ```
  node-engine/.venv/bin/python -m app --dry-run --raw-log logs/step1.txt
  ```

  (On Windows use `node-engine\.venv\Scripts\python`.)
- The log is written to `logs/` in the repo, which git ignores.
- To watch it live, in a second terminal:
  - macOS/Linux: `tail -f logs/step1.txt`
  - Windows PowerShell: `Get-Content logs\step1.txt -Wait`
- **Log line markers:**

  | Marker | Meaning |
  |---|---|
  | `<` | from the ESP32 |
  | `>` | to the ESP32 |
  | `#` | connection change |
  | `!` | an action fired, or the held keys changed |

- The exact lines the firmware should send are in
  [firmware/MESSAGE_FORMAT.md](firmware/MESSAGE_FORMAT.md).

### Step 1: the ESP32 alone, with the test sketch

**Do:**
1. Upload `firmware/test_sketch` (instructions in
   [firmware/README.md](firmware/README.md)). Close the Arduino Serial Monitor.
2. Plug the board in.
3. Run the app with `--dry-run --raw-log logs/step1.txt` and no `--port`.

**When it works:**
- **Terminal:** the startup list shows the board, then a connected line:

  ```
  serial ports:
    /dev/cu.usbserial-0001       looks like an ESP32 (Silicon Labs CP210x)
  14:02:11 grid connected: /dev/cu.usbserial-0001 (fw test-0.1, 4 slots)
  ```

- **GUI:**
  - The top bar says **Connected** with a green dot and `test-0.1`.
  - Four nodes appear and move by themselves:
    - the stick circles;
    - the switch flips every 5 s;
    - the distance gauge fills and empties;
    - the joystick disappears for 5 s every 30 s and comes back.
  - Pressing the board's **BOOT** button lights △.
- **Raw log:**

  ```
  < {"t":"hello","fw":"test-0.1","slots":4}
  > {"t":"get_state"}
  < {"t":"state","nodes":[{"slot":0,"node":"buttons4",...}, ...]}
  < {"t":"input","slot":1,"control":0,"kind":"axis","value":0.312}
  ```

  A few garbled lines right after connecting are normal: the ESP32's boot
  messages.

**If not:**

| What you see | Most likely cause |
|---|---|
| "no USB serial device is plugged in" | A charge-only USB cable (try another), or on Windows a missing CP210x/CH340 driver |
| "… is in use by another program" | The Arduino Serial Monitor is still open: close it |
| "found 2 boards that look like an ESP32" | Unplug the other one, or use `--port` |
| Connected, but it says **Waiting for the grid** and no `<` lines arrive | The sketch isn't running: press the board's EN/RST button. On an ESP32-S3/C3, set **USB CDC On Boot: Enabled** and upload again. |
| `<` lines arrive but are all "rejected" garbage | Wrong baud rate in the sketch: it must be 115200 |

### Step 2: each real node, one at a time, in slot 0

**Do:**
1. Upload the real firmware.
2. Plug **one** node into **slot 0**.
3. Run with `--dry-run --raw-log logs/step2-<node>.txt`.

**Every node, when it works:**
- Plugging it in gives one `< {"t":"added","slot":0,...}` line, and the node
  appears in slot 0.
- When you don't touch it, **no** `<` lines arrive.

#### buttons4

**Do:** press each button, one at a time.

**When it works:**
- **△ top, ○ right, ✕ bottom, □ left** light up in the matching positions
  on the drawing.
- Each press is exactly two lines: `value":1` on press, `value":0` on
  release, with `control` 0, 1, 2, 3 for △ ○ ✕ □.

**If not:**

| What you see | Most likely cause |
|---|---|
| The wrong symbol lights up | Button order in the firmware: control 0 must be △ (top), 1 ○ (right), 2 ✕ (bottom), 3 □ (left) |
| Several 1/0 lines per press | Debouncing is missing |
| Lines say "rejected" | `1.0` or `true` instead of `1` (see the common mistakes in MESSAGE_FORMAT.md) |

#### joystick

**Do:** leave it alone, then push it fully left, right, up and down, then
press it in.

**When it works:**
- **At rest:** the stick is centred, the heading reads `X 0.00 Y 0.00`, and
  no lines stream.
- **Left:** the stick moves left, the ← arrow lights up, and X reaches
  **−1.00**.
- **Right:** X reaches **1.00**.
- **Up:** Y reaches **−1.00** (up is negative).
- **Down:** Y reaches **1.00**.
- **Pressing it in** gives Click (control 2) as `1`/`0`.

**If not:**

| What you see | Most likely cause |
|---|---|
| Lines keep streaming at rest, or it isn't 0.00 | Centre calibration or the small firmware deadzone is missing |
| A direction is reversed | Invert that axis in the firmware |
| Never reaches ±1.00 | Scale each side of the centre separately |
| Values like `2048`, "rejected" | Raw ADC values are being sent; convert them to −1…1 |

#### switch

**Do:** flip it on, wait, flip it off.

**When it works:**
- The lever slides to **On** and **stays** there.
- One line with `value":1`, then nothing until you flip it off (`value":0`).

**If not:**

| What you see | Most likely cause |
|---|---|
| Shows On when it's physically off | Invert it in the firmware |
| Several lines per flip | Debounce it |

#### ultrasonic

**Do:** hold your hand still at about 20 cm, move it slowly in and out, then
take it away.

**When it works:**
- The heading shows a sensible number (about 20 cm) and the gauge fills to
  match.
- With your hand away it says **No hand** (the value is 400).
- With your hand held still, the number barely changes, and lines arrive
  only when you move.

**If not:**

| What you see | Most likely cause |
|---|---|
| The number jumps around with a still hand | Smoothing is missing (use the median of 5 readings) |
| Always 400 / No hand | Trig/echo wiring, or the sensor needs 5 V |
| `0` or negative values, "rejected" | An echo timeout must send `400.0` |

### Step 3: each node in every slot

**Do:** move each node through slots 0, 1, 2 and 3, unplugging and
replugging it each time.

**When it works:**
- The node appears in **that** slot on the drawing.
- The raw log shows `removed` with the old slot, then `added` with the new
  slot.

**If not:**

| What you see | Most likely cause |
|---|---|
| It appears in the wrong slot | Slot detection in the firmware |
| Nothing happens on unplugging | A missing `removed` |

### Step 4: all four nodes at once, with hot-swapping

**Do:**
1. Plug in all four nodes.
2. Hold a button down and unplug that node while you're still holding it.
3. Plug it back in.
4. Unplug the USB cable for a few seconds, then plug it back in.

**When it works:**
- All four nodes appear.
- Unplugging a node while holding its button: the node disappears and the
  bottom bar says **Holding No keys**.
- Plugging it back in: it reappears.
- Unplugging the USB cable: the grid dims and says "Grid unplugged.
  Reconnecting…". The terminal says `grid reconnecting`.
- Plugging the USB cable back in: it reconnects by itself and the grid is
  live again.

**If not:**

| What you see | Most likely cause |
|---|---|
| A node is missing | Check `state` in the raw log: every attached node must be in it |
| It doesn't reconnect | The board didn't send `hello` after the reset. Press EN/RST to check. |

### Step 5: real keystrokes

**Do:**
1. Stop the app, then start it **without** `--dry-run`:

   ```
   node-engine/.venv/bin/python -m app --raw-log logs/step5.txt
   ```

2. Check the terminal does **not** print a "macOS hasn't allowed this app to
   press keys" WARNING. If it does, see [Troubleshooting](#5-troubleshooting).
3. Open a text editor (TextEdit, Notepad) and click into it.

**When it works:**
- **✕** types `Hello from the grid!`.
- **Holding ○** and typing on your real keyboard gives CAPITALS.

**No key may stay stuck.** Each of these releases everything:
1. Hold ○ and unplug the buttons node.
2. Hold ○ and unplug the USB cable.
3. Hold ○ and switch profiles in the GUI's Profile menu. You need a second
   profile for this: copy `default.json` to `test.json` in the profiles
   folder first.
4. Hold ○ and press Ctrl+C in the terminal.

After each one:
- The bottom bar says **Holding No keys**.
- The raw log ends with `! keys held: none`.
- Typing on the real keyboard gives lowercase again.

**Careful:** with the example profile, △ starts a screenshot, □ opens
Terminal, the joystick holds W/A/S/D, and a hand near the ultrasonic holds
Space. Click into the editor before you touch them.

**If not:**

| What you see | Most likely cause |
|---|---|
| Nothing is typed | The Accessibility permission (macOS), or the editor didn't have focus |
| A key stays stuck | Press **Panic** in the GUI, or press and release that key on the real keyboard. Then send the raw log (section 6). |

---

## 5. Troubleshooting

The app's messages say what's wrong. This table explains each one.

| Message (terminal or GUI) | What to do |
|---|---|
| `no ESP32 found yet: no USB serial device is plugged in…` | Plug the board in with a **data** cable; some cables only charge. On Windows, install the USB driver for your board's chip ([CP210x](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers) or [CH340](https://www.wch-ic.com/downloads/CH341SER_EXE.html)). |
| `no ESP32 found yet. … it may be one of: …; restart with --port NAME` | A serial device is plugged in, but it isn't a USB chip the app recognises. If it's your board, start with `--port` and that name. |
| `found 2 boards that look like an ESP32 (…). Unplug the extra one, or restart with --port …` | Exactly what it says. |
| `… is in use by another program. Close the Arduino Serial Monitor…` | Only one program can use a serial port. Close the Arduino IDE's Serial Monitor (or PlatformIO's monitor, or a second copy of this app). The app reconnects by itself. |
| `… doesn't exist (unplugged, or the wrong name?). Ports seen now: …` | The `--port` name is wrong, or the board is unplugged. Use a name from the list. On Windows the COM number can change after replugging, so leave out `--port` to auto-detect. |
| `WARNING: macOS hasn't allowed this app to press keys…` | Open **System Settings → Privacy & Security → Accessibility** and turn on the app you run this from (Terminal, iTerm, or **Visual Studio Code** for VS Code's terminal). Use **+** if it isn't listed. Then **quit that app with Cmd+Q**, reopen it, and start again. Until you do, keys are silently not sent, even though the GUI shows actions firing. |
| `no permission to open /dev/ttyUSB0…` (Linux) | `sudo usermod -aG dialout $USER`, then log out and back in. |
| `couldn't start the web server on 127.0.0.1:8737` | The app is probably already running in another terminal: stop it there. Or use `--http-port 8738`. |
| `This app needs Python 3.11 or newer` | See [Setup](#1-setup-once): make the environment with a newer Python (delete `node-engine/.venv` first). |
| `pip install` fails with `Failed building wheel for pyobjc-core` (or another package) | Your Python is too old: almost always macOS's built-in 3.9. Install 3.11+ (see [Setup](#1-setup-once)), delete `node-engine/.venv`, and make it again. |
| `refusing to start: bad profile …` | A profile file in the profiles folder has a mistake; the message names the field. Fix it, or start with `--profile` and another file. |
| `ModuleNotFoundError: No module named 'fastapi'` (or another module) | The install step didn't run in this environment. Run the `pip install` line from [Setup](#1-setup-once) again. |
| The browser page says **Connecting to the engine** forever | The app isn't running, or it's on another `--http-port`. |
| Keys go to the wrong window | Keys go to whichever window has focus. Click into the target app first. |
| A key seems stuck | **Panic** in the GUI. Or press and release that key on the real keyboard. Quitting the app always releases everything. |

---

## 6. Reporting a problem

1. **Reproduce it with a raw log**, using a new file name:

   ```
   node-engine/.venv/bin/python -m app --dry-run --raw-log logs/problem-buttons.txt
   ```

   Leave out `--dry-run` if the problem is with real keys.
2. **Send** (in a message or an issue):
   - **What you did:** the steps, in order, such as "plugged buttons4 into
     slot 2, pressed ✕ twice".
   - **What you expected to happen.**
   - **What happened instead.** Include a screenshot of the GUI if it shows
     the problem, and the terminal output.
   - **The raw log file** from `logs/`. It records every line both ways,
     the connection changes and the keys pressed, with timestamps.
     - It also contains any text your profile's "Type" actions typed.
     - Glance through it before sending if a profile types anything private.
     - The file is readable only by you.
   - **Your setup:** your OS (macOS/Windows and version), the ESP32 board,
     which firmware (and its version, the `fw` in `hello`), and which nodes
     are in which slots.

---

## 7. Windows

The code is written to work on Windows, but **it hasn't been tested there
yet**. What's different:

- **Commands:**
  - `node-engine\.venv\Scripts\python` instead of `node-engine/.venv/bin/python`.
  - `py -3` instead of `python3`.
  - Backslashes in paths.
- **Serial ports** are named `COM3`, `COM4`, …
  - **Auto-detect** (no `--port`) finds the board by its USB chip.
  - **The COM number can change** when you replug, so prefer auto-detect
    over a fixed `--port`.
  - **Drivers:** most ESP32 boards need a driver installed once. That's
    CP210x or CH340, depending on the chip printed near the USB socket (see
    [Troubleshooting](#5-troubleshooting)).
  - **"Access is denied"** when opening the port usually means another
    program has it. The app reports that as "in use by another program".
- **Profiles** are in `%APPDATA%\modular-grid\`. Paste that into the
  Explorer address bar to open it.
- **Key permissions:** none needed. Keys are sent straight away.
- **⌘ (cmd) is the Windows key.**
  - The example profile was written on a Mac, so on Windows △ presses
    Win+Shift+4 and □ presses Win+Space.
  - Change those to `ctrl` combos in the GUI if you need them.
  - ✕ (type text) and ○ (hold Shift) behave the same everywhere, so use
    those for hardware step 5.
- **Live mode** (`sim/live.py`, which turns your keyboard into a fake grid)
  is macOS only. Everything else, including `--sim`, is meant to work on
  Windows.

If something Windows-specific breaks, report it as in section 6 and
mention it's Windows.

---

## 8. Known limitations

- **Only tested with the simulator.** The serial code has been tested
  against simulated serial ports, never a real ESP32. Section 4 is the first
  real test.
- **Feel settings were tuned in the simulator.** Real nodes are noisier, so
  the joystick deadzone, ultrasonic hysteresis and step sizes may need
  retuning.
  - Per control, change them in the GUI panel.
  - To change the defaults for every mapping, see
    [node-engine/README.md, "Feel settings"](node-engine/README.md#feel-settings-tuning).
- **No Settings screen or profile manager in the GUI yet.** The gear icon is
  disabled. Instead:
  - Choose the serial port with `--port` (or auto-detect).
  - Turn dry run on with `--dry-run`.
  - Manage profiles as files in the profiles folder: create, rename or
    delete them there, and switch between them in the GUI's Profile menu.
- **Windows hasn't been tested** (section 7). **Live mode is macOS only.**
- **The example profile is Mac-oriented** (⌘ shortcuts, Spotlight).
- **Some apps ignore simulated keys:** password fields, macOS's "Secure
  Keyboard Entry" in Terminal, and some games.
- **One grid at a time,** with 4 slots and these node types: buttons4,
  joystick, switch, ultrasonic (and a knob used only for testing). A new
  node type needs adding to `node-engine/protocol/catalog.py`. It works in
  the GUI straight away with a plain drawing (see
  [gui/README.md](gui/README.md#adding-a-node-types-drawing)).
- **The test sketch checks the USB link and the app, not the nodes.**

---

## 9. Where things are

| Path | What |
|---|---|
| [`PROTOCOL.md`](PROTOCOL.md) | The ESP32 ↔ PC protocol: rules and firmware responsibilities |
| [`firmware/MESSAGE_FORMAT.md`](firmware/MESSAGE_FORMAT.md) | The exact JSON lines, with examples and common mistakes |
| [`firmware/`](firmware/) | The test sketch; the real firmware goes in `firmware/src/` |
| [`app/`](app/) | `python -m app`: starts the engine, the local server and the GUI together |
| [`node-engine/`](node-engine/README.md) | The engine: protocol, mapping, keyboard output, local server. Also has the profile format and tuning docs. |
| [`node-engine/sim/`](node-engine/sim/README.md) | The simulator (fake grid), scenarios, live mode |
| [`gui/`](gui/README.md) | The GUI source. You only need it to change the GUI (that needs Node.js 22.12+). Its look is defined in `gui/DESIGN.md`. |
| [`profiles/default.json`](profiles/default.json) | The example profile, copied to your profiles folder on first run |
