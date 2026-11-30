"""The mapper: (event, profile, state) -> actions + new state.

WHY IT IS PURE: map_event() never presses a key, sleeps, logs, or mutates
the state it is given. It only decides. That makes every rule below testable
with plain asserts (no threads, no pynput, no timing), and it means the same
decisions drive real output, --dry-run, and the FakeExecutor in tests. All
side effects happen later, in the executor on the worker thread.

`event` is a validated protocol message (dict). Only `input` ever FIRES an
action. `added` and `state` set baselines and may RELEASE holds that are no
longer valid, but never press anything (resync must not fire). `removed`
releases everything that node was holding (PROTOCOL.md Rule 5: no release or
"off" messages are sent for held buttons or on switches, so we must do it).
"""

import bisect
import math
from dataclasses import dataclass, field

from engine.actions import Hold, Press, Release
from engine.profile import AxisMapping, ButtonMapping, StepsMapping, SwitchMapping, ZonesMapping
from engine.state import EngineState, holder_name, parse_holder
from protocol.catalog import BINARY_KINDS, NODE_TYPES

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
    """Resync after (re)connect, or after a profile reload. Never fires; only
    releases what is no longer held.

    For each current hold, keep it only if the snapshot shows the same node in
    the same slot AND that control is still "on": button pressed, switch on,
    axis still past its release point on the same side, hand still in the
    same hold zone. Anything else is released.
    A control that is newly "on" in the snapshot is NOT pressed: the next real
    `input` decides. A switch that is already on stays released until it goes
    off and on again; a hand already inside a hold zone until it leaves and
    comes back; an axis still pushed out activates on its next move.
    """
    nodes = {n["slot"]: n for n in event["nodes"]}
    actions = []

    for holder, keys in list(st.holds.items()):
        slot, node, control, part = parse_holder(holder)
        n = nodes.get(slot)
        keep = (n is not None and n["node"] == node
                and _still_on(profile, st, slot, node, control, part, n["values"][control]))
        if not keep:
            actions.append(Release(keys, holder))
            del st.holds[holder]

    # Remember axis sides and zones, then rebuild per-slot memory. For a slot
    # whose node didn't change, the previous zone/side is carried over (with
    # hysteresis), so a kept hold and the remembered zone always agree.
    prev_axis, prev_zone, prev_slots = dict(st.axis_active), dict(st.zone), dict(st.slots)
    for slot in list(st.slots):
        st.forget_slot(slot)
    notes = []
    for slot, n in sorted(nodes.items()):
        same_node = prev_slots.get(slot) == n["node"]
        st.slots[slot] = n["node"]
        _set_baselines(st, profile, slot, n["node"], n["values"], prev_zone if same_node else {})
        notes += _wrong_node_notes(profile, slot, n["node"])
        if not same_node:
            continue
        # An axis side stays active only if it was active before and still is.
        for control, value in enumerate(n["values"]):
            m = profile.lookup(slot, n["node"], control)
            side = prev_axis.get((slot, control))
            if isinstance(m, AxisMapping) and side and _axis_side(value, m, side) == side:
                st.axis_active[(slot, control)] = side
    return MapResult(actions, st, MAPPED, notes)


def _still_on(profile, st, slot, node, control, part, value):
    """Is the control that owns this hold still "on" at `value`?"""
    kind = NODE_TYPES[node].controls[control].kind
    if kind in BINARY_KINDS:
        return value == 1
    m = profile.lookup(slot, node, control)
    if isinstance(m, AxisMapping):
        side = st.axis_active.get((slot, control))
        return side is not None and _axis_side(value, m, side) == side
    if isinstance(m, ZonesMapping) and part and part.startswith("zone"):
        return _zone_for(value, m, st.zone.get((slot, control))) == int(part[4:])
    return False


def _set_baselines(st, profile, slot, node, values, prev_zone=None):
    """A node's first values are a starting point, not a movement: record them
    so the next `input` is measured from here, and fire nothing."""
    st.slots[slot] = node
    for control, value in enumerate(values):
        key = (slot, control)
        m = profile.lookup(slot, node, control)
        if isinstance(m, StepsMapping):
            if not _no_detection(m, value):
                st.step_baseline[key] = value
        elif isinstance(m, ZonesMapping):
            st.zone[key] = _zone_for(value, m, (prev_zone or {}).get(key))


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
    elif isinstance(mapping, SwitchMapping):
        actions = _switch(mapping, value, st)
    elif isinstance(mapping, StepsMapping):
        actions = _steps(mapping, value, st)
    elif isinstance(mapping, ZonesMapping):
        actions = _zones(mapping, value, st)
    elif isinstance(mapping, AxisMapping):
        actions = _axis(mapping, value, st)
    else:  # pragma: no cover - profile.py only builds the types above
        actions = []
    return MapResult(actions, st, MAPPED)


