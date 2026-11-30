# gui/

The desktop GUI for the Modular Grid: a live view of the grid, and the editor
for assigning actions. Vite + React + TypeScript + Tailwind + Framer
Motion. Its look is specified in `DESIGN.md`.

The GUI only **displays** engine state and **edits** profiles. It never sends
a keystroke itself: all key output stays in the engine (`node-engine/`). It
talks to the engine's local server (`python -m app`, see
`node-engine/README.md`, "Server") over REST and one WebSocket.

## You don't need Node to use it

A built copy of the GUI is committed in **`gui/prebuilt/`**, and
`python -m app` serves it. Teammates who only run the app never touch npm.

> **Why `prebuilt/` and not `dist/`?** The repo's `.gitignore` ignores `dist/`
> and `build/` for Python packaging and firmware builds. Rather than add an
> exception that's easy to miss, the GUI builds into a separately named
> folder, which says what it is: generated output. Rebuild it; don't edit it.

## Changing the GUI (needs Node 22.12+)

    cd gui
    npm install

Run the engine with `--dev`, which makes it accept the Vite dev server's
address, then start Vite:

    # terminal 1, from the repo root
    node-engine/.venv/bin/python -m app --sim --dev --no-browser
    # terminal 2
    cd gui && npm run dev            # http://localhost:5173, hot reload

Vite forwards `/api` and `/ws` to the engine on :8737.

**Before committing,** rebuild and commit `gui/prebuilt/`:

    npm run build                    # type-checks, then builds into gui/prebuilt/

## Tests

    npm test                         # unit + component tests (Vitest + Testing Library)
    npm run e2e                      # builds, starts `python -m app --sim`, drives Chrome

- The end-to-end test uses your installed **Google Chrome** (Playwright's
  `channel: "chrome"`), so there's no browser download. It needs
  node-engine's venv.
- `src/test/fixtures/` holds the engine's real catalog and the example
  profile. When the catalog or example changes, regenerate them from the
  repo root:

      node-engine/.venv/bin/python -c "import json,sys; sys.path.insert(0,'node-engine'); \
      from server.catalog_api import build_catalog; \
      json.dump(build_catalog(), open('gui/src/test/fixtures/catalog.json','w'), indent=1, ensure_ascii=False); \
      json.dump(json.load(open('profiles/default.json')), open('gui/src/test/fixtures/profile.json','w'), indent=1, ensure_ascii=False)"

## How it works

```
src/
  main.tsx, App.tsx       app shell: top bar, stage, side panel, status bar
  index.css               the design tokens (colours, type, radii, the one shadow)
  design.test.ts          fails on anything DESIGN.md bans (one-off colours, gradients, emoji, ...)
  lib/
    api.ts                REST helper; adds this run's token to every change
    socket.ts             the WebSocket: reconnect with backoff, token refresh
    store.ts              live state; renders at most once per animation frame
    engine.ts             hooks: open the socket, fetch the catalog and profile
    connection.ts         what the connection status says; whether the view is live
    describe.ts           callout text from a mapping ("Tap ⌘⇧4", "< 10 cm · Hold Space")
    layout.ts             every size the stage is built from
    stage.ts              where callouts go and how leader lines run (pure geometry)
    draft.ts              editing helpers: build mappings, find unfinished fields, route save errors
    useDraft.ts           the profile being edited; saves itself 400 ms after the last change
    types.ts              shapes of what the server sends
  ui/                     Button, Kbd, Icon (lucide, one stroke width), Glyph, form controls
  components/
    TopBar, ProfileMenu, ConnectionStatus, PanicButton
    Stage                 the device view: plate, modules, leader lines, callouts
    stageModel.ts         what each slot shows; rebuilt only when the layout changes
    Plate, Callouts       the plate and module bodies; one slot's callout column
    SidePanel             opens when you click a control: live value, editor, save status
    editor/               MappingEditor (one per kind of control), ActionEditor,
                          KeyComboPicker, MacroEditor, ZoneEditor
    BottomBar, Toasts, LiveRegion
    nodes/                one drawing per node type (see below)
```

