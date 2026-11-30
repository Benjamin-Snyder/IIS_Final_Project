> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# node-engine/

Host-side engine with **no UI**. Runs on the PC.

**Belongs here**
- Receiving and parsing events from the ESP32
- Tracking which node is in which slot
- Node-type definitions (`protocol/catalog.py`)
- Remapping: node input → keyboard actions
- Loading profiles from [`profiles/`](../profiles/)

**Does not belong here**
- Any GUI code or GUI framework dependency. **node-engine must not depend on `gui/`.**
- Firmware → `firmware/`

The engine should be usable on its own (e.g. headless or from a CLI).

For the simulator (the fake grid), see [sim/README.md](sim/README.md).


## Setup

From `node-engine/`:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt

`requirements.txt` has the runtime dependencies: pynput (keyboard output),
FastAPI + uvicorn + websockets (the local server for the GUI) and pyserial
(the real grid). `requirements-dev.txt` adds pytest and httpx. Tests and
`--dry-run` never press a key.

### macOS permissions (required for real key output)

pynput sends keys as synthetic keyboard events, which macOS only allows from
apps you have approved. Open **System Settings → Privacy & Security →
Accessibility** and enable the terminal app you run the engine from
(Terminal, iTerm, or VS Code if you use its terminal). If keys still don't
arrive, enable the same app under **Input Monitoring** too. Quit and reopen
the terminal after changing either setting.

**Without this permission there's no error: keys just silently don't
send.** The engine checks at startup and prints a WARNING if Accessibility
isn't granted.

**Live mode** (`sim/live.py`) needs **both** Accessibility and Input
Monitoring, and refuses to start without them. To grant them:

1. Open **System Settings → Privacy & Security → Input Monitoring**.
2. Turn on the app you run it from: Terminal, iTerm, or Visual Studio Code.
   If it isn't listed, click **+** and add it from Applications.
3. Do the same under **System Settings → Privacy & Security → Accessibility**.
4. Fully quit that app with **Cmd+Q** and reopen it. Permissions only take
   effect after a restart.


## Running

Run from `node-engine/`. Add `--profile` to either sim entry point:

    # interactive fake grid, printing what WOULD be pressed
    .venv/bin/python sim/interactive.py --profile default.json --dry-run

    # same, but pressing real keys
    .venv/bin/python sim/interactive.py --profile default.json

    # play a scenario file
    .venv/bin/python sim/run_scenario.py sim/scenarios/demo.txt --profile default.json --dry-run

    # live mode: YOUR KEYBOARD is the grid, so you can feel the mappings (macOS)
    .venv/bin/python sim/live.py --profile default.json            # real key output
    .venv/bin/python sim/live.py --profile default.json --dry-run  # nothing pressed

