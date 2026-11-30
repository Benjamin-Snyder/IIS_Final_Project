# KEEP IN SYNC WITH PROTOCOL.md ("Node Types", "Fields", Rule 1). Single source
# of node and control definitions for the engine, the simulator, and (through
# the server's catalog endpoint) the GUI, which renders from this data.

import math
from dataclasses import dataclass

# Legal value range per control kind.
KIND_RANGES = {
    "button": (0, 1),           # exactly the integers 0 (released) or 1 (pressed)
    "switch": (0, 1),           # exactly the integers 0 (off) or 1 (on); stays 1 while on
    "knob": (0.0, 1.0),
    "axis": (-1.0, 1.0),        # 0.0 = centered; X -1.0 = left, Y -1.0 = up
    "distance": (2.0, 400.0),   # centimetres; 400.0 = nothing detected
}

# Kinds whose value is the integer 0 or 1 (an on/off state). Every other kind
# is a float range that is rounded to 3 decimals and sent with a threshold.
BINARY_KINDS = ("button", "switch")

# Rule 1: an analog value is only sent when it moved at least this far from
# the last SENT value...
KIND_THRESHOLDS = {
    "knob": 0.01,
    "axis": 0.01,
    "distance": 0.5,            # cm
}

# ...except that these exact values are always sent when reached.
KIND_ENDPOINTS = {
    "knob": (0.0, 1.0),
    "axis": (-1.0, 0.0, 1.0),
    "distance": (2.0, 400.0),
}

# A reading that means "nothing there" rather than a real position. For the
# ultrasonic sensor, 400.0 cm = no echo = no hand in front of it.
# HARDWARE: the firmware sends this on an echo timeout (see PROTOCOL.md,
# "Firmware responsibilities").
NO_DETECTION = {
    "distance": 400.0,
}

# Display words, used by log lines, the sim's status view and the GUI.
KIND_UNITS = {"distance": "cm"}
BINARY_WORDS = {               # kind -> (word for 0, word for 1)
    "button": ("released", "pressed"),
    "switch": ("off", "on"),
}


@dataclass(frozen=True)
class Control:
    label: str          # short ASCII id, used in logs and the sim (e.g. "cross")
    kind: str           # "button" | "switch" | "knob" | "axis" | "distance"
    display: str = ""   # human name for the GUI (e.g. "Cross")
    symbol: str = ""    # optional glyph for the GUI (e.g. "✕")


@dataclass(frozen=True)
class NodeType:
    name: str
    controls: tuple     # of Control, in control-index order
    display: str = ""   # human name for the GUI (e.g. "Buttons")

    @property
    def count(self):
        return len(self.controls)


NODE_TYPES = {
    # PS3 layout. The FIRMWARE must report the buttons in exactly this order
    # (control 0 = triangle/top, 1 = circle/right, 2 = cross/bottom,
    # 3 = square/left); the PC only knows them by index.
    # HARDWARE: a wiring mix-up shows up as the wrong symbol lighting up.
    "buttons4": NodeType("buttons4", (
        Control("triangle", "button", "Triangle", "△"),
        Control("circle", "button", "Circle", "○"),
        Control("cross", "button", "Cross", "✕"),
        Control("square", "button", "Square", "□"),
    ), "Buttons"),
    # HARDWARE: the firmware turns the 0-4095 ADC readings into -1.0..1.0
    # with center calibration and a small deadzone (PROTOCOL.md).
    "joystick": NodeType("joystick", (
        Control("x", "axis", "X axis"),
        Control("y", "axis", "Y axis"),
        Control("click", "button", "Click"),
    ), "Joystick"),
    "switch": NodeType("switch", (
        Control("switch", "switch", "Switch"),
    ), "Switch"),
    # HARDWARE: raw ultrasonic readings are noisy; the firmware must smooth
    # them (e.g. median of 5) and send 400.0 when nothing is detected.
    "ultrasonic": NodeType("ultrasonic", (
        Control("distance", "distance", "Distance"),
    ), "Ultrasonic"),
    # No current hardware; kept because it is tested and harmless.
    "knob": NodeType("knob", (
        Control("knob", "knob", "Knob"),
    ), "Knob"),
}


def default_value(kind):
    """Starting value when none is given: off/released for binary kinds,
    "nothing detected" for distance, 0.0 (centered / minimum) otherwise."""
    if kind in BINARY_KINDS:
        return 0
    return NO_DETECTION.get(kind, 0.0)


def is_valid_value(kind, value):
    """True if `value` is legal for this kind."""
    # bool is an int subclass; JSON `true` must not count as 1.
    if isinstance(value, bool):
        return False
    if kind in BINARY_KINDS:
        return type(value) is int and value in (0, 1)
    if kind in KIND_RANGES:
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return False
        lo, hi = KIND_RANGES[kind]
        return lo <= value <= hi
    return False
