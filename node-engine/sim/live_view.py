"""The live-mode readout: control values, keys held, recent actions. Plain text."""

from engine.profile import AxisMapping
from protocol.catalog import NODE_TYPES
from sim import config

BAR = 24


def _bar(value, lo, hi, marks=()):
    """[█████·········|·······] with optional marker positions."""
    cells = []
    for i in range(BAR):
        x = lo + (hi - lo) * (i + 0.5) / BAR
        mark = any(abs(x - m) < (hi - lo) / BAR / 2 for m in marks)
        filled = (lo < 0 and ((value < 0 and value <= x <= 0) or (value > 0 and 0 <= x <= value))) \
            or (lo >= 0 and x <= value)
        cells.append("█" if filled else ("|" if mark else "·"))
    return "[" + "".join(cells) + "]"


def render(ctl, width=100):
    s = ctl.session
    eng = s.engine
    keys = ctl.keys
    out = []
    mode = "DRY-RUN (nothing is pressed)" if eng.dry_run else "REAL KEYS"
    state = "PAUSED (all keys normal)" if ctl.paused else "ACTIVE"
    out.append(f"LIVE MODE  output: {mode}  |  profile {eng.profile.name!r}  |  {state}")
    out.append(f"  {keys.pause.describe()} pause/resume   {keys.panic} panic   "
               f"{'/'.join(keys.exit)} exit   (cmd/ctrl/alt + any key works normally)")
    out.append("")

    hints = {}
    for k, (slot, c) in keys.buttons.items():
        hints[(slot, c)] = k
    for k, (slot, c, sign) in keys.knobs.items():
        hints.setdefault((slot, c), "")
        hints[(slot, c)] = (hints[(slot, c)] + "/" + k).strip("/")
    for k, (slot, c, sign) in keys.sticks.items():
        hints[(slot, c)] = (hints.get((slot, c), "") + "/" + k).strip("/")

    for slot in sorted(eng.nodes):
        entry = eng.nodes[slot]
        node = NODE_TYPES[entry["node"]]
        out.append(f"slot {slot}  {node.name}")
        for c, (control, value) in enumerate(zip(node.controls, entry["values"])):
            hint = hints.get((slot, c), "-")
            if control.kind == "button":
                dot = "●" if value else "○"
                out.append(f"    {control.label:<6} {dot}  key {hint}")
            elif control.kind == "knob":
                out.append(f"    {control.label:<6} {value:6.3f} {_bar(value, 0.0, 1.0)}  keys {hint}")
            else:
                m = eng.profile.lookup(slot, entry["node"], c)
                marks = ()
                extra = ""
                if isinstance(m, AxisMapping):
                    marks = (-m.deadzone, m.deadzone, -m.deactivate_at, m.deactivate_at)
                    side = eng.map_state.axis_active.get((slot, c))
                    name = {"neg": m.negative_name, "pos": m.positive_name}.get(side, "-")
                    extra = f"  deadzone {m.deadzone:g}/{m.deactivate_at:g}  active: {name}"
                out.append(f"    {control.label:<6} {value:+6.3f} {_bar(value, -1.0, 1.0, marks)}"
                           f"  keys {hint}{extra}")
    out.append("")

    held = s.runner.held_keys()
    out.append(f"engine holding: {', '.join(held) if held else 'nothing'}")
    out.append(f"queue: {s.runner.depth()} waiting   noise: {'±' + str(s.sim.noise) if s.sim.noise else 'off'}")
    out.append("")
    out.append("last actions (time since start, delay from event to action):")
    recent = list(s.runner.stats.recent)[-config.LIVE_RECENT_ACTIONS:]
    if not recent:
        out.append("    (none yet)")
    for t, latency, text in reversed(recent):
        out.append(f"    {t - ctl.started:8.3f}s  {text[:width - 30]:<50} +{latency * 1000:.1f} ms")
    for t, text in ctl.notes:
        out.append(f"note {t:8.3f}s  {text}")
    return "\n".join(line[:width] for line in out)
