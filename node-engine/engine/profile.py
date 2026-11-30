"""Load and validate a profile JSON file.

The format is documented in node-engine/README.md ("Profile format").
Nothing is hardcoded to a use: any control can be mapped to any action, and
the shape a mapping needs follows from the control's KIND in the catalog
(see engine/kinds.py for the full table):

    button    -> "action"                              (any action type)
    switch    -> "on" / "off"                          (or "on": hold = held while on)
    axis      -> direction names, e.g. "left"/"right"  (any action type)
    knob      -> "mode": "steps" | "zones"             (0.0-1.0, equal zones)
    distance  -> "mode": "steps" | "zones"             (cm, zones at "boundaries")

Any object may also carry a "_comment" string, which is ignored.

Every problem is reported with the file and the exact JSON path, e.g.
    profiles/x.json: mappings[2].action.keys: unknown key 'comand'
and load_profile() raises ProfileError listing all of them. The engine must
refuse to start on a ProfileError.
"""

import json
import math
import os
from dataclasses import dataclass

from engine import defaults
from engine import defaults as _defaults
from engine.actions import Delay, Hold, KeyDown, KeyUp, Macro, Tap, TypeText
from engine.keys import ComboError, parse_combo
from engine.kinds import AXIS_DIRECTIONS, RANGE_KINDS, SWITCH_OFF_HOLD_REASON
from protocol.catalog import KIND_RANGES, NODE_TYPES

PROFILE_VERSION = 1

# repo_root/profiles. A bare filename given to --profile is looked up here.
PROFILES_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "profiles"))

# Defaults for every feel setting live in engine/defaults.py. The parser takes
# a Defaults object so the GUI's settings can override them at runtime.
DEFAULT_MAX_PENDING = defaults.MAX_PENDING
MAX_DELAY_MS = defaults.MAX_DELAY_MS

# Allowed on every object; ignored by the engine. Lets example profiles
# explain themselves (JSON has no comments).
COMMENT = "_comment"


class ProfileError(Exception):
    """The profile can't be used. str() lists every problem, one per line
    ("file: path: message"); `.items` has the same as [(path, message)] for
    the GUI, which shows each message on the field at `path`."""

    def __init__(self, text, items=()):
        super().__init__(text)
        self.items = list(items)


# ---- loaded profile model -------------------------------------------------

@dataclass(frozen=True)
class ButtonMapping:
    slot: int
    node: str
    control: int
    action: object          # Tap | Hold | TypeText | Macro


@dataclass(frozen=True)
class SwitchMapping:
    slot: int
    node: str
    control: int
    on: object              # action fired when the switch turns on, a Hold
                            # (keys held while on), or None
    off: object             # action fired when it turns off, or None (never a Hold)


@dataclass(frozen=True)
class StepsMapping:
    """Knob or distance "steps" mode: every `step` of movement fires one action."""
    slot: int
    node: str
    control: int
    step: float
    increase: object         # action as the value goes up (knob: clockwise, distance: farther)
    decrease: object         # action as it goes down (counterclockwise / closer)
    reverse_hysteresis: float  # extra movement to step back the other way
    max_pending: int         # queued steps kept per control (None = unlimited)
    increase_name: str = "clockwise"
    decrease_name: str = "counterclockwise"
    no_detection: float = None  # a reading meaning "nothing there": fires no steps


@dataclass(frozen=True)
class ZonesMapping:
    """Knob or distance "zones" mode: entering a zone fires that zone's action."""
    slot: int
    node: str
    control: int
    boundaries: tuple        # N ascending values splitting the range into N+1 zones
    zones: tuple             # one action (or None) per zone, lowest values first
    hysteresis: float        # how far past an edge the value must go to change zone


@dataclass(frozen=True)
class AxisMapping:
    slot: int
    node: str
    control: int
    deadzone: float          # activate when |value| goes past this
    deactivate_at: float     # deactivate when |value| drops below this
    negative: object         # action for the -1.0 end (left / up) or None
    positive: object         # action for the +1.0 end (right / down) or None
    negative_name: str
    positive_name: str


