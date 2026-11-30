"""Load and validate a profile JSON file.

The format is documented in node-engine/README.md ("Profile format").
Nothing is hardcoded to a use: any control can be mapped to any action, and
the shape a mapping needs follows from the control's KIND in the catalog:

    button  -> "action"                                   (any action type)
    knob    -> "mode": "steps" | "zones"                  (any action but hold)
    axis    -> direction names, e.g. "left"/"right"       (any action type)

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
from engine.actions import Delay, Hold, KeyDown, KeyUp, Macro, Tap, TypeText
from engine.keys import ComboError, parse_combo
from protocol.catalog import NODE_TYPES

PROFILE_VERSION = 1

# repo_root/profiles. A bare filename given to --profile is looked up here.
PROFILES_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "profiles"))

# Direction names for each axis control, by the control's catalog label.
# (negative end, positive end). Matches PROTOCOL.md: X -1.0 = left, Y -1.0 = up.
AXIS_DIRECTIONS = {"x": ("left", "right"), "y": ("up", "down")}

# Defaults for every feel setting live in engine/defaults.py.
DEFAULT_STEP = defaults.STEP
DEFAULT_REVERSE_HYSTERESIS = defaults.REVERSE_HYSTERESIS
DEFAULT_MAX_PENDING = defaults.MAX_PENDING
DEFAULT_DEADZONE = defaults.DEADZONE
DEFAULT_DEACTIVATE_AT = defaults.DEACTIVATE_AT
DEFAULT_ZONE_HYSTERESIS = defaults.ZONE_HYSTERESIS
MAX_DELAY_MS = defaults.MAX_DELAY_MS


class ProfileError(Exception):
    """The profile can't be used. str() lists every problem, one per line."""


# ---- loaded profile model -------------------------------------------------

@dataclass(frozen=True)
class ButtonMapping:
    slot: int
    node: str
    control: int
    action: object          # Tap | Hold | TypeText | Macro


@dataclass(frozen=True)
class KnobSteps:
    slot: int
    node: str
    control: int
    step: float
    clockwise: object        # action or None (clockwise = value increasing)
    counterclockwise: object
    reverse_hysteresis: float = DEFAULT_REVERSE_HYSTERESIS  # extra movement to reverse direction
    max_pending: int = DEFAULT_MAX_PENDING  # queued steps kept per knob (None = unlimited)


@dataclass(frozen=True)
class KnobZones:
    slot: int
    node: str
    control: int
    zones: tuple             # one action per zone, low values first
    hysteresis: float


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


def load_profile(arg):
    path = resolve_profile_path(arg)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise ProfileError(f"{path}: can't read profile ({e.strerror})") from None
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ProfileError(f"{path}: not valid JSON ({e})") from None
    return parse_profile(data, path)


def parse_profile(data, path="<profile>"):
    """Validate an already-decoded profile. Raises ProfileError."""
    p = _Parser(path)
    profile = p.profile(data)
    if p.errors:
        raise ProfileError("\n".join(f"{path}: {e}" for e in p.errors))
    return profile


