"""ActionRunner: runs actions on ONE worker thread, in per-control lanes.

WHY A QUEUE: a knob sweep can fire dozens of taps and a macro can contain
delays. If those ran on the thread that reads the grid, new events (e.g. the
release of a held button) would sit unread until the macro finished. Instead
the engine drops actions into the runner and keeps reading.

WHY LANES: with one plain FIFO, a macro waiting in a 250 ms delay would also
hold up every other control's actions, so a joystick release would arrive
250 ms late and its key would stay down too long. Instead every action is
tagged with a LANE (the control that caused it, e.g. "slot0/buttons4/c3"):

  * Inside one lane, actions run strictly in order. A control's next action
    waits until its running macro has finished.
  * A macro that is waiting in a delay only blocks its own lane. Other lanes
    keep running in the meantime.
  * Otherwise actions run in global submission order (oldest first), so
    key-down/key-up order across controls is preserved too.

It is still ONE worker thread and every key change happens under one lock;
a macro's delay is a scheduled wake-up time, not a sleep. So a panic can
never interleave with half of a tap, and KeyTracker's holder counting
(engine/executor.py) never sees two actions at once.

BACKLOG CAP (max_pending): submit() can limit how many not-yet-started
actions a lane may have. When a new one would exceed it, the OLDEST pending
action in that lane is dropped, so the most recent intent (e.g. the newest
knob direction) survives. Default unlimited.

PANIC / RELEASE-ALL (the "stuck cmd key" defence):
  panic() bumps a generation number, throws away everything pending, stops
  every running macro, wakes anything sleeping, and forces every key up.
  cancel_lanes() does the same for some lanes only (node removed mid-macro),
  releasing whatever those macros still had down.
  close() panics and stops the worker. Safe to call repeatedly, from any
  thread; it is what the exit/signal/crash paths call (engine/safety.py).

TEST CLOCK: if `sleep(seconds, cancel_event)` is given, macro delays call it
synchronously on the worker instead of being scheduled. Tests pass a function
that returns at once, so delays are instant (a fake clock). While it runs, the
worker does nothing else; real runs never pass it.
"""

import itertools
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from engine.actions import Delay, KeyDown, KeyUp, Macro, Press, Release, Tap, TypeText
from engine.executor import KeyTracker

DEFAULT_LANE = "main"


@dataclass
class _Item:
    seq: int
    lane: str
    gen: int
    action: object
    queued_at: float


@dataclass
class _MacroRun:
    item: _Item
    holder: str
    index: int = 0          # next step to run
    wake: float = 0.0       # when a delay ends (scheduled mode)
    cancelled: bool = False


@dataclass
class RunnerStats:
    """Counters for the stress report. Bounded, so safe in long runs."""
    submitted: int = 0
    executed: int = 0
    dropped: int = 0              # by max_pending
    cancelled: int = 0            # by panic / cancel_lanes
    max_depth: int = 0            # most actions waiting at once
    latencies: deque = field(default_factory=lambda: deque(maxlen=10_000))   # seconds, queue -> start
    depth_samples: deque = field(default_factory=lambda: deque(maxlen=10_000))  # (time, depth)
    recent: deque = field(default_factory=lambda: deque(maxlen=20))  # (start time, latency, text)


