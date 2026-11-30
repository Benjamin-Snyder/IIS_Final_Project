"""Wires the simulator and engine together.

Single-threaded: pump() passes lines back and forth until both sides are quiet,
which keeps tests deterministic. Fast mode skips sleeps; messages are identical.
"""

import time

from engine.log import Log
from engine.source import make_simulated_link
from engine import safety
from engine.engine import Engine, make_runner
from engine.stub import EngineStub
from sim import config
from sim.simulator import GridSimulator


class Session:
    def __init__(self, realtime=True, echo=True, slot_count=config.GRID_SLOTS,
                 profile=None, dry_run=False, executor=None, runner_sleep=None,
                 install_safety=False, history_limit=None):
        """With no `profile`, the plain EngineStub is used (no remapping, exactly
        as before). With one, the real Engine maps input to actions; `dry_run`
        only logs them, `executor` overrides the output (tests pass FakeExecutor).
        `install_safety` adds the atexit/signal release-all hooks (the CLI
        scripts turn it on; tests leave it off). `history_limit` bounds the
        log and the dry-run event record for long sessions (None = keep all)."""
        self.realtime = realtime
        self.log = Log(echo=echo, max_records=history_limit)
        engine_end, grid_end = make_simulated_link(self.log)
        # Engine starts first, then the grid boots and says hello.
        if profile is None:
            self.engine = EngineStub(engine_end, self.log)
        else:
            runner = make_runner(dry_run, self.log, executor=executor, sleep=runner_sleep,
                                 history_limit=history_limit)
            self.engine = Engine(engine_end, self.log, profile, runner, dry_run=dry_run)
            if install_safety:
                safety.install(runner)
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

    # remapping (only when a profile is loaded)

    @property
    def runner(self):
        return getattr(self.engine, "runner", None)

    def drain(self, timeout=None):
        """Wait for queued actions to finish (no-op without a profile)."""
        if self.runner:
            self.runner.wait_idle(timeout)

    def held_keys(self):
        """Keys currently held down, or None without a profile."""
        if not self.runner:
            return None
        self.drain(1.0)
        return self.runner.held_keys()

    def panic(self):
        """Release every key now. Returns False if there is no profile."""
        if not self.runner:
            return False
        self.engine.panic()
        return True

    def close(self):
        """SAFETY PATH: release every key and stop the action worker."""
        if self.runner:
            self.runner.close()
