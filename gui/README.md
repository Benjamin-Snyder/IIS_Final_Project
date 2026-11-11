> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# gui/

Desktop GUI built on top of [`node-engine`](../node-engine/).

**Belongs here**
- Live view of the grid and which node is in each slot
- Assigning actions (keyboard macros, MIDI messages) to nodes
- Saving and loading profiles

**Does not belong here**
- Device communication, slot tracking, or remapping logic → `node-engine/`
- Firmware → `firmware/`

The GUI calls into `node-engine`; never the other way around. The UI framework has
**not been chosen yet**.
