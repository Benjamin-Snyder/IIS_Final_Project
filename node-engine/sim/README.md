# sim/ — the fake grid

A pretend ESP32 that runs on your laptop. It speaks the protocol in
PROTOCOL.md (repo root) to a minimal engine stub, so the engine can be built
and tested without hardware.

- Python 3, standard library only (pytest for the tests).
- The simulator and the engine run in one process, joined by an in-memory
  "cable" (SimulatedSource).
- Every message crosses that cable as a real JSON text line, just like serial
  bytes would, so the engine's parser is tested from day one.


## 1. Quick start

Run everything from the `node-engine/` folder.

Interactive prompt:

    python3 sim/interactive.py

Play a scenario in real time:

    python3 sim/run_scenario.py sim/scenarios/demo.txt

Play a scenario instantly and show only the final status:

    python3 sim/run_scenario.py sim/scenarios/demo.txt --fast --quiet

Add `--profile default.json` (and optionally `--dry-run`) to either command
to remap input to keyboard actions. See node-engine/README.md.

Keys at the prompt:

- Up arrow: command history
- Ctrl-C: stop a long sweep
- Ctrl-D, or type `quit`: exit

On startup the simulator "boots" and sends `hello`. The engine answers with
`get_state` and syncs to the empty grid. You'll see this in the log straight
away.


## 2. Reading the log

Every line on the wire is printed with a timestamp and a label:

    13:52:41.144 [grid → pc] {"t":"input","slot":0,"control":2,"kind":"button","value":1}
    13:52:41.144 [engine] slot 0 buttons4 b2 pressed
    13:52:41.144 [pc → grid] {"t":"get_state"}
    13:52:41.099 [sim] raw line, sent unvalidated (validator says: invalid: ...)

What the labels mean:

- `[grid → pc]` : a line the simulator sent (what the ESP32 will send)
- `[pc → grid]` : a line the engine sent
- `[engine]`    : what the engine understood, ignored, or rejected
- `[sim]`       : simulator notes (raw lines, removals with buttons held, sweep totals)


## 3. Commands

Slots and controls count from 0. The grid has 4 slots: 0, 1, 2 and 3. The
default layout (used by the demo, live mode and the example profile) is
slot 0 = buttons4, slot 1 = joystick, slot 2 = switch, slot 3 = ultrasonic.

Controls per node:

- buttons4   : controls 0-3 are buttons: 0 = triangle, 1 = circle, 2 = cross, 3 = square
- joystick   : control 0 = X axis, 1 = Y axis (-1.0 to 1.0), 2 = click button
- switch     : control 0 is the switch (1 = on, 0 = off; it stays on)
- ultrasonic : control 0 is the distance in cm (2.0 to 400.0; 400.0 = no hand)
- knob       : control 0 is the knob (0.0 to 1.0). No current hardware; kept for testing.

### Nodes

    add <slot> <node> [values...]
        Attach buttons4, joystick, switch, ultrasonic or knob. You can give
        one starting value per control (sent in the `added` message).
        Default: 0 for buttons and switches (off), 0.0 for axes and knobs,
        400.0 (no hand) for an ultrasonic.
        e.g.  add 0 buttons4
              add 2 switch 1              (plugged in already on)
              add 3 ultrasonic 25         (a hand is already at 25 cm)
              add 0 buttons4 0 1 0 0      (circle already held when plugged in)

    remove <slot>
        Detach a node. Held buttons and switches that are on get NO release or
        "off" message (PROTOCOL.md Rule 5).
        e.g.  remove 0

### Buttons

    press <slot> <control>
        Press a button control (buttons4 0-3, or joystick 2).
        e.g.  press 0 2

    release <slot> <control>
        Release it.
        e.g.  release 0 2

    spam <slot> <control> <n> [ms]
        n press/release pairs, ms apart (default 10).
        e.g.  spam 0 1 50 5

### Knob

    knob <slot> <value>
        Turn a knob to a value from 0.0 to 1.0.
        e.g.  knob 1 0.75

    knob sweep <slot> <from> <to> <sec>
        Turn it smoothly over sec seconds.
        e.g.  knob sweep 1 0 1 2

