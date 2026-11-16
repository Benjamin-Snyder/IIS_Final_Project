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
