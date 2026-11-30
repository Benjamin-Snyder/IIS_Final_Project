"""GET /api/catalog: everything the GUI needs to render and edit, as data.

The GUI hardcodes no node, control, kind, action type or key name. It draws
each node from `node_types`, decides which editor to show for a control from
its kind's `mapping`, and fills the key picker from `keys`. All of it comes
from the same tables the engine itself uses:
    protocol/catalog.py   node types, controls, kinds, ranges
    engine/kinds.py       how each kind is mapped (shapes, modes, names)
    engine/keys.py        the allowed key names
    engine/defaults.py    default settings (with the user's overrides)
"""

from engine import defaults as defaults_module
from engine.keys import DIGITS, FUNCTION_KEYS, KEY_NAMES, LETTERS, MEDIA, MODIFIERS, NAMED, PUNCTUATION
from engine.kinds import AXIS_DIRECTIONS, RANGE_KINDS
from protocol.catalog import (BINARY_KINDS, BINARY_WORDS, KIND_ENDPOINTS, KIND_RANGES, KIND_THRESHOLDS,
                              KIND_UNITS, NO_DETECTION, NODE_TYPES)

ALL_ACTIONS = ["tap", "hold", "type", "macro"]
NO_HOLD = ["tap", "type", "macro"]

# Glyphs/labels the GUI shows on key caps. Keys not listed show their name.
# No emoji code points (U+21A9, U+2196 and U+2198 render as colour emoji on
# some systems): the GUI's design test (gui/src/design.test.ts) checks the catalog for them.
KEY_LABELS = {
    "cmd": "⌘", "shift": "⇧", "alt": "⌥", "ctrl": "⌃",
    "enter": "↵", "tab": "⇥", "esc": "esc", "backspace": "⌫", "delete": "⌦",
    "up": "↑", "down": "↓", "left": "←", "right": "→", "space": "Space",
    "home": "Home", "end": "End", "pageup": "⇞", "pagedown": "⇟", "capslock": "⇪",
    "volumeup": "Vol +", "volumedown": "Vol −", "mute": "Mute",
    "playpause": "Play/Pause", "nexttrack": "Next", "prevtrack": "Prev",
}
KEY_TITLES = {
    "cmd": "Command (⌘ on a Mac, Windows key on a PC)", "ctrl": "Control", "alt": "Option / Alt",
    "shift": "Shift", "backspace": "Backspace (the Mac delete key)", "delete": "Forward delete",
}

# KeyboardEvent.code -> engine key name, for the GUI's "press the keys" field.
# Physical positions, so it works the same on any keyboard layout.
BROWSER_CODES = {
    **{f"Key{c.upper()}": c for c in LETTERS},
    **{f"Digit{d}": d for d in DIGITS},
    **{f"F{n}": f"f{n}" for n in range(1, 21)},
    "MetaLeft": "cmd", "MetaRight": "cmd", "OSLeft": "cmd", "OSRight": "cmd",
    "ControlLeft": "ctrl", "ControlRight": "ctrl", "AltLeft": "alt", "AltRight": "alt",
    "ShiftLeft": "shift", "ShiftRight": "shift",
    "Space": "space", "Enter": "enter", "NumpadEnter": "enter", "Tab": "tab", "Escape": "esc",
    "Backspace": "backspace", "Delete": "delete", "CapsLock": "capslock",
    "ArrowUp": "up", "ArrowDown": "down", "ArrowLeft": "left", "ArrowRight": "right",
    "Home": "home", "End": "end", "PageUp": "pageup", "PageDown": "pagedown",
    "Minus": "-", "Equal": "=", "BracketLeft": "[", "BracketRight": "]", "Semicolon": ";",
    "Quote": "'", "Comma": ",", "Period": ".", "Slash": "/", "Backslash": "\\", "Backquote": "`",
    "AudioVolumeUp": "volumeup", "AudioVolumeDown": "volumedown", "AudioVolumeMute": "mute",
    "MediaPlayPause": "playpause", "MediaTrackNext": "nexttrack", "MediaTrackPrevious": "prevtrack",
}


def _setting(default, lo, hi, lo_open=False, unit="", note=""):
    return {"default": default, "min": lo, "max": hi, "min_exclusive": lo_open, "unit": unit, "note": note}


