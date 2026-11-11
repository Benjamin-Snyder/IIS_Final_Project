> **Disclaimer:** This README was AI-generated as an initial scaffold. It will likely
> need to be revised as the project's design and implementation evolve.

# Modular Macro & MIDI Controller

A modular input device built around a physical base grid driven by an ESP32. The grid
has slots that accept swappable input modules ("nodes") such as buttons, switches,
knobs, and possibly MIDI modules later. The grid automatically detects which node is
in which slot and streams input events to a PC over USB. A desktop app lets the user
map each node to keyboard macros or MIDI messages.

> The physical design (how nodes attach to the grid and how they are identified) is
> **not decided yet**. Everything in this repo is intentionally hardware-agnostic.

## Repository layout

| Folder | Purpose |
| --- | --- |
| [`firmware/`](firmware/) | ESP32 code: detects nodes in slots, reads their input, sends events to the PC. |
| [`node-engine/`](node-engine/) | Headless host engine: receives events, tracks slot state, holds node-type definitions, performs remapping. |
| [`gui/`](gui/) | Desktop GUI on top of `node-engine`: live grid view, action assignment, profile save/load. |
| [`hardware/`](hardware/) | Future CAD files, schematics, wiring diagrams, and bill of materials. |
| [`profiles/`](profiles/) | Example mapping profiles shared by the engine and the GUI. |

## Data flow

```
 +-----------+     +------------------+   USB    +------+
 |   Nodes   | --> |  Grid / ESP32    | -------> |  PC  |
 | (buttons, |     |  (firmware/)     |          +------+
 |  knobs,   |     |  slot detection, |             |
 |  switches)|     |  input reading   |             v
 +-----------+     +------------------+    +------------------+
                                           |   node-engine    |
                                           |  slot state,     |
                                           |  node types,     |
                                           |  remapping       |
                                           +------------------+
                                             |       |       |
                                             v       v       v
                                       +-------+ +--------+ +--------+
                                       |  GUI  | |Keyboard| |  MIDI  |
                                       | (gui/)| | output | | output |
                                       +-------+ +--------+ +--------+
```

## Dependency rule

`gui` depends on `node-engine`. **`node-engine` must never depend on `gui`.** The
engine must be fully usable on its own (headless).

## Status

Early planning. No application code yet.