Live mode's keys, its pause hotkey, and how it avoids a feedback loop are
described in [sim/README.md](sim/README.md#live-mode).

- `--profile FILE`: a bare filename such as `default.json` is read from the
  repo's [`profiles/`](../profiles/) folder. Anything with a directory in it
  (`./mine.json`, `~/x/mine.json`) is used as a normal path.
- `--dry-run`: actions are printed as `[dry-run] tap cmd+shift+4` lines and
  no key is pressed. It requires `--profile`.
- Without `--profile`, the sim behaves exactly as before: the plain engine
  stub runs and nothing is remapped.
- Real mode logs each action as `[action] ...`.
- An input with no mapping is logged as `... (unmapped)`.

With a profile loaded, `status` also prints `keys held: ...`, and the
**`panic`** command releases every held key immediately and cancels any queued
or running actions.

If a profile is invalid, the engine **refuses to start** and lists every
problem with the file and the exact JSON path:

    refusing to start: bad profile
    /…/profiles/mine.json: mappings[2].action.keys: unknown key 'comand' (did you mean 'cmd'?)


## Profile format

A profile is one JSON file. Every control on every node can be mapped to
any action. Nothing in the engine is tied to a particular use; the example
below is only an example.

```json
{
  "version": 1,
  "name": "Default",
  "_comment": "Maps the four real nodes in the default layout: slot 0 buttons4, slot 1 joystick, slot 2 switch, slot 3 ultrasonic. The LAST TWO mappings are alternates: they only apply if you plug a different node into that slot (a switch into slot 3, an ultrasonic into slot 2). They exist to demonstrate the second switch mode (hold while on) and the second ultrasonic mode (steps), and the GUI's 'saved mapping for another node type' note. Delete them if you don't need them.",
  "mappings": [
    { "slot": 0, "node": "buttons4", "control": 0,
      "action": { "type": "tap", "keys": "cmd+shift+4" } },

    { "slot": 0, "node": "buttons4", "control": 1,
      "action": { "type": "hold", "keys": "shift" } },

    { "slot": 0, "node": "buttons4", "control": 2,
      "action": { "type": "type", "text": "Hello from the grid!" } },

    { "slot": 0, "node": "buttons4", "control": 3,
      "action": { "type": "macro", "steps": [
        { "tap": "cmd+space" },
        { "delay_ms": 250 },
        { "text": "Terminal" },
        { "tap": "enter" }
      ] } },

    { "slot": 1, "node": "joystick", "control": 0,
      "left":  { "type": "hold", "keys": "a" },
      "right": { "type": "hold", "keys": "d" } },

    { "slot": 1, "node": "joystick", "control": 1,
      "up":   { "type": "hold", "keys": "w" },
      "down": { "type": "hold", "keys": "s" } },

    { "slot": 1, "node": "joystick", "control": 2,
      "action": { "type": "tap", "keys": "space" } },

    { "slot": 2, "node": "switch", "control": 0,
      "on":  { "type": "tap", "keys": "mute" },
      "off": { "type": "tap", "keys": "mute" } },

    { "slot": 3, "node": "ultrasonic", "control": 0,
      "mode": "zones",
      "boundaries": [10, 30],
      "zones": [
        { "type": "hold", "keys": "space" },
        { "type": "tap", "keys": "playpause" },
        null
      ] },

    { "_comment": "Alternate: only used if a switch is plugged into slot 3. Holds shift while the switch is on.",
      "slot": 3, "node": "switch", "control": 0,
      "on": { "type": "hold", "keys": "shift" } },

    { "_comment": "Alternate: only used if an ultrasonic is plugged into slot 2. Moving your hand away turns the volume up, moving it closer turns it down.",
      "slot": 2, "node": "ultrasonic", "control": 0,
      "mode": "steps",
      "closer":  { "type": "tap", "keys": "volumedown" },
      "farther": { "type": "tap", "keys": "volumeup" } }
  ]
}
```

(This is [`profiles/default.json`](../profiles/default.json). It sets no feel
settings, so it uses the tuned defaults; see "Feel settings" below. Its last
two mappings are alternates for a different node in slots 2 and 3, as its
`_comment` explains.)

### Top level

| Field | Required | Meaning |
|---|---|---|
| `version` | yes | must be `1` |
| `name` | no | display name |
| `mappings` | yes | list of mappings |
| `_comment` | no | free text, ignored (allowed on any object, including each mapping) |

Unknown fields are errors, so a typo like `"clockwse"` is caught at load time.

### Mappings

Every mapping has `slot`, `node` and `control` (as in PROTOCOL.md), plus an
optional `label` for a GUI to show.

A mapping only fires when that exact node type is in that slot. The key is
`(slot, node, control)`, so one profile can say "if slot 0 holds a buttons4,
do this; if it holds a joystick, do that". Whatever is plugged in picks its
mapping. If a slot has mappings only for other node types, the engine logs a
warning and ignores that node's input.

The fields a mapping needs depend on the control's **kind**, never on the
node's name. The table of kinds lives in [engine/kinds.py](engine/kinds.py).

| Kind | Controls | Mapped with |
|---|---|---|
| `button` | buttons4 0–3 (△ ○ ✕ □), joystick 2 (click) | `action` |
| `switch` | switch 0 | `on` / `off`, or `on` = hold |
| `axis` | joystick 0 (X), 1 (Y) | one action per direction |
| `distance` | ultrasonic 0 (cm) | `mode`: `steps` or `zones` |
| `knob` | knob 0 (no current hardware) | `mode`: `steps` or `zones` |

**Button controls**

| Field | Meaning |
|---|---|
| `action` | any action type (see below) |

`tap`, `type` and `macro` fire on press, never on release, and holding a
button doesn't repeat. `hold` keeps the keys down for as long as the button
is held.

**Switch controls.** A switch stays on until it's turned off.

| Field | Meaning |
|---|---|
| `on` | action fired when the switch turns on (tap, type or macro), **or** a `hold`: the keys stay down while the switch is on |
| `off` | action fired when it turns off (tap, type or macro). Must be empty when `on` is a hold, because turning off is what releases the keys. |

- Either may be empty (left out, or `null`), but not both.
- A switch that is already on when it's plugged in, or after a reconnect,
  fires nothing and presses nothing until it changes: a hold switch only
  presses its keys after it goes off and on again. The same is true after a
  panic.

**Axis controls** (joystick 0 = X, 1 = Y). Per PROTOCOL.md, X −1.0 is
left and Y −1.0 is up.

| Field | Default | Meaning |
|---|---|---|
| `left` / `right` | | X axis direction actions (at least one) |
| `up` / `down` | | Y axis direction actions (at least one) |
| `deadzone` | `0.3` | a direction activates when \|value\| goes past this |
| `deactivate_at` | `0.2` | it deactivates when \|value\| drops below this (must be < `deadzone`) |

- X and Y are separate mappings, so diagonals (e.g. up + left) work.
- With `hold`, the keys stay down while the direction is active.
- With `tap`, `type` or `macro`, the action fires once each time the direction
  activates.

**Distance controls** (ultrasonic, in cm, 2.0–400.0). `mode` is required.
400.0 means nothing is in front of the sensor ("no hand").

`"mode": "zones"`: you choose where the zones split.

| Field | Default | Meaning |
|---|---|---|
| `boundaries` | | N distances in cm, increasing, strictly between 2 and 400. They split the range into N+1 zones, nearest first. |
| `zones` | | N+1 actions, one per zone, nearest first. `null` = that zone does nothing. |
| `hysteresis` | `1.0` cm (at most ¼ of the narrowest zone) | how far past a boundary the hand must go to change zone |

```json
{ "slot": 3, "node": "ultrasonic", "control": 0, "mode": "zones",
  "boundaries": [10, 30],
  "zones": [ {"type": "hold", "keys": "space"}, {"type": "tap", "keys": "playpause"}, null ] }
```

This reads: under 10 cm, hold space; 10–30 cm, tap play/pause; over 30 cm
(including no hand), nothing.

- Entering a zone fires that zone's action once. If the hand skips over a
  zone, only the zone it lands in fires.
- A `hold` zone keeps its keys down while the hand is in that zone, and
  releases them when it leaves (including when the hand is pulled away, the
  node is removed, or the grid disconnects).
- 400.0 (no hand) belongs to the farthest zone, like any other value.
- A value exactly on a boundary belongs to the zone above it.

`"mode": "steps"`: every few cm of hand movement fires an action.

| Field | Default | Meaning |
|---|---|---|
| `step` | `5.0` cm | how much movement fires one action |
| `closer` | | action for each step closer (value decreasing) |
| `farther` | | action for each step farther (value increasing) |
| `reverse_hysteresis` | `1.0` cm | extra movement needed before the first step in the opposite direction |
| `max_pending` | unlimited | most steps allowed to wait in the queue (`null` = unlimited) |

- **No hand:** a reading of 400.0 fires no steps. The next real reading
  becomes the new starting point, so pulling your hand away from 10 cm
  doesn't fire about 78 "farther" steps.
- Otherwise it works like knob steps (below).

Distance steps can't use `hold`, since a step has no release.

**Knob controls** (no current hardware; kept for testing). `mode` is required.

`"mode": "steps"`

| Field | Default | Meaning |
|---|---|---|
| `step` | `0.05` | how much movement fires one action |
| `clockwise` | | action for each step up (value increasing) |
| `counterclockwise` | | action for each step down |
| `reverse_hysteresis` | `0.015` | extra movement needed before the first step in the opposite direction |
| `max_pending` | unlimited | most steps allowed to wait in the queue for this knob (`null` = unlimited) |

- At least one of `clockwise` and `counterclockwise` is required.
- A fast turn fires several steps from one message.
- Leftover movement carries over to the next step, so a turn is never rounded away.
- The knob's value when it is attached, or after a resync, is a starting
  point, not a movement.

`"mode": "zones"`

| Field | Default | Meaning |
|---|---|---|
| `zones` | | list of N actions (`null` = nothing); 0.0–1.0 is split into N equal zones, lowest first |
| `hysteresis` | `0.035` (at most ¼ of a zone) | how far past a zone's edge the knob must go to leave it |

- Entering a zone fires that zone's action once.
- If a fast turn skips over zones, only the zone it lands in fires.
- Hysteresis stops a knob resting on a boundary from flickering between two zones.

Knob actions can be `tap`, `type` or `macro`. `hold` isn't allowed, because a
step or zone has no "release".

### Actions

| `type` | Fields | Does |
|---|---|---|
| `tap` | `keys` | press the combo, then release it |
| `hold` | `keys` | keep the keys down while the control is active |
| `type` | `text` | type the string |
| `macro` | `steps` | run the steps in order |

Macro steps are objects with exactly one field:

| Step | Example | Does |
|---|---|---|
| `tap` | `{"tap": "cmd+c"}` | press and release a combo |
| `down` | `{"down": "shift"}` | press and keep down |
| `up` | `{"up": "shift"}` | release (it must be down at that point) |
| `text` | `{"text": "hi"}` | type a string |
| `delay_ms` | `{"delay_ms": 100}` | wait (0–60000 ms) |

A macro must release every key it puts `down`, or the profile is refused.

### Behaviour worth knowing

- **Combos** such as `"cmd+shift+4"` are pressed left to right and released
  right to left.
- **Shared keys:** if two sources hold the same key, the key stays down until
  the last one lets go. For example, two buttons can both hold shift, or a
  tap of `shift+a` can happen while a button holds shift. In both cases
  shift stays down until its last holder releases it.
- **Node removed while holding:** its keys are released. The grid sends no
  release or "off" first (PROTOCOL.md Rule 5), so the engine does it.
- **Reconnect / resync:** values from `added` and `state` never fire actions.
  The engine only releases holds that the new snapshot says are no longer
  held. Anything else waits for the next real input.
- **Node removed mid-macro:** a macro that node started is cancelled, and any
  key it put `down` but hadn't released yet is released. The same happens
  when a node is replaced, or is missing after a resync.
- **After a panic,** anything still held stays released until it changes:
  a button or stick until you let go and press or push again, a switch until
  it goes off and on again, a hand until it leaves the hold zone and comes back.
- **Always released:** every held key is released on exit, Ctrl+C, SIGTERM,
  SIGHUP, an uncaught crash, or the `panic` command.


## Feel settings (tuning)

> **Provisional.** These defaults were picked in the simulator. Real hardware
> is noisier than the sim, so expect to re-tune them once the real grid exists.

Every default lives in one place, [engine/defaults.py](engine/defaults.py),
and every setting can be overridden per mapping in a profile.

**How they were tuned:** each joystick and knob band was set to hold ±0.03
noise, the top of what real sticks and knobs are expected to produce, with a
small margin and no more. That keeps the controls feeling direct.
`tests/test_jitter.py` proves each default across many resting positions and
seeds. The ultrasonic's zone hysteresis (1.0 cm) and step size (5 cm) are your
chosen values; its reverse hysteresis (1.0 cm) gives a 6 cm step band.

| Setting | Used by | Default | What it does | Too high feels like | Too low feels like |
|---|---|---|---|---|---|
| `deadzone` | joystick axis | `0.3` | how far you push before a direction turns on | you must push far before anything happens | slight touches (or a resting stick) trigger movement |
| `deactivate_at` | joystick axis | `0.2` | where it turns off again (must be below `deadzone`) | close to `deadzone`: a stick held near the edge flickers on/off | far below: the direction stays on until the stick is almost centered |
| `hysteresis` | ultrasonic `zones` | `1.0` cm | how far past a boundary the hand must go to change zone | zones feel sticky: you overshoot a boundary to switch | a hand resting near a boundary flickers between two zones |
| `step` | ultrasonic `steps` | `5.0` cm | hand movement per fired action | sluggish: big movements for one step | twitchy: noise and small wobbles fire steps |
| `reverse_hysteresis` | ultrasonic `steps` | `1.0` cm | extra movement before the first step back the other way | changing direction feels like a dead spot | a resting hand can tick closer/farther from noise |
| `step` | knob `steps` | `0.05` | how far the knob turns per fired action (20 per full turn) | sluggish: lots of turning for one volume notch | twitchy: a nudge fires many actions; noise can fire steps |
| `reverse_hysteresis` | knob `steps` | `0.015` | extra turn needed before the first step back the other way | changing direction feels like a dead spot | a knob resting between two steps can tick up/down from noise |
| `hysteresis` | knob `zones` | `0.035` | how far past a zone edge you must go to change zone | zones feel sticky: you overshoot the edge to switch | resting on an edge flickers between two zones |
| `max_pending` | knob / ultrasonic `steps` | unlimited | most steps waiting in the queue; older ones are dropped | (unlimited) slow steps keep firing after you stop turning | turns feel "lossy": fast turns drop steps |

`max_pending` stays unlimited by default because a cap also drops the burst of
steps from one fast flick, losing volume notches. Set it only on a control
whose step is a slow action, such as a macro with a delay; `"max_pending": 3`
is a good start.

**Noise rule of thumb** (measured with the sim's `noise` commands, see
[sim/README.md](sim/README.md)): a mode stays still as long as the noise's
peak-to-peak range (2 × amplitude) is smaller than its band.

| Mode | Band | Default band | Holds noise up to |
|---|---|---|---|
| joystick | `deadzone − deactivate_at` | 0.1 | ±0.05 (extra margin: a flickering movement key feels worst) |
| ultrasonic zones | `2 × hysteresis` | 2 cm | ±1 cm |
| ultrasonic steps | `step + reverse_hysteresis` | 6 cm | ±3 cm |
| knob steps | `step + reverse_hysteresis` | 0.065 | ±0.0325 |
| knob zones | `2 × hysteresis` | 0.07 | ±0.035 |

If the real nodes turn out noisier, widen the band for that mode in
`engine/defaults.py`. If they're quieter, you can narrow it for a snappier feel.
The ultrasonic is the one most likely to need it: its noise depends on the
firmware's smoothing (PROTOCOL.md asks for a median of 5 readings).


## Key names

Lowercase, joined with `+`. The list lives in one place,
[engine/keys.py](engine/keys.py), and every profile is checked against it.

| Group | Names |
|---|---|
| Modifiers | `cmd` `ctrl` `alt` `shift` |
| Letters | `a` … `z` |
| Digits | `0` … `9` |
| Function | `f1` … `f20` |
| Navigation / editing | `space` `enter` `tab` `esc` `backspace` `delete` `up` `down` `left` `right` `home` `end` `pageup` `pagedown` `capslock` |
| Media | `volumeup` `volumedown` `mute` `playpause` `nexttrack` `prevtrack` |
| Punctuation | `-` `=` `[` `]` `;` `'` `,` `.` `/` `\` `` ` `` |

- `cmd` and `ctrl` are different keys. `cmd` is ⌘ on a Mac and the
  Windows/Super key elsewhere.
- `backspace` is the Mac delete key (it deletes to the left). `delete` is
  forward delete.
- `+` is the separator, not a key name. For a literal plus, use `shift+=`.
- In JSON, `\` is written `"\\"`.


## How it fits together

```
grid line ─▶ EngineStub (validate, track slots) ─▶ Engine
                                                    │
                     map_event(event, profile, state) ─▶ actions + new state   (pure)
                                                    │
                       ActionRunner queue ─▶ worker thread ─▶ KeyTracker ─▶ Executor
                                                                            ├ KeyboardExecutor (pynput)
                                                                            └ FakeExecutor (tests, --dry-run)
```

| File | What it does |
|---|---|
| `engine/keys.py` | allowed key names, combo parsing |
| `engine/profile.py` | load + validate profiles (errors give the exact path) |
| `engine/actions.py` | action objects (Tap, Hold, TypeText, Macro, Press, Release, …) |
| `engine/state.py` | EngineState: knob baselines/zones, active joystick directions, holds |
| `engine/mapper.py` | the pure mapper: (event, profile, state) → actions + new state |
| `engine/executor.py` | Executor interface, FakeExecutor, KeyTracker (shared-key counting) |
| `engine/keyboard.py` | KeyboardExecutor (pynput), macOS permission check |
| `engine/defaults.py` | every feel setting's default, in one place |
| `engine/kinds.py` | how each control KIND is mapped (shapes, step/zone names, per-kind defaults) |
| `engine/runner.py` | ActionRunner: one worker, per-control lanes, max_pending, panic, close |
| `engine/safety.py` | atexit + signal hooks that release every key |
| `engine/engine.py` | Engine: the stub plus mapping and output; hot reload (`set_profile`) |
| `engine/serial_source.py` | SerialSource: the real grid over USB (pyserial), port listing |

### Why it's built this way

- **The mapper is pure.** It decides and never acts: no key presses, no
  sleeps, no mutation of its input. That makes every rule testable with plain
  asserts, and the same decisions drive real output, `--dry-run`, and the tests.
- **Actions run on a queue.** A macro with delays, or a burst of knob steps,
  must not stop the engine from reading the next event (such as the release of
  a held button). One worker thread runs them.
- **The queue has one lane per control.** Inside a lane, actions run strictly
  in order. A macro waiting in a delay only holds up its own control, so a
  joystick release doesn't wait for another button's macro. Measured: the
  release goes out in about 1 ms instead of about 230 ms. Across lanes, actions
  still run oldest-first, so key-down/key-up order is preserved.
- **Holder counting happens in the executor layer.** It must follow the order
  keys are actually pressed, which includes taps and macros running on the
  worker thread.


## Server (for the GUI)

`server/` is a layer **on top of** the engine: nothing in `engine/` imports
it, and the CLI tools above still run headless exactly as before. The
one-command launcher lives at the repo root, in `app/`, because it's the one
piece that knows about both the engine and the GUI's built files, so
node-engine never depends on gui/.

    # from the repo root
    node-engine/.venv/bin/python -m app --sim           # fake grid; sim prompt in this terminal
    node-engine/.venv/bin/python -m app --port COM3     # real grid on that port
    node-engine/.venv/bin/python -m app                 # real grid, auto-detected
    #   --dry-run  --profile FILE  --profiles-dir DIR  --http-port 8737  --no-browser  --raw-log [FILE]  --dev
    # (all of them are explained in HANDOFF.md at the repo root)

It serves the API (and the built GUI) on `http://127.0.0.1:8737`. Every
endpoint is listed, with a "try it" form, at `/api/docs`.

### Threading

```
 serial reader thread ──("line", text)────────┐
 (owns the port; reconnect loop)             │
 sim cable (--sim) ──────("line", text)───────┤
                                             ▼
 asyncio thread ────────("call", fn, ..)──▶ ENGINE THREAD ── Engine.handle_line → mapper → runner.submit
 (uvicorn: REST + WebSocket)                 │  owns the Engine, profile, mapper state, grid, connection
 sim prompt (--sim) ─────("call", fn, ..)─────┘            │ events
                                                          ▼
 runner worker thread ── action / keys_held ──────▶  EventBus ──call_soon_threadsafe──▶ WebSocket clients
```

- **One thread owns all engine state.** The engine thread
  (`server/host.py`) is the only one that touches the Engine, its profile,
  its mapper state, the grid and the connection status. Everyone else puts a
  message in its **inbox**, and waits on a Future if it needs an answer. It
  handles one message at a time, in order: no locks around engine state, and
  a profile switch can never land halfway through mapping a line.
- **Lines from the grid** come from the serial reader thread
  (`server/serial_link.py`). With `--sim`, the simulator puts lines straight
  into the inbox, so a line it sent is always handled before any later
  request.
- **The runner's worker** executes actions as before, and reports "action
  started" and "keys held changed" to the EventBus.
- **The EventBus** (`server/events.py`) takes events from any thread and
  passes them to the asyncio loop, where each WebSocket client has its own
  queue.
- **With `--sim`**, the simulator acts like a separate device
  (`server/sim_device.py`). The terminal prompt runs on the main thread, and
  uvicorn runs in a background thread. Without `--sim`, the main thread just
  waits for Ctrl+C.

### Safety paths (no key stays stuck)

| When | What happens |
|---|---|
| a profile is switched, or the active one is saved | every key is released and queued actions are cancelled (the panic path); then baselines are rebuilt from the grid without firing anything. A control that's still held acts again only after it changes. |
| the USB cable is unplugged | every key is released, the grid is marked stale (the GUI dims it), and the link retries every second. The next `hello` resyncs. |
| "disconnect" in the GUI | the same as unplugging |
| dry-run switched on/off | every key is released on the old output before switching |
| quit, Ctrl+C, SIGTERM, a crash | the port closes, then every key is released (the same hooks as the CLI) |

### Where profiles live

The GUI keeps profiles and `settings.json` in a per-user folder, outside
the repo:

| OS | Folder |
|---|---|
| macOS / Linux | `~/.modular-grid/` |
| Windows | `%APPDATA%\modular-grid\` (C:\Users\you\AppData\Roaming\modular-grid) |

- On first run it's created and seeded with a copy of `profiles/default.json`.
- `--profiles-dir DIR` uses another folder.
- The path is printed at startup. (There's no Settings screen in the GUI yet.)
- `settings.json` holds the active profile, `dry_run`, your engine-default
  overrides (`defaults`), and `serial_port` (a fixed port to use instead of
  auto-detecting; `--port` overrides it).

### REST API (`/api/...`)

| Endpoint | Does |
|---|---|
| `GET /session` | this run's secret token (see "Local only" below) |
| `GET /state` | the same full snapshot the WebSocket sends first |
| `GET /catalog` | node types, controls (labels, symbols), kinds, how each kind is mapped, action types, key names with glyphs and browser key codes, current defaults. The GUI renders from this alone. |
| `GET` / `PUT /settings` | engine defaults (deadzone, release point, distance hysteresis and step, knob step, …), `dry_run` (switchable at runtime), the serial mode/port, the profiles folder |
| `GET /profiles` | list: file, name, active, valid |
| `GET /profiles/{file}` | the raw JSON plus `errors: [{path, message}]` |
| `PUT /profiles/{file}` | save. Invalid → **422**, and nothing is written. Saving the active profile hot-reloads it. |
| `POST /profiles` | new (`{name}`) or import (`{name, data}`) |
| `POST /profiles/{file}/rename` | `{name}` |
| `POST /profiles/{file}/duplicate` | `{name}` |
| `DELETE /profiles/{file}` | 409 if it's the active profile |
| `POST /profiles/{file}/activate` | invalid → 422 (never activated) |
| `POST /profiles/validate` | check a draft without saving |
| `GET /serial/ports` | `[{device, description, chip, likely_esp32}]` |
| `POST /serial/connect` `{port}` · `POST /serial/disconnect` | 409 with `--sim` |
| `POST /panic` | release every key |

Errors: `422 {"errors": [{"path": "mappings[2].action.keys", "message": "unknown key 'comand' (did you mean 'cmd'?)"}]}`,
or `400` / `404` / `409 {"error": "..."}`.

**Local only.** No web page in your browser may drive this API: saving a
profile is enough to make your next button press type a shell command.
`server/api.py` (`LocalOnly`) enforces:

- **Binding:** the server binds to 127.0.0.1 only.
- **Host:** must be `127.0.0.1` or `localhost`. This blocks DNS-rebinding
  pages.
- **Origin:** a browser request must be same-origin. An `Origin` header, if
  present, must be the app itself. A request the browser marks as
  cross-site (`Sec-Fetch-Site`) is refused even without one.
- **Token:** every change (anything but GET/HEAD) needs this run's secret
  token in the `X-Grid-Token` header, and `/ws` needs it as `?token=`.
  - The GUI fetches it from `GET /api/session`.
  - Other pages can send requests to 127.0.0.1, but can't read the
    responses (no CORS headers are ever sent), so they can't learn it.
  - A new token is made every run.
- **Dev server:** the Vite dev server's origin (`localhost:5173`) is only
  accepted when the app runs with `--dev`.
- **Serial ports:** `POST /serial/connect` only accepts a port this computer
  lists right now, never an arbitrary path.

From a terminal, fetch the token first:

    TOKEN=$(curl -s http://127.0.0.1:8737/api/session | python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")
    curl -X POST -H "X-Grid-Token: $TOKEN" http://127.0.0.1:8737/api/panic

### WebSocket (`/ws`)

Server → GUI only.
1. On every connect, the GUI gets a full **`snapshot`** first, then events.
2. The client is subscribed *before* the snapshot is taken.
3. Events the snapshot already includes (by `seq`) are dropped.

So the GUI rebuilds from the engine's full state after any reconnect, and
nothing is missed or applied twice.

| `type` | Fields |
|---|---|
| `snapshot` | `seq`, `connection`, `grid {slots, stale, nodes{slot: {node, values}}}`, `keys_held`, `profile {file, name}`, `dry_run`, `recent_actions` |
| `connection` | `status` (`connected` / `simulated` / `disconnected` / `reconnecting`), `transport`, `port`, `fw`, `slots`, `reason` |
| `node_added` / `node_removed` | `slot`, `node`, `values` / `slot` |
| `grid` | full `nodes` + `stale` (after a resync, or marked stale on disconnect) |
| `values` | `changes: [{slot, control, value}]` |
| `keys_held` | `keys` (the full set each time) |
| `action` | `text`, `slot`, `control`, `latency_ms` |
| `warning` / `grid_error` | `msg` (+ `slot`) |
| `profile` | `file`, `name`, `reason` (`activated` / `reloaded` / `renamed`) |
| `dry_run` | `enabled` |
| `panic` | (nothing) |

How `values` messages are sent:
- **Buttons and switches are never merged.** Every press/release and
  on/off is its own `values` message, in order, so a tap shorter than one
  frame still reaches the GUI.
- **Analog values (axis, distance, knob) are coalesced.** Only the latest
  value per control is kept, flushed at up to 60 Hz, so a sweep can't flood
  the GUI, and the latest value always arrives.
- **Order is kept.** Pending analog values are flushed before any other
  message.
- **A client that falls far behind** is disconnected, and gets a fresh
  snapshot when it reconnects.

## Tests

    .venv/bin/python -m pytest

| File | Covers |
|---|---|
| `tests/test_profile.py` | example profile, key names, every kind of bad profile |
| `tests/test_mapper.py` | the pure mapper: buttons, knob steps/zones, joystick, resync, unmapped, wrong node |
| `tests/test_runner.py` | queue order, macro delays (fake clock), shared keys, panic, release-all |
| `tests/test_engine.py` | end to end through the sim with FakeExecutor, every scenario with the example profile, SIGTERM |
| `tests/test_jitter.py` | noisy resting knobs, sticks and hands don't flicker; the noise is seeded |
| `tests/test_switch.py` | the switch node: protocol, sim, profile shapes, on/off/hold, resync, panic |
| `tests/test_ultrasonic.py` | the ultrasonic node: range, 0.5 cm threshold, end values, zones, steps, "no hand", hold zones |
| `tests/test_edge_cases.py` | Ctrl+C / quit mid-action (real subprocess), panic mid-motion, node removed mid-macro, shared keys across nodes, garbage mid-sweep, long-run memory, lanes, max_pending |
| `tests/test_live.py` | live mode's controller and its feedback-loop filter (no real keyboard used) |
| `tests/test_server.py` | the server against the sim: profile CRUD and path errors, hot reload and switching releasing keys, settings, dry-run toggle, WebSocket snapshot/events, button taps never merged, analog floods coalesced, panic, Host/Origin/token guard, serial port check |
| `tests/test_serial.py` | SerialSource over a pseudo-terminal (partial lines, bad bytes, unplug), unplug releasing keys, replug + resync, auto-detect |
| `tests/test_store.py` | the profiles folder per OS, seeding, safe names, atomic writes |
| `tests/test_app.py` | `python -m app --sim` as a real process: banner, API, quit and Ctrl+C |

The tests listed above sit alongside the existing simulator and validator tests.

### Stress report

    .venv/bin/python sim/stress.py [--key-cost-ms 0.5]

Reports, with FakeExecutor:
- grid lines handled per second
- queue depth
- delay from an event to its action starting
- how long keys keep firing after input stops

`--key-cost-ms` makes each fake key event take that long, standing in for
pynput's real cost.
