"""Every message the simulator can send passes the validator, and the
validator rejects what PROTOCOL.md forbids."""

import json

import pytest

from engine.log import GRID_TO_PC, PC_TO_GRID
from protocol.validator import IGNORABLE, INVALID, VALID, validate
from protocol.validator import GRID_TO_PC as G2P, PC_TO_GRID as P2G
from sim.commands import run_command
from sim.session import Session

# Commands that together make the simulator (and engine) send every type.
COMMANDS = [
    "add 0 buttons4", "add 1 knob 0.42", "add 2 joystick -0.5 1 1", "add 3 ultrasonic",
    "press 0 3", "release 0 3", "knob 1 0.9", "knob sweep 1 0.9 0 0.1",
    "joy 2 0 -1", "click 2 up", "click 2", "dist 3 20", "dist sweep 3 20 2 0.1", "dist 3 400",
    "remove 1", "add 1 switch", "switch 1 on", "switch 1 off",
    "engine ping", "engine get_state",
    "error disk on fire", "error slot=2 read timeout", "hello", "remove 0",
]


@pytest.fixture(scope="module")
def session():
    s = Session(realtime=False, echo=False)
    for c in COMMANDS:
        run_command(s, c)
    return s


def test_simulator_sends_every_message_type(session):
    lines = session.log.lines(GRID_TO_PC)
    types = {json.loads(l)["t"] for l in lines}
    assert types == {"hello", "added", "removed", "input", "state", "error", "pong"}
    kinds = {json.loads(l).get("kind") for l in lines} - {None}
    assert kinds == {"button", "knob", "axis", "switch", "distance"}


def test_every_simulator_line_is_valid(session):
    for line in session.log.lines(GRID_TO_PC):
        result = validate(line, G2P)
        assert result.status == VALID, f"{line}: {result.describe()}"
        assert not result.notes, f"simulator sent extra fields: {line}"


def test_every_engine_line_is_valid(session):
    lines = session.log.lines(PC_TO_GRID)
    assert {json.loads(l)["t"] for l in lines} == {"get_state", "ping"}
    for line in lines:
        assert validate(line, P2G).status == VALID


def test_lines_are_compact_single_line_json(session):
    for line in session.log.lines(GRID_TO_PC):
        assert "\n" not in line and ", " not in line and ": " not in line


@pytest.mark.parametrize("line", [
    '{"t":"inp',
    "garbage",
    "",
    "[1,2]",
    '{"slot":1}',
    '{"t":5}',
    '{"t":"hello","fw":"1"}',                                              # missing slots
    '{"t":"added","slot":0,"node":"toaster","controls":1,"values":[0]}',   # unknown node
    '{"t":"added","slot":0,"node":"knob","controls":2,"values":[0.0]}',    # wrong controls
    '{"t":"added","slot":0,"node":"knob","controls":1,"values":[]}',       # wrong value count
    '{"t":"added","slot":0,"node":"buttons4","controls":4,"values":[0,0,2,0]}',
    '{"t":"input","slot":0,"control":0,"kind":"button","value":1.0}',      # button must be int
    '{"t":"input","slot":0,"control":0,"kind":"button","value":true}',
    '{"t":"input","slot":0,"control":0,"kind":"knob","value":1.01}',
    '{"t":"input","slot":0,"control":0,"kind":"axis","value":-1.5}',
    '{"t":"input","slot":0,"control":0,"kind":"axis","value":NaN}',
    '{"t":"input","slot":-1,"control":0,"kind":"knob","value":0.5}',
    '{"t":"input","slot":0,"control":0,"kind":"slider","value":0.5}',
    '{"t":"state","nodes":[{"slot":0,"node":"knob","controls":1}]}',      # no values
    '{"t":"state","nodes":[{"slot":0,"node":"knob","controls":1,"values":[0.1]},'
    '{"slot":0,"node":"knob","controls":1,"values":[0.2]}]}',              # duplicate slot
    '{"t":"error"}',
    '{"t":"error","msg":"x","slot":"two"}',
])
def test_invalid_lines(line):
    assert validate(line, G2P).status == INVALID


def test_knob_and_axis_accept_ints():
    assert validate('{"t":"input","slot":0,"control":0,"kind":"knob","value":1}').ok
    assert validate('{"t":"input","slot":0,"control":0,"kind":"axis","value":-1}').ok


def test_unknown_type_is_ignorable():
    assert validate('{"t":"battery","pct":80}', G2P).status == IGNORABLE
    # get_state is PC -> grid only
    assert validate('{"t":"get_state"}', G2P).status == IGNORABLE
    assert validate('{"t":"hello","fw":"1","slots":3}', P2G).status == IGNORABLE


def test_extra_fields_are_valid_with_a_note():
    r = validate('{"t":"input","slot":0,"control":0,"kind":"knob","value":0.5,"debug":1}')
    assert r.status == VALID and "debug" in r.notes[0]
    r = validate('{"t":"state","nodes":[{"slot":0,"node":"knob","controls":1,"values":[0.5],"x":1}]}')
    assert r.status == VALID and r.notes


def test_trailing_newline_is_accepted():
    assert validate('{"t":"pong"}\n').ok
    assert validate('{"t":"pong"}\r\n').ok
