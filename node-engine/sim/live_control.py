"""LiveController: turns physical key events into fake-grid input.

Two threads touch it, so it is split in two:

  on_key()  TAP THREAD (sim/live_tap.py). Must be fast and must never touch
            the sim. Decides "swallow or pass through" from the key layout,
            the pause flag and the physical modifiers, and queues the event.
  tick()    MAIN THREAD, LIVE_TICK_HZ times a second. Drains the queue and
            moves the simulator through its normal press/release/move calls,
            so the threshold rules (and noise, if on) apply exactly as for
            scripted input. Only this thread ever touches the session.

No macOS code here, so tests drive it with plain calls and a fake clock.

Rules:
  * Drive keys act only with NO physical modifier held, so cmd+q, ctrl+c,
    alt+tab etc. still work normally while live mode runs.
  * The pause hotkey toggles capture. While paused nothing is swallowed and
    nothing drives the grid. Pausing first releases every grid input (buttons
    up, stick centered, knob stops) so nothing stays stuck.
  * Key autorepeat is ignored: holding a key is one press, so hold vs. tap
    feels like real buttons.
"""

import queue
import threading
import time
from collections import deque

from sim import config
from sim.simulator import SimError


class LiveController:
    def __init__(self, session, keys, clock=time.monotonic):
        self.session = session
        self.keys = keys
        self.clock = clock
        self.started = clock()
        self.paused = False
        self.exit_requested = False
        self.notes = deque(maxlen=3)          # short status lines for the readout
        self._events = queue.Queue()
        self._lock = threading.Lock()
        self._swallowed = {}                  # key -> "drive" | "hotkey" (swallow its key-up too)
        self._drive = keys.drive_keys()
        # main-thread state
        self.held_buttons = set()             # drive keys holding a grid button down
        self.knob_keys = {}                   # knob key -> time pressed
        self.stick_keys = set()               # stick keys currently down
        self._last_tick = None

    # ---- tap thread ---------------------------------------------------------

    def on_key(self, name, down, repeat, mods):
        """Return True to SWALLOW this physical key event."""
        with self._lock:
            if not down:
                kind = self._swallowed.pop(name, None)
                if kind == "drive":
                    self._events.put(("up", name))
                return kind is not None       # swallow the up iff we swallowed the down
            pause = self.keys.pause
            if pause is not None and name == pause.key and mods == pause.mods:
                if not repeat:
                    self.paused = not self.paused
                    self._events.put(("pause", self.paused))
                self._swallowed[name] = "hotkey"
                return True
            if self.paused or mods or name not in self._drive:
                return False                  # a normal key: the app gets it
            self._swallowed[name] = "drive"
            if not repeat:                    # autorepeat: still swallowed, but ignored
                self._events.put(("down", name))
            return True

    # ---- main thread ----------------------------------------------------------

    def setup(self):
        """Attach the layout's nodes (like plugging them into the grid)."""
        sim = self.session.sim
        for slot, node, values in self.keys.layout:
            if slot not in sim.slots:
                sim.add(slot, node, values)
        self.session.pump()

    def tick(self, now=None):
        now = self.clock() if now is None else now
        dt = 0.0 if self._last_tick is None else now - self._last_tick
        self._last_tick = now
        moved = set()
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "pause":
                if value:
                    self.release_inputs()
                self.note("PAUSED: keys behave normally" if value else "resumed")
            elif kind == "down":
                self._down(value, now, moved)
            else:
                self._up(value)
        self._turn_knobs(now, dt, moved)
        self._move_sticks(dt, moved)
        self._resample_noise(moved)
        self.session.pump()

    def release_inputs(self):
        """Let go of everything you're driving: buttons up, stick centered, knob stopped."""
        sim = self.session.sim
        for name in sorted(self.held_buttons):
            slot, ctl = self.keys.buttons[name]
            self._sim(sim.release, slot, ctl)
        self.held_buttons.clear()
        self.knob_keys.clear()
        self.stick_keys.clear()
        for slot, ctl in self._stick_controls():
            self._sim(sim.move, slot, ctl, 0.0)
        self.session.pump()

    def shutdown(self):
        """Exit path: release grid inputs, then every key the engine holds."""
        self.release_inputs()
        self.session.close()

    def note(self, text):
        self.notes.append((self.clock() - self.started, text))

    # ---- helpers ------------------------------------------------------------

    def _down(self, name, now, moved):
        k = self.keys
        if name in k.buttons:
            slot, ctl = k.buttons[name]
            if self._sim(self.session.sim.press, slot, ctl):
                self.held_buttons.add(name)
        elif name in k.knobs:
            slot, ctl, sign = k.knobs[name]
            self._nudge(slot, ctl, sign * config.LIVE_KNOB_TAP, moved)
            self.knob_keys[name] = now
        elif name in k.sticks:
            self.stick_keys.add(name)
        elif name == k.panic:
            self.session.panic()
            self.note("PANIC: every key released")
        elif name in k.exit:
            self.exit_requested = True

    def _up(self, name):
        if name in self.held_buttons:
            slot, ctl = self.keys.buttons[name]
            self._sim(self.session.sim.release, slot, ctl)
            self.held_buttons.discard(name)
        self.knob_keys.pop(name, None)
        self.stick_keys.discard(name)

    def _turn_knobs(self, now, dt, moved):
        for name, pressed_at in self.knob_keys.items():
            if now - pressed_at >= config.LIVE_KNOB_HOLD_DELAY:
                slot, ctl, sign = self.keys.knobs[name]
                self._nudge(slot, ctl, sign * config.LIVE_KNOB_RATE * dt, moved)

    def _move_sticks(self, dt, moved):
        """Each axis heads for the pushed direction (opposite keys cancel) at
        LIVE_STICK_RAMP, or springs back to center at LIVE_STICK_RETURN. The
        gradual ramp is what lets you feel the deadzone."""
        for slot, ctl in self._stick_controls():
            target = sum(sign for key, (s, c, sign) in self.keys.sticks.items()
                         if s == slot and c == ctl and key in self.stick_keys)
            target = max(-1, min(1, target))
            pos = self._target(slot, ctl)
            if pos is None:
                continue
            rate = config.LIVE_STICK_RAMP if target else config.LIVE_STICK_RETURN
            step = rate * dt
            new = target if abs(target - pos) <= step else pos + step * (1 if target > pos else -1)
            if new != pos:
                self._sim(self.session.sim.move, slot, ctl, round(new, 6))
                moved.add((slot, ctl))

    def _resample_noise(self, moved):
        """With `noise` on, a control left alone still wobbles, like hardware."""
        sim = self.session.sim
        if not sim.noise:
            return
        for slot, node in sim.slots.items():
            for ctl, c in enumerate(node.type.controls):
                if c.kind != "button" and (slot, ctl) not in moved:
                    self._sim(sim.move, slot, ctl, node.target[ctl])

    def _nudge(self, slot, ctl, delta, moved):
        pos = self._target(slot, ctl)
        if pos is not None:
            self._sim(self.session.sim.move, slot, ctl, round(max(0.0, min(1.0, pos + delta)), 6))
            moved.add((slot, ctl))

    def _target(self, slot, ctl):
        node = self.session.sim.slots.get(slot)
        if node is None or ctl >= node.type.count:
            return None
        return node.target[ctl]

    def _stick_controls(self):
        return sorted({(s, c) for s, c, _ in self.keys.sticks.values()
                       if s in self.session.sim.slots})

    def _sim(self, fn, *args):
        """Drive the sim; a refused action (empty slot, already held) is just skipped."""
        try:
            fn(*args)
            return True
        except SimError as e:
            self.note(f"ignored: {e}")
            return False
