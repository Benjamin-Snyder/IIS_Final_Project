"""Wires the simulator and engine together.

Single-threaded: pump() passes lines back and forth until both sides are quiet,
which keeps tests deterministic. Fast mode skips sleeps; messages are identical.
"""

import time

from engine.log import Log
from engine.source import make_simulated_link
from engine.stub import EngineStub
from sim import config
from sim.simulator import GridSimulator


class Session:
    def __init__(self, realtime=True, echo=True, slot_count=config.GRID_SLOTS):
        self.realtime = realtime
        self.log = Log(echo=echo)
        engine_end, grid_end = make_simulated_link(self.log)
        # Engine starts first, then the grid boots and says hello.
        self.engine = EngineStub(engine_end, self.log)
        self.sim = GridSimulator(grid_end, self.log, slot_count)
        self.sim.tick = self._tick
        self.sim.boot()
        self.pump()

    def pump(self):
        while self.engine.poll() or self.sim.poll():
            pass

    def _tick(self, delay):
        self.pump()
        if self.realtime and delay > 0:
            time.sleep(delay)

    def wait(self, seconds):
        self._tick(seconds)
        self.pump()

    def in_sync(self):
        return self.engine.snapshot() == self.sim.snapshot()
