> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# profiles/

Mapping profiles shared by [`node-engine`](../node-engine/) and [`gui`](../gui/).

A profile says which keyboard action each node control triggers. It's one
JSON file with `"version": 1` and a list of `mappings`:

- Each mapping is keyed by `slot` + `node` + `control`, and fires only when
  that node type is in that slot.
- Button controls take an `action`: `tap`, `hold`, `type` or `macro`.
- Switches take an `on` and/or `off` action, or `"on": hold` to hold keys
  while the switch is on.
- Joystick axes take direction actions (`left`/`right`, `up`/`down`) with a
  deadzone.
- The ultrasonic takes a `mode`: `zones` (you choose the cm boundaries; each
  zone has an action, and a hold zone holds while your hand is in it) or
  `steps` (every few cm closer or farther fires an action).
- Knobs (no current hardware) take a `mode` too: `steps` or `zones`.
- Any object may carry a `"_comment"` string; the engine ignores it.

[`default.json`](default.json) is the example. It maps all four real nodes in
the default layout (slot 0 buttons4, slot 1 joystick, slot 2 switch, slot 3
ultrasonic) and uses every action type and mode.

**About its last two mappings:** they're *alternates*. They only apply if you
plug a different node into that slot: a switch into slot 3 (holds shift while
on) or an ultrasonic into slot 2 (steps mode). They're there to demonstrate
the second switch and ultrasonic modes, and the GUI's "saved mapping for
another node type" note. Their `_comment` fields say so. Delete them if you
don't need them.

**Full reference** (every field, defaults, behaviour, allowed key names):
[node-engine/README.md](../node-engine/README.md#profile-format).

Use a profile with:

    cd node-engine
    .venv/bin/python sim/interactive.py --profile default.json --dry-run

A bare filename is read from this folder; anything else is treated as a path.

**Belongs here**
- Example and default profiles

**Does not belong here**
- Code for reading or writing profiles → `node-engine/`
- Users' personal profiles (keep these outside the repo and pass their path)
