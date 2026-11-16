# KEEP IN SYNC WITH PROTOCOL.md ("Node Types"). Single source of node
# definitions for both the engine and the simulator.

import math
from dataclasses import dataclass

# Legal value range per control kind.
KIND_RANGES = {
    "button": (0, 1),       # exactly the integers 0 (released) or 1 (pressed)
    "knob": (0.0, 1.0),
    "axis": (-1.0, 1.0),    # 0.0 = centered
}

# Always sent when reached, even under the threshold (Rule 1).
KIND_ENDPOINTS = {
    "knob": (0.0, 1.0),
    "axis": (-1.0, 0.0, 1.0),
}


@dataclass(frozen=True)
class Control:
    label: str   # short human name, used only for display
    kind: str    # "button" | "knob" | "axis"


@dataclass(frozen=True)
class NodeType:
    name: str
    controls: tuple  # of Control, in control-index order

    @property
    def count(self):
        return len(self.controls)


NODE_TYPES = {
    "buttons4": NodeType("buttons4", (
        Control("b0", "button"),
        Control("b1", "button"),
        Control("b2", "button"),
        Control("b3", "button"),
    )),
    "knob": NodeType("knob", (
        Control("knob", "knob"),
    )),
    "joystick": NodeType("joystick", (
        Control("x", "axis"),
        Control("y", "axis"),
        Control("click", "button"),
    )),
}


def default_value(kind):
    """Default starting value: 0 for buttons, 0.0 otherwise."""
    return 0 if kind == "button" else 0.0


def is_valid_value(kind, value):
    """True if `value` is legal for this kind."""
    # bool is an int subclass; JSON `true` must not count as 1.
    if isinstance(value, bool):
        return False
    if kind == "button":
        return type(value) is int and value in (0, 1)
    if kind in ("knob", "axis"):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return False
        lo, hi = KIND_RANGES[kind]
        return lo <= value <= hi
    return False
