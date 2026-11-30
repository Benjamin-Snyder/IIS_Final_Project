"""How a control of each KIND is mapped in a profile.

A mapping's shape always comes from its control's kind (from the catalog),
never from the node's name. The profile parser, the mapper and the GUI's
catalog endpoint all read this module, so they can't disagree.

    button    "action": any action type
    switch    "on" / "off": any action except hold (either may be empty),
              or "on": {"type": "hold"} = keys held while the switch is on
    axis      one action per direction (left/right on X, up/down on Y),
              plus "deadzone" and "deactivate_at"
    knob      "mode": "steps" | "zones"   values 0.0-1.0; N equal-width zones
    distance  "mode": "steps" | "zones"   values in cm; zones split at the
              profile's own "boundaries"
"""

from dataclasses import dataclass

from protocol.catalog import KIND_UNITS, NO_DETECTION

# Direction names for each axis control, by the control's catalog label:
# (negative end, positive end). PROTOCOL.md: X -1.0 = left, Y -1.0 = up.
AXIS_DIRECTIONS = {"x": ("left", "right"), "y": ("up", "down")}


@dataclass(frozen=True)
class RangeKind:
    """A kind whose value moves over a range, mapped by "steps" or "zones"."""
    increase: str                # steps: field for the action as the value goes UP
    decrease: str                # ...and as it goes DOWN
    prefix: str                  # its defaults in engine.defaults.Defaults: "<prefix>_step",
                                 # "<prefix>_reverse_hysteresis", "<prefix>_zone_hysteresis"
                                 # (zone hysteresis is capped at 1/4 of the narrowest zone)
    zone_boundaries: bool        # True: zones split at the profile's "boundaries";
                                 # False: "zones" alone makes N equal-width zones
    zone_hold: bool              # may a zone's action be a hold (held while inside it)?
    no_hold_reason: str          # error text when hold isn't allowed
    unit: str = ""
    no_detection: float = None   # a reading that means "nothing there" (steps ignore it)

    def default(self, defaults, name):
        """This kind's default for `name` ("step", "reverse_hysteresis" or
        "zone_hysteresis") from a Defaults object (engine/defaults.py)."""
        return getattr(defaults, f"{self.prefix}_{name}")


RANGE_KINDS = {
    "knob": RangeKind(
        increase="clockwise", decrease="counterclockwise", prefix="knob",
        zone_boundaries=False, zone_hold=False,
        no_hold_reason="hold isn't allowed on a knob (a knob step or zone has no release); "
                       "use tap, type or macro"),
    "distance": RangeKind(
        increase="farther", decrease="closer", prefix="distance",
        zone_boundaries=True, zone_hold=True,
        no_hold_reason="hold isn't allowed in steps mode (a step has no release); "
                       "use tap, type or macro",
        unit=KIND_UNITS["distance"], no_detection=NO_DETECTION["distance"]),
}

SWITCH_OFF_HOLD_REASON = ('hold is only allowed in "on" '
                          "(it holds the keys while the switch is on)")