@dataclass(frozen=True)
class Profile:
    name: str
    path: str
    mappings: dict           # (slot, node, control) -> mapping

    def lookup(self, slot, node, control):
        return self.mappings.get((slot, node, control))

    def nodes_for_slot(self, slot):
        """Node types this profile has any mapping for in `slot`."""
        return sorted({n for (s, n, _) in self.mappings if s == slot})


# ---- loading ----------------------------------------------------------------

def resolve_profile_path(arg):
    """A bare filename ("default.json") is looked up in repo_root/profiles;
    anything with a directory in it is used as a normal path."""
    if os.path.dirname(arg) == "":
        return os.path.join(PROFILES_DIR, arg)
    return arg


def load_profile(arg, defaults=None):
    path = resolve_profile_path(arg)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        msg = f"can't read profile ({e.strerror})"
        raise ProfileError(f"{path}: {msg}", [("(file)", msg)]) from None
    try:
        data = json.loads(text)
    except ValueError as e:
        msg = f"not valid JSON ({e})"
        raise ProfileError(f"{path}: {msg}", [("(json)", msg)]) from None
    return parse_profile(data, path, defaults)


def parse_profile(data, path="<profile>", defaults=None):
    """Validate an already-decoded profile. Raises ProfileError.

    `defaults` (an engine.defaults.Defaults) supplies every setting a mapping
    leaves out; None means the built-in defaults."""
    p = _Parser(path, defaults or _defaults.Defaults())
    profile = p.profile(data)
    if p.errors:
        raise ProfileError("\n".join(f"{path}: {where}: {msg}" for where, msg in p.errors), p.errors)
    return profile


