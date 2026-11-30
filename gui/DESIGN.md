# Modular Grid: design system

The app should read like shipped hardware software (Logi Options+, Linear,
Raycast): quiet chrome, one hero (the device), precise type. Every
component uses only the tokens below; `src/design.test.ts` fails the build on
one-off colours, sizes, radii, shadows, gradients, blur, decorative animation
or emoji.

## Colour (`src/index.css`, `@theme`; Tailwind's own palette is switched off)

| Token | Value | Use |
|---|---|---|
| `bg` | `#121211` | the one background |
| `surface` | `#1a1a19` | the one raised surface: bars, panel, menus, toasts, device plate |
| `border` | `#2c2b29` | the one border colour; does most of the separation |
| `hover` | `#222220` | hover/pressed tint of a surface (state, not a new surface) |
| `fg-1` / `fg-2` / `fg-3` | `#ededea` / `#a09f99` / `#64635e` | text: primary, secondary, disabled; nothing else |
| `accent` + `accent-ink` | `#f26b1d` + `#1a0f05` | the selected control, the primary button, live input. Nothing decorative. |
| `ok` / `warn` / `bad` | `#3e9b6d` / `#c9962f` / `#d2544f` | status only: connected / reconnecting or warning / error or panic (`fg-3` dot: not known yet) |

Illustration tones (drawings only): `cap` `#20201e`, `cap-shadow` `#0b0b0a`,
`line` `#3a3936`.

## Type

Inter (bundled, works offline), weights 400/500/600 only.

| Token | Size / line | Use |
|---|---|---|
| `text-xs` | 12 / 16 | metadata, tiny section labels (the only ALL CAPS) |
| `text-sm` | 13 / 20 | body, callouts, buttons |
| `text-md` | 15 / 20 | app name, panel values |
| `text-lg` | 20 / 28 | panel title, stage title |
| `text-xl` | 28 / 32 | one big live readout |

- Sentence case everywhere.
- Every live number (cm, axis, %, latency) is `tabular-nums`.

## Space, shape, depth

- **Spacing:** 4 px steps only (Tailwind's 1, 2, 3, 4, 6, 8, 10, 12, 16; no halves).
- **Layout widths:** in `src/lib/layout.ts`.
- **Radius:** `rounded-surface` 10 px for surfaces, `rounded-control` 6 px for
  controls, `rounded-full` only for dots. Most rows are square.
- **Separation:** borders. The only shadow is `shadow-pop` (menus, toasts).
- **No nesting:** cards inside cards are not allowed. The stage is flat: callout
  columns, the device, callout columns.
- **Alignment:** everything aligns to the page grid. Left edges line up.

## The device (the hero)

- **Style:** a top-down product diagram, flat, one style for every node.
  - Strokes are 1.5 px in `line`.
  - Raised parts sit on a 3 px `cap-shadow` offset (light from above).
  - No gradients and no glows.
- **Live state:** shown with `accent` plus a small physical move.
  - A key drops 2 px and loses its shadow.
  - The switch lever slides.
  - The stick dot moves.
  - The distance gauge fills.
- **Layout:** the 4 slots sit 2 × 2 on a plate. Even slots are labelled in the
  left column, odd slots in the right. The page title sits top-left, its text
  in line with the callouts' text; the stage is centred below it and scaled as
  a whole to fit (`lib/layout.ts`).
- **Callouts:** one 1 px leader line per control, in `line`, from the label
  column to a `fg-3` dot on the control (`lib/stage.ts`).
  - Lines pass *behind* raised parts: plate, module bodies, lines, controls,
    dots.
  - A control's rows are sorted by where its line meets the drawing, so lines
    never cross. Drawings space those points one row (32 px) apart, so lines
    run straight; when they can't, a line bends once, inside the gutter.
  - A control with several rows (a joystick axis: left and right) gets a `]`
    bracket joining them.
  - Hover turns a line `fg-3`; the selected control's line and dot turn
    `accent`.
- **Glyphs:** control symbols (△ ○ ✕ □ ↑ ↓ ← →) are lucide icons via
  `ui/Glyph`, so they all match; zone numbers stay text.

## Motion

- **Only state changes animate:**
  - a node plugged in or pulled out
  - the panel opening or closing
  - a key press
  - the switch
  - a value moving
- **When nothing is happening, nothing moves:** no pulsing, shimmer, floating
  or bounce.
- **Timing:** 150 ms (presses), 200 ms (panel, swap), 250 ms max, ease-out
  `cubic-bezier(0.25, 1, 0.5, 1)`.
- **Live values:** follow a critically damped spring (no overshoot).
- **Reduced motion:** with it switched on, everything is instant.

## States and copy

- **Interactive states:** every control has hover, active, `focus-visible`
  (2 px `accent` ring, 2 px offset) and disabled.
- **Designed states** (the status line under the title, with a status dot):
  - **Loading:** the empty plate, static, and "Connecting to the engine".
  - **Empty slot:** its connector shows, with a line to "Plug in a node".
  - **Disconnected:** the last layout at 40 % and why ("Grid unplugged.
    Reconnecting…"). Nothing is highlighted as live, since values are stale.
  - **Error:** inline on the status line (a profile that can't be read), or a
    toast (grid errors).
- **Copy is short and specific:** "Plug in a node", "No hand detected", "Saved",
  "Couldn't save: zones[1].keys: unknown key 'comand'".
  - No filler.
  - No exclamation marks.
- **Forms** (the side panel): fields are `bg` with a `border` (hover:
  `fg-3`, error: `bad`), 32 px tall (40 px for key-combo fields), labels in
  `fg-2` above them, and the error (red) or hint (`fg-3`) below. Choices
  are segmented controls; the chosen segment is `hover` + `fg-1`, not
  accent. Sections are separated by borders, not boxes.
- **Save status** sits in the panel footer: "Saving", "Saved",
  "Not saved yet: pick the keys" (amber dot), or "Couldn't save: …" (red).
- **Keyboard hints** where they help: `Esc` closes the panel.
- **Icons:** lucide only, one stroke width (1.5), via `ui/Icon`.
