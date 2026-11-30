"""The live-mode readout: key legend, control values, keys held, recent actions.
Plain text, redrawn LIVE_RENDER_HZ times a second by sim/live.py."""

from engine.profile import AxisMapping, StepsMapping, ZonesMapping
from protocol.catalog import NO_DETECTION, NODE_TYPES
from sim import config

BAR = 24
# The ultrasonic bar shows 2-120 cm (where a hand usually is), not all of 2-400.
DIST_BAR_MAX = 120.0
LEGEND_WIDTH = 88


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


def legend(keys):
    """One line per group of drive keys, built from the key layout."""
    drive = []
    nodes = {slot: node for slot, node, _ in keys.layout}
    by_slot = {}
    for k, (slot, ctl) in sorted(keys.buttons.items(), key=lambda kv: kv[1]):
        by_slot.setdefault(slot, []).append((k, ctl))
    for slot, entries in sorted(by_slot.items()):
        node = nodes.get(slot, f"slot {slot}")
        if len(entries) == 1:                       # e.g. "space = joystick click"
            k, ctl = entries[0]
            label = NODE_TYPES[node].controls[ctl].label if node in NODE_TYPES else f"control {ctl}"
            drive.append(f"{k} = {node} {label}")
        else:                                       # e.g. "1 2 3 4 = buttons4"
            drive.append(" ".join(k for k, _ in entries) + f" = {node}")
    if keys.sticks:
        order = {(1, -1): 0, (0, -1): 1, (1, 1): 2, (0, 1): 3}        # up, left, down, right
        drive.append("".join(sorted(keys.sticks, key=lambda k: order[keys.sticks[k][1:]]))
                     + " = stick")
    if keys.knobs:
        drive.append("/".join(sorted(keys.knobs, key=lambda k: keys.knobs[k][2])) + " = knob down/up")
    if keys.switches:
        drive.append(" ".join(keys.switches) + " = toggle switch")
    if keys.distances:
        drive.append("/".join(sorted(keys.distances, key=lambda k: keys.distances[k][2]))
                     + " = hand closer/farther")
    if keys.hands:
        drive.append(" ".join(keys.hands) + " = hand away/back")
    drive.append(f"{keys.pause.describe()} = pause/resume")
    drive.append(f"{keys.panic} = panic")
    drive.append(f"{'/'.join(keys.exit)} = exit")
    # Wrap so nothing is cut off in a narrow terminal.
    lines, line = [], ""
    for entry in drive:
        if line and len(line) + 3 + len(entry) > LEGEND_WIDTH:
            lines.append(line)
            line = entry
        else:
            line = f"{line}   {entry}" if line else entry
    lines.append(line)
    lines.append("(cmd/ctrl/alt + any key works normally)")
    return [("  keys: " if i == 0 else "        ") + l for i, l in enumerate(lines)]


def _hints(keys):
    hints = {}

    def add(slot_ctl, text):
        hints[slot_ctl] = (hints.get(slot_ctl, "") + "/" + text).strip("/")

    for k, (slot, c) in keys.buttons.items():
        add((slot, c), k)
    for k, (slot, c, _) in sorted(keys.knobs.items(), key=lambda kv: kv[1][2]):
        add((slot, c), k)
    for k, (slot, c, _) in keys.sticks.items():
        add((slot, c), k)
    for k, (slot, c) in (keys.switches or {}).items():
        add((slot, c), k)
    for k, (slot, c, _) in sorted((keys.distances or {}).items(), key=lambda kv: kv[1][2]):
        add((slot, c), k)
    for k, (slot, c) in (keys.hands or {}).items():
        add((slot, c), k)
    return hints


def render(ctl, width=100):
    s = ctl.session
    eng = s.engine
    keys = ctl.keys
    out = []
    mode = "DRY-RUN (nothing is pressed)" if eng.dry_run else "REAL KEYS"
    state = "PAUSED (all keys normal)" if ctl.paused else "ACTIVE"
    out.append(f"LIVE MODE  output: {mode}  |  profile {eng.profile.name!r}  |  {state}")
    out += legend(keys)
    out.append("")

    hints = _hints(keys)
    for slot in sorted(eng.nodes):
        entry = eng.nodes[slot]
        node = NODE_TYPES[entry["node"]]
        out.append(f"slot {slot}  {node.name}")
        for c, (control, value) in enumerate(zip(node.controls, entry["values"])):
            hint = hints.get((slot, c), "-")
            m = eng.profile.lookup(slot, entry["node"], c)
            name = f"{control.label:<8}"
            if control.kind == "button":
                out.append(f"    {name} {'●' if value else '○'}  key {hint}")
            elif control.kind == "switch":
                out.append(f"    {name} {'● on ' if value else '○ off'}  key {hint} (toggle)")
            elif control.kind == "knob":
                out.append(f"    {name} {value:6.3f} {_bar(value, 0.0, 1.0)}  keys {hint}")
            elif control.kind == "distance":
                out.append(f"    {name} {_distance(value, m, eng, slot, c)}  keys {hint}")
            else:
                marks = ()
                extra = ""
                if isinstance(m, AxisMapping):
                    marks = (-m.deadzone, m.deadzone, -m.deactivate_at, m.deactivate_at)
                    side = eng.map_state.axis_active.get((slot, c))
                    active = {"neg": m.negative_name, "pos": m.positive_name}.get(side, "-")
                    extra = f"  deadzone {m.deadzone:g}/{m.deactivate_at:g}  active: {active}"
                out.append(f"    {name} {value:+6.3f} {_bar(value, -1.0, 1.0, marks)}"
                           f"  keys {hint}{extra}")
    out.append("")

    held = s.runner.held_keys()
    out.append(f"engine holding: {', '.join(held) if held else 'nothing'}")
    noise = [f"±{s.sim.noise}" if s.sim.noise else "", f"±{s.sim.noise_cm} cm" if s.sim.noise_cm else ""]
    out.append(f"queue: {s.runner.depth()} waiting   noise: {' '.join(n for n in noise if n) or 'off'}")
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


def _distance(value, m, eng, slot, c):
    if value >= NO_DETECTION["distance"]:
        text = f"{'no hand':>8} {_bar(0, 2.0, DIST_BAR_MAX)}"
    else:
        marks = m.boundaries if isinstance(m, ZonesMapping) else ()
        text = f"{value:5.1f} cm {_bar(min(value, DIST_BAR_MAX), 2.0, DIST_BAR_MAX, marks)}"
    if isinstance(m, ZonesMapping):
        zone = eng.map_state.zone.get((slot, c))
        edges = ", ".join(f"{b:g}" for b in m.boundaries)
        text += f"  zones at {edges} cm  in zone: {'-' if zone is None else zone}"
    elif isinstance(m, StepsMapping):
        text += f"  step {m.step:g} cm"
    return text
