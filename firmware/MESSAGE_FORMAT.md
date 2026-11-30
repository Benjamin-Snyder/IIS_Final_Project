# Message format: the exact JSON lines

A plain reference for writing the ESP32 firmware. It's based on
[PROTOCOL.md](../PROTOCOL.md) (the full rules and reasons) and checked against
`node-engine/protocol/validator.py`, which is what the PC actually accepts.
Where the code is stricter than PROTOCOL.md says, this page says so.

To see what your board really sends, run the app with
`--raw-log logs/session.txt` (see [HANDOFF.md](../HANDOFF.md)).

## Basics

- **Link:** USB serial at **115200 baud**, 8N1.
- **Framing:** one JSON object per line, ending in `\n`.
  - `\r\n` is fine too (the PC strips the `\r`), so `Serial.println()` works.
- **Nothing else on the line:** no debug prints, no prefixes, and no line
  breaks inside the object.
- **Encoding:** UTF-8. Keep lines short; the PC drops anything over 64 KB
  that has no newline.
- **Every message has `"t"`**, a string: the message type.
- **Unknown fields are ignored**, and so are unknown `"t"` types. Neither is
  an error, and both sides should behave this way.
- **Plain JSON numbers only.** `NaN` and `Infinity` are rejected.

## ESP32 → PC

### `hello`

Sent **only on boot or reconnect**; the PC answers with `get_state`.

- `fw`: **string** (`"0.1"`, not `0.1`).
- `slots`: integer ≥ 1 (currently `4`).

```
{"t":"hello","fw":"0.1","slots":4}
```

### `added`

A node was plugged in, with its starting values. No `input` follows it.

- `slot`: integer ≥ 0, below `slots`.
- `node`: `"buttons4"`, `"joystick"`, `"switch"` or `"ultrasonic"` (`"knob"`
  exists for testing only).
- `controls`: integer. It **must equal** the node's control count.
- `values`: a list with **exactly** one value per control, in control order,
  each valid for that control's kind (see [Node types](#node-types)).

```
{"t":"added","slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]}
```

### `removed`

A node was unplugged. Send only this: no releases first.

- `slot`: integer ≥ 0.

```
{"t":"removed","slot":0}
```

### `input`

One control changed.

- `slot`: integer ≥ 0.
- `control`: integer ≥ 0, the control's index on that node.
- `kind`: `"button"`, `"switch"`, `"axis"` or `"distance"` (or `"knob"`).
  - It **must match** the kind of that control on the node in that slot;
    otherwise the PC ignores the line (with a warning in its log).
- `value`: valid for that kind.

The PC also ignores input from an **empty slot**, and input for a control
index the node doesn't have.

```
{"t":"input","slot":0,"control":2,"kind":"button","value":1}
```

### `state`

A snapshot of every attached node: the reply to `get_state`.

- `nodes`: a list (may be empty). Each item has the same four fields as
  `added`: `slot`, `node`, `controls`, `values`.
- No slot may appear twice.

```
{"t":"state","nodes":[{"slot":0,"node":"buttons4","controls":4,"values":[0,1,0,0]},{"slot":3,"node":"ultrasonic","controls":1,"values":[400.0]}]}
{"t":"state","nodes":[]}
```

### `error`

Something went wrong; it's shown to the user.

- `msg`: string, **required**.
- `slot`: integer ≥ 0, optional.

```
{"t":"error","msg":"slot 3 read timeout","slot":3}
```

### `pong`

The reply to `ping`. No other fields.

```
{"t":"pong"}
```

## PC → ESP32

These also end in `\n`. Ignore any `"t"` you don't recognise.

| Message | What to do | Line |
|---|---|---|
| `get_state` | reply with one `state` line | `{"t":"get_state"}` |
| `ping` | reply with `{"t":"pong"}` | `{"t":"ping"}` |

## Value rules by kind

| kind | type | allowed |
|---|---|---|
| `button` | integer | exactly `0` (released) or `1` (pressed) |
| `switch` | integer | exactly `0` (off) or `1` (on); stays `1` while on |
| `axis` | number | `-1.0` to `1.0`, `0.0` = centred. X: `-1.0` = left. Y: `-1.0` = up. |
| `distance` | number | `2.0` to `400.0` cm; `400.0` = nothing detected |

For `axis` and `distance`, integers such as `0` or `400` are accepted, but
send floats rounded to 3 decimals.

## Node types

### `buttons4`

4 controls, all `button`.

- Order: 0 = △ triangle (top), 1 = ○ circle (right), 2 = ✕ cross (bottom),
  3 = □ square (left).
- The PC knows buttons only by index, so a wiring mix-up shows up as the
  wrong symbol lighting up in the GUI.
- Debounce each button.

```
{"t":"added","slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]}
{"t":"input","slot":0,"control":2,"kind":"button","value":1}
{"t":"input","slot":0,"control":2,"kind":"button","value":0}
{"t":"state","nodes":[{"slot":0,"node":"buttons4","controls":4,"values":[0,0,1,0]}]}
```

