"""Engine: the EngineStub plus remapping.

The stub still does all protocol work (validation, resync, slot tracking,
its log lines). This class adds one step after each message the stub
accepts:

    message -> mapper (pure: decides) -> log the actions -> ActionRunner (does)

Only `input` can fire. `added`/`state` set baselines and `removed`/`state`
may release holds, exactly as described in engine/mapper.py.
"""

from engine.log import ACTION, DRY_RUN, ENGINE
from engine.mapper import UNMAPPED, WRONG_NODE, map_event
from engine.state import EngineState
from engine.stub import EngineStub


class Engine(EngineStub):
    def __init__(self, source, log, profile, runner, dry_run=False):
        super().__init__(source, log)
        self.profile = profile
        self.runner = runner
        self.dry_run = dry_run
        self.map_state = EngineState()
        self._pending = []

    # ---- message hooks (each runs after the stub has accepted the message) --

    def _on_input(self, msg):
        self._pending = []
        super()._on_input(msg)          # calls _input_note() if the input is valid
        actions, self._pending = self._pending, []
        self._run(actions)

    def _input_note(self, msg):
        result = self._map(msg)
        self._pending = result.actions
        if result.status == UNMAPPED:
            return " (unmapped)"
        if result.status == WRONG_NODE:
            return f" (warning: {result.notes[0]})"
        return ""

    def _on_added(self, msg):
        super()._on_added(msg)
        entry = self.nodes.get(msg["slot"])
        if entry is not None:           # None if the stub refused it (outside the grid)
            self._apply({"t": "added", "slot": msg["slot"], "node": entry["node"],
                         "values": list(entry["values"])})

    def _on_removed(self, msg):
        super()._on_removed(msg)
        self._apply(msg)

    def _on_state(self, msg):
        super()._on_state(msg)
        # Map the stub's filtered view, so out-of-grid slots are skipped here too.
        self._apply({"t": "state", "nodes": [
            {"slot": s, "node": e["node"], "values": list(e["values"])}
            for s, e in sorted(self.nodes.items())]})

    # ---- panic / shutdown ----------------------------------------------------

    def panic(self):
        self.runner.panic()
        self._say("PANIC: cancelled queued actions and released every key")

    def close(self):
        self.runner.close()

    # ---- helpers ---------------------------------------------------------

    def _map(self, event):
        result = map_event(event, self.profile, self.map_state)
        self.map_state = result.state
        return result

    def _apply(self, event):
        result = self._map(event)
        for note in result.notes:
            self._say(f"warning: {note}")
        self._run(result.actions)

    def _run(self, actions):
        if not actions:
            return
        label = DRY_RUN if self.dry_run else ACTION
        for text, count in _grouped(actions):
            self.log.write(label, text if count == 1 else f"{text} ×{count}")
        self.runner.submit(actions)


def _grouped(actions):
    """Collapse runs of identical actions (a fast knob turn) into one log line."""
    out = []
    for a in actions:
        text = a.describe()
        if out and out[-1][0] == text:
            out[-1][1] += 1
        else:
            out.append([text, 1])
    return out


def make_runner(dry_run, log, executor=None, sleep=None):
    """ActionRunner with the right executor. Real output imports pynput lazily."""
    from engine.runner import ActionRunner
    if executor is None:
        if dry_run:
            from engine.executor import FakeExecutor
            executor = FakeExecutor()
        else:
            from engine.keyboard import KeyboardExecutor
            executor = KeyboardExecutor()
    return ActionRunner(executor, on_error=lambda m: log.write(ENGINE, f"error: {m}"), sleep=sleep)
