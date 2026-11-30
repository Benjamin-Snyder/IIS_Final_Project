"""The mapper: (event, profile, state) -> actions + new state.

WHY IT IS PURE: map_event() never presses a key, sleeps, logs, or mutates
the state it is given. It only decides. That makes every rule below testable
with plain asserts (no threads, no pynput, no timing), and it means the same
decisions drive real output, --dry-run, and the FakeExecutor in tests. All
side effects happen later, in the executor on the worker thread.

`event` is a validated protocol message (dict). Only `input` ever FIRES an
action. `added` and `state` set baselines and may RELEASE holds that are no
longer valid, but never press anything (resync must not fire). `removed`
releases everything that node was holding (PROTOCOL.md Rule 5: no release
messages are sent for held buttons, so we must do it ourselves).
"""

import math
from dataclasses import dataclass, field

from engine.actions import Hold, Press, Release
from engine.profile import AxisMapping, ButtonMapping, KnobSteps, KnobZones
from engine.state import EngineState, holder_name, parse_holder
from protocol.catalog import NODE_TYPES

# Statuses for an `input` event (used for the engine's log line).
MAPPED = "mapped"          # a mapping exists (it may still produce no actions)
UNMAPPED = "unmapped"      # nothing in the profile for this control
WRONG_NODE = "wrong_node"  # the profile maps this slot, but for another node type
IGNORED = "ignored"        # not something the mapper acts on

# Float slack for step counting, so 0.42 -> 0.47 counts as exactly one 0.05 step.
EPS = 1e-9


@dataclass
class MapResult:
    actions: list
    state: EngineState
    status: str = MAPPED
    notes: list = field(default_factory=list)   # human-readable warnings


def map_event(event, profile, state):
    """Pure. Returns a MapResult; `state` is not modified."""
    new = state.copy()
    handler = _HANDLERS.get(event.get("t"))
    if handler is None:
        return MapResult([], new, IGNORED)
    return handler(event, profile, new)


# ---- attach / detach / resync ---------------------------------------------

def _on_added(event, profile, st):
    slot, node = event["slot"], event["node"]
    actions = _release_slot(st, slot)   # a replaced node can't keep holding keys
    st.forget_slot(slot)
    st.slots[slot] = node
    _set_baselines(st, profile, slot, node, event["values"])
    return MapResult(actions, st, MAPPED, _wrong_node_notes(profile, slot, node))


def _on_removed(event, profile, st):
    slot = event["slot"]
    actions = _release_slot(st, slot)
    st.forget_slot(slot)
    return MapResult(actions, st, MAPPED)


def _on_state(event, profile, st):
    """Resync after (re)connect. Never fires; only releases what is no longer held.

    For each current hold, keep it only if the snapshot shows the same node in
    the same slot AND that control is still "on" (button still 1, axis still
    past its release point on the same side). Anything else is released.
    A control that is newly "on" in the snapshot is NOT pressed: the next real
    `input` decides (an axis still pushed out will activate on its next move).
    """
    nodes = {n["slot"]: n for n in event["nodes"]}
    actions = []

    for holder, keys in list(st.holds.items()):
        slot, node, control, _ = parse_holder(holder)
        n = nodes.get(slot)
        keep = (n is not None and n["node"] == node
                and _still_on(profile, st, slot, node, control, n["values"][control]))
        if not keep:
            actions.append(Release(keys, holder))
            del st.holds[holder]

    # Remember which axis sides were active, then rebuild per-slot memory.
    prev_axis = dict(st.axis_active)
    for slot in list(st.slots):
        st.forget_slot(slot)
    notes = []
    for slot, n in sorted(nodes.items()):
        st.slots[slot] = n["node"]
        _set_baselines(st, profile, slot, n["node"], n["values"])
        notes += _wrong_node_notes(profile, slot, n["node"])
        # An axis side stays active only if it was active before and still is.
        for control, value in enumerate(n["values"]):
            m = profile.lookup(slot, n["node"], control)
            side = prev_axis.get((slot, control))
            if isinstance(m, AxisMapping) and side and _axis_side(value, m, side) == side:
                st.axis_active[(slot, control)] = side
    return MapResult(actions, st, MAPPED, notes)


def _still_on(profile, st, slot, node, control, value):
    kind = NODE_TYPES[node].controls[control].kind
    if kind == "button":
        return value == 1
    if kind == "axis":
        m = profile.lookup(slot, node, control)
        side = st.axis_active.get((slot, control))
        return isinstance(m, AxisMapping) and side is not None and _axis_side(value, m, side) == side
    return False


def _set_baselines(st, profile, slot, node, values):
    """A node's first values are a starting point, not a movement: record them
    so the next `input` is measured from here, and fire nothing."""
    st.slots[slot] = node
    for control, value in enumerate(values):
        m = profile.lookup(slot, node, control)
        if isinstance(m, KnobSteps):
            st.knob_baseline[(slot, control)] = value
        elif isinstance(m, KnobZones):
            st.knob_zone[(slot, control)] = _zone_for(value, m, None)


def _release_slot(st, slot):
    actions = []
    for holder, keys in list(st.holds.items()):
        if parse_holder(holder)[0] == slot:
            actions.append(Release(keys, holder))
            del st.holds[holder]
    return actions


def _wrong_node_notes(profile, slot, node):
    expected = profile.nodes_for_slot(slot)
    if expected and node not in expected:
        return [f"profile maps slot {slot} for {', '.join(expected)}, not {node}; its input is ignored"]
    return []


# ---- input ----------------------------------------------------------------

