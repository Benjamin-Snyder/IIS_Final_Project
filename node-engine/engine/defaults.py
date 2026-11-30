"""Every feel setting's default, in ONE place.

Each can be overridden per mapping in a profile. node-engine/README.md
("Feel settings") documents what each one does and what too high / too low
feels like.

HOW THESE WERE TUNED: a mode stays still while the noise's peak-to-peak
range (2 x amplitude) is smaller than its band. Real knobs/sticks are
expected to be about ±0.01-0.03, so each band is set a little wider than
±0.03 needs (0.06), and no wider, so the controls still feel direct. tests/test_jitter.py
proves each one at ±0.03.

PROVISIONAL: tuned in the simulator, not on real nodes.
# HARDWARE: measure the real nodes' noise and re-check every value here.
"""

# Knob, "steps" mode
STEP = 0.05                # movement per fired step (20 per full turn). Unchanged.
REVERSE_HYSTERESIS = 0.015 # extra movement needed to step back the other way.
                           # Band 0.05 + 0.015 = 0.065: holds ±0.03 with margin.
                           # Was 0 (held ±0.025). Costs a ~4° dead spot (on a 270°
                           # knob) when you change direction.
MAX_PENDING = None         # max queued steps per knob mapping (None = unlimited).
                           # Kept unlimited: a cap also drops steps from one fast
                           # flick (many steps arrive at once), which loses volume
                           # notches. Set it per mapping only for SLOW step actions
                           # (macros with delays), e.g. "max_pending": 3.

# Knob, "zones" mode
ZONE_HYSTERESIS = 0.035    # how far past a zone edge the knob must go to leave the zone.
                           # Band 2 x 0.035 = 0.07: holds ±0.03 with margin.
                           # Was 0.02 (held ±0.02). Costs ~9° of overshoot at an edge.
                           # When a profile doesn't set it, it is capped at 1/4 of a
                           # zone's width, so profiles with many small zones still work.

# Joystick axes
DEADZONE = 0.3             # a direction activates when |value| goes past this. Unchanged.
DEACTIVATE_AT = 0.2        # ...and deactivates when |value| drops below this.
                           # Band 0.3 - 0.2 = 0.1: holds ±0.05. Was 0.25 (held ±0.025).
                           # Extra margin on purpose: a flickering movement key is the
                           # worst-feeling failure, and the stick springs back fast, so
                           # releasing at 0.2 instead of 0.25 costs only a few ms.

# Ultrasonic (kind "distance", in centimetres)
DISTANCE_STEP = 5.0                # "steps" mode: hand movement per fired step
DISTANCE_REVERSE_HYSTERESIS = 1.0  # extra cm before the first step the other way.
                                   # Band 5 + 1 = 6 cm: holds ±3 cm of (smoothed) noise.
DISTANCE_ZONE_HYSTERESIS = 1.0     # "zones" mode: cm past a boundary to change zone.
                                   # Band 2 x 1 = 2 cm: holds ±1 cm. Capped at 1/4 of the
                                   # narrowest zone when a profile doesn't set it.
# HARDWARE: ultrasonic noise depends on the sensor and the firmware's
# smoothing (PROTOCOL.md asks for a median of 5). Measure it and re-check.

# Macros (a limit, not a feel setting)
MAX_DELAY_MS = 60_000      # longest allowed single delay step


# ---- runtime overrides ------------------------------------------------------
# The GUI's Settings panel can change some defaults without editing this file.
# They're stored in the user's settings.json and passed to the profile parser
# as a Defaults object. The VALUES above stay the single source of the
# out-of-the-box defaults; Defaults() with no arguments is exactly them.

from dataclasses import asdict, dataclass, fields, replace  # noqa: E402


@dataclass(frozen=True)
class Defaults:
    deadzone: float = DEADZONE
    deactivate_at: float = DEACTIVATE_AT
    knob_step: float = STEP
    knob_reverse_hysteresis: float = REVERSE_HYSTERESIS
    knob_zone_hysteresis: float = ZONE_HYSTERESIS
    distance_step: float = DISTANCE_STEP
    distance_reverse_hysteresis: float = DISTANCE_REVERSE_HYSTERESIS
    distance_zone_hysteresis: float = DISTANCE_ZONE_HYSTERESIS

    def to_dict(self):
        return asdict(self)


# name -> (lowest, highest, lowest is excluded). Checked by with_overrides().
DEFAULT_LIMITS = {
    "deadzone": (0.0, 1.0, True),
    "deactivate_at": (0.0, 1.0, False),
    "knob_step": (0.0, 1.0, True),
    "knob_reverse_hysteresis": (0.0, 1.0, False),
    "knob_zone_hysteresis": (0.0, 0.5, False),
    "distance_step": (0.0, 398.0, True),
    "distance_reverse_hysteresis": (0.0, 398.0, False),
    "distance_zone_hysteresis": (0.0, 199.0, False),
}


def with_overrides(base, overrides):
    """A new Defaults with `overrides` ({name: number}) applied.

    Returns (defaults, errors); errors is a list of (path, message) using the
    same path style as profile errors, e.g. ("defaults.deadzone", "...").
    """
    errors = []
    known = {f.name for f in fields(Defaults)}
    clean = {}
    if not isinstance(overrides, dict):
        return base, [("defaults", "must be an object")]
    for name, v in overrides.items():
        where = f"defaults.{name}"
        if name not in known:
            errors.append((where, f"unknown setting (known: {', '.join(sorted(known))})"))
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
            errors.append((where, f"must be a number, got {v!r}"))
            continue
        lo, hi, lo_open = DEFAULT_LIMITS[name]
        if (v <= lo if lo_open else v < lo) or v > hi:
            errors.append((where, f"{v!r} is out of range {'(' if lo_open else '['}{lo:g}, {hi:g}]"))
            continue
        clean[name] = float(v)
    result = replace(base, **clean)
    if not errors and result.deactivate_at >= result.deadzone:
        errors.append(("defaults.deactivate_at", f"must be lower than deadzone "
                                                 f"({result.deactivate_at:g} >= {result.deadzone:g})"))
    return (base, errors) if errors else (result, [])
