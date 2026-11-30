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

Slots and controls count from 0. The grid has 3 slots: 0, 1 and 2.

Controls per node:

- buttons4 : controls 0-3 are buttons
- knob     : control 0 is the knob (0.0 to 1.0)
- joystick : control 0 = X axis, 1 = Y axis (-1.0 to 1.0), 2 = click button

### Nodes

    add <slot> <node> [values...]
        Attach buttons4, knob or joystick. You can give one starting value
        per control (sent in the `added` message). Default: 0 for each.
        e.g.  add 0 buttons4
              add 1 knob 0.42
              add 0 buttons4 0 1 0 0     (button 1 already held when plugged in)

    remove <slot>
        Detach a node. Held buttons get NO release message (PROTOCOL.md Rule 5).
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
        e.g.  joy 2 -0.6 0

    joy sweep <slot> <x0> <y0> <x1> <y1> <sec>
        Move the stick smoothly from (x0, y0) to (x1, y1).
        e.g.  joy sweep 2 0 0 1 -1 1.5

    click <slot> [down|up]
        Joystick click. With no down/up it presses then releases.
        e.g.  click 2
              click 2 down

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

- demo.txt               : normal use of all three node types
- remove_while_held.txt  : nodes pulled out with buttons held (no release is sent)
- press_spam.txt         : rapid press/release spam, including with no gap at all
- knob_flood.txt         : fast knob and joystick sweeps (a message flood)
- garbage_line.txt       : malformed lines sent with raw
- unknown_and_extra.txt  : an unknown message type, and messages with extra fields
- error_msg.txt          : error with and without a slot, plus an invalid one
- reconnect.txt          : the engine is desynced, then hello restores full state

A new .txt file in `sim/scenarios/` is picked up by the tests automatically.


## 7. Tests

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


## 8. File layout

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
      tests/                  pytest tests


## 9. When real hardware arrives

Search the code for `HARDWARE:` comments. The main job is adding a SerialSource
in `engine/source.py`, with the same read_line / send_line methods. The engine
stub doesn't change. Settings in `sim/config.py` marked HARDWARE: must match
what the firmware does.
