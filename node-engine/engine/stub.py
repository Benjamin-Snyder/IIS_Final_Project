"""Minimal engine: resync on hello, track grid state, log what it understood.
No remapping (that's engine/engine.py, which subclasses this).

EVENTS: if `events` is set to a callable, every change the stub accepts is
also reported to it as a small dict (the server streams these to the GUI):
    {"type": "hello", "fw", "slots"}            grid (re)booted
    {"type": "grid", "nodes"}                   full state after a resync
    {"type": "node_added", "slot", "node", "values"}
    {"type": "node_removed", "slot"}
    {"type": "value", "slot", "control", "kind", "value"}
    {"type": "grid_error", "msg", "slot"}
    {"type": "warning", "msg"}
It is called on whatever thread handles lines (the engine thread in the
server). The headless CLI leaves it as None, so nothing changes there."""

import json

from engine.log import ENGINE
from protocol.catalog import BINARY_KINDS, BINARY_WORDS, KIND_UNITS, NO_DETECTION, NODE_TYPES
from protocol.validator import GRID_TO_PC, IGNORABLE, INVALID, validate


class EngineStub:
    def __init__(self, source, log):
        self.source = source
        self.log = log
        self.fw = None
        self.slot_count = None      # learned from `hello`; None until then
        self.nodes = {}             # slot -> {"node": name, "values": [..]}
        self.events = None          # optional observer, see the module docstring

    # running

    def poll(self, timeout=0.0):
        """Handle at most one incoming line. Returns True if one was handled."""
        line = self.source.read_line(timeout)
        if line is None:
            return False
        self.handle_line(line)
        return True

    def run_forever(self):
        # HARDWARE: use this loop with a SerialSource (the sim calls poll() itself).
        while True:
            self.poll(timeout=0.1)

    def send(self, msg):
        self.source.send_line(json.dumps(msg, separators=(",", ":")))

    def ping(self):
        self.send({"t": "ping"})

    def request_state(self):
        self.send({"t": "get_state"})

    # parsing

    def handle_line(self, line):
        result = validate(line, GRID_TO_PC)
        if result.status == INVALID:
            self._say(f"rejected line: {result.describe()}")
            return
        if result.status == IGNORABLE:
            self._say(f"ignored: {result.describe()}")   # PROTOCOL.md Rule 3
            return
        if result.notes:
            self._say("note: " + "; ".join(result.notes))
        msg = result.msg
        getattr(self, "_on_" + msg["t"])(msg)

    def _on_hello(self, msg):
        self.fw, self.slot_count = msg["fw"], msg["slots"]
        self._say(f"grid connected: fw {self.fw}, {self.slot_count} slots -> requesting state")
        self._emit({"type": "hello", "fw": self.fw, "slots": self.slot_count})
        self.request_state()

    def _on_state(self, msg):
        # Full resync: rebuild from the snapshot.
        self.nodes = {}
        for n in msg["nodes"]:
            if self._slot_ok(n["slot"]):
                self.nodes[n["slot"]] = {"node": n["node"], "values": list(n["values"])}
        self._say("state synced: " + (", ".join(
            f"slot {s}={v['node']}{v['values']}" for s, v in sorted(self.nodes.items())) or "grid empty"))
        self._emit({"type": "grid", "nodes": self.nodes_payload()})

    def _on_added(self, msg):
        slot = msg["slot"]
        if not self._slot_ok(slot):
            return
        if slot in self.nodes:
            self._say(f"warning: added on occupied slot {slot}; replacing {self.nodes[slot]['node']}")
        self.nodes[slot] = {"node": msg["node"], "values": list(msg["values"])}
        self._say(f"slot {slot}: {msg['node']} attached, values {msg['values']}")
        self._emit({"type": "node_added", "slot": slot, "node": msg["node"], "values": list(msg["values"])})

    def _on_removed(self, msg):
        slot = msg["slot"]
        entry = self.nodes.pop(slot, None)
        if entry is None:
            self._say(f"warning: removed for empty slot {slot}")
            return
        # Rule 5: no release is sent first, so drop held buttons here.
        held = self._held(entry)
        extra = f" (dropping held buttons/switches: {', '.join(held)})" if held else ""
        self._say(f"slot {slot}: {entry['node']} detached{extra}")
        self._emit({"type": "node_removed", "slot": slot})

    def _on_input(self, msg):
        slot, ctl, kind, value = msg["slot"], msg["control"], msg["kind"], msg["value"]
        entry = self.nodes.get(slot)
        if entry is None:
            self._say(f"warning: input from empty slot {slot}, ignored")
            return
        node = NODE_TYPES[entry["node"]]
        if ctl >= node.count:
            self._say(f"warning: {node.name} has no control {ctl}, ignored")
            return
        control = node.controls[ctl]
        if control.kind != kind:
            self._say(f"warning: {node.name} control {ctl} is {control.kind}, got {kind}; ignored")
            return
        entry["values"][ctl] = value
        self._emit({"type": "value", "slot": slot, "control": ctl, "kind": kind, "value": value})
        label = f" {control.label}" if node.count > 1 else ""
        what = self._describe_value(kind, value)
        self._say(f"slot {slot} {node.name}{label} {what}{self._input_note(msg)}")

    def _input_note(self, msg):
        """Hook: text appended to the input log line. Called only for input the
        stub accepted. The real Engine (engine/engine.py) does its mapping here."""
        return ""

    def _on_error(self, msg):
        where = f" (slot {msg['slot']})" if "slot" in msg else ""
        self._say(f"grid reported error{where}: {msg['msg']}")
        self._emit({"type": "grid_error", "msg": msg["msg"], "slot": msg.get("slot")})

    def _on_pong(self, msg):
        self._say("pong: connection alive")

    # helpers

    def _slot_ok(self, slot):
        if self.slot_count is not None and slot >= self.slot_count:
            self._say(f"warning: slot {slot} outside grid of {self.slot_count}, ignored")
            return False
        return True

    @staticmethod
    def _describe_value(kind, value):
        """'pressed', 'on', '= 23.5 cm', '= 400.0 cm (no hand)', '= 0.42'."""
        if kind in BINARY_WORDS:
            return BINARY_WORDS[kind][value]
        unit = f" {KIND_UNITS[kind]}" if kind in KIND_UNITS else ""
        nothing = " (no hand)" if kind in NO_DETECTION and value >= NO_DETECTION[kind] else ""
        return f"= {value}{unit}{nothing}"

    @staticmethod
    def _held(entry):
        """Buttons held down and switches that are on (Rule 5: no release comes)."""
        node = NODE_TYPES[entry["node"]]
        return [c.label for c, v in zip(node.controls, entry["values"])
                if c.kind in BINARY_KINDS and v == 1]

    def nodes_payload(self):
        """{slot: {"node", "values"}} as plain JSON-able data (a copy)."""
        return {s: {"node": e["node"], "values": list(e["values"])} for s, e in sorted(self.nodes.items())}

    def _emit(self, event):
        if self.events is not None:
            self.events(event)

    def snapshot(self):
        """{slot: (node, values tuple)} for comparing with the simulator."""
        return {s: (v["node"], tuple(v["values"])) for s, v in self.nodes.items()}

    def _say(self, text):
        self.log.write(ENGINE, text)
        # Warnings and rejected lines also go to the GUI (as non-blocking toasts).
        for prefix in ("warning: ", "rejected line: "):
            if text.startswith(prefix):
                msg = text[len(prefix):] if prefix == "warning: " else f"rejected a line from the grid: {text[len(prefix):]}"
                self._emit({"type": "warning", "msg": msg})
