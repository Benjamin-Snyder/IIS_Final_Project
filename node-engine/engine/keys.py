"""The ONE list of key names a profile may use, and combo parsing.

A combo is lowercase key names joined by "+", e.g. "cmd+shift+4". It is
pressed in the order written and released in reverse. "+" is the separator,
so it is not itself a key name (on a US keyboard "+" is "shift+=" anyway).

cmd and ctrl are different keys: cmd is ⌘ on a Mac (the Windows/Super key
elsewhere), ctrl is Control everywhere.

engine/keyboard.py turns these names into real keys; keep the two in sync.
The README's "Key names" section documents this list.
"""

import difflib
import string

MODIFIERS = ("cmd", "ctrl", "alt", "shift")
LETTERS = tuple(string.ascii_lowercase)
DIGITS = tuple(string.digits)
FUNCTION_KEYS = tuple(f"f{n}" for n in range(1, 21))
NAMED = ("space", "enter", "tab", "esc", "backspace", "delete",
         "up", "down", "left", "right",
         "home", "end", "pageup", "pagedown", "capslock")
MEDIA = ("volumeup", "volumedown", "mute", "playpause", "nexttrack", "prevtrack")
PUNCTUATION = ("-", "=", "[", "]", ";", "'", ",", ".", "/", "\\", "`")

KEY_NAMES = frozenset(MODIFIERS + LETTERS + DIGITS + FUNCTION_KEYS + NAMED + MEDIA + PUNCTUATION)


class ComboError(ValueError):
    """A combo string that isn't valid. The message says exactly why."""


def parse_combo(text):
    """'cmd+shift+4' -> ('cmd', 'shift', '4'). Raises ComboError if invalid."""
    if not isinstance(text, str):
        raise ComboError("must be a string like \"cmd+shift+4\"")
    if text == "":
        raise ComboError("is empty")
    parts = text.split("+")
    if "" in parts:
        raise ComboError(f"{text!r} has an empty part (stray '+'? '+' is the separator, not a key)")
    for p in parts:
        if p not in KEY_NAMES:
            raise ComboError(f"unknown key {p!r}" + _suggest(p))
    if len(set(parts)) != len(parts):
        raise ComboError(f"{text!r} lists the same key twice")
    return tuple(parts)


def _suggest(name):
    if name.lower() in KEY_NAMES:
        return f" (key names are lowercase: {name.lower()!r})"
    close = difflib.get_close_matches(name, KEY_NAMES, n=1, cutoff=0.6)
    return f" (did you mean {close[0]!r}?)" if close else ""
