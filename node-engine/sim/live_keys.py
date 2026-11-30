"""Load and validate the live-mode key layout (sim/live_keys.json by default).

Which physical key drives which slot/control. Errors name the file and the
exact field, like profile errors do.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from protocol.catalog import NODE_TYPES
from sim.live_tap import KEYCODES

DEFAULT_PATH = Path(__file__).with_name("live_keys.json")
MODIFIERS = ("cmd", "ctrl", "alt", "shift")


class LiveKeysError(Exception):
    pass


@dataclass(frozen=True)
class Hotkey:
    mods: frozenset
    key: str
    text: str = ""          # as written in the config, e.g. "ctrl+alt+l"

    def describe(self):
        return self.text or "+".join(sorted(self.mods) + [self.key])


@dataclass(frozen=True)
class LiveKeys:
    layout: tuple       # ((slot, node, values or None), ...): nodes added at start
    buttons: dict       # key -> (slot, control)
    knobs: dict         # key -> (slot, control, +1 / -1)
    sticks: dict        # key -> (slot, axis control, -1 / +1)
    panic: str
    exit: tuple
    pause: Hotkey
    switches: dict = None   # key -> (slot, control): each press toggles the switch
    distances: dict = None  # key -> (slot, control, -1 closer / +1 farther)
    hands: dict = None      # key -> (slot, control): take the hand away / bring it back

    def drive_keys(self):
        return (set(self.buttons) | set(self.knobs) | set(self.sticks) | set(self.switches or {})
                | set(self.distances or {}) | set(self.hands or {}) | {self.panic, *self.exit})


def load_live_keys(path=None):
    path = Path(path) if path else DEFAULT_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise LiveKeysError(f"{path}: can't read ({e.strerror})") from None
    except ValueError as e:
        raise LiveKeysError(f"{path}: not valid JSON ({e})") from None
    errors = []
    keys = _parse(data, errors)
    if errors:
        raise LiveKeysError("\n".join(f"{path}: {e}" for e in errors))
    return keys


def _parse(d, errors):
    def err(where, msg):
        errors.append(f"{where}: {msg}")

    used = {}

    def key(v, where):
        if v not in KEYCODES:
            err(where, f"{v!r} can't be a live-mode key (use a letter, digit, punctuation, "
                       "f1-f20, space, enter, tab, esc, backspace, delete, arrows, home/end/pageup/pagedown)")
            return None
        if v in used:
            err(where, f"key {v!r} is already used by {used[v]}")
        used[v] = where
        return v

    def int_field(obj, name, where):
        v = obj.get(name)
        if isinstance(v, bool) or type(v) is not int or v < 0:
            err(f"{where}.{name}", f"must be a non-negative integer, got {v!r}")
            return None
        return v

    if not isinstance(d, dict):
        err("(top level)", "must be an object")
        return None

    layout = []
    for i, n in enumerate(d.get("layout", [])):
        w = f"layout[{i}]"
        slot = int_field(n, "slot", w)
        if n.get("node") not in NODE_TYPES:
            err(f"{w}.node", f"unknown node type {n.get('node')!r}")
            continue
        layout.append((slot, n["node"], n.get("values")))

    buttons = {}
    for i, b in enumerate(d.get("buttons", [])):
        w = f"buttons[{i}]"
        k, slot, ctl = key(b.get("key"), f"{w}.key"), int_field(b, "slot", w), int_field(b, "control", w)
        if None not in (k, slot, ctl):
            buttons[k] = (slot, ctl)

    knobs = {}
    for i, kn in enumerate(d.get("knobs", [])):
        w = f"knobs[{i}]"
        slot, ctl = int_field(kn, "slot", w), int_field(kn, "control", w)
        for name, sign in (("down", -1), ("up", +1)):
            k = key(kn.get(name), f"{w}.{name}")
            if None not in (k, slot, ctl):
                knobs[k] = (slot, ctl, sign)

    sticks = {}
    for i, j in enumerate(d.get("joysticks", [])):
        w = f"joysticks[{i}]"
        slot = int_field(j, "slot", w)
        # PROTOCOL.md: X -1.0 = left, Y -1.0 = up.
        for name, ctl, sign in (("left", 0, -1), ("right", 0, +1), ("up", 1, -1), ("down", 1, +1)):
            k = key(j.get(name), f"{w}.{name}")
            if None not in (k, slot):
                sticks[k] = (slot, ctl, sign)

    switches = {}
    for i, sw in enumerate(d.get("switches", [])):
        w = f"switches[{i}]"
        k, slot, ctl = key(sw.get("key"), f"{w}.key"), int_field(sw, "slot", w), int_field(sw, "control", w)
        if None not in (k, slot, ctl):
            switches[k] = (slot, ctl)

    distances, hands = {}, {}
    for i, ds in enumerate(d.get("distances", [])):
        w = f"distances[{i}]"
        slot, ctl = int_field(ds, "slot", w), int_field(ds, "control", w)
        for name, sign in (("closer", -1), ("farther", +1)):
            k = key(ds.get(name), f"{w}.{name}")
            if None not in (k, slot, ctl):
                distances[k] = (slot, ctl, sign)
        if "hand" in ds:
            k = key(ds.get("hand"), f"{w}.hand")
            if None not in (k, slot, ctl):
                hands[k] = (slot, ctl)

    panic = key(d.get("panic"), "panic")
    exits = d.get("exit", [])
    if not isinstance(exits, list) or not exits:
        err("exit", "must be a non-empty list of keys")
        exits = []
    exits = tuple(k for i, e in enumerate(exits) if (k := key(e, f"exit[{i}]")))

    pause = None
    parts = str(d.get("pause", "")).split("+")
    mods, last = parts[:-1], parts[-1]
    if not mods or any(m not in MODIFIERS for m in mods) or last not in KEYCODES:
        # A modifier is required so the hotkey can't collide with a drive key.
        err("pause", f"must be modifier(s) + one key, like \"ctrl+alt+l\", got {d.get('pause')!r}")
    else:
        pause = Hotkey(frozenset(mods), last, d["pause"])
    return LiveKeys(tuple(layout), buttons, knobs, sticks, panic, exits, pause, switches, distances, hands)
