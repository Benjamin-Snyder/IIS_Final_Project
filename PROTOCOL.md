### ESP32 ↔ PC Protocol

**Transport:** USB serial, 115200 baud. Each message is one JSON object on a single line, ending with a newline (`\n`).

**Division of responsibility:** The ESP32 detects nodes, reads their controls, and handles debouncing/smoothing. It reports *what happened*. All remapping (keys, macros, MIDI) happens on the PC. The ESP32 never knows what an input is mapped to.

#### Messages: ESP32 → PC
Every message has a `t` (type) field.

| Type | Purpose | Example |
|---|---|---|
| `hello` | Sent on boot; firmware version and slot count | `{"t":"hello","fw":"0.1","slots":8}` |
| `added` | A node was attached | `{"t":"added","slot":3,"node":"buttons4","controls":4}` |
| `removed` | A node was detached | `{"t":"removed","slot":3}` |
| `input` | A control changed | `{"t":"input","slot":3,"control":2,"kind":"button","value":1}` |
| `state` | Snapshot of all attached nodes | `{"t":"state","nodes":[{"slot":3,"node":"buttons4"}]}` |
| `error` | Something went wrong | `{"t":"error","msg":"slot 4 read timeout"}` |

#### Messages: PC → ESP32
| Type | Purpose | Example |
|---|---|---|
| `get_state` | Ask for a `state` snapshot (used when the app starts or reconnects) | `{"t":"get_state"}` |
| `ping` | Check the connection; ESP32 replies with `hello` | `{"t":"ping"}` |

#### Fields
- **slot:** grid position the node is in (0-indexed)
- **node:** node type name: `buttons4`, `knob`, or `joystick` (see Node Types)
- **controls:** number of controls on the node
- **control:** which control on the node the input came from (0-indexed; single-control nodes always use 0)(if a node has multiple buttons or multiple functions)
- **kind:** control type: `button`, `knob`, or `axis`
- **value:** normalized value
  - button: `1` = pressed, `0` = released
  - knob: `0.0` to `1.0`
  - axis: `-1.0` to `1.0`, where `0.0` = centered

#### Node Types
| Node | Controls | Control index | Kind | Value range |
|---|---|---|---|---|
| `buttons4` | 4 | 0–3 = buttons 1–4 | `button` | `1` = pressed, `0` = released |
| `knob` | 1 | 0 = knob | `knob` | `0.0` to `1.0` |
| `joystick` | 3 | 0 = X axis | `axis` | `-1.0` to `1.0` (`0.0` = centered) |
| | | 1 = Y axis | `axis` | `-1.0` to `1.0` (`0.0` = centered) |
| | | 2 = click | `button` | `1` = pressed, `0` = released |

#### Examples
**buttons4**
```
{"t":"added","slot":3,"node":"buttons4","controls":4}
{"t":"input","slot":3,"control":2,"kind":"button","value":1}
```

**knob**
```
{"t":"added","slot":1,"node":"knob","controls":1}
{"t":"input","slot":1,"control":0,"kind":"knob","value":0.75}
```

**joystick**
```
{"t":"added","slot":5,"node":"joystick","controls":3}
{"t":"input","slot":5,"control":0,"kind":"axis","value":-0.6}
{"t":"input","slot":5,"control":2,"kind":"button","value":1}
```
The second line is an X-axis move (pushed left); the third is a joystick click.

#### Rules
1. Only report changes. Buttons send on change only; knobs and axes send only when the value moves past a small threshold.
2. Values are always normalized. The PC converts them (e.g. to MIDI 0–127).
3. Receivers ignore unknown fields and unknown message types, so the protocol can grow without breaking older code.
4. A remapping trigger on the PC is identified by `(slot, control)` plus the value/event.
5. How nodes physically connect to the ESP32 (I²C, resistor ID, etc.) is separate from this protocol and does not affect it.