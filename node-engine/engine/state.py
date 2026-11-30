"""EngineState: everything the mapper must remember between events.

Kept in one plain object (never globals) so the mapper can stay a pure
function: it receives a state and returns a NEW state, leaving the old one
untouched. Tests can build any state they like and inspect the result.

What lives here (all keyed by (slot, control) unless noted):
  slots          slot -> node type currently attached (what the mapper trusts)
  step_baseline  "steps" mode (knob, distance): the position steps are counted
                 from. Set from `added`/`state` without firing (a node's first
                 value is a starting point, not a movement), then advanced by
                 WHOLE steps only, so leftover movement carries into the next
                 event. Absent for an ultrasonic seeing "no hand" (400 cm):
                 the next real reading becomes the new baseline.
  step_dir       +1 / -1, direction of the last fired step (reverse_hysteresis).
  zone           "zones" mode (knob, distance): index of the zone the value is in.
  axis_active    "neg", "pos" or absent: which end of an axis is past the
                 deadzone (with hysteresis, see mapper.py).
  holds          holder name -> keys tuple, for every Press not yet Released.
                 Used to release the right keys on release, removal or resync.

What does NOT live here: how many holders each physical key has. That is
counted in the executor (KeyTracker) because it must follow the order keys
are actually pressed on the worker thread, including taps and macros.
"""

from dataclasses import dataclass, field


@dataclass
class EngineState:
    slots: dict = field(default_factory=dict)
    step_baseline: dict = field(default_factory=dict)
    zone: dict = field(default_factory=dict)
    axis_active: dict = field(default_factory=dict)
    holds: dict = field(default_factory=dict)
    step_dir: dict = field(default_factory=dict)

    def copy(self):
        """Copy every table so the mapper never mutates the caller's state."""
        return EngineState(dict(self.slots), dict(self.step_baseline), dict(self.zone),
                           dict(self.axis_active), dict(self.holds), dict(self.step_dir))

    def forget_slot(self, slot):
        """Drop step/zone/axis memory for a slot (holds are released separately)."""
        for table in (self.step_baseline, self.zone, self.axis_active, self.step_dir):
            for key in [k for k in table if k[0] == slot]:
                del table[key]
        self.slots.pop(slot, None)


def holder_name(slot, node, control, direction=None):
    """Who is holding keys, e.g. 'slot0/buttons4/c1', 'slot1/joystick/c0/left' or
    'slot3/ultrasonic/c0/zone0' (a hold zone)."""
    name = f"slot{slot}/{node}/c{control}"
    return f"{name}/{direction}" if direction else name


def parse_holder(name):
    """Inverse of holder_name: (slot, node, control, direction or None)."""
    parts = name.split("/")
    return int(parts[0][4:]), parts[1], int(parts[2][1:]), (parts[3] if len(parts) > 3 else None)