def _mapping(kind, d):
    """How a control of `kind` is mapped (mirrors engine/profile.py)."""
    if kind == "button":
        return {"shape": "action", "actions": ALL_ACTIONS}
    if kind == "switch":
        return {"shape": "on_off",
                "on": {"actions": ALL_ACTIONS, "hold_means": "the keys stay down while the switch is on"},
                "off": {"actions": NO_HOLD},
                "rules": ['either may be empty, but not both', '"off" must be empty when "on" is a hold']}
    if kind == "axis":
        return {"shape": "directions", "directions": {k: list(v) for k, v in AXIS_DIRECTIONS.items()},
                "actions": ALL_ACTIONS,
                "settings": {"deadzone": _setting(d.deadzone, 0.0, 1.0, True),
                             "deactivate_at": _setting(d.deactivate_at, 0.0, 1.0,
                                                       note="must be lower than deadzone")}}
    if kind in RANGE_KINDS:
        k = RANGE_KINDS[kind]
        lo, hi = KIND_RANGES[kind]
        span = hi - lo
        zone_actions = ALL_ACTIONS if k.zone_hold else NO_HOLD
        return {
            "shape": "modes",
            "unit": k.unit,
            "modes": {
                "steps": {"increase": k.increase, "decrease": k.decrease, "actions": NO_HOLD,
                          "settings": {
                              "step": _setting(k.default(d, "step"), 0.0, span, True, k.unit),
                              "reverse_hysteresis": _setting(k.default(d, "reverse_hysteresis"), 0.0, span,
                                                             unit=k.unit),
                              "max_pending": {"default": defaults_module.MAX_PENDING, "min": 1,
                                              "note": "null = unlimited"}},
                          "no_detection_fires_nothing": k.no_detection is not None},
                "zones": {"boundaries": "custom" if k.zone_boundaries else "equal",
                          "actions": zone_actions, "null_means": "this zone does nothing",
                          "hold_means": "the keys stay down while the value is in that zone" if k.zone_hold else None,
                          "settings": {"hysteresis": _setting(
                              k.default(d, "zone_hysteresis"), 0.0, span / 2, unit=k.unit,
                              note="at most half the narrowest zone; left out = the default, "
                                   "but at most a quarter of the narrowest zone")}},
            },
        }
    return {"shape": "none"}


def build_catalog(d=None):
    d = d or defaults_module.Defaults()
    kinds = {}
    for kind, (lo, hi) in KIND_RANGES.items():
        kinds[kind] = {
            "range": [lo, hi],
            "binary": kind in BINARY_KINDS,
            "words": list(BINARY_WORDS.get(kind, ())),
            "unit": KIND_UNITS.get(kind, ""),
            "threshold": KIND_THRESHOLDS.get(kind),
            "endpoints": list(KIND_ENDPOINTS.get(kind, ())),
            "no_detection": NO_DETECTION.get(kind),
            "mapping": _mapping(kind, d),
        }
    groups = [("Modifiers", MODIFIERS), ("Letters", LETTERS), ("Digits", DIGITS),
              ("Function", FUNCTION_KEYS), ("Navigation / editing", NAMED), ("Media", MEDIA),
              ("Punctuation", PUNCTUATION)]
    return {
        "node_types": [
            {"name": n.name, "display": n.display or n.name,
             "controls": [{"index": i, "label": c.label, "display": c.display or c.label,
                           "symbol": c.symbol, "kind": c.kind} for i, c in enumerate(n.controls)]}
            for n in NODE_TYPES.values()],
        "kinds": kinds,
        "actions": {
            "types": [{"type": "tap", "fields": ["keys"]}, {"type": "hold", "fields": ["keys"]},
                      {"type": "type", "fields": ["text"]}, {"type": "macro", "fields": ["steps"]}],
            "macro_steps": ["tap", "down", "up", "text", "delay_ms"],
            "max_delay_ms": defaults_module.MAX_DELAY_MS,
            "rules": ["every key a macro puts down must be released with an up step"],
        },
        "keys": {
            "groups": [{"name": g, "keys": [{"name": k, "label": KEY_LABELS.get(k, k.upper() if len(k) == 1 else k),
                                             "title": KEY_TITLES.get(k, "")} for k in keys]}
                       for g, keys in groups],
            "all": sorted(KEY_NAMES),
            "separator": "+",
            "browser_codes": BROWSER_CODES,
            "not_capturable": sorted(set(MEDIA) | {"capslock"}),
        },
        "defaults": d.to_dict(),
    }