### `joystick`

3 controls: 0 = X (`axis`), 1 = Y (`axis`), 2 = click (`button`).

The firmware converts the raw 0-4095 readings:

1. Calibrate the centre at boot.
2. Scale each side separately to ±1.0.
3. Apply a small deadzone (about ±3 %), so a resting stick sends exactly `0.0`.
4. Clamp, and invert an axis if needed, so that left and up are `-1.0`.

```
{"t":"added","slot":1,"node":"joystick","controls":3,"values":[0.0,0.0,0]}
{"t":"input","slot":1,"control":0,"kind":"axis","value":-0.6}
{"t":"input","slot":1,"control":1,"kind":"axis","value":1.0}
{"t":"input","slot":1,"control":2,"kind":"button","value":1}
{"t":"state","nodes":[{"slot":1,"node":"joystick","controls":3,"values":[-0.6,1.0,1]}]}
```

### `switch`

1 control, kind `switch`.

- Send `1` when it turns on and `0` when it turns off, and nothing in between.
- If it's mounted upside down, invert it in the firmware so `1` always means on.
- Debounce it.

```
{"t":"added","slot":2,"node":"switch","controls":1,"values":[0]}
{"t":"input","slot":2,"control":0,"kind":"switch","value":1}
{"t":"state","nodes":[{"slot":2,"node":"switch","controls":1,"values":[1]}]}
```

### `ultrasonic`

1 control, kind `distance`, in cm.

- Smooth the readings (for example, the median of the last 5).
- Send `400.0` on an echo timeout, or for anything beyond 400 cm.
- Clamp to 2.0–400.0.

```
{"t":"added","slot":3,"node":"ultrasonic","controls":1,"values":[400.0]}
{"t":"input","slot":3,"control":0,"kind":"distance","value":23.5}
{"t":"input","slot":3,"control":0,"kind":"distance","value":400.0}
{"t":"state","nodes":[{"slot":3,"node":"ultrasonic","controls":1,"values":[23.5]}]}
```

## When to send

**Buttons and switches:** on change only.
- Never two presses without a release in between.
- Never "on" twice.

**Axis and distance:** only when the value has moved at least a threshold
since the last **sent** value.
- Thresholds: `0.01` for an axis, `0.5` cm for distance.
- The comparison is with the last value sent, not the last reading, so slow
  drift is still reported.
- Exact end values are always sent when reached: `-1.0`, `0.0` and `1.0` for
  an axis, `2.0` and `400.0` for distance.
- Round to 3 decimals. Apply thresholds after smoothing and calibration,
  never to raw readings.

**Unplugging:** only `removed` (no releases); the PC releases held keys itself.

**Startup and reconnect:** `hello` → the PC sends `get_state` → you reply
with `state`.

## Common mistakes the PC rejects or ignores

- **`1.0` instead of `1`** for a button or switch. They must be the integers
  `0`/`1`; `1.0` is invalid.
- **`true`/`false` instead of `1`/`0`.** Rejected everywhere, including in
  `slot`, `control` and `controls`.
- **Raw joystick values** like `2048` or `4095`. Out of range; send `-1.0`
  to `1.0`.
- **Distance as `0` or negative** for "no echo". Send `400.0`; anything
  outside 2–400 is invalid.
- **A missing `\n`.** The line never arrives (the PC waits for the newline).
- **Debug text on the same serial port** (`Serial.print("reading...")`, a
  stray `Serial.println(value)`). Those lines aren't JSON and are rejected.
  Send debug output elsewhere or turn it off.
- **Pretty-printed JSON** (line breaks inside the object). One message, one
  line.
- **`fw` as a number** (`"fw":0.1`). It must be a string.
- **Slots or controls as floats** (`"slot":0.0`). Integers only.
- **`controls` or `values` that don't match the node type.** For example,
  `buttons4` must have `controls:4` and exactly 4 values.
- **The wrong `kind` in `input`** (`"kind":"button"` for joystick control 0).
  Ignored.
- **`input` for a slot you never sent `added` for.** Ignored.
- **Misspelled names:** `"type"` instead of `"t"`, `"buttons"` instead of
  `"buttons4"`, `"btn"` instead of `"button"`. A missing `"t"` is invalid; an
  unknown `"t"` is silently ignored, so a typo there fails quietly.
- **Sending `hello` repeatedly.** Send it only on boot or reconnect: each one
  makes the PC rebuild its state.
- **`NaN` or `Infinity`** (a divide by zero in calibration, for example).
  Rejected.

**Normal, not a mistake:** when the port opens, the ESP32 usually resets and
its boot ROM prints a few non-JSON lines (`ets Jun  8 2016 ...`, `rst:0x1`).
They show up in the raw log as rejected lines and do no harm.
