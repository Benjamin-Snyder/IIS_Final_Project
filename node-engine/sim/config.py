"""Simulator settings (the only place to change them)."""

# HARDWARE: must match the real grid. Sent in `hello`.
GRID_SLOTS = 3

# Sent in `hello`.
FW_VERSION = "sim-0.1"

# Min change from the last SENT value before a knob/axis sends (Rule 1).
# HARDWARE: firmware must use the same value.
THRESHOLD = 0.01

# Knob/axis values are rounded to this many decimals.
DECIMALS = 3

# Sweep sample rate, standing in for the ADC read loop.
# HARDWARE: the real rate is set by the firmware.
SWEEP_HZ = 200

# Default `spam` gap, in ms.
SPAM_DEFAULT_MS = 10

# Largest allowed `noise` amplitude (±). Real pots/sticks are maybe ±0.01-0.03.
# HARDWARE: measure the real nodes' noise and test with that.
NOISE_MAX = 0.2

# ---- live mode (sim/live.py): how your keyboard moves the fake controls ----
# These are sim settings, not engine feel settings: they only decide how fast
# YOUR keys move the knob/stick. The engine's feel settings are in
# engine/defaults.py.
LIVE_TICK_HZ = 200            # input loop rate (same as SWEEP_HZ: like an ADC loop)
LIVE_RENDER_HZ = 20           # readout redraws per second
LIVE_KNOB_TAP = 0.01          # one tap of a knob key moves it this much
LIVE_KNOB_HOLD_DELAY = 0.3    # hold a knob key this long (s) before it turns continuously
LIVE_KNOB_RATE = 0.5          # then it turns this much per second (full range in 2 s)
LIVE_STICK_RAMP = 2.0         # a pushed stick moves this much per second (center to edge in 0.5 s)
LIVE_STICK_RETURN = 5.0       # a released stick springs back this fast (per second)
LIVE_RECENT_ACTIONS = 10      # actions shown in the readout
