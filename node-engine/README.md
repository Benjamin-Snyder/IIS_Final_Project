> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# node-engine/

Host-side engine with **no UI**. Runs on the PC.

**Belongs here**
- Receiving and parsing events from the ESP32
- Tracking which node is in which slot
- Node-type definitions (`node-types/`)
- Remapping: node input → keyboard macro or MIDI message
- Loading profiles from [`profiles/`](../profiles/)

**Does not belong here**
- Any GUI code or GUI framework dependency. **node-engine must not depend on `gui/`.**
- Firmware → `firmware/`

The engine should be usable on its own (e.g. headless or from a CLI).
