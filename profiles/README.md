> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# profiles/

Mapping profiles shared by [`node-engine`](../node-engine/) and [`gui`](../gui/).

A profile says which keyboard action each node control triggers. It's one
JSON file with `"version": 1` and a list of `mappings`:

- Each mapping is keyed by `slot` + `node` + `control`, and fires only when
  that node type is in that slot.
- Button controls take an `action`: `tap`, `hold`, `type` or `macro`.
- Knob controls take a `mode`: `steps` fires per amount turned, `zones` fires
  on entering a range.
- Joystick axes take direction actions (`left`/`right`, `up`/`down`) with a
  deadzone.

[`default.json`](default.json) is the example. It maps all three node types
and uses every action type.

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