class _Parser:
    """Collects every error (with its JSON path) instead of stopping at the first."""

    def __init__(self, path):
        self.path = path
        self.errors = []

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")
        return None

    # generic field helpers

    def fields(self, obj, where, required, optional):
        """Check obj is an object with these keys and no others (catches typos)."""
        if not isinstance(obj, dict):
            self.err(where, "must be an object")
            return False
        ok = True
        for name in required:
            if name not in obj:
                self.err(where, f"missing field {name!r}")
                ok = False
        for name in sorted(set(obj) - set(required) - set(optional)):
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

        ctl = node.controls[control]
        base = ("slot", "node", "control")
        if ctl.kind == "button":
            return self.button(m, where, base, slot, node_name, control)
        if ctl.kind == "knob":
            return self.knob(m, where, base, slot, node_name, control)
        if ctl.kind == "axis":
            return self.axis(m, where, base, slot, node_name, control, ctl.label)
        return self.err(where, f"control kind {ctl.kind!r} can't be mapped yet")

    def button(self, m, where, base, slot, node, control):
        self.fields(m, where, base + ("action",), ("label",))
        if "action" not in m:
            return None
        action = self.action(m["action"], f"{where}.action", allow_hold=True)
        return ButtonMapping(slot, node, control, action) if action else None

    def knob(self, m, where, base, slot, node, control):
        mode = m.get("mode")
        if mode == "steps":
            self.fields(m, where, base + ("mode",), ("label", "step", "clockwise", "counterclockwise",
                                                     "reverse_hysteresis", "max_pending"))
            step = self.number(m, "step", where, DEFAULT_STEP, 0.0, 1.0, lo_open=True)
            rev = self.number(m, "reverse_hysteresis", where, DEFAULT_REVERSE_HYSTERESIS, 0.0, 1.0)
            pending = self.max_pending(m, where)
            cw = self.knob_action(m, "clockwise", where)
            ccw = self.knob_action(m, "counterclockwise", where)
            if "clockwise" not in m and "counterclockwise" not in m:
                return self.err(where, "steps mode needs 'clockwise' and/or 'counterclockwise'")
            if (step is None or rev is None or pending is False
                    or ("clockwise" in m and cw is None) or ("counterclockwise" in m and ccw is None)):
                return None
            return KnobSteps(slot, node, control, step, cw, ccw, rev, pending)
        if mode == "zones":
            self.fields(m, where, base + ("mode", "zones"), ("label", "hysteresis"))
            zones = m.get("zones")
            if not isinstance(zones, list) or not zones:
                return self.err(f"{where}.zones", "must be a non-empty list of actions")
            actions = [self.action(z, f"{where}.zones[{i}]", allow_hold=False) for i, z in enumerate(zones)]
            # Hysteresis must leave part of every zone reachable.
            width = 1.0 / len(zones)
            # Unset: the default, but at most 1/4 of a zone, so many-zone profiles stay usable.
            hyst = self.number(m, "hysteresis", where, min(DEFAULT_ZONE_HYSTERESIS, width / 4), 0.0, width / 2)
            if hyst is None or any(a is None for a in actions):
                return None
            return KnobZones(slot, node, control, tuple(actions), hyst)
        if "mode" not in m:
            return self.err(where, "knob mappings need \"mode\": \"steps\" or \"zones\"")
        return self.err(f"{where}.mode", f"must be \"steps\" or \"zones\", got {mode!r}")

    def max_pending(self, m, where):
        """Positive integer, or null/absent for unlimited. Returns False on error."""
        v = m.get("max_pending", DEFAULT_MAX_PENDING)
        if v is None:
            return None
        if isinstance(v, bool) or type(v) is not int or v < 1:
            self.err(f"{where}.max_pending", f"must be a positive integer or null (unlimited), got {v!r}")
            return False
        return v

    def knob_action(self, m, name, where):
        if name not in m:
            return None
        return self.action(m[name], f"{where}.{name}", allow_hold=False)

    def axis(self, m, where, base, slot, node, control, label):
        neg_name, pos_name = AXIS_DIRECTIONS[label]
        self.fields(m, where, base, ("label", "deadzone", "deactivate_at", neg_name, pos_name))
        if neg_name not in m and pos_name not in m:
            return self.err(where, f"axis mapping needs {neg_name!r} and/or {pos_name!r}")
        dz = self.number(m, "deadzone", where, DEFAULT_DEADZONE, 0.0, 1.0, lo_open=True)
        off = self.number(m, "deactivate_at", where, DEFAULT_DEACTIVATE_AT, 0.0, 1.0)
        if dz is not None and off is not None and off >= dz:
            self.err(f"{where}.deactivate_at",
                     f"must be lower than deadzone ({off:g} >= {dz:g}); that gap is the hysteresis")
            return None
        neg = self.action(m[neg_name], f"{where}.{neg_name}", allow_hold=True) if neg_name in m else None
        pos = self.action(m[pos_name], f"{where}.{pos_name}", allow_hold=True) if pos_name in m else None
        if dz is None or off is None or (neg_name in m and neg is None) or (pos_name in m and pos is None):
            return None
        return AxisMapping(slot, node, control, dz, off, neg, pos, neg_name, pos_name)

    # actions

    def action(self, a, where, allow_hold):
        if not isinstance(a, dict):
            return self.err(where, "must be an object with a \"type\"")
        t = a.get("type")
        if t in ("tap", "hold"):
            if not self.fields(a, where, ("type", "keys"), ()):
                return None
            if t == "hold" and not allow_hold:
                return self.err(f"{where}.type",
                                "hold isn't allowed on a knob (a knob step or zone has no release); "
                                "use tap, type or macro")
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
