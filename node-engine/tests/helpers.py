"""Shared test helpers: build a profile from a dict, run the sim with a FakeExecutor."""

from engine.executor import FakeExecutor
from engine.profile import parse_profile
from sim.commands import run_command
from sim.session import Session


def profile(*mappings):
    return parse_profile({"version": 1, "mappings": list(mappings)}, "test.json")


def btn(slot, control, action, node="buttons4"):
    return {"slot": slot, "node": node, "control": control, "action": action}


def tap(keys):
    return {"type": "tap", "keys": keys}


def hold(keys):
    return {"type": "hold", "keys": keys}


class Rig:
    """A simulator session with a real Engine, real ActionRunner and FakeExecutor.

    `sleeps` records every macro delay (fake clock: no real waiting)."""

    def __init__(self, *mappings, on_sleep=None):
        self.out = FakeExecutor()
        self.sleeps = []

        def fake_sleep(seconds, cancel):
            self.sleeps.append(seconds)
            if on_sleep:
                on_sleep(self)

        self.session = Session(realtime=False, echo=False, profile=profile(*mappings),
                               executor=self.out, runner_sleep=fake_sleep)

    def do(self, *commands):
        for c in commands:
            run_command(self.session, c)
        self.session.drain(5)
        return self

    @property
    def events(self):
        return list(self.out.events)

    def held(self):
        return self.session.held_keys()

    def engine_lines(self):
        return self.session.log.lines("engine")

    def close(self):
        self.session.close()
