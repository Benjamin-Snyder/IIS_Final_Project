### ESP32 ↔ PC Protocol

**Transport:** USB serial, 115200 baud. Each message is one JSON object on a single line, ending with a newline (`\n`).

**Division of responsibility:** The ESP32 detects nodes, reads their controls, and turns raw readings into clean values (debouncing, smoothing, calibration; see Firmware responsibilities). It reports *what happened*. All remapping (keyboard actions) happens on the PC. The ESP32 never knows what an input is mapped to.

#### Messages: ESP32 → PC
Every message has a `t` (type) field.

| Type | Purpose | Example |
|---|---|---|
| `hello` | Sent on boot or reconnect only; firmware version and slot count. The PC replies with `get_state` | `{"t":"hello","fw":"0.1","slots":4}` |
| `added` | A node was attached, with its starting values | `{"t":"added","slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]}` |
| `removed` | A node was detached | `{"t":"removed","slot":0}` |
| `input` | A control changed | `{"t":"input","slot":0,"control":2,"kind":"button","value":1}` |
| `state` | Snapshot of all attached nodes and their current values | `{"t":"state","nodes":[{"slot":0,"node":"buttons4","controls":4,"values":[0,1,0,0]}]}` |
| `error` | Something went wrong (`slot` is optional) | `{"t":"error","msg":"slot 3 read timeout","slot":3}` |
| `pong` | Reply to `ping` | `{"t":"pong"}` |

#### Messages: PC → ESP32
| Type | Purpose | Example |
|---|---|---|
| `get_state` | Ask for a `state` snapshot (used when the app starts or reconnects) | `{"t":"get_state"}` |
| `ping` | Check the connection; ESP32 replies with `pong` | `{"t":"ping"}` |

#### Fields
- **slot:** grid position the node is in (0-indexed). The number of slots is sent in `hello`; the current grid has 4 (slots 0–3).
- **node:** node type name: `buttons4`, `joystick`, `switch`, `ultrasonic`, or `knob` (see Node Types)
- **controls:** number of controls on the node
- **control:** which control on the node the input came from (0-indexed; single-control nodes always use 0)
- **kind:** control type: `button`, `switch`, `axis`, `distance`, or `knob`
- **value:**
  - button: `1` = pressed, `0` = released (integers)
  - switch: `1` = on, `0` = off (integers). Unlike a button, it stays `1` for as long as the switch is on.
  - axis: `-1.0` to `1.0`, where `0.0` = centered
  - axis direction: X `-1.0` = left, `1.0` = right; Y `-1.0` = up, `1.0` = down
  - distance: centimetres, `2.0` to `400.0`. `400.0` means nothing was detected ("no hand").
  - knob: `0.0` to `1.0`
- **values:** (in `added` and in each `state` node) one value per control, in control-index order, using the ranges above. A held button is just a button value of `1`; a switch that is on is a switch value of `1`.
- **msg:** (in `error`) human-readable description. Required.

#### Node Types
| Node | Controls | Control index | Kind | Value range |
|---|---|---|---|---|
| `buttons4` | 4 | 0 = △ triangle (top) | `button` | `1` = pressed, `0` = released |
| | | 1 = ○ circle (right) | `button` | |
| | | 2 = ✕ cross (bottom) | `button` | |
| | | 3 = □ square (left) | `button` | |
| `joystick` | 3 | 0 = X axis | `axis` | `-1.0` to `1.0` (`0.0` = centered) |
| | | 1 = Y axis | `axis` | `-1.0` to `1.0` (`0.0` = centered) |
| | | 2 = click | `button` | `1` = pressed, `0` = released |
| `switch` | 1 | 0 = switch | `switch` | `1` = on, `0` = off |
| `ultrasonic` | 1 | 0 = distance | `distance` | `2.0` to `400.0` cm (`400.0` = nothing detected) |
| `knob` | 1 | 0 = knob | `knob` | `0.0` to `1.0` (no current hardware; kept for testing) |

#### Examples
**buttons4**
```
{"t":"added","slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]}
{"t":"input","slot":0,"control":2,"kind":"button","value":1}
```
The second line is ✕ (cross) pressed.

**joystick**
```
{"t":"added","slot":1,"node":"joystick","controls":3,"values":[0.0,0.0,0]}
{"t":"input","slot":1,"control":0,"kind":"axis","value":-0.6}
{"t":"input","slot":1,"control":2,"kind":"button","value":1}
```
The second line is an X-axis move (pushed left); the third is a joystick click.

