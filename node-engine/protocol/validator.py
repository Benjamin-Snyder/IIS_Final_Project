"""Checks one line against PROTOCOL.md.

VALID (extra fields allowed, listed in notes), IGNORABLE (unknown type, Rule 3),
or INVALID. State checks (grid size, slot contents) are left to the caller.
"""

import json
from dataclasses import dataclass, field

from protocol.catalog import KIND_RANGES, NODE_TYPES, is_valid_value

VALID = "valid"
IGNORABLE = "ignorable"
INVALID = "invalid"

GRID_TO_PC = "grid_to_pc"
PC_TO_GRID = "pc_to_grid"


@dataclass
class Result:
    status: str
    msg: dict = None                       # parsed object (None if not JSON)
    errors: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def ok(self):
        return self.status == VALID

    def describe(self):
        text = self.status
        if self.errors:
            text += ": " + "; ".join(self.errors)
        if self.notes:
            text += " (" + "; ".join(self.notes) + ")"
        return text


# Field checks: return an error string, or None if fine.

def _int_ge0(v):
    if isinstance(v, bool) or type(v) is not int or v < 0:
        return "must be a non-negative integer"


def _int_ge1(v):
    if isinstance(v, bool) or type(v) is not int or v < 1:
        return "must be a positive integer"


def _str(v):
    if not isinstance(v, str):
        return "must be a string"


def _node_name(v):
    if v not in NODE_TYPES:
        return f"unknown node type {v!r} (known: {', '.join(NODE_TYPES)})"


def _kind(v):
    if v not in KIND_RANGES:
        return f"unknown kind {v!r} (known: {', '.join(KIND_RANGES)})"


def _list(v):
    if not isinstance(v, list):
        return "must be a list"


# type -> (required fields, optional fields), each {name: check}
SCHEMAS = {
    GRID_TO_PC: {
        "hello":   ({"fw": _str, "slots": _int_ge1}, {}),
        "added":   ({"slot": _int_ge0, "node": _node_name,
                     "controls": _int_ge1, "values": _list}, {}),
        "removed": ({"slot": _int_ge0}, {}),
        "input":   ({"slot": _int_ge0, "control": _int_ge0,
                     "kind": _kind, "value": lambda v: None}, {}),
        "state":   ({"nodes": _list}, {}),
        "error":   ({"msg": _str}, {"slot": _int_ge0}),
        "pong":    ({}, {}),
    },
    PC_TO_GRID: {
        "get_state": ({}, {}),
        "ping":      ({}, {}),
    },
}


def _check_fields(obj, required, optional, where=""):
    errors, notes = [], []
    for name, check in required.items():
        if name not in obj:
            errors.append(f"{where}missing field {name!r}")
        else:
            err = check(obj[name])
            if err:
                errors.append(f"{where}{name!r} {err}")
    for name, check in optional.items():
        if name in obj:
            err = check(obj[name])
            if err:
                errors.append(f"{where}{name!r} {err}")
    known = set(required) | set(optional) | {"t"}
    extra = sorted(set(obj) - known)
    if extra:
        notes.append(f"{where}extra fields ignored: {', '.join(extra)}")
    return errors, notes


def _check_node_values(obj, where=""):
    """Shared by `added` and each `state` node: node/controls/values agree."""
    node = NODE_TYPES.get(obj.get("node"))
    controls, values = obj.get("controls"), obj.get("values")
    if node is None or not isinstance(values, list):
        return []  # already reported by field checks
    errors = []
    if controls != node.count:
        errors.append(f"{where}{node.name} has {node.count} controls, not {controls!r}")
    if len(values) != node.count:
        errors.append(f"{where}{node.name} needs {node.count} values, got {len(values)}")
        return errors
    for i, (ctl, v) in enumerate(zip(node.controls, values)):
        if not is_valid_value(ctl.kind, v):
            errors.append(f"{where}value[{i}]={v!r} is not a valid {ctl.kind} value")
    return errors


_NODE_FIELDS = {"slot": _int_ge0, "node": _node_name,
                "controls": _int_ge1, "values": _list}


def _check_semantics(t, obj):
    errors, notes = [], []
    if t == "added":
        errors += _check_node_values(obj)
    elif t == "input":
        kind = obj.get("kind")
        if kind in KIND_RANGES and not is_valid_value(kind, obj.get("value")):
            errors.append(f"value {obj.get('value')!r} is not a valid {kind} value")
    elif t == "state" and isinstance(obj.get("nodes"), list):
        seen = set()
        for i, n in enumerate(obj["nodes"]):
            where = f"nodes[{i}]: "
            if not isinstance(n, dict):
                errors.append(f"{where}must be an object")
                continue
            e, nt = _check_fields(n, _NODE_FIELDS, {}, where)
            errors += e + _check_node_values(n, where)
            notes += nt
            if n.get("slot") in seen:
                errors.append(f"{where}duplicate slot {n.get('slot')}")
            seen.add(n.get("slot"))
    return errors, notes


def validate(line, direction=GRID_TO_PC):
    """Validate one line (str, trailing newline optional). Returns a Result."""
    text = line[:-1] if line.endswith("\n") else line
    text = text[:-1] if text.endswith("\r") else text
    if "\n" in text:
        return Result(INVALID, errors=["contains an embedded newline"])
    try:
        # Reject NaN/Infinity, which Python's json accepts.
        obj = json.loads(text, parse_constant=lambda c: _raise(c))
    except (ValueError, TypeError) as e:
        return Result(INVALID, errors=[f"not valid JSON ({e})"])
    if not isinstance(obj, dict):
        return Result(INVALID, errors=["not a JSON object"])
    t = obj.get("t")
    if not isinstance(t, str):
        return Result(INVALID, msg=obj, errors=["missing or non-string 't' field"])
    schemas = SCHEMAS[direction]
    if t not in schemas:
        return Result(IGNORABLE, msg=obj, notes=[f"unknown message type {t!r}"])

    required, optional = schemas[t]
    errors, notes = _check_fields(obj, required, optional)
    if not errors:
        e2, n2 = _check_semantics(t, obj)
        errors += e2
        notes += n2
    return Result(INVALID if errors else VALID, msg=obj, errors=errors, notes=notes)


def _raise(constant):
    raise ValueError(f"{constant} is not allowed")
