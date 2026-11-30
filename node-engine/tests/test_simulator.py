"""Refusals, change-only rules, and engine behaviour."""

import pytest

from engine.log import GRID_TO_PC
from sim import config
from sim.commands import run_command
from sim.session import Session
from sim.simulator import SimError


@pytest.fixture
def s():
    session = Session(realtime=False, echo=False)
    for c in ("add 0 buttons4", "add 1 knob 0.5", "add 2 joystick"):
        run_command(session, c)
    return session


def sent(session):
    return len(session.log.lines(GRID_TO_PC))


@pytest.mark.parametrize("command, reason", [
    ("press 1 0", "is a knob"),                        # knob has no button
    ("add 0 knob", "already has"),                     # occupied slot
    ("add 4 knob", "outside the grid"),             # 4 slots: 0-3
    ("add -1 knob", "outside the grid"),
    ("add 1 toaster", "already has"),           # occupied wins over bad name
    ("press 4 0", "outside the grid"),
    ("press 0 4", "controls 0-3"),                     # control beyond count
    ("knob 1 1.5", "out of range"),
    ("knob 1 -0.1", "out of range"),
    ("joy 2 0 -1.2", "out of range"),
    ("knob sweep 1 0 2 1", "out of range"),
    ("knob 0 0.5", "not a knob"),
    ("click 1", "not a joystick"),
    ("press 2 0", "not a button"),                     # joystick axis
    ("release 0 1", "not held"),                       # release without press
])
def test_impossible_actions_are_refused(s, command, reason):
    before = sent(s)
    with pytest.raises(SimError, match=reason):
        run_command(s, command)
    assert sent(s) == before, "a refused action must send nothing"


def test_input_from_empty_slot_is_refused(s):
    run_command(s, "remove 0")
    before = sent(s)
    for command in ("press 0 0", "release 0 0", "remove 0", "spam 0 0 3"):
        with pytest.raises(SimError, match="empty"):
            run_command(s, command)
    assert sent(s) == before


def test_add_with_bad_starting_values_is_refused():
    s = Session(realtime=False, echo=False)
    for command in ("add 0 toaster", "add 0 knob 1.2", "add 0 knob 0.1 0.2", "add 0 buttons4 0 0 2 0"):
        with pytest.raises(SimError):
            run_command(s, command)
    assert s.sim.slots == {}


def test_no_double_press(s):
    run_command(s, "press 0 1")
    with pytest.raises(SimError, match="already held"):
        run_command(s, "press 0 1")


def test_joy_with_one_bad_axis_moves_nothing(s):
    with pytest.raises(SimError):
        run_command(s, "joy 2 0.5 9")
    assert s.sim.slots[2].physical[0] == 0.0


# change-only / threshold

def test_small_move_is_not_sent_but_drift_adds_up(s):
    before = sent(s)
    assert run_command(s, "knob 1 0.505") is not None   # "(not sent...)"
    assert sent(s) == before
    run_command(s, "knob 1 0.509")
    assert sent(s) == before                            # still < 0.01 from 0.5
    run_command(s, "knob 1 0.51")                       # exactly 0.01: sent
    assert sent(s) == before + 1
    assert s.sim.slots[1].sent[0] == 0.51


def test_endpoints_always_sent(s):
    run_command(s, "knob 1 0.995")
    before = sent(s)
    run_command(s, "knob 1 1")                           # 0.005 move, but an endpoint
    assert sent(s) == before + 1
    run_command(s, "joy 2 0.005 0")
    run_command(s, "joy 2 0.012 0")
    run_command(s, "joy 2 0.004 0")
    run_command(s, "joy 2 0 0")                          # back to exactly center
    assert s.engine.snapshot()[2][1][0] == 0.0


def test_values_rounded_and_no_negative_zero(s):
    run_command(s, "joy 2 -0.123456 -0.0001")
    x, y = s.sim.slots[2].sent[:2]
    assert x == -0.123
    assert str(y) == "0.0"                               # rounds to -0.0 -> 0.0
    assert '"value":-0.0' not in "".join(s.log.lines(GRID_TO_PC))


def test_sweep_message_count_follows_threshold(s):
    before = sent(s)
    run_command(s, "knob sweep 1 0 1 1")                 # 201 samples
    count = sent(s) - before
    assert count <= 1 / config.THRESHOLD + 2
    assert count > 50
    assert s.engine.snapshot()[1] == ("knob", (1.0,))


# engine behaviour

def test_engine_drops_held_on_removed(s):
    run_command(s, "press 0 2")
    assert s.engine.snapshot()[0][1][2] == 1
    run_command(s, "remove 0")
    assert 0 not in s.engine.nodes


def test_engine_applies_extra_field_input(s):
    run_command(s, 'raw {"t":"input","slot":1,"control":0,"kind":"knob","value":0.9,"x":1}')
    assert s.engine.nodes[1]["values"] == [0.9]


def test_engine_ignores_input_for_wrong_kind_or_slot(s):
    run_command(s, 'raw {"t":"input","slot":1,"control":0,"kind":"button","value":1}')
    run_command(s, 'raw {"t":"input","slot":1,"control":3,"kind":"knob","value":0.1}')
    run_command(s, 'raw {"t":"added","slot":7,"node":"knob","controls":1,"values":[0.1]}')
    assert s.in_sync()


def test_ping_gets_pong_not_hello(s):
    hellos = len([l for l in s.log.lines(GRID_TO_PC) if '"hello"' in l])
    run_command(s, "engine ping")
    lines = s.log.lines(GRID_TO_PC)
    assert lines[-1] == '{"t":"pong"}'
    assert len([l for l in lines if '"hello"' in l]) == hellos