def _button(m, value, st):
    """tap/type/macro fire on PRESS only; release does nothing and holding
    does not repeat. hold presses on press and releases on release."""
    holder = holder_name(m.slot, m.node, m.control)
    if value == 1:
        return _activate(m.action, holder, st)
    return _deactivate(m.action, holder, st)


def _switch(m, value, st):
    """Turning on fires "on", turning off fires "off" (either may be empty).
    If "on" is a hold, its keys stay down while the switch is on and are
    released when it turns off. Unlike a button, a switch stays at 1."""
    holder = holder_name(m.slot, m.node, m.control)
    if isinstance(m.on, Hold):
        return _activate(m.on, holder, st) if value == 1 else _deactivate(m.on, holder, st)
    action = m.on if value == 1 else m.off
    return [action] if action is not None else []


def _no_detection(m, value):
    return m.no_detection is not None and value >= m.no_detection


def _steps(m, value, st):
    """Every `step` of movement from the baseline fires one action
    (knob: clockwise/counterclockwise; distance: farther/closer).

    The baseline moves by WHOLE steps only. From 0.42 to 0.75 with step 0.05
    that is 6 steps (0.30), and the baseline becomes 0.72, so the leftover
    0.03 counts toward the next step instead of being lost. One fast turn can
    therefore fire many steps from a single message.

    REVERSE HYSTERESIS: a value resting between two step points with noise of
    about ±step/2 can step up, then straight back down, forever. With
    reverse_hysteresis > 0, moving AGAINST the direction of the last fired
    step needs that much extra movement before the first reversed step fires.
    The extra is only "paid" once per reversal: after it, steps fire every
    `step` again.

    NO HAND (ultrasonic): 400.0 cm means nothing is in front of the sensor,
    not that a hand moved to 400 cm. Pulling your hand away from 10 cm would
    otherwise fire ~78 "farther" steps. So a no-detection reading fires
    nothing and forgets the baseline; the next real reading becomes the new
    baseline, and the direction memory starts fresh.
    """
    key = (m.slot, m.control)
    if _no_detection(m, value):
        st.step_baseline.pop(key, None)
        st.step_dir.pop(key, None)
        return []
    base = st.step_baseline.get(key)
    if base is None:                     # no baseline yet: this value is it
        st.step_baseline[key] = value
        return []
    diff = value - base
    sign = 1 if diff > 0 else -1
    distance = abs(diff)
    last_dir = st.step_dir.get(key)
    if last_dir is not None and sign != last_dir:
        distance -= m.reverse_hysteresis   # reversing: pay the extra first
    steps = math.floor(distance / m.step + EPS) if distance > 0 else 0
    if steps <= 0:
        return []
    st.step_baseline[key] = round(base + sign * steps * m.step, 9)
    st.step_dir[key] = sign
    action = m.increase if sign > 0 else m.decrease
    return [action] * steps if action else []


def _zones(m, value, st):
    """Entering a new zone fires that zone's action once (a null zone fires
    nothing). A fast move that skips zones fires only the zone it lands in.
    A HOLD zone keeps its keys down while the value stays in that zone and
    releases them when it leaves, before the new zone's action."""
    key = (m.slot, m.control)
    prev = st.zone.get(key)
    zone = _zone_for(value, m, prev)
    st.zone[key] = zone
    if prev is None or zone == prev:
        return []
    return (_deactivate(m.zones[prev], _zone_holder(m, prev), st)
            + _activate(m.zones[zone], _zone_holder(m, zone), st))


def _zone_for(value, m, prev):
    """Zone index for `value`: zone i is between boundaries[i-1] and
    boundaries[i]; a value exactly on a boundary belongs to the zone above.
    The last zone has no upper edge, so 400.0 ("no hand") is the farthest zone.

    HYSTERESIS: once in a zone, the value must go `hysteresis` PAST the zone's
    edge before it counts as leaving. A knob or hand resting right on a
    boundary and jittering would otherwise flip between two zones and fire
    both actions over and over.
    """
    b = m.boundaries
    if prev is not None and 0 <= prev <= len(b):
        lo = b[prev - 1] if prev > 0 else -math.inf
        hi = b[prev] if prev < len(b) else math.inf
        if lo - m.hysteresis <= value <= hi + m.hysteresis:
            return prev
    return bisect.bisect_right(b, value)


def _zone_holder(m, zone):
    return holder_name(m.slot, m.node, m.control, f"zone{zone}")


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
    only DEACTIVATES when |value| drops below `deactivate_at` (0.2). A stick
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