def _on_input(event, profile, st):
    slot, control, value = event["slot"], event["control"], event["value"]
    node = st.slots.get(slot)
    if node is None:
        return MapResult([], st, IGNORED)
    mapping = profile.lookup(slot, node, control)
    if mapping is None:
        notes = _wrong_node_notes(profile, slot, node)
        return MapResult([], st, WRONG_NODE if notes else UNMAPPED, notes)

    if isinstance(mapping, ButtonMapping):
        actions = _button(mapping, value, st)
    elif isinstance(mapping, KnobSteps):
        actions = _knob_steps(mapping, value, st)
    elif isinstance(mapping, KnobZones):
        actions = _knob_zones(mapping, value, st)
    elif isinstance(mapping, AxisMapping):
        actions = _axis(mapping, value, st)
    else:  # pragma: no cover - profile.py only builds the four types above
        actions = []
    return MapResult(actions, st, MAPPED)


def _button(m, value, st):
    """tap/type/macro fire on PRESS only; release does nothing and holding
    does not repeat. hold presses on press and releases on release."""
    holder = holder_name(m.slot, m.node, m.control)
    if value == 1:
        return _activate(m.action, holder, st)
    return _deactivate(m.action, holder, st)


def _knob_steps(m, value, st):
    """Every `step` of movement from the baseline fires one action.

    The baseline moves by WHOLE steps only. From 0.42 to 0.75 with step 0.05
    that is 6 steps (0.30), and the baseline becomes 0.72, so the leftover
    0.03 counts toward the next step instead of being lost. One fast turn can
    therefore fire many steps from a single message.

    REVERSE HYSTERESIS: a knob resting between two step points with noise of
    about ±step/2 can step up, then straight back down, forever. With
    reverse_hysteresis > 0, moving AGAINST the direction of the last fired
    step needs that much extra movement before the first reversed step fires.
    The extra is only "paid" once per reversal: after it, steps fire every
    `step` again. Default 0 = no extra (plain behaviour).
    """
    key = (m.slot, m.control)
    base = st.knob_baseline.get(key)
    if base is None:                     # no baseline yet: this value is it
        st.knob_baseline[key] = value
        return []
    diff = value - base
    sign = 1 if diff > 0 else -1
    distance = abs(diff)
    last_dir = st.knob_dir.get(key)
    if last_dir is not None and sign != last_dir:
        distance -= m.reverse_hysteresis   # reversing: pay the extra first
    steps = math.floor(distance / m.step + EPS) if distance > 0 else 0
    if steps <= 0:
        return []
    st.knob_baseline[key] = round(base + sign * steps * m.step, 9)
    st.knob_dir[key] = sign
    action = m.clockwise if sign > 0 else m.counterclockwise
    return [action] * steps if action else []


def _knob_zones(m, value, st):
    """Entering a new zone fires that zone's action once. A fast turn that
    skips zones fires only the zone it lands in."""
    key = (m.slot, m.control)
    prev = st.knob_zone.get(key)
    zone = _zone_for(value, m, prev)
    st.knob_zone[key] = zone
    if prev is None or zone == prev:
        return []
    return [m.zones[zone]]


def _zone_for(value, m, prev):
    """Zone index for `value`.

    HYSTERESIS: once in a zone, the knob must go `hysteresis` PAST the zone's
    edge before it counts as leaving. A knob resting right on a boundary and
    jittering by ±0.01 would otherwise flip between two zones and fire both
    actions over and over.
    """
    n = len(m.zones)
    width = 1.0 / n
    if prev is not None and prev * width - m.hysteresis <= value <= (prev + 1) * width + m.hysteresis:
        return prev
    return min(int(value * n), n - 1)


def _axis(m, value, st):
    """One axis = two directions (negative end, positive end).

    Only one side of an axis can be active at a time, but X and Y are
    separate mappings with separate state, so diagonals (e.g. up + left)
    work naturally.
    """
    key = (m.slot, m.control)
    prev = st.axis_active.get(key)
    side = _axis_side(value, m, prev)
    if side == prev:
        return []
    actions = []
    if prev:
        actions += _deactivate(_side_action(m, prev), _side_holder(m, prev), st)
        del st.axis_active[key]
    if side:
        st.axis_active[key] = side
        actions += _activate(_side_action(m, side), _side_holder(m, side), st)
    return actions


def _axis_side(value, m, prev):
    """"neg", "pos" or None for this axis value.

    HYSTERESIS: a side ACTIVATES when |value| goes past `deadzone` (0.3) but
    only DEACTIVATES when |value| drops below `deactivate_at` (0.25). A stick
    resting near 0.3 and jittering 0.29/0.31 therefore stays on, instead of
    flickering the key down and up.
    """
    if prev == "neg" and value <= -m.deactivate_at:
        return "neg"
    if prev == "pos" and value >= m.deactivate_at:
        return "pos"
    if value < -m.deadzone:
        return "neg"
    if value > m.deadzone:
        return "pos"
    return None


def _side_action(m, side):
    return m.negative if side == "neg" else m.positive


def _side_holder(m, side):
    return holder_name(m.slot, m.node, m.control, m.negative_name if side == "neg" else m.positive_name)


# ---- shared activate / deactivate -----------------------------------------

def _activate(action, holder, st):
    """Control turned on: hold presses (and remembers it); anything else fires once."""
    if action is None:
        return []
    if isinstance(action, Hold):
        if holder in st.holds:           # already holding: never double-press
            return []
        st.holds[holder] = action.keys
        return [Press(action.keys, holder)]
    return [action]


def _deactivate(action, holder, st):
    """Control turned off: release only if this holder is actually holding."""
    keys = st.holds.pop(holder, None)
    return [Release(keys, holder)] if keys else []


_HANDLERS = {
    "added": _on_added,
    "removed": _on_removed,
    "state": _on_state,
    "input": _on_input,
}
