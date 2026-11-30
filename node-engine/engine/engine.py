"""Engine: the EngineStub plus remapping.

The stub still does all protocol work (validation, resync, slot tracking,
its log lines). This class adds one step after each message the stub
accepts:

    message -> mapper (pure: decides) -> log the actions -> ActionRunner (does)

Only `input` can fire. `added`/`state` set baselines and `removed`/`state`
may release holds, exactly as described in engine/mapper.py.

LANES: every action is submitted on its control's lane (e.g.
"slot0/buttons4/c3"), so one control's macro delay never holds up another
control (see engine/runner.py). When a node is removed, replaced, or gone
after a resync, its lanes are cancelled: a macro it started stops, and any
key that macro still had down is released.
"""

from engine.log import ACTION, DRY_RUN, ENGINE
from engine.actions import Press, Release
from engine.mapper import UNMAPPED, WRONG_NODE, map_event
from engine.profile import StepsMapping
from engine.state import EngineState, holder_name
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
        self._pending_lane = self._pending_cap = None
        super()._on_input(msg)          # calls _input_note() if the input is valid
        actions, self._pending = self._pending, []
        self._run(actions, self._pending_lane, self._pending_cap)

    def _input_note(self, msg):
        node = self.map_state.slots.get(msg["slot"])
        result = self._map(msg)
        self._pending = result.actions
        if node is not None:
            self._pending_lane = holder_name(msg["slot"], node, msg["control"])
            mapping = self.profile.lookup(msg["slot"], node, msg["control"])
            if isinstance(mapping, StepsMapping):
                self._pending_cap = mapping.max_pending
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

    # ---- profile switch / hot reload ------------------------------------------

    def set_profile(self, profile):
        """Switch to `profile`, or reload the active one after it was edited.
        Call it on the thread that owns this engine (the server's engine thread).

        HOT RELOAD SAFETY: first cancel everything queued and release every key
        (the panic path), because the old profile's holds and macros mean
        nothing under the new one. Then rebuild the step baselines and zones
        from the current grid exactly like a resync: nothing fires and nothing
        is pressed. A control that is still held (a button, a switch that is
        on, a hand in a hold zone) acts again only after it changes."""
        self.runner.panic()
        self.profile = profile
        self.rebuild()

    def rebuild(self):
        """Forget all held/step/zone memory and rebuild it from the current grid
        without firing anything (also used after a USB disconnect)."""
        self.map_state = EngineState()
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
        before = dict(self.map_state.slots)
        result = self._map(event)
        for note in result.notes:
            self._say(f"warning: {note}")
        # A node that is gone (removed, replaced, or missing after a resync)
        # can't keep running macros. Cancel first, then queue its releases.
        for slot, node in before.items():
            replaced = event["t"] == "added" and event["slot"] == slot
            if replaced or self.map_state.slots.get(slot) != node:
                if self.runner.cancel_lanes(f"slot{slot}/"):
                    self._say(f"slot {slot}: cancelled actions still running for the old {node}")
        self._run(result.actions)

    def _run(self, actions, lane=None, max_pending=None):
        if not actions:
            return
        label = DRY_RUN if self.dry_run else ACTION
        for text, count in _grouped(actions):
            self.log.write(label, text if count == 1 else f"{text} ×{count}")
        for action in actions:
            self.runner.submit([action], _lane_of(action, lane), max_pending)


def _lane_of(action, lane):
    """Press/Release carry their holder ("slot2/joystick/c0/left"); its lane is
    the control part ("slot2/joystick/c0"). Everything else uses the event's lane."""
    if isinstance(action, (Press, Release)):
        return "/".join(action.holder.split("/")[:3])
    return lane or "main"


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


def make_executor(dry_run, history_limit=None):
    """The output for real keys (pynput, imported lazily) or a dry run."""
    if dry_run:
        from engine.executor import FakeExecutor
        return FakeExecutor(max_events=history_limit)
    from engine.keyboard import KeyboardExecutor
    return KeyboardExecutor()


def make_runner(dry_run, log, executor=None, sleep=None, history_limit=None, on_start=None, on_keys=None):
    """ActionRunner with the right executor. Real output imports pynput lazily.
    on_start / on_keys are optional observers (see ActionRunner)."""
    from engine.runner import ActionRunner
    if executor is None:
        executor = make_executor(dry_run, history_limit)
    return ActionRunner(executor, on_error=lambda m: log.write(ENGINE, f"error: {m}"), sleep=sleep,
                        on_start=on_start, on_keys=on_keys)
