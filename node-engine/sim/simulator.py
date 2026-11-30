"""GridSimulator: the fake grid's state and the lines it sends.

Sends JSON strings, not dicts, so the engine's parser is tested like real serial.
Every line is validated before sending, except send_raw.
"""

import json
import random

from engine.log import SIM
from protocol.catalog import KIND_ENDPOINTS, KIND_RANGES, NODE_TYPES, default_value, is_valid_value
from protocol.validator import GRID_TO_PC, PC_TO_GRID, IGNORABLE, INVALID, validate
from sim import config


def _a(word):
    """'a knob' / 'an axis'."""
    return ("an " if word[0] in "aeiou" else "a ") + word


class SimError(Exception):
    """An action real hardware couldn't do. Nothing was sent."""


class SimNode:
    def __init__(self, node_type, values):
        self.type = node_type
        # `sent` = what the engine was told; `physical` = last reading
        # (position + noise); `target` = where the knob/stick really is.
        self.sent = list(values)
        self.physical = list(values)
        self.target = list(values)


class GridSimulator:
    def __init__(self, source, log, slot_count=config.GRID_SLOTS):
        self.source = source
        self.log = log
        self.slot_count = slot_count
        self.slots = {}              # slot -> SimNode
        # Called between sweep/spam steps; Session sets it to pump and sleep.
        self.tick = lambda delay: None
        # JITTER: ± amplitude of uniform random noise added to every knob/axis
        # reading, before the normal threshold rule (see set_noise).
        self.noise = 0.0
        self.rng = random.Random()

    # sending

    def _send(self, msg):
        line = json.dumps(msg, separators=(",", ":"))
        result = validate(line, GRID_TO_PC)
        if not result.ok:
            raise AssertionError(f"simulator built a bad line {line}: {result.describe()}")
        self.source.send_line(line)

    def boot(self):
        # HARDWARE: the real ESP32 sends hello on power-up.
        self.send_hello()

    def send_hello(self):
        """Also used to simulate a reconnect."""
        self._send({"t": "hello", "fw": config.FW_VERSION, "slots": self.slot_count})

    def send_error(self, text, slot=None):
        msg = {"t": "error", "msg": text}
        if slot is not None:
            self._check_slot(slot)
            msg["slot"] = slot
        self._send(msg)

    def send_raw(self, text):
        """Deliberately breaks the protocol: no validation, no state update."""
        verdict = validate(text, GRID_TO_PC)
        self.log.write(SIM, f"raw line, sent unvalidated (validator says: {verdict.describe()})")
        self.source.send_line(text)

    # incoming (PC -> grid)

    def poll(self):
        line = self.source.read_line(0)
        if line is None:
            return False
        result = validate(line, PC_TO_GRID)
        if result.status == INVALID:
            self.log.write(SIM, f"ignoring bad line from pc: {result.describe()}")
        elif result.status == IGNORABLE:
            self.log.write(SIM, f"ignoring: {result.describe()}")
        elif result.msg["t"] == "get_state":
            self._send({"t": "state", "nodes": [
                {"slot": s, "node": n.type.name, "controls": n.type.count, "values": list(n.sent)}
                for s, n in sorted(self.slots.items())]})
        elif result.msg["t"] == "ping":
            self._send({"t": "pong"})
        return True

    # checks (each raises SimError with a clear message)

    def _check_slot(self, slot):
        if not 0 <= slot < self.slot_count:
            raise SimError(f"slot {slot} is outside the grid (slots 0-{self.slot_count - 1})")

    def _node_at(self, slot):
        self._check_slot(slot)
        if slot not in self.slots:
            raise SimError(f"slot {slot} is empty")
        return self.slots[slot]

    def require_type(self, slot, node_name):
        """Refuse unless `slot` holds a `node_name`."""
        node = self._node_at(slot)
        if node.type.name != node_name:
            raise SimError(f"slot {slot} has a {node.type.name}, not a {node_name}")
        return node

    def _control(self, slot, control, kind=None):
        node = self._node_at(slot)
        if not 0 <= control < node.type.count:
            raise SimError(f"{node.type.name} in slot {slot} has controls 0-{node.type.count - 1}, "
                           f"not {control}")
        actual = node.type.controls[control].kind
        if kind and actual != kind:
            raise SimError(f"{node.type.name} control {control} is {_a(actual)}, not {_a(kind)}")
        return node, actual

    @staticmethod
    def check_value(kind, value):
        if not is_valid_value(kind, value):
            lo, hi = KIND_RANGES[kind]
            allowed = "0 or 1" if kind == "button" else f"{lo} to {hi}"
            raise SimError(f"{value!r} is out of range for {_a(kind)} (allowed: {allowed})")

    # node attach / detach

    def add(self, slot, node_name, values=None):
        self._check_slot(slot)
        if slot in self.slots:
            raise SimError(f"slot {slot} already has a {self.slots[slot].type.name}; remove it first")
        node_type = NODE_TYPES.get(node_name)
        if node_type is None:
            raise SimError(f"unknown node type {node_name!r} (known: {', '.join(NODE_TYPES)})")
        if values is None:
            values = [default_value(c.kind) for c in node_type.controls]
        if len(values) != node_type.count:
            raise SimError(f"{node_name} needs {node_type.count} starting values, got {len(values)}")
        for c, v in zip(node_type.controls, values):
            self.check_value(c.kind, v)
        values = [self._normalize(c.kind, v) for c, v in zip(node_type.controls, values)]
        self.slots[slot] = SimNode(node_type, values)
        self._send({"t": "added", "slot": slot, "node": node_name,
                    "controls": node_type.count, "values": values})

    def remove(self, slot):
        node = self._node_at(slot)
        # Rule 5: no release is sent for held buttons.
        del self.slots[slot]
        held = [c.label for c, v in zip(node.type.controls, node.sent) if c.kind == "button" and v]
        if held:
            self.log.write(SIM, f"removing slot {slot} with buttons held ({', '.join(held)}); no release sent")
        self._send({"t": "removed", "slot": slot})

    # buttons

    def press(self, slot, control):
        self._set_button(slot, control, 1)

    def release(self, slot, control):
        self._set_button(slot, control, 0)

    def _set_button(self, slot, control, value):
        node, _ = self._control(slot, control, "button")
        # Change-only (Rule 1): no repeated press or release.
        if node.sent[control] == value:
            state = "already held" if value else "not held"
            raise SimError(f"slot {slot} {node.type.controls[control].label} is {state}")
        node.sent[control] = node.physical[control] = value
        self._send({"t": "input", "slot": slot, "control": control, "kind": "button", "value": value})

    def spam(self, slot, control, count, gap_ms=config.SPAM_DEFAULT_MS):
        """`count` press/release pairs, `gap_ms` apart."""
        node, _ = self._control(slot, control, "button")
        if node.sent[control]:
            raise SimError(f"slot {slot} control {control} is held; release it before spamming")
        if count < 1:
            raise SimError("spam count must be at least 1")
        for _ in range(count):
            self.press(slot, control)
            self.tick(gap_ms / 1000)
            self.release(slot, control)
            self.tick(gap_ms / 1000)

    # knobs and axes

    @staticmethod
    def _normalize(kind, value):
        if kind == "button":
            return value
        # "+ 0.0" turns -0.0 into 0.0.
        return round(float(value), config.DECIMALS) + 0.0

    # jitter

    def set_noise(self, amount, seed=None):
        """Make readings noisy like real hardware: every knob/axis sample gets
        uniform random noise in [-amount, +amount], clamped to the legal range,
        and then goes through the normal threshold rule (Rule 1), exactly as a
        noisy ADC would. A seed makes the noise repeatable (tests)."""
        if not 0 <= amount <= config.NOISE_MAX:
            raise SimError(f"noise must be 0 to {config.NOISE_MAX}, got {amount!r}")
        self.noise = amount
        self.rng = random.Random(seed)

    def _noisy(self, kind, value):
        if not self.noise:
            return value
        lo, hi = KIND_RANGES[kind]
        return min(hi, max(lo, value + self.rng.uniform(-self.noise, self.noise)))

    def rest(self, slot, seconds):
        """Leave a knob/stick where it is for `seconds`, sampling it at SWEEP_HZ.
        With noise on, this is "hardware sitting still": readings wobble around
        the real position. Returns how many messages were sent."""
        node = self._node_at(slot)
        if seconds < 0:
            raise SimError("rest time can't be negative")
        controls = [c for c, ctl in enumerate(node.type.controls) if ctl.kind != "button"]
        if not controls:
            raise SimError(f"{node.type.name} has no knob or axis to rest")
        samples = max(1, round(seconds * config.SWEEP_HZ))
        sent = 0
        for i in range(samples):
            for c in controls:
                sent += self.move(slot, c, node.target[c])
            if i < samples - 1:
                self.tick(1 / config.SWEEP_HZ)
        self.log.write(SIM, f"rest done: {samples} samples, {sent} messages sent")
        return sent

    def move(self, slot, control, value):
        """Move a knob/axis to `value`. Returns True if a message was sent.

        `value` is the true position; with noise on, the reading sent is
        that plus noise."""
        node, kind = self._control(slot, control)
        if kind == "button":
            raise SimError(f"{node.type.name} control {control} is a button; use press/release")
        self.check_value(kind, value)
        node.target[control] = self._normalize(kind, value)
        value = self._normalize(kind, self._noisy(kind, value))
        node.physical[control] = value
        last = node.sent[control]
        if not self._should_send(kind, value, last):
            return False
        node.sent[control] = value
        self._send({"t": "input", "slot": slot, "control": control, "kind": kind, "value": value})
        return True

    @staticmethod
    def _should_send(kind, value, last_sent):
        """Threshold rule (Rule 1). Compares to the last SENT value so slow
        drift still adds up; end values always send; epsilon absorbs float error."""
        if value == last_sent:
            return False
        if value in KIND_ENDPOINTS[kind]:
            return True
        return abs(value - last_sent) >= config.THRESHOLD - 1e-9

    def sweep(self, slot, moves, seconds):
        """Sweep controls {control: (start, end)} over `seconds` at SWEEP_HZ."""
        for control, (a, b) in moves.items():
            node, kind = self._control(slot, control)
            if kind == "button":
                raise SimError(f"{node.type.name} control {control} is a button; can't sweep it")
            self.check_value(kind, a)
            self.check_value(kind, b)
        if seconds < 0:
            raise SimError("sweep time can't be negative")
        steps = max(1, round(seconds * config.SWEEP_HZ))
        sent = 0
        for i in range(steps + 1):  # i=0 is the start position
            for control, (a, b) in moves.items():
                sent += self.move(slot, control, a + (b - a) * i / steps)
            if i < steps:
                self.tick(seconds / steps)
        self.log.write(SIM, f"sweep done: {steps + 1} samples, {sent} messages sent")
        return sent

    # for status / tests

    def snapshot(self):
        """{slot: (node, sent values)}, same shape as EngineStub.snapshot()."""
        return {s: (n.type.name, tuple(n.sent)) for s, n in self.slots.items()}