The look is defined in **`DESIGN.md`** (tokens, type, spacing, the device
drawings, motion, states). Every component uses only those tokens, and
`src/design.test.ts` enforces it.

- **The catalog.** The GUI hardcodes no node, control, kind or key.
  `GET /api/catalog` returns:
  - every node type and control (label, symbol, kind)
  - how each kind is mapped
  - every key name, with its glyph

  It's refetched after every resync, because settings can change while the
  GUI is open.
- **Resync.** The server sends a full snapshot first on every WebSocket
  connection. After any drop, the GUI reconnects and rebuilds everything from
  it, so the GUI and the engine never silently disagree.
- **Render throttling.** Every message is applied at once, but React only
  sees the newest state once per animation frame. Sweeps stay smooth, and the
  latest value always wins.
- **Sub-frame taps.** A button pressed and released within one frame is
  still flashed. Every press is recorded as a "pulse", and the drawing stays
  lit for a moment.
- **Editing.** Click a control (on the drawing or its callout) and change it
  in the side panel. Which editor you get comes from the control's kind in the
  catalog: a button gets one action; a switch gets on/off or "hold while on";
  an axis gets an action per direction plus deadzone and release sliders; a
  knob or distance sensor gets zones or steps.
  - Changes apply to a local copy at once (the callouts follow), and the
    whole profile is saved 400 ms after the last change. The engine
    validates it: if it's invalid, nothing is written, and the error shows on
    the field that caused it.
  - Nothing is sent while something is obviously unfinished (a Tap with no
    keys yet, a macro that presses a key and never releases it); the footer
    says what's missing.
  - Saving the active profile hot-reloads it in the engine: every key is
    released and nothing fires. **Reset** removes the control's mapping.
  - Key combos: click the field and press them (it records one combo, or
    modifiers alone when you let go), or add keys from the searchable list.
    The list is how you get media keys and combos the OS keeps for itself
    (⌘Tab, ⌘Space).
- **Accessibility.**
  - Every callout row is a real button, with keyboard focus and a full
    screen-reader label that includes the live state.
  - Connection changes are announced.
  - With "reduce motion" switched on in your OS, nothing animates.
- **Security.** Changes carry this run's secret token, which the GUI reads
  from `/api/session`. Other websites can't read it.

## Adding a node type's drawing

A new node type works without any GUI change: it gets a plain fallback
drawing (`nodes/GenericNode.tsx`), and its callouts come from the catalog. To
give it a real drawing:

1. Add the node type to `node-engine/protocol/catalog.py`, with its controls
   (label, kind, display name, optional symbol). If it uses a new **kind**,
   add the kind to `engine/kinds.py`. The callout rows follow automatically.
2. Create `src/components/nodes/MyNode.tsx` exporting a `NodeDrawing`
   (`nodes/types.ts`) with two parts:
   - **`Controls`** draws the controls in the module's own coordinates (0 to
     200 square). The stage draws the module's body underneath.
     - Find each control with `controlIndex(nodeType, "label")`, so the
       drawing follows the catalog's control order.
     - Read live values from `values`.
     - Spread `hit(control, props)` on each part, so clicking selects it and
       hovering outlines it.
     - Use the shared parts in `nodes/parts.tsx` (`RoundKey`, `outlineClass`,
       `markClass`) and the sizes in `lib/layout.ts` (`STROKE`, `DEPTH`,
       `PRESS`, `SPRING`), so every node looks and moves alike.
     - For buttons, use `usePulse(pulses[key(slot, control)])`, so even
       sub-frame taps light up.
     - Colours are token classes only: `fill-cap`, `stroke-line`,
       `fill-accent`, ...
   - **`anchor(control, ctx)`** says where that control's leader line meets
     the drawing, for a callout column on `ctx.side`.
     - Give each control its own height.
     - Space them one row (32) apart, top to bottom, so the lines run
       straight.
3. Register it in `src/components/nodes/index.ts`: `{ mynode: MyDrawing }`.
4. Add a test in `nodes/nodes.test.tsx` (the anchor checks there cover every
   registered drawing), then run `npm test` and `npm run build`.
