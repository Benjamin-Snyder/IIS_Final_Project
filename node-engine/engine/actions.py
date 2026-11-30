"""Action objects: what the profile says to do, and what the mapper emits.

Profile actions (fired by a mapping):
    Tap(keys)       press the combo, then release it in reverse
    TypeText(text)  type a string
    Macro(steps)    run steps in order; a step is Tap, KeyDown, KeyUp,
                    TypeText or Delay
    Hold(keys)      config only: keys stay down while the control is active.
                    The mapper turns it into Press / Release below.

Emitted only by the mapper, for holds:
    Press(keys, holder)    holder starts holding the keys
    Release(keys, holder)  holder stops holding them

`holder` names who holds the keys (e.g. "slot0/buttons4/c1"). The executor
counts holders per key, so a key only goes up when its LAST holder lets go.

All of these are immutable, so the mapper can hand them around freely.
"""

from dataclasses import dataclass


def _combo(keys):
    return "+".join(keys)


@dataclass(frozen=True)
class Tap:
    keys: tuple

    def describe(self):
        return f"tap {_combo(self.keys)}"


@dataclass(frozen=True)
class TypeText:
    text: str

    def describe(self):
        return f"type {self.text!r}"


@dataclass(frozen=True)
class KeyDown:
    """Macro step only."""
    keys: tuple

    def describe(self):
        return f"down {_combo(self.keys)}"


@dataclass(frozen=True)
class KeyUp:
    """Macro step only."""
    keys: tuple

    def describe(self):
        return f"up {_combo(self.keys)}"


@dataclass(frozen=True)
class Delay:
    """Macro step only."""
    ms: float

    def describe(self):
        return f"wait {self.ms:g}ms"


@dataclass(frozen=True)
class Macro:
    steps: tuple

    def describe(self):
        return "macro [" + ", ".join(s.describe() for s in self.steps) + "]"


@dataclass(frozen=True)
class Hold:
    keys: tuple

    def describe(self):
        return f"hold {_combo(self.keys)}"


@dataclass(frozen=True)
class Press:
    keys: tuple
    holder: str

    def describe(self):
        return f"hold {_combo(self.keys)} down ({self.holder})"


@dataclass(frozen=True)
class Release:
    keys: tuple
    holder: str

    def describe(self):
        return f"release {_combo(self.keys)} ({self.holder})"
