"""KeyboardExecutor: real key output through pynput.

pynput is imported only here, and this module is imported only when real
output is requested, so tests and --dry-run never need it (or macOS
permissions).

macOS: the terminal app running the engine needs Accessibility permission
(System Settings → Privacy & Security → Accessibility), and possibly Input
Monitoring. Without it, pynput raises no error: keys just silently don't
arrive. accessibility_warning() checks for that up front.
"""

import sys

from pynput.keyboard import Controller, Key, KeyCode

from engine.executor import Executor
from engine.keys import KEY_NAMES

# Names from engine/keys.py that aren't a single printable character.
_SPECIAL = {
    "cmd": Key.cmd, "ctrl": Key.ctrl, "alt": Key.alt, "shift": Key.shift,
    "space": Key.space, "enter": Key.enter, "tab": Key.tab, "esc": Key.esc,
    "backspace": Key.backspace,   # the Mac "delete" key (deletes left)
    "delete": Key.delete,         # forward delete (fn+delete on a Mac laptop)
    "up": Key.up, "down": Key.down, "left": Key.left, "right": Key.right,
    "home": Key.home, "end": Key.end, "pageup": Key.page_up, "pagedown": Key.page_down,
    "capslock": Key.caps_lock,
    "volumeup": Key.media_volume_up, "volumedown": Key.media_volume_down,
    "mute": Key.media_volume_mute, "playpause": Key.media_play_pause,
    "nexttrack": Key.media_next, "prevtrack": Key.media_previous,
    **{f"f{n}": getattr(Key, f"f{n}") for n in range(1, 21)},
}


def _build_key_map():
    table = {}
    for name in KEY_NAMES:
        if name in _SPECIAL:
            table[name] = _SPECIAL[name]
        elif len(name) == 1:
            table[name] = KeyCode.from_char(name)   # letters, digits, punctuation
        else:
            raise RuntimeError(f"engine/keyboard.py has no pynput key for {name!r}; "
                               "update it to match engine/keys.py")
    return table


class KeyboardExecutor(Executor):
    def __init__(self):
        self._keys = _build_key_map()
        self._controller = Controller()

    def key_down(self, key):
        self._controller.press(self._keys[key])

    def key_up(self, key):
        self._controller.release(self._keys[key])

    def type_text(self, text):
        self._controller.type(text)


def accessibility_warning():
    """A warning string if macOS will silently drop our keys, else None."""
    if sys.platform != "darwin":
        return None
    try:
        from ApplicationServices import AXIsProcessTrusted   # installed with pynput
    except ImportError:
        return None
    if AXIsProcessTrusted():
        return None
    import os
    app = {"Apple_Terminal": "Terminal", "iTerm.app": "iTerm", "vscode": "Visual Studio Code"}.get(
        os.environ.get("TERM_PROGRAM", ""), "the app you're running this from (Terminal, iTerm, VS Code)")
    return ("macOS hasn't allowed this app to press keys, so NO KEYS WILL BE SENT (the GUI still "
            "shows actions firing).\n"
            f"  Fix: System Settings → Privacy & Security → Accessibility → turn on {app}\n"
            "       (click + to add it if it's not listed), then quit it with Cmd+Q, reopen it, "
            "and start again.\n"
            "  Or run with --dry-run to try things without pressing keys.")
