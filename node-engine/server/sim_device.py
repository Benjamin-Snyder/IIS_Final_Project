"""The simulator as a separate DEVICE, for the app's --sim mode.

In the CLI (sim/session.py) the simulator and engine share one thread and
pump() passes lines back and forth. In the app the engine runs on its own
thread (server/host.py), so the simulator becomes what the ESP32 really is:
a separate device on the other end of a cable.

  sim -> engine   every line the simulator sends goes straight into the
                  engine thread's inbox (no reader thread), so it is always
                  handled before any request posted after it.
  engine -> sim   get_state / ping land in a queue that the device answers.

The simulator's state is guarded by one lock. The terminal prompt holds it
while running a command (and releases it while a sweep sleeps); a small
responder thread takes it to answer the engine when nobody is typing.

DeviceSession gives sim/commands.py the same session interface it uses in
the CLI (sim, log, pump, wait, engine, panic, held_keys), so every sim
command works unchanged at the app's prompt.
"""

import queue
import threading
import time

from engine.log import GRID_TO_PC, PC_TO_GRID
from engine.source import SimulatedSource
from sim import config
from sim.commands import run_command
from sim.simulator import GridSimulator

RESPOND_EVERY_S = 0.02


class _ToEngineInbox:
    """Looks like a queue to SimulatedSource; puts lines in the engine inbox."""

    def __init__(self, host):
        self.host = host

    def put(self, raw):
        self.host.post_line(raw[:-1] if raw.endswith("\n") else raw)


class SimDevice:
    def __init__(self, host, slot_count=config.GRID_SLOTS):
        self.host = host
        self.lock = threading.Lock()
        to_grid = queue.Queue()
        grid_end = SimulatedSource(inbox=to_grid, outbox=_ToEngineInbox(host),
                                   log=host.log, send_label=GRID_TO_PC)
        engine_end = SimulatedSource(inbox=queue.Queue(), outbox=to_grid,
                                     log=host.log, send_label=PC_TO_GRID)
        self.sim = GridSimulator(grid_end, host.log, slot_count)
        host.link.attach(engine_end)
        self._stop = threading.Event()
        self._responder = threading.Thread(target=self._respond, name="sim-device", daemon=True)
        host.attach_sim(self)
        self._responder.start()
        with self.lock:
            self.sim.boot()               # sends hello; the engine asks for state

    def answer_engine(self):
        """Answer every pending get_state / ping. Call with the lock held."""
        while self.sim.poll():
            pass

    def stop(self):
        self._stop.set()
        self._responder.join(1.0)

    def _respond(self):
        while not self._stop.wait(RESPOND_EVERY_S):
            with self.lock:
                self.answer_engine()


class DeviceSession:
    """The session interface sim/commands.py expects, for the app's prompt."""

    def __init__(self, device, realtime=True):
        self.device = device
        self.host = device.host
        self.sim = device.sim
        self.log = self.host.log
        self.realtime = realtime
        self.sim.tick = self._tick

    def run(self, line):
        """Run one sim command line (the prompt calls this)."""
        with self.device.lock:
            return run_command(self, line)

    # --- the interface run_command uses ----------------------------------------

    def pump(self):
        """Let the engine catch up: everything the sim sent so far is handled,
        and anything the engine asked for (get_state, ping) is answered."""
        for _ in range(10):
            self.host.call_sync(lambda: None)     # inbox is FIFO: earlier lines are done
            if not self.sim.poll():
                return
            self.device.answer_engine()

    def _tick(self, delay):
        # Between sweep/spam steps: let the engine catch up, then sleep WITHOUT
        # the lock so the responder can still answer the engine.
        self.pump()
        if self.realtime and delay > 0:
            self.device.lock.release()
            try:
                time.sleep(delay)
            finally:
                self.device.lock.acquire()

    def wait(self, seconds):
        self._tick(seconds)
        self.pump()

    @property
    def engine(self):
        return self.host.call_sync(self.host.engine_view)

    @property
    def runner(self):
        return self.host.engine.runner

    def panic(self):
        self.host.call_sync(self.host.panic)
        return True

    def held_keys(self):
        self.runner.wait_idle(1.0)
        return self.runner.held_keys()

    def drain(self, timeout=None):
        self.runner.wait_idle(timeout)

    def in_sync(self):
        return self.engine.snapshot() == self.sim.snapshot()
