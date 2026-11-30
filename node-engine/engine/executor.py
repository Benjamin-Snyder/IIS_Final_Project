"""Executors (physical key output) and KeyTracker (shared-key counting).

An Executor only knows three things: put one key down, let one key up, type
text. Everything smarter lives above it:

    mapper -> actions -> ActionRunner (worker thread) -> KeyTracker -> Executor

Implementations:
    FakeExecutor      records every call; used by tests and --dry-run
    KeyboardExecutor  real output via pynput (engine/keyboard.py)
"""

import threading
from collections import deque
from abc import ABC, abstractmethod


class Executor(ABC):
    @abstractmethod
    def key_down(self, key):
        """Press one key (a name from engine/keys.py)."""

    @abstractmethod
    def key_up(self, key):
        """Release one key."""

    @abstractmethod
    def type_text(self, text):
        """Type a string."""


class FakeExecutor(Executor):
    """Records what it would have done, e.g. [("down","cmd"), ("up","cmd"), ("type","hi")]."""

    def __init__(self, max_events=None):
        """max_events=None keeps every event (tests). --dry-run passes a limit
        so a long session can't grow memory; physically_down() is then only
        reliable while fewer than max_events have happened."""
        self.events = [] if max_events is None else deque(maxlen=max_events)
        self._lock = threading.Lock()

    def key_down(self, key):
        with self._lock:
            self.events.append(("down", key))

    def key_up(self, key):
        with self._lock:
            self.events.append(("up", key))

    def type_text(self, text):
        with self._lock:
            self.events.append(("type", text))

    def physically_down(self):
        """Keys this executor has pressed and not released, in press order."""
        down = []
        for kind, key in list(self.events):
            if kind == "down":
                down.append(key)
            elif kind == "up" and key in down:
                down.remove(key)
        return down


class KeyTracker:
    """Shared-key counting: who is holding each key right now.

    Two sources can hold the same key, e.g. two buttons both mapped to hold
    shift, or a held shift plus a tap of "shift+a". Each key keeps a SET of
    holders. The key physically goes down when its first holder arrives and
    physically goes up only when its last holder leaves. So releasing one
    shift button while the other is still held leaves shift down, and a tap
    of shift+a while shift is held leaves shift held afterward.

    Not thread-safe on its own; ActionRunner calls it under its lock.
    """

    def __init__(self, executor, on_error=None, on_change=None):
        self.executor = executor
        self.holders = {}               # key -> set of holder names, in press order
        self.on_error = on_error or (lambda msg: None)
        # Called with the list of physically held keys whenever it changes
        # (the server streams it to the GUI as "keys held by the engine").
        self.on_change = on_change or (lambda keys: None)

    def down(self, key, holder):
        holders = self.holders.setdefault(key, set())
        first = not holders
        holders.add(holder)
        if first:
            self.executor.key_down(key)
            self.on_change(list(self.holders))

    def up(self, key, holder):
        holders = self.holders.get(key)
        if not holders or holder not in holders:
            return                       # not held by this holder: nothing to do
        holders.discard(holder)
        if not holders:
            del self.holders[key]
            self.executor.key_up(key)
            self.on_change(list(self.holders))

    def release_holder(self, holder):
        """Drop `holder` from every key it holds (newest first)."""
        for key in [k for k, h in self.holders.items() if holder in h][::-1]:
            self.up(key, holder)

    def held_keys(self):
        return list(self.holders)

    def release_all(self):
        """SAFETY PATH: force every key up regardless of holder counts.

        Newest key first, so modifiers pressed first are released last (the
        same order a person would let go). One failing key_up must not stop
        the others, so each is tried separately.
        """
        had_keys = bool(self.holders)
        for key in list(self.holders)[::-1]:
            try:
                self.executor.key_up(key)
            except Exception as e:  # noqa: BLE001 - keep releasing the rest
                self.on_error(f"failed to release {key!r}: {e}")
        self.holders.clear()
        if had_keys:
            self.on_change([])