### Joystick

    joy <slot> <x> <y>
        Move the stick. Each axis is -1.0 to 1.0. Only axes that moved are sent.
        e.g.  joy 1 -0.6 0

    joy sweep <slot> <x0> <y0> <x1> <y1> <sec>
        Move the stick smoothly from (x0, y0) to (x1, y1).
        e.g.  joy sweep 1 0 0 1 -1 1.5

    click <slot> [down|up]
        Joystick click. With no down/up it presses then releases.
        e.g.  click 1
              click 1 down

### Switch

    switch <slot> on|off
        Flip a switch node. Unlike a button it STAYS where you put it, and it
        can't be turned on twice in a row (change-only, Rule 1).
        e.g.  switch 2 on

### Ultrasonic

    dist <slot> <cm>
        Put a hand at this distance (2.0 to 400.0 cm). 400 = take the hand away.
        Only moves of 0.5 cm or more are sent, except the end values 2.0 and
        400.0, which are always sent.
        e.g.  dist 3 25
              dist 3 400

    dist sweep <slot> <from> <to> <sec>
        Move the hand smoothly.
        e.g.  dist sweep 3 60 5 1

### Checking

    status
        Simulator vs engine, side by side. A ≠ marks a slot where they disagree.
        e.g.  status

### Edge cases / protocol testing

    hello
        Resend hello mid-session (a "reconnect"). The engine should resync.
        e.g.  hello

    error [slot=N] <text...>
        Send an error message, optionally tied to a slot.
        e.g.  error slot=1 read timeout
              error i2c bus stuck

    raw <text...>
        Send the text EXACTLY as typed, with NO validation. The simulator's
        own state is not changed. See section 5.
        e.g.  raw {"t":"inp

    engine ping
    engine get_state
        Make the engine send a PC → grid message. ping gets a pong back.
        e.g.  engine ping

### Jitter (noisy hardware)

    noise <amp> [seed]
    noise off
        Add uniform random noise of ±amp (0 to 0.2) to every knob and axis
        reading. Each noisy reading still goes through the threshold rule
        (only changes of 0.01 or more are sent), the way a noisy ADC would.
        A seed makes the noise repeatable. `noise` alone shows the setting.
        e.g.  noise 0.02 1

    rest <slot> <sec>
        Leave a knob, stick or hand where it is for sec seconds, sampling it
        at SWEEP_HZ. With noise on this is "hardware sitting still": readings
        wobble around the real position. Use it to check that a knob or hand
        on a step or zone boundary, or a stick near the deadzone, doesn't
        flicker.
        e.g.  knob 1 0.575
              noise 0.02 1
              rest 1 3

    noise dist <cm> [seed]
        The same for ultrasonic readings, in cm (0 to 20). A reading of 400.0
        (no hand) stays exact, because a sensor with nothing in front of it
        times out the same way every time. `noise off` turns both kinds off.
        e.g.  dist 3 10
              noise dist 0.8 1
              rest 3 3

    Real knobs and sticks are probably ±0.01-0.03; a smoothed ultrasonic maybe
    ±0.5-1 cm. The engine's bands, and which noise levels they hold, are in
    node-engine/README.md ("Feel settings").
    # HARDWARE: measure the real nodes' noise and test with that amplitude.

### Remapping (only with --profile, see node-engine/README.md)

    panic
        Release every held key now and cancel queued/running actions.
        With a profile loaded, `status` also shows `keys held: ...`.
        e.g.  panic

### Other

    wait <sec>          pause (mainly for scenarios)      e.g.  wait 0.5
    log on | log off    show/hide the live log            e.g.  log off
    help [command]      list commands, or show one        e.g.  help joy
    quit                exit


## 4. Rules the simulator enforces

### Refused actions

The simulator refuses anything real hardware couldn't do. It prints
`REFUSED: <reason>` and sends nothing. It refuses:

- input from an empty slot
- a control number beyond the node's count
- the wrong kind of control (e.g. `press` on a joystick axis)
- `add` to a slot that's already occupied, or an unknown node type
- a slot outside the grid
- a value outside the control's range
- pressing a button that's already held, or releasing one that isn't

### Only changes are sent (PROTOCOL.md Rule 1)

Settings live in `sim/config.py`.

- Buttons send only when they change. You can't press one twice without
  releasing it in between.
- A knob or axis sends only when it moves at least THRESHOLD (0.01) away
  from the LAST SENT value. Smaller moves are tracked but not sent. They add
  up, so a slow drift still goes out eventually.
- `status` shows an unsent position in brackets: `knob=0.750[0.755]` means
  0.750 was sent and the knob is physically at 0.755.
- The exact end values are always sent: knob 0.0 and 1.0; axis -1.0, 0.0
  (center) and 1.0.
- Values are rounded to 3 decimals.
- Sweeps sample at SWEEP_HZ (200 per second), and the threshold decides which
  samples are sent. A 0.5 s full-range knob sweep sends about 100 messages.


## 5. Breaking the protocol on purpose: `raw`

`raw` is the only command that can send something invalid. It's there to test
how the engine copes with bad input:

    raw {"t":"inp
        truncated JSON. The engine rejects it.

    raw {"t":"battery","pct":80}
        unknown message type. The engine ignores it (PROTOCOL.md Rule 3).

    raw {"t":"input","slot":1,"control":0,"kind":"knob","value":0.5,"debug":true}
        valid, with an extra field. The engine applies it and notes the extra field.

Because `raw` doesn't touch the simulator's state, a valid raw message can push
the engine out of sync. For example, `raw {"t":"removed","slot":1}`.
`status` then shows ≠, and `hello` fixes it.


## 6. Scenarios

A scenario is a plain-text file of commands, one per line, using the same
commands as the prompt.

- Blank lines and lines starting with # are skipped.
- Comments must be on their own line. A # later in a line is kept, because
  raw JSON can contain one.
- `wait <sec>` adds timing. `status` prints the side-by-side view at that point.
- If a command is refused or malformed, the scenario stops and shows the file
  and line number, because that means the scenario itself is wrong.

Example:

    # my_scenario.txt
    add 0 buttons4
    press 0 1
    wait 0.2
    release 0 1
    add 1 knob
    knob sweep 1 0 1 0.5
    status

The runner's exit code:

- 0 : the engine ended in sync with the simulator
- 1 : they disagree
- 2 : the scenario failed (bad or refused command)

Included scenarios (in `sim/scenarios/`):

- demo.txt               : normal use of all four real node types (default layout)
- remove_while_held.txt  : nodes pulled out with buttons held (no release is sent)
- press_spam.txt         : rapid press/release spam, including with no gap at all
- knob_flood.txt         : fast knob and joystick sweeps (a message flood)
- garbage_line.txt       : malformed lines sent with raw
- unknown_and_extra.txt  : an unknown message type, and messages with extra fields
- error_msg.txt          : error with and without a slot, plus an invalid one
- reconnect.txt          : the engine is desynced, then hello restores full state
- remove_readd.txt       : node pulled while held, re-plugged with the button down
- swap_while_held.txt    : node swapped for another type while a button is held
- shared_key_two_nodes.txt : two nodes held at once, released in both orders
- jitter_rest.txt        : noisy knob/stick resting on boundaries (seeded)
- long_run.txt           : thousands of events (run with --fast)
- switch.txt             : a switch stays on, is pulled out while on, comes back on, reconnects
- ultrasonic.txt         : a hand sweeps in to the 2.0 cm end, leaves (400.0), rests noisily on a boundary

A new .txt file in `sim/scenarios/` is picked up by the tests automatically.


## 7. Live mode

Your keyboard becomes the grid, so you can FEEL the mappings: real
press/release for buttons, a knob you turn by holding a key, and a stick that
moves gradually so you can feel the deadzone. macOS only.

> Live mode is ONLY a testing stand-in for the real grid. The real product
> reads the grid from the ESP32 over USB and never captures or swallows the
> laptop's keyboard. Nothing outside the `sim/live*.py` files uses the key
> listener, and `tests/test_live.py` checks that.

### Start

From `node-engine/`:

    .venv/bin/python sim/live.py --profile default.json            # REAL keys
    .venv/bin/python sim/live.py --profile default.json --dry-run  # nothing pressed

Options: `--keys FILE` (key layout, default `sim/live_keys.json`), `--noise AMP
[--seed N]` (noisy hardware).

1. A banner says whether output is **REAL KEYS** or **DRY-RUN**.
2. Press Enter to start. The layout's nodes are plugged in automatically
   (default: slot 0 buttons4, slot 1 joystick, slot 2 switch, slot 3 ultrasonic).
3. The terminal switches to a live readout:
   - every control's value, with the stick's deadzone marked
   - the keys the engine is holding
   - the last 10 actions, with when they fired and the delay from event to action
4. You can click into another app (TextEdit, a game) and keep driving. The
   readout keeps updating, and the actions land in that app.

It refuses to start without **Input Monitoring** (to read your keys) and
**Accessibility** (to swallow them and send output). Grant both to your
terminal app (Terminal, iTerm, or Visual Studio Code) under System Settings →
Privacy & Security, then fully quit the app (Cmd+Q) and reopen it.

### Keys (default `sim/live_keys.json`)

| Key | Drives |
|---|---|
| `1` `2` `3` `4` | buttons4 in slot 0: △ triangle, ○ circle, ✕ cross, □ square. Key down = press, key up = release. |
| `i` `j` `k` `l` | joystick in slot 1: up, left, down, right. The stick ramps out (center to edge in 0.5 s) and springs back to center on release. Diagonals work; opposite keys cancel. |
| `space` | joystick click |
| `t` | toggle the switch in slot 2 (it stays where you leave it) |
| `down` / `up` | ultrasonic in slot 3: move the hand closer / farther. A tap moves it 1 cm. Hold for 0.3 s and it moves 30 cm per second (from 2 to 400 cm). |
| `n` | take the hand away (400 cm = "no hand") / bring it back to where it was. The hand starts away; a closer or farther key also brings it back (first time: at 50 cm). |
| `p` | panic: release every key |
| `q` / `esc` | exit live mode (releases everything) |
| `ctrl+alt+l` | pause / resume key capture |

- Holding a key never repeats. Autorepeat is ignored, so hold vs. tap
  feels like real buttons.
- Drive keys only act with **no modifier held**. cmd+q, ctrl+c, alt+tab and
  so on keep working normally.
- **Pause:** `ctrl+alt+l` turns capture off without exiting. Every grid input
  is let go first (buttons up, stick centered, the hand stops moving), then
  every key the engine still holds is released (the panic path). That covers
  a switch that is on with a "hold while on" mapping, or a hand inside a hold
  zone: they would otherwise keep a key down while you type in other apps.
  The switch position and hand distance aren't changed, and those holds stay
  released until the switch or hand changes, like after a panic. While
  paused, nothing is swallowed, nothing drives the grid, and the readout
  shows PAUSED. Press it again to resume.
- The readout's top lines list every drive key from the layout file.
- The rates (tap sizes, speeds, hand start) are `LIVE_*` in `sim/config.py`.
  They are sim settings, not engine feel settings.
- A knob can still be driven: add a `"knobs"` entry (e.g. `{"slot": 1,
  "control": 0, "down": "left", "up": "right"}`) and a knob to `"layout"`.

The layout file maps keys to any slot/control:

    "buttons":   [{ "key": "1", "slot": 0, "control": 0 }, ...]
    "joysticks": [{ "slot": 1, "up": "i", "left": "j", "down": "k", "right": "l" }]
    "switches":  [{ "key": "t", "slot": 2, "control": 0 }]
    "distances": [{ "slot": 3, "control": 0, "closer": "down", "farther": "up", "hand": "n" }]
    "knobs":     []
    "panic": "p", "exit": ["q", "esc"], "pause": "ctrl+alt+l"

Keys are physical US-layout positions. A key can't be used twice. The pause
hotkey must include a modifier.

### The feedback loop, and how it's prevented

The engine presses real keys, and you're also typing to drive the grid. Two
rules keep them apart (`sim/live_tap.py`):

1. **Engine output is never read as grid input.** macOS records which
   process created each key event: a physical keypress records none, and a
   synthetic one records its PID. Live mode ignores every event that has a
   PID. So when the engine types `w`, live mode can't mistake it for you,
   even if `w` were a drive key.
2. **Drive keys don't leak into the app.** A physical press of a drive key is
   swallowed (and so is its release), so the focused app never sees it.
   Other keys pass through untouched.

Modifiers you hold are tracked from physical events only. So while the engine
holds cmd (a button mapped to hold cmd), pressing `2` still counts as a plain
`2`, not cmd+2.

**Tradeoffs:**
- macOS only.
- It needs two permissions.
- Drive keys don't work in other apps while live mode is active; that's what pause is for.
- If the readout loop ever hung, macOS would disable the key tap after a
  timeout. Keys would stop being swallowed, but none can get stuck.
- The default stick keys are IJKL, so they don't overlap the example
  profile's WASD output and the readout is easy to follow.

Exit (`q`/`esc`, Ctrl+C in the terminal, or a crash) removes the key tap
first, then releases every held key.


## 8. Tests

One-time setup, from `node-engine/`:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt

Run the tests:

    .venv/bin/python -m pytest

What's covered:

- tests/test_validator.py : every message the simulator and engine send passes
  the validator, and the validator rejects what PROTOCOL.md forbids
- tests/test_scenarios.py : every scenario runs (fast mode), and the engine's
  final state matches the simulator's
- tests/test_simulator.py : impossible actions are refused and send nothing,
  the threshold rules hold, and the engine handles `removed` and odd input
- tests/test_jitter.py    : noise + rest: nothing flickers inside the bands
- tests/test_live.py      : live mode's controller and feedback-loop filter

The engine's own tests are listed in node-engine/README.md.


## 9. File layout

    node-engine/
      protocol/catalog.py     node types, controls, kinds, ranges
                              (must be kept in sync with PROTOCOL.md)
      protocol/validator.py   checks a line against PROTOCOL.md:
                              valid / ignorable / invalid
      engine/source.py        EventSource interface + SimulatedSource
      engine/stub.py          minimal engine: resyncs on hello, tracks state
      engine/engine.py        the stub + remapping (other engine/ files: see
                              node-engine/README.md)
      engine/log.py           timestamped, labelled log
      sim/config.py           GRID_SLOTS, THRESHOLD, SWEEP_HZ, ... (all settings)
      sim/simulator.py        the fake grid: state, refusals, change-only logic
      sim/session.py          wires simulator + engine together
      sim/commands.py         command parser (prompt and scenarios)
      sim/engine_args.py      --profile / --dry-run for both scripts
      sim/status.py           side-by-side status view
      sim/interactive.py      the interactive prompt
      sim/run_scenario.py     the scenario runner
      sim/scenarios/          scenario files
      sim/live.py             live mode: your keyboard is the grid (macOS)
      sim/live_tap.py         live mode's key tap + feedback-loop filter
      sim/live_control.py     live mode: keys -> sim input
      sim/live_keys.py/.json  live mode's key layout
      sim/live_view.py        live mode's readout
      sim/stress.py           stress / performance report
      tests/                  pytest tests


## 10. When real hardware arrives

The real grid already works through the same engine: `python -m app` (no
`--sim`) reads it over USB serial (`engine/serial_source.py`,
`server/serial_link.py`). The step-by-step first hardware test is in
[HANDOFF.md](../../HANDOFF.md#4-first-hardware-test). Search the code for
`HARDWARE:` comments for the places where real hardware behaves differently
from the simulator; settings in `sim/config.py` marked HARDWARE: must match
what the firmware does.