**switch**
```
{"t":"added","slot":2,"node":"switch","controls":1,"values":[0]}
{"t":"input","slot":2,"control":0,"kind":"switch","value":1}
```
The second line is the switch turned on. It stays on (no further messages) until an `input` with `0`.

**ultrasonic**
```
{"t":"added","slot":3,"node":"ultrasonic","controls":1,"values":[400.0]}
{"t":"input","slot":3,"control":0,"kind":"distance","value":23.5}
{"t":"input","slot":3,"control":0,"kind":"distance","value":400.0}
```
Nothing in front of the sensor, then a hand at 23.5 cm, then the hand is taken away.

**knob**
```
{"t":"added","slot":1,"node":"knob","controls":1,"values":[0.42]}
{"t":"input","slot":1,"control":0,"kind":"knob","value":0.75}
```

#### Rules
1. Only report changes. Buttons and switches send on change only (never two presses without a release between them, never "on" twice). Knobs, axes and distances send only when the value differs from the last *sent* value by at least the kind's threshold: `0.01` for knob and axis, `0.5` (cm) for distance. The comparison is against the last sent value, not the last sample, so slow drift is still reported. The exact end values are always sent when reached, even if the change is smaller than the threshold: `0.0` and `1.0` for knobs; `-1.0`, `1.0` and center `0.0` for axes; `2.0` and `400.0` for distance. Knob, axis and distance values are rounded to 3 decimal places.
2. Values always use the ranges in Fields (knob and axis are normalized, distance is in cm). The firmware converts raw readings into these ranges (see Firmware responsibilities); the PC never sees raw ADC or echo-time values.
3. Receivers ignore unknown fields and unknown message types, so the protocol can grow without breaking older code.
4. A remapping trigger on the PC is identified by `(slot, node type, control)` plus the value/event.
5. When a node is detached, only `removed` is sent. No release (or "off") is sent first for buttons that were held or switches that were on. The PC must drop any held state for that slot when it sees `removed`.
6. A node's starting values are sent in its `added` message (`values`). No separate initial `input` follows.
7. `hello` is sent only on boot or reconnect. When the PC receives `hello` it sends `get_state` and rebuilds its full state (nodes and values) from the `state` reply.
8. How nodes physically connect to the ESP32 (I²C, resistor ID, etc.) is separate from this protocol and does not affect it.

#### Firmware responsibilities
The PC trusts the values it receives and does no filtering of its own beyond its mapping settings, so the firmware must send clean values.

- **Slot count:** `hello` sends the number of physical slots (currently 4).
- **buttons4:** debounce each button. Report the buttons in this order: control 0 = △ triangle (top), 1 = ○ circle (right), 2 = ✕ cross (bottom), 3 = □ square (left). The PC labels buttons by index only, so a wiring mix-up shows up as the wrong symbol lighting up in the GUI.
- **switch:** debounce it. Send `1` when it turns on and `0` when it turns off; `added` and `state` carry its current position. If a switch is mounted so that "up" reads as off, invert it in the firmware so `1` always means on.
- **joystick:** each axis is read as 0–4095. Convert to `-1.0`…`1.0`:
  1. Calibrate the center at boot, by averaging a few readings while the stick is untouched. Real centers are rarely exactly 2048.
  2. Scale each side separately (center→min becomes 0→`-1.0`, center→max becomes 0→`1.0`) so full deflection reaches ±1.0 in both directions.
  3. Apply a small deadzone around the center (for example ±3% of the range) so a resting stick reads exactly `0.0`.
  4. Clamp to ±1.0, and invert an axis if needed so that X `-1.0` = left and Y `-1.0` = up.

  This small firmware deadzone only removes resting noise. The PC has its own, larger per-mapping deadzone (default 0.3) that decides when a direction counts as pushed.
- **ultrasonic:** raw readings are noisy. Smooth them before applying the threshold, for example with the median of the last 5 readings. When no echo comes back (timeout), or the distance is beyond 400 cm, send `400.0` ("no hand"). Clamp to 2.0–400.0 and round to 3 decimals.
- **All analog kinds:** apply Rule 1's threshold and end values after smoothing and calibration, never on raw readings.