class _Parser:
    """Collects every error (with its JSON path) instead of stopping at the first."""

    def __init__(self, path, defaults):
        self.path = path
        self.defaults = defaults
        self.errors = []           # [(path, message)]

    def err(self, where, msg):
        self.errors.append((where, msg))
        return None

    # generic field helpers

    def fields(self, obj, where, required, optional):
        """Check obj is an object with these keys and no others (catches typos).
        "_comment" is always allowed (and must be a string)."""
        if not isinstance(obj, dict):
            self.err(where, "must be an object")
            return False
        ok = True
        for name in required:
            if name not in obj:
                self.err(where, f"missing field {name!r}")
                ok = False
        if COMMENT in obj and not isinstance(obj[COMMENT], str):
            self.err(f"{where}.{COMMENT}", "must be a string")
            ok = False
        for name in sorted(set(obj) - set(required) - set(optional) - {COMMENT}):
            allowed = ", ".join(sorted(set(required) | set(optional)))
            self.err(f"{where}.{name}", f"unknown field (allowed here: {allowed})")
            ok = False
        return ok

    def number(self, obj, name, where, default, lo, hi, lo_open=False):
        if name not in obj:
            return default
        v = obj[name]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            return self.err(f"{where}.{name}", f"must be a number, got {v!r}")
        bad_lo = v <= lo if lo_open else v < lo
        if bad_lo or v > hi:
            bracket = "(" if lo_open else "["
            return self.err(f"{where}.{name}", f"{v!r} is out of range {bracket}{lo}, {hi}]")
        return float(v)

    def combo(self, value, where):
        try:
            return parse_combo(value)
        except ComboError as e:
            return self.err(where, str(e))

    # top level

    def profile(self, data):
        if not self.fields(data, "(top level)", ("version", "mappings"), ("name",)):
            if not isinstance(data, dict):
                return None
        version = data.get("version")
        if "version" in data and (isinstance(version, bool) or version != PROFILE_VERSION):
            self.err("version", f"unsupported version {version!r} (this engine reads version {PROFILE_VERSION})")
        name = data.get("name", os.path.basename(self.path))
        if not isinstance(name, str):
            self.err("name", "must be a string")
        mappings = data.get("mappings", [])
        if not isinstance(mappings, list):
            self.err("mappings", "must be a list")
            mappings = []

        table, first_seen = {}, {}
        for i, m in enumerate(mappings):
            where = f"mappings[{i}]"
            mapping = self.mapping(m, where)
            if mapping is None:
                continue
            key = (mapping.slot, mapping.node, mapping.control)
            if key in table:
                self.err(where, f"duplicate mapping for slot {key[0]} {key[1]} control {key[2]} "
                                f"(already in {first_seen[key]})")
                continue
            table[key] = mapping
            first_seen[key] = where
        return Profile(name=name if isinstance(name, str) else "?", path=self.path, mappings=table)

    # one mapping

    def mapping(self, m, where):
        if not isinstance(m, dict):
            return self.err(where, "must be an object")
        # Find the control's kind first: it decides which fields are allowed.
        slot, node_name, control = m.get("slot"), m.get("node"), m.get("control")
        bad = False
        for name, v in (("slot", slot), ("control", control)):
            if name not in m:
                self.err(where, f"missing field {name!r}")
                bad = True
            elif isinstance(v, bool) or type(v) is not int or v < 0:
                self.err(f"{where}.{name}", f"must be a non-negative integer, got {v!r}")
                bad = True
        if "node" not in m:
            return self.err(where, "missing field 'node'")
        node = NODE_TYPES.get(node_name)
        if node is None:
            return self.err(f"{where}.node", f"unknown node type {node_name!r} (known: {', '.join(NODE_TYPES)})")
        if bad:
            return None
        if control >= node.count:
            return self.err(f"{where}.control", f"{node_name} has controls 0-{node.count - 1}, not {control}")

        # The KIND decides the shape (engine/kinds.py), never the node name.
        ctl = node.controls[control]
        base = ("slot", "node", "control")
        if ctl.kind == "button":
            return self.button(m, where, base, slot, node_name, control)
        if ctl.kind == "switch":
            return self.switch(m, where, base, slot, node_name, control)
        if ctl.kind == "axis":
            return self.axis(m, where, base, slot, node_name, control, ctl.label)
        if ctl.kind in RANGE_KINDS:
            return self.ranged(m, where, base, slot, node_name, control, ctl.kind)
        return self.err(where, f"control kind {ctl.kind!r} can't be mapped yet")

    def button(self, m, where, base, slot, node, control):
        self.fields(m, where, base + ("action",), ("label",))
        if "action" not in m:
            return None
        action = self.action(m["action"], f"{where}.action", allow_hold=True)
        return ButtonMapping(slot, node, control, action) if action else None

    def switch(self, m, where, base, slot, node, control):
        """"on" and "off" are each optional (absent or null = nothing), but not
        both. "on" may be a hold (keys held while the switch is on); then "off"
        must be empty, because turning off is what releases them."""
        ok = self.fields(m, where, base, ("label", "on", "off"))
        on_raw, off_raw = m.get("on"), m.get("off")
        if on_raw is None and off_raw is None:
            return self.err(where, 'switch mapping needs "on" and/or "off"')
        on = self.action(on_raw, f"{where}.on", allow_hold=True) if on_raw is not None else None
        off = (self.action(off_raw, f"{where}.off", allow_hold=False, no_hold_reason=SWITCH_OFF_HOLD_REASON)
               if off_raw is not None else None)
        if isinstance(on, Hold) and off_raw is not None:
            return self.err(f"{where}.off", 'must be empty when "on" is a hold '
                                            "(the keys are released when the switch turns off)")
        if not ok or (on_raw is not None and on is None) or (off_raw is not None and off is None):
            return None
        return SwitchMapping(slot, node, control, on, off)

    def ranged(self, m, where, base, slot, node, control, kind):
        """Knob and distance: "steps" or "zones", with per-kind names/defaults."""
        k = RANGE_KINDS[kind]
        mode = m.get("mode")
        if mode == "steps":
            return self.steps(m, where, base, slot, node, control, kind, k)
        if mode == "zones":
            return self.zones(m, where, base, slot, node, control, kind, k)
        if "mode" not in m:
            return self.err(where, f"{node} mappings need \"mode\": \"steps\" or \"zones\"")
        return self.err(f"{where}.mode", f"must be \"steps\" or \"zones\", got {mode!r}")

    def steps(self, m, where, base, slot, node, control, kind, k):
        lo, hi = KIND_RANGES[kind]
        span = hi - lo
        self.fields(m, where, base + ("mode",), ("label", "step", k.increase, k.decrease,
                                                 "reverse_hysteresis", "max_pending"))
        step = self.number(m, "step", where, k.default(self.defaults, "step"), 0.0, span, lo_open=True)
        rev = self.number(m, "reverse_hysteresis", where, k.default(self.defaults, "reverse_hysteresis"),
                          0.0, span)
        pending = self.max_pending(m, where)
        inc = self.optional_action(m, k.increase, where, False, k.no_hold_reason)
        dec = self.optional_action(m, k.decrease, where, False, k.no_hold_reason)
        if m.get(k.increase) is None and m.get(k.decrease) is None:
            return self.err(where, f"steps mode needs '{k.increase}' and/or '{k.decrease}'")
        if (step is None or rev is None or pending is False
                or (m.get(k.increase) is not None and inc is None)
                or (m.get(k.decrease) is not None and dec is None)):
            return None
        return StepsMapping(slot, node, control, step, inc, dec, rev, pending,
                            k.increase, k.decrease, k.no_detection)

    def zones(self, m, where, base, slot, node, control, kind, k):
        lo, hi = KIND_RANGES[kind]
        required = base + ("mode", "zones") + (("boundaries",) if k.zone_boundaries else ())
        ok = self.fields(m, where, required, ("label", "hysteresis"))
        zones = m.get("zones")
        if not isinstance(zones, list) or not zones:
            return self.err(f"{where}.zones", "must be a non-empty list of actions (null = no action)")
        if k.zone_boundaries:
            boundaries = self.boundaries(m.get("boundaries"), f"{where}.boundaries", lo, hi)
            if boundaries is None:
                return None
            if len(zones) != len(boundaries) + 1:
                return self.err(f"{where}.zones", f"has {len(zones)} zones, but {len(boundaries)} "
                                                  f"boundaries make {len(boundaries) + 1}")
        else:
            n = len(zones)
            boundaries = tuple(lo + (hi - lo) * i / n for i in range(1, n))
        actions, bad = [], not ok
        for i, z in enumerate(zones):
            if z is None:
                actions.append(None)          # this zone does nothing
                continue
            a = self.action(z, f"{where}.zones[{i}]", allow_hold=k.zone_hold, no_hold_reason=k.no_hold_reason)
            bad |= a is None
            actions.append(a)
        # Hysteresis must leave part of every zone reachable: at most half the
        # narrowest zone. Unset: the default, but at most 1/4 of the narrowest,
        # so profiles with many small zones stay usable.
        edges = (lo,) + boundaries + (hi,)
        narrowest = min(b - a for a, b in zip(edges, edges[1:]))
        hyst = self.number(m, "hysteresis", where, min(k.default(self.defaults, "zone_hysteresis"), narrowest / 4),
                           0.0, narrowest / 2)
        if hyst is None or bad:
            return None
        return ZonesMapping(slot, node, control, boundaries, tuple(actions), hyst)

    def boundaries(self, v, where, lo, hi):
        """Strictly increasing numbers strictly inside the kind's range."""
        if not isinstance(v, list):
            return self.err(where, "must be a list of numbers (N boundaries make N+1 zones)")
        out, ok = [], True
        for i, b in enumerate(v):
            if isinstance(b, bool) or not isinstance(b, (int, float)) or not math.isfinite(b):
                self.err(f"{where}[{i}]", f"must be a number, got {b!r}")
                ok = False
                continue
            if not lo < b < hi:
                self.err(f"{where}[{i}]", f"{b!r} must be between {lo:g} and {hi:g} (exclusive)")
                ok = False
            elif out and b <= out[-1]:
                self.err(f"{where}[{i}]", f"{b!r} must be larger than the boundary before it ({out[-1]:g})")
                ok = False
            out.append(float(b))
        return tuple(out) if ok else None

    def max_pending(self, m, where):
        """Positive integer, or null/absent for unlimited. Returns False on error."""
        v = m.get("max_pending", DEFAULT_MAX_PENDING)
        if v is None:
            return None
        if isinstance(v, bool) or type(v) is not int or v < 1:
            self.err(f"{where}.max_pending", f"must be a positive integer or null (unlimited), got {v!r}")
            return False
        return v

    def optional_action(self, m, name, where, allow_hold, no_hold_reason=None):
        """An action that may be absent or null (= nothing)."""
        if m.get(name) is None:
            return None
        return self.action(m[name], f"{where}.{name}", allow_hold=allow_hold, no_hold_reason=no_hold_reason)

    def axis(self, m, where, base, slot, node, control, label):
        neg_name, pos_name = AXIS_DIRECTIONS[label]
        self.fields(m, where, base, ("label", "deadzone", "deactivate_at", neg_name, pos_name))
        if m.get(neg_name) is None and m.get(pos_name) is None:
            return self.err(where, f"axis mapping needs {neg_name!r} and/or {pos_name!r}")
        dz = self.number(m, "deadzone", where, self.defaults.deadzone, 0.0, 1.0, lo_open=True)
        off = self.number(m, "deactivate_at", where, self.defaults.deactivate_at, 0.0, 1.0)
        if dz is not None and off is not None and off >= dz:
            self.err(f"{where}.deactivate_at",
                     f"must be lower than deadzone ({off:g} >= {dz:g}); that gap is the hysteresis")
            return None
        neg = self.optional_action(m, neg_name, where, True)
        pos = self.optional_action(m, pos_name, where, True)
        if (dz is None or off is None or (m.get(neg_name) is not None and neg is None)
                or (m.get(pos_name) is not None and pos is None)):
            return None
        return AxisMapping(slot, node, control, dz, off, neg, pos, neg_name, pos_name)

    # actions

    def action(self, a, where, allow_hold, no_hold_reason=None):
        if not isinstance(a, dict):
            return self.err(where, "must be an object with a \"type\"")
        t = a.get("type")
        if t in ("tap", "hold"):
            if not self.fields(a, where, ("type", "keys"), ()):
                return None
            if t == "hold" and not allow_hold:
                return self.err(f"{where}.type", no_hold_reason or "hold isn't allowed here")
            keys = self.combo(a["keys"], f"{where}.keys")
            if keys is None:
                return None
            return Tap(keys) if t == "tap" else Hold(keys)
        if t == "type":
            if not self.fields(a, where, ("type", "text"), ()):
                return None
            return TypeText(a["text"]) if self.text(a["text"], f"{where}.text") else None
        if t == "macro":
            if not self.fields(a, where, ("type", "steps"), ()):
                return None
            return self.macro(a["steps"], f"{where}.steps")
        if "type" not in a:
            return self.err(where, "missing field 'type'")
        return self.err(f"{where}.type", f"unknown action type {t!r} (known: tap, hold, type, macro)")

    def text(self, v, where):
        if not isinstance(v, str) or v == "":
            self.err(where, "must be a non-empty string")
            return False
        return True

    def macro(self, steps, where):
        if not isinstance(steps, list) or not steps:
            return self.err(where, "must be a non-empty list of steps")
        out = []
        down = {}          # key -> path of the step that pressed it
        errors_before = len(self.errors)
        for i, s in enumerate(steps):
            sw = f"{where}[{i}]"
            if not isinstance(s, dict) or len(s) != 1:
                self.err(sw, "each step must be an object with exactly one of: tap, down, up, text, delay_ms")
                continue
            (kind, value), = s.items()
            if kind in ("tap", "down", "up"):
                keys = self.combo(value, f"{sw}.{kind}")
                if keys is None:
                    continue
                if kind == "tap":
                    out.append(Tap(keys))
                elif kind == "down":
                    for k in keys:
                        if k in down:
                            self.err(f"{sw}.down", f"{k!r} is already down (from {down[k]})")
                        down[k] = sw
                    out.append(KeyDown(keys))
                else:
                    for k in keys:
                        if k not in down:
                            self.err(f"{sw}.up", f"{k!r} isn't down at this point in the macro")
                        down.pop(k, None)
                    out.append(KeyUp(keys))
            elif kind == "text":
                if self.text(value, f"{sw}.text"):
                    out.append(TypeText(value))
            elif kind == "delay_ms":
                ms = self.number(s, "delay_ms", sw, None, 0, MAX_DELAY_MS)
                if ms is not None:
                    out.append(Delay(ms))
            else:
                self.err(f"{sw}.{kind}", "unknown step (use one of: tap, down, up, text, delay_ms)")
        # A macro must never leave a key stuck down after it finishes.
        for k, at in down.items():
            self.err(where, f"{k!r} is pressed at {at} but never released; add an \"up\" step")
        if len(self.errors) != errors_before:
            return None
        return Macro(tuple(out))
