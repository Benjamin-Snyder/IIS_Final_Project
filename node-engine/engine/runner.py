"""ActionRunner: runs actions on a worker thread, in order.

WHY A QUEUE: a knob sweep can fire dozens of taps and a macro can contain
delays. If those ran on the thread that reads the grid, new events (e.g. the
release of a held button) would sit unread until the macro finished. Instead
the engine drops actions into a FIFO queue and keeps reading; ONE worker
thread executes them strictly in submission order, so key-down/key-up order
is always preserved.

PANIC / RELEASE-ALL (the "stuck cmd key" defence):
  panic() bumps a generation number, wakes any macro that is sleeping in a
  delay, throws away everything still queued, and forces every key up.
  Actions submitted before the panic carry the old generation and are
  skipped if the worker reaches them; a running macro stops at its next step.
  close() does the same and then stops the worker. It is safe to call more
  than once and from any thread, and it is what the exit/signal/crash paths
  call (see engine/safety.py).

All key state changes happen under one lock, so a panic can never interleave
with half of a tap.
"""

import itertools
import queue
import threading
import time

from engine.actions import Delay, KeyDown, KeyUp, Macro, Press, Release, Tap, TypeText
from engine.executor import KeyTracker

_STOP = object()


class ActionRunner:
    def __init__(self, executor, on_error=None, sleep=None):
        """`sleep(seconds, cancel_event)` replaces real waiting in tests (fake clock).
        The default waits on the cancel event so panic interrupts a delay at once."""
        self.executor = executor
        self.on_error = on_error or (lambda msg: None)
        self.tracker = KeyTracker(executor, on_error=self.on_error)
        self._sleep = sleep or (lambda seconds, cancel: cancel.wait(seconds))
        self._queue = queue.Queue()
        self._lock = threading.RLock()
        self._generation = 0
        self._cancel = threading.Event()
        self._ids = itertools.count(1)
        self._closed = False
        self._thread = threading.Thread(target=self._worker, name="action-runner", daemon=True)
        self._thread.start()

    # ---- called from the engine thread -----------------------------------

    def submit(self, actions):
        if self._closed:
            return
        with self._lock:
            gen = self._generation
        for action in actions:
            self._queue.put((gen, action))

    def wait_idle(self, timeout=None):
        """Block until everything queued has run. Returns False on timeout."""
        q = self._queue
        deadline = None if timeout is None else time.monotonic() + timeout
        with q.all_tasks_done:
            while q.unfinished_tasks:
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    return False
                q.all_tasks_done.wait(remaining)
        return True

    def panic(self):
        """Cancel running/queued actions and force every key up, immediately."""
        with self._lock:
            self._generation += 1
            self._cancel.set()               # wakes a macro sleeping in a delay
            self._cancel = threading.Event()
            stop_requested = False
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                stop_requested |= item is _STOP
                self._queue.task_done()
            if stop_requested:
                self._queue.put(_STOP)
            self.tracker.release_all()

    def close(self, timeout=2.0):
        """SAFETY PATH: release everything and stop the worker. Idempotent."""
        if self._closed:
            return
        self._closed = True
        self.panic()
        self._queue.put(_STOP)
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout)

    def held_keys(self):
        with self._lock:
            return self.tracker.held_keys()

    # ---- worker thread ---------------------------------------------------

    def _worker(self):
        while True:
            item = self._queue.get()
            try:
                if item is _STOP:
                    return
                gen, action = item
                if isinstance(action, Macro):
                    self._run_macro(gen, action)
                else:
                    self._run_one(gen, action)
            except Exception as e:  # noqa: BLE001 - the worker must never die
                self.on_error(f"action failed: {e!r}")
            finally:
                self._queue.task_done()

    def _run_one(self, gen, action):
        holder = f"tap#{next(self._ids)}"
        with self._lock:
            if gen != self._generation:
                return                       # cancelled by a panic
            try:
                self._step(action, holder)
            finally:
                # A tap's keys must never outlive the tap, even if output failed.
                self.tracker.release_holder(holder)

    def _run_macro(self, gen, macro):
        holder = f"macro#{next(self._ids)}"
        with self._lock:
            if gen != self._generation:
                return                       # cancelled before it started
            cancel = self._cancel            # set by the next panic()
        try:
            for step in macro.steps:
                with self._lock:
                    if gen != self._generation:
                        return               # panic: stop between steps
                    if not isinstance(step, Delay):
                        self._step(step, holder)
                        continue
                # Sleep OUTSIDE the lock so panic() can run (and wake us) meanwhile.
                self._sleep(step.ms / 1000, cancel)
        finally:
            # Profiles can't load with unbalanced down/up, but if a macro is
            # cut short (panic, error) it must not leave its keys down.
            with self._lock:
                self.tracker.release_holder(holder)

    def _step(self, action, holder):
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
