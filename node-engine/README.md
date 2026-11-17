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

`requirements.txt` is the runtime dependency (pynput, for keyboard output).
`requirements-dev.txt` is pytest. Tests and `--dry-run` never import pynput.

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


## Running

Run from `node-engine/`. Add `--profile` to either sim entry point:

    # interactive fake grid, printing what WOULD be pressed
    .venv/bin/python sim/interactive.py --profile default.json --dry-run

    # same, but pressing real keys
    .venv/bin/python sim/interactive.py --profile default.json

    # play a scenario file
    .venv/bin/python sim/run_scenario.py sim/scenarios/demo.txt --profile default.json --dry-run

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

    { "slot": 1, "node": "knob", "control": 0,
      "mode": "steps", "step": 0.05,
      "clockwise":        { "type": "tap", "keys": "volumeup" },
      "counterclockwise": { "type": "tap", "keys": "volumedown" } },

    { "slot": 0, "node": "knob", "control": 0,
      "mode": "zones", "hysteresis": 0.02,
      "zones": [
        { "type": "tap", "keys": "cmd+1" },
        { "type": "tap", "keys": "cmd+2" },
        { "type": "macro", "steps": [
          { "down": "cmd" }, { "tap": "tab" }, { "delay_ms": 150 },
          { "tap": "tab" }, { "up": "cmd" }
        ] }
      ] },

    { "slot": 2, "node": "joystick", "control": 0,
      "deadzone": 0.3, "deactivate_at": 0.25,
      "left":  { "type": "hold", "keys": "a" },
      "right": { "type": "hold", "keys": "d" } },

    { "slot": 2, "node": "joystick", "control": 1,
      "deadzone": 0.3, "deactivate_at": 0.25,
      "up":   { "type": "hold", "keys": "w" },
      "down": { "type": "hold", "keys": "s" } },

    { "slot": 2, "node": "joystick", "control": 2,
      "action": { "type": "tap", "keys": "space" } }
  ]
}
```

(This is [`profiles/default.json`](../profiles/default.json).)

### Top level

| Field | Required | Meaning |
|---|---|---|
| `version` | yes | must be `1` |
| `name` | no | display name |
| `mappings` | yes | list of mappings |

Unknown fields are errors, so a typo like `"clockwse"` is caught at load time.

### Mappings

Every mapping has `slot`, `node` and `control` (as in PROTOCOL.md), plus an
optional `label` for a GUI to show.

A mapping only fires when that exact node type is in that slot. The key is
`(slot, node, control)`, so one profile can say "if slot 0 holds a buttons4,
do this; if it holds a knob, do that". Whatever is plugged in picks its
mapping. If a slot has mappings only for other node types, the engine logs a
warning and ignores that node's input.

The fields a mapping needs depend on the control's **kind**:

**Button controls** (buttons4 0–3, joystick 2 = click)

| Field | Meaning |
|---|---|
| `action` | any action type (see below) |

`tap`, `type` and `macro` fire on press, never on release, and holding a
button doesn't repeat. `hold` keeps the keys down for as long as the button
is held.

**Knob controls**: `mode` is required.

`"mode": "steps"`

| Field | Default | Meaning |
|---|---|---|
| `step` | `0.05` | how much movement fires one action |
| `clockwise` | | action for each step up (value increasing) |
| `counterclockwise` | | action for each step down |

- At least one of `clockwise` and `counterclockwise` is required.
- A fast turn fires several steps from one message.
- Leftover movement carries over to the next step, so a turn is never rounded away.
- The knob's value when it is attached, or after a resync, is a starting
  point, not a movement.

`"mode": "zones"`

| Field | Default | Meaning |
|---|---|---|
| `zones` | | list of N actions; 0.0–1.0 is split into N equal zones, lowest first |
| `hysteresis` | `0.02` | how far past a zone's edge the knob must go to leave it |

- Entering a zone fires that zone's action once.
- If a fast turn skips over zones, only the zone it lands in fires.
- Hysteresis stops a knob resting on a boundary from flickering between two zones.

Knob actions can be `tap`, `type` or `macro`. `hold` isn't allowed, because a
step or zone has no "release".

**Axis controls** (joystick 0 = X, 1 = Y). Per PROTOCOL.md, X −1.0 is
left and Y −1.0 is up.

| Field | Default | Meaning |
|---|---|---|
| `left` / `right` | | X axis direction actions (at least one) |
| `up` / `down` | | Y axis direction actions (at least one) |
| `deadzone` | `0.3` | a direction activates when \|value\| goes past this |
| `deactivate_at` | `0.25` | it deactivates when \|value\| drops below this (must be < `deadzone`) |

- X and Y are separate mappings, so diagonals (e.g. up + left) work.
- With `hold`, the keys stay down while the direction is active.
- With `tap`, `type` or `macro`, the action fires once each time the direction
  activates.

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
  release first (PROTOCOL.md Rule 5), so the engine does it.
- **Reconnect / resync:** values from `added` and `state` never fire actions.
  The engine only releases holds that the new snapshot says are no longer
  held. Anything else waits for the next real input.
- **Always released:** every held key is released on exit, Ctrl+C, SIGTERM,
  SIGHUP, an uncaught crash, or the `panic` command.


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
| `engine/runner.py` | ActionRunner: worker-thread queue, panic, close |
| `engine/safety.py` | atexit + signal hooks that release every key |
| `engine/engine.py` | Engine: the stub plus mapping and output |

### Why it's built this way

- **The mapper is pure.** It decides and never acts: no key presses, no
  sleeps, no mutation of its input. That makes every rule testable with plain
  asserts, and the same decisions drive real output, `--dry-run`, and the tests.
- **Actions run on a queue.** A macro with delays, or a burst of knob steps,
  must not stop the engine from reading the next event (such as the release of
  a held button). One worker thread runs actions strictly in order, so
  key-down/key-up order is preserved.
- **Holder counting happens in the executor layer.** It must follow the order
  keys are actually pressed, which includes taps and macros running on the
  worker thread.


## Tests

    .venv/bin/python -m pytest

| File | Covers |
|---|---|
| `tests/test_profile.py` | example profile, key names, every kind of bad profile |
| `tests/test_mapper.py` | the pure mapper: buttons, knob steps/zones, joystick, resync, unmapped, wrong node |
| `tests/test_runner.py` | queue order, macro delays (fake clock), shared keys, panic, release-all |
| `tests/test_engine.py` | end to end through the sim with FakeExecutor, every scenario with the example profile, SIGTERM |

The tests listed above sit alongside the existing simulator and validator tests.
