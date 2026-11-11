# profiles/

Example mapping profiles shared by [`node-engine`](../node-engine/) and [`gui`](../gui/).

A profile describes which action (keyboard macro or MIDI message) each node input
triggers.

**Belongs here**
- Example and default profiles (`examples/`)

**Does not belong here**
- Code for reading or writing profiles → `node-engine/`
- Users' personal profiles (these should live outside the repo)

The profile file format is **not decided yet**. Record it in
[`docs/decisions.md`](../docs/decisions.md) once chosen.