class ActionRunner:
    def __init__(self, executor, on_error=None, sleep=None, clock=time.monotonic,
                 on_start=None, on_keys=None):
        """Optional observers (the server uses them; the CLI doesn't):
          on_start(lane, action, latency_s)  an action started running
          on_keys(keys)                      the physically held keys changed
        Both are called on the worker thread (or a panicking thread) while the
        runner's lock is held, so they must be quick and must not call back
        into the runner."""
        self.executor = executor
        self.on_error = on_error or (lambda msg: None)
        self.on_start = on_start or (lambda lane, action, latency: None)
        self.tracker = KeyTracker(executor, on_error=self.on_error, on_change=on_keys)
        self.stats = RunnerStats()
        self._sleep = sleep
        self._clock = clock
        self._cv = threading.Condition(threading.RLock())
        self._pending = deque()          # _Item, oldest first
        self._lane_counts = Counter()    # lane -> pending items
        self._running = {}               # lane -> _MacroRun waiting in a delay
        self._busy = None                # _MacroRun / _Item being executed right now
        self._generation = 0
        self._cancel = threading.Event()
        self._seq = itertools.count(1)
        self._ids = itertools.count(1)
        self._closed = False
        self._stop = False
        self._thread = threading.Thread(target=self._worker, name="action-runner", daemon=True)
        self._thread.start()

    # ---- called from the engine thread -----------------------------------

    def submit(self, actions, lane=DEFAULT_LANE, max_pending=None):
        """Queue actions on `lane`. With max_pending, keep at most that many
        not-yet-started actions in the lane (the oldest are dropped)."""
        if self._closed or not actions:
            return
        with self._cv:
            now = self._clock()
            for action in actions:
                if max_pending is not None and self._lane_counts[lane] >= max_pending:
                    self._drop_oldest(lane)
                self._pending.append(_Item(next(self._seq), lane, self._generation, action, now))
                self._lane_counts[lane] += 1
                self.stats.submitted += 1
            depth = len(self._pending)
            self.stats.max_depth = max(self.stats.max_depth, depth)
            self.stats.depth_samples.append((now, depth))
            self._cv.notify_all()

    def wait_idle(self, timeout=None):
        """Block until nothing is pending or running. Returns False on timeout."""
        with self._cv:
            return self._cv.wait_for(self._idle, timeout)

    def panic(self):
        """Cancel everything pending/running and force every key up, now."""
        with self._cv:
            self._generation += 1
            self._cancel.set()               # wakes a test-clock sleep
            self._cancel = threading.Event()
            self.stats.cancelled += len(self._pending) + len(self._running)
            self._pending.clear()
            self._lane_counts.clear()
            for run in self._running.values():
                run.cancelled = True
            self._running.clear()
            if isinstance(self._busy, _MacroRun):
                self._busy.cancelled = True
            self.tracker.release_all()
            self._cv.notify_all()

    def cancel_lanes(self, prefix):
        """Cancel pending actions and running macros in every lane starting with
        `prefix` (e.g. "slot0/" when that node is removed). Keys those macros
        pressed with `down` and haven't released yet are released now.
        Returns how many actions were cancelled."""
        with self._cv:
            count = 0
            keep = deque()
            for item in self._pending:
                if item.lane.startswith(prefix):
                    self._lane_counts[item.lane] -= 1
                    count += 1
                else:
                    keep.append(item)
            self._pending = keep
            for lane in [l for l in self._running if l.startswith(prefix)]:
                run = self._running.pop(lane)
                run.cancelled = True
                self.tracker.release_holder(run.holder)
                count += 1
            busy = self._busy
            if isinstance(busy, _MacroRun) and busy.item.lane.startswith(prefix):
                busy.cancelled = True        # stops at its next step; releases then
                count += 1
            self.stats.cancelled += count
            self._cv.notify_all()
            return count

    def close(self, timeout=2.0):
        """SAFETY PATH: release everything and stop the worker. Idempotent."""
        if self._closed:
            return
        self._closed = True
        self.panic()
        with self._cv:
            self._stop = True
            self._cv.notify_all()
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout)

    def held_keys(self):
        with self._cv:
            return self.tracker.held_keys()

    def set_executor(self, executor):
        """Switch output (real keys <-> dry run) at runtime. Everything pending
        is cancelled and every key is released on the OLD output first, so
        nothing can stay stuck on either side."""
        with self._cv:
            self.panic()
            self.executor = executor
            self.tracker.executor = executor

    def depth(self):
        with self._cv:
            return len(self._pending)

    # ---- worker thread ---------------------------------------------------

    def _idle(self):
        return not self._pending and not self._running and self._busy is None

    def _worker(self):
        with self._cv:
            while not self._stop:
                try:
                    if not self._step_once():
                        self._cv.wait(self._next_wake_in())
                except Exception as e:  # noqa: BLE001 - the worker must never die
                    self.on_error(f"action failed: {e!r}")
                    self._busy = None
                self._cv.notify_all()

    def _step_once(self):
        """Do one unit of work. Returns False if there was nothing to do."""
        now = self._clock()
        # 1. A macro whose delay has ended (oldest first) resumes.
        due = [r for r in self._running.values() if r.wake <= now]
        if due:
            run = min(due, key=lambda r: r.item.seq)
            del self._running[run.item.lane]
            self._advance(run)
            return True
        # 2. Otherwise the oldest pending action whose lane isn't busy starts.
        for item in self._pending:
            if item.lane not in self._running:
                self._pending.remove(item)
                self._lane_counts[item.lane] -= 1
                self._start(item, now)
                return True
        return False

    def _next_wake_in(self):
        if not self._running:
            return None
        return max(0.0, min(r.wake for r in self._running.values()) - self._clock())

    def _start(self, item, now):
        if item.gen != self._generation:
            return                           # queued before a panic
        latency = now - item.queued_at
        self.stats.latencies.append(latency)
        self.stats.recent.append((now, latency, item.action.describe()))
        self.stats.executed += 1
        self.on_start(item.lane, item.action, latency)
        if isinstance(item.action, Macro):
            self._advance(_MacroRun(item, holder=f"macro#{next(self._ids)}"))
            return
        holder = f"tap#{next(self._ids)}"
        self._busy = item
        try:
            self._do(item.action, holder)
        finally:
            # A tap's keys must never outlive the tap, even if output failed.
            self.tracker.release_holder(holder)
            self._busy = None

    def _advance(self, run):
        """Run macro steps until the next delay (scheduled) or the end."""
        steps = run.item.action.steps
        self._busy = run
        try:
            while run.index < len(steps):
                if run.cancelled or run.item.gen != self._generation:
                    return                   # panic / node removed: stop here
                step = steps[run.index]
                run.index += 1
                if not isinstance(step, Delay):
                    self._do(step, run.holder)
                    continue
                if self._sleep is not None:
                    # Test clock: call it OUTSIDE the lock so a panic can run meanwhile.
                    cancel = self._cancel
                    self._cv.release()
                    try:
                        self._sleep(step.ms / 1000, cancel)
                    finally:
                        self._cv.acquire()
                    continue
                run.wake = self._clock() + step.ms / 1000
                self._running[run.item.lane] = run   # only this lane waits
                return
        finally:
            self._busy = None
            waiting = self._running.get(run.item.lane) is run
            if waiting and (run.cancelled or run.item.gen != self._generation):
                del self._running[run.item.lane]
                waiting = False
            if not waiting:
                # Finished or cut short: a macro must never leave keys down.
                # (A macro waiting in a delay, even a trailing one, isn't
                # finished: its lane stays blocked until the delay ends.)
                self.tracker.release_holder(run.holder)

    def _do(self, action, holder):
        """Run one non-macro action. Combos go down in order, up in reverse."""
        t = self.tracker
        if isinstance(action, Tap):
            for k in action.keys:
                t.down(k, holder)
            for k in reversed(action.keys):
                t.up(k, holder)
        elif isinstance(action, KeyDown):
            for k in action.keys:
                t.down(k, holder)
        elif isinstance(action, KeyUp):
            for k in reversed(action.keys):
                t.up(k, holder)
        elif isinstance(action, Press):
            for k in action.keys:
                t.down(k, action.holder)
        elif isinstance(action, Release):
            for k in reversed(action.keys):
                t.up(k, action.holder)
        elif isinstance(action, TypeText):
            self.executor.type_text(action.text)
        else:
            raise TypeError(f"can't run {action!r}")

    def _drop_oldest(self, lane):
        for item in self._pending:
            if item.lane == lane:
                self._pending.remove(item)
                self._lane_counts[lane] -= 1
                self.stats.dropped += 1
                return
