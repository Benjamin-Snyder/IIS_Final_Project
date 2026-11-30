"""macOS keyboard tap for live mode: physical keys in, nothing leaks out.

LIVE MODE ONLY. Nothing else in node-engine may import this. The real product
reads the grid from the ESP32 over USB and never captures or swallows the
laptop's keyboard. (tests/test_live.py checks that no other file imports it.)

FEEDBACK-LOOP PREVENTION. The engine presses real keys, and in live mode you
also type to drive the grid. Two rules keep these apart:

  1. Engine output is never read as grid input. Every macOS key event
     records which process created it: a physical keypress records 0, while
     a synthetic one (from pynput, ours or anyone else's) records that
     process's PID. Any event with a PID is passed through untouched and
     never read. So when the engine sends "w", live mode can't mistake it
     for you pressing w, even if w is also a drive key. (pynput uses this
     same check internally.)
  2. Drive keys don't leak into the app being controlled. A physical press
     of a drive key is SWALLOWED (the event tap returns None), so the
     focused app never sees it, and its key-up is swallowed too. Every
     other key passes through normally.

Why not simpler approaches: a terminal's stdin has no key-release events
(so "hold" can't be felt), and synthetic keys always go to the focused
window, so "read keys only while the terminal is focused, send output to
another app" isn't possible.

Keys are identified by PHYSICAL position (US ANSI layout key codes). That is
deliberate: with ctrl/alt held, the character a key produces changes
(alt+l is "¬"), but its key code doesn't.

If this callback ever hangs, macOS disables the tap after a timeout, so keys
stop being swallowed; they can't get stuck. The callback only does a dict
lookup and a queue put, so that shouldn't happen.
# HARDWARE: none of this exists on the real product; the grid is a USB device.
"""

import sys

# CGEventType values (from CoreGraphics; fixed numbers).
KEY_DOWN, KEY_UP, FLAGS_CHANGED = 10, 11, 12

# macOS virtual key codes (kVK_*), US ANSI positions, for every name live mode
# accepts as a drive or hotkey key. Names match engine/keys.py.
KEYCODES = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05, "z": 0x06, "x": 0x07,
    "c": 0x08, "v": 0x09, "b": 0x0B, "q": 0x0C, "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10,
    "t": 0x11, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17, "=": 0x18,
    "9": 0x19, "7": 0x1A, "-": 0x1B, "8": 0x1C, "0": 0x1D, "]": 0x1E, "o": 0x1F, "u": 0x20,
    "[": 0x21, "i": 0x22, "p": 0x23, "enter": 0x24, "l": 0x25, "j": 0x26, "'": 0x27, "k": 0x28,
    ";": 0x29, "\\": 0x2A, ",": 0x2B, "/": 0x2C, "n": 0x2D, "m": 0x2E, ".": 0x2F, "tab": 0x30,
    "space": 0x31, "`": 0x32, "backspace": 0x33, "esc": 0x35,
    "f1": 0x7A, "f2": 0x78, "f3": 0x63, "f4": 0x76, "f5": 0x60, "f6": 0x61, "f7": 0x62,
    "f8": 0x64, "f9": 0x65, "f10": 0x6D, "f11": 0x67, "f12": 0x6F, "f13": 0x69, "f14": 0x6B,
    "f15": 0x71, "f16": 0x6A, "f17": 0x40, "f18": 0x4F, "f19": 0x50, "f20": 0x5A,
    "home": 0x73, "pageup": 0x74, "delete": 0x75, "end": 0x77, "pagedown": 0x79,
    "left": 0x7B, "right": 0x7C, "down": 0x7D, "up": 0x7E,
}
NAMES = {code: name for name, code in KEYCODES.items()}

# Modifier key codes (left and right) -> name.
MODIFIER_CODES = {0x37: "cmd", 0x36: "cmd", 0x38: "shift", 0x3C: "shift",
                  0x3A: "alt", 0x3D: "alt", 0x3B: "ctrl", 0x3E: "ctrl"}
# CGEventFlags bit for each modifier.
MODIFIER_FLAGS = {"shift": 0x20000, "ctrl": 0x40000, "alt": 0x80000, "cmd": 0x100000}


class PhysicalModifiers:
    """Which modifiers YOU are holding, from physical events only.

    The event's own flags can't be trusted for this: they also include
    modifiers the ENGINE is holding (e.g. a button mapped to hold cmd), and
    then pressing "2" would look like cmd+2. So we track physical modifier
    presses ourselves: a physical flags-changed event for a modifier key
    toggles it, except that a cleared flag bit always means "up" (which also
    fixes a modifier that was already down when live mode started).
    """

    def __init__(self):
        self._down = {}            # keycode -> bool

    def update(self, keycode, flags):
        name = MODIFIER_CODES.get(keycode)
        if name is None:
            return
        if not flags & MODIFIER_FLAGS[name]:
            self._down[keycode] = False
        else:
            self._down[keycode] = not self._down.get(keycode, False)

    def held(self):
        return frozenset(MODIFIER_CODES[c] for c, down in self._down.items() if down)


def handle_event(controller, mods, event_type, keycode, pid, autorepeat, flags):
    """Decide one event. Returns True to SWALLOW it. Pure: no Quartz needed.

    Called on the tap thread for every key event in the whole session.
    """
    if pid != 0:
        return False                     # rule 1: synthetic (engine output): never read
    if event_type == FLAGS_CHANGED:
        mods.update(keycode, flags)
        return False                     # modifiers always pass through
    if event_type not in (KEY_DOWN, KEY_UP):
        return False
    name = NAMES.get(keycode)
    if name is None:
        return False
    return controller.on_key(name, event_type == KEY_DOWN, bool(autorepeat), mods.held())


def permission_problems():
    """List of missing macOS permissions (empty if live mode can start)."""
    if sys.platform != "darwin":
        return ["live mode is macOS-only (it uses a macOS keyboard event tap)"]
    import Quartz
    from ApplicationServices import AXIsProcessTrusted
    problems = []
    if not Quartz.CGPreflightListenEventAccess():
        problems.append("Input Monitoring is not granted (needed to READ your keys)")
    if not AXIsProcessTrusted():
        problems.append("Accessibility is not granted (needed to SWALLOW drive keys and send output)")
    return problems


def start(controller):
    """Install the tap; returns the pynput listener (call .stop() to remove it)."""
    import Quartz
    from pynput import keyboard

    mods = PhysicalModifiers()

    def intercept(event_type, event):
        try:
            field = Quartz.CGEventGetIntegerValueField
            swallow = handle_event(
                controller, mods, event_type,
                field(event, Quartz.kCGKeyboardEventKeycode),
                field(event, Quartz.kCGEventSourceUnixProcessID),
                field(event, Quartz.kCGKeyboardEventAutorepeat),
                Quartz.CGEventGetFlags(event))
        except Exception:  # noqa: BLE001 - never break the user's keyboard
            return event
        return None if swallow else event

    # darwin_intercept makes the tap active (able to drop events); our
    # on_press/on_release are unused because intercept sees everything.
    listener = keyboard.Listener(darwin_intercept=intercept)
    listener.start()
    listener.wait()
    return listener
