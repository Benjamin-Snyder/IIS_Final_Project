### ESP32 ↔ PC Protocol

**Transport:** USB serial, 115200 baud. Each message is one JSON object on a single line, ending with a newline (`\n`).

**Division of responsibility:** The ESP32 detects nodes, reads their controls, and handles debouncing/smoothing. It reports *what happened*. All remapping (keys, macros; MIDI is a stretch goal) happens on the PC. The ESP32 never knows what an input is mapped to.

#### Messages: ESP32 → PC
Every message has a `t` (type) field.

| Type | Purpose | Example |
|---|---|---|
| `hello` | Sent on boot or reconnect only; firmware version and slot count. The PC replies with `get_state` | `{"t":"hello","fw":"0.1","slots":8}` |
| `added` | A node was attached, with its starting values | `{"t":"added","slot":3,"node":"buttons4","controls":4,"values":[0,0,0,0]}` |
| `removed` | A node was detached | `{"t":"removed","slot":3}` |
| `input` | A control changed | `{"t":"input","slot":3,"control":2,"kind":"button","value":1}` |
| `state` | Snapshot of all attached nodes and their current values | `{"t":"state","nodes":[{"slot":3,"node":"buttons4","controls":4,"values":[0,1,0,0]}]}` |
| `error` | Something went wrong (`slot` is optional) | `{"t":"error","msg":"slot 4 read timeout","slot":4}` |
| `pong` | Reply to `ping` | `{"t":"pong"}` |

#### Messages: PC → ESP32
| Type | Purpose | Example |
|---|---|---|
| `get_state` | Ask for a `state` snapshot (used when the app starts or reconnects) | `{"t":"get_state"}` |
| `ping` | Check the connection; ESP32 replies with `pong` | `{"t":"ping"}` |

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
  - axis direction: X `-1.0` = left, `1.0` = right; Y `-1.0` = up, `1.0` = down
- **values:** (in `added` and in each `state` node) one value per control, in control-index order, using the ranges above. A held button is just a button value of `1`.
- **msg:** (in `error`) human-readable description. Required.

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
{"t":"added","slot":3,"node":"buttons4","controls":4,"values":[0,0,0,0]}
{"t":"input","slot":3,"control":2,"kind":"button","value":1}
```

**knob**
```
{"t":"added","slot":1,"node":"knob","controls":1,"values":[0.42]}
{"t":"input","slot":1,"control":0,"kind":"knob","value":0.75}
```

**joystick**
```
{"t":"added","slot":5,"node":"joystick","controls":3,"values":[0.0,0.0,0]}
{"t":"input","slot":5,"control":0,"kind":"axis","value":-0.6}
{"t":"input","slot":5,"control":2,"kind":"button","value":1}
```
The second line is an X-axis move (pushed left); the third is a joystick click.

#### Rules
1. Only report changes. Buttons send on change only (never two presses without a release between them). Knobs and axes send only when the value differs from the last *sent* value by at least `0.01` (comparing against the last sent value, not the last sample, so slow drift is still reported). The exact end values (`0.0` and `1.0` for knobs, `-1.0`, `1.0`, and center `0.0` for axes) are always sent when reached, even if the change is smaller than the threshold. Knob and axis values are rounded to 3 decimal places.
2. Values are always normalized. The PC converts them as needed (e.g. to MIDI 0–127, a stretch goal).
3. Receivers ignore unknown fields and unknown message types, so the protocol can grow without breaking older code.
4. A remapping trigger on the PC is identified by `(slot, control)` plus the value/event.
5. When a node is detached, only `removed` is sent. No release is sent first for buttons that were held. The PC must drop any held state for that slot when it sees `removed`.
6. A node's starting values are sent in its `added` message (`values`). No separate initial `input` follows.
7. `hello` is sent only on boot or reconnect. When the PC receives `hello` it sends `get_state` and rebuilds its full state (nodes and values) from the `state` reply.
8. How nodes physically connect to the ESP32 (I²C, resistor ID, etc.) is separate from this protocol and does not affect it.