> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# firmware/

ESP32 firmware for the base grid.

**Belongs here**
- Code that detects which node is in which slot
- Code that reads node input (button presses, switch states, knob positions, ...)
- Code that sends events to the PC over USB
- Firmware build configuration, once a toolchain is chosen

**Does not belong here**
- Mapping or remapping logic (keyboard macros, MIDI messages) → `node-engine/`
- Any UI → `gui/`
- CAD, schematics, wiring → `hardware/`

The node attachment and identification method is not decided yet, so keep
slot-detection code behind an abstraction that can be swapped later.
