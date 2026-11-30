"""The `switch` node (kind "switch"): protocol values, sim commands, profile
shapes, mapper rules, and resync / panic behaviour end to end."""

import pytest

from engine.actions import Hold, Press, Release, Tap
from engine.mapper import map_event
from engine.profile import ProfileError, SwitchMapping, parse_profile
from engine.state import EngineState
from helpers import Rig, tap, hold
from protocol.validator import INVALID, VALID, validate
from sim.commands import run_command
from sim.session import Session
from sim.simulator import SimError


def sw(on=None, off=None, slot=2):
    m = {"slot": slot, "node": "switch", "control": 0}
    if on is not None:
        m["on"] = on
    if off is not None:
        m["off"] = off
    return m


def profile(*mappings):
    return parse_profile({"version": 1, "mappings": list(mappings)}, "test.json")


def inp(value, slot=2):
    return {"t": "input", "slot": slot, "control": 0, "kind": "switch", "value": value}


def added(value, slot=2):
    return {"t": "added", "slot": slot, "node": "switch", "controls": 1, "values": [value]}


def feed(p, *events, state=None):
    st, actions = state or EngineState(), []
    for e in events:
        r = map_event(e, p, st)
        st, actions = r.state, actions + r.actions
    return actions, st


# ---- protocol ---------------------------------------------------------------

@pytest.mark.parametrize("line, status", [
    ('{"t":"input","slot":2,"control":0,"kind":"switch","value":1}', VALID),
    ('{"t":"input","slot":2,"control":0,"kind":"switch","value":0}', VALID),
    ('{"t":"input","slot":2,"control":0,"kind":"switch","value":1.0}', INVALID),   # integers only
    ('{"t":"input","slot":2,"control":0,"kind":"switch","value":true}', INVALID),
    ('{"t":"input","slot":2,"control":0,"kind":"switch","value":2}', INVALID),
    ('{"t":"added","slot":2,"node":"switch","controls":1,"values":[1]}', VALID),
    ('{"t":"added","slot":2,"node":"switch","controls":1,"values":[0.5]}', INVALID),
])
def test_switch_values(line, status):
    assert validate(line).status == status


# ---- sim --------------------------------------------------------------------

@pytest.fixture
def s():
    session = Session(realtime=False, echo=False)
    run_command(session, "add 2 switch")
    return session


def test_switch_stays_on_until_turned_off(s):
    run_command(s, "switch 2 on")
    assert s.engine.nodes[2]["values"] == [1]
    with pytest.raises(SimError, match="already on"):
        run_command(s, "switch 2 on")                # change-only: never "on" twice
    run_command(s, "switch 2 off")
    with pytest.raises(SimError, match="already off"):
        run_command(s, "switch 2 off")
    assert s.in_sync()


@pytest.mark.parametrize("command, reason", [
    ("press 2 0", "is a switch, not a button"),
    ("switch 2 maybe", "usage"),
    ("add 3 switch 1.0", "must be an integer"),
    ("add 3 switch 2", "out of range"),
])
def test_switch_refusals(s, command, reason):
    with pytest.raises(Exception, match=reason):
        run_command(s, command)


def test_switch_command_on_a_node_without_a_switch(s):
    run_command(s, "add 0 buttons4")
    with pytest.raises(SimError, match="has no switch"):
        run_command(s, "switch 0 on")


def test_removed_while_on_sends_only_removed(s):
    run_command(s, "switch 2 on")
    run_command(s, "remove 2")
    assert s.log.lines("grid → pc")[-1] == '{"t":"removed","slot":2}'
    assert any("dropping held buttons/switches: switch" in l for l in s.log.lines("engine"))


def test_status_and_log_say_on_and_off(s):
    run_command(s, "switch 2 on")
    assert "slot 2 switch on" in s.log.lines("engine")
    assert "switch=on" in run_command(s, "status")


# ---- profile ----------------------------------------------------------------

def test_switch_shapes():
    p = profile(sw(on=tap("mute"), off=tap("mute")), sw(on=hold("shift"), slot=3), sw(off=tap("x"), slot=1))
    assert p.lookup(2, "switch", 0) == SwitchMapping(2, "switch", 0, Tap(("mute",)), Tap(("mute",)))
    assert isinstance(p.lookup(3, "switch", 0).on, Hold)
    assert p.lookup(1, "switch", 0).on is None       # either side may be empty


@pytest.mark.parametrize("mapping, error", [
    (sw(), 'mappings[0]: switch mapping needs "on" and/or "off"'),
    ({**sw(), "on": None, "off": None}, 'switch mapping needs "on" and/or "off"'),
    (sw(on=hold("shift"), off=tap("x")), 'mappings[0].off: must be empty when "on" is a hold'),
    (sw(off=hold("shift")), 'mappings[0].off.type: hold is only allowed in "on"'),
    ({**sw(on=tap("x")), "action": tap("y")}, "mappings[0].action: unknown field"),
    (sw(on={"type": "tap", "keys": "comand"}), "mappings[0].on.keys: unknown key 'comand'"),
])
def test_bad_switch_mappings(mapping, error):
    with pytest.raises(ProfileError) as e:
        profile(mapping)
    assert error in str(e.value)


# ---- mapper -----------------------------------------------------------------

def test_on_and_off_actions():
    acts, _ = feed(profile(sw(on=tap("a"), off=tap("b"))), added(0), inp(1), inp(0), inp(1))
    assert acts == [Tap(("a",)), Tap(("b",)), Tap(("a",))]


def test_only_an_off_action():
    acts, _ = feed(profile(sw(off=tap("b"))), added(0), inp(1), inp(0))
    assert acts == [Tap(("b",))]


def test_hold_while_on():
    acts, st = feed(profile(sw(on=hold("shift"))), added(0), inp(1))
    assert acts == [Press(("shift",), "slot2/switch/c0")] and st.holds
    acts, st = feed(profile(sw(on=hold("shift"))), inp(0), state=st)
    assert acts == [Release(("shift",), "slot2/switch/c0")] and not st.holds


def test_added_or_resync_on_never_fires_or_presses():
    p = profile(sw(on=tap("a"), off=tap("b")), sw(on=hold("shift"), slot=3))
    state_on = {"t": "state", "nodes": [{"slot": 2, "node": "switch", "controls": 1, "values": [1]},
                                        {"slot": 3, "node": "switch", "controls": 1, "values": [1]}]}
    acts, st = feed(p, added(1), added(1, slot=3), state_on)
    assert acts == [] and st.holds == {}
    # The hold switch only presses after it goes off and on again.
    acts, st = feed(p, inp(0, slot=3), state=st)
    assert acts == []
    acts, _ = feed(p, inp(1, slot=3), state=st)
    assert acts == [Press(("shift",), "slot3/switch/c0")]


def test_resync_releases_a_hold_switch_that_is_now_off_and_keeps_one_still_on():
    p = profile(sw(on=hold("shift")), sw(on=hold("cmd"), slot=3))
    _, st = feed(p, added(0), added(0, slot=3), inp(1), inp(1, slot=3))
    snapshot = {"t": "state", "nodes": [{"slot": 2, "node": "switch", "controls": 1, "values": [0]},
                                        {"slot": 3, "node": "switch", "controls": 1, "values": [1]}]}
    acts, st = feed(p, snapshot, state=st)
    assert acts == [Release(("shift",), "slot2/switch/c0")]
    assert set(st.holds) == {"slot3/switch/c0"}


# ---- end to end -------------------------------------------------------------------

@pytest.fixture
def rigs():
    made = []

    def make(*mappings, **kw):
        rig = Rig(*mappings, **kw)
        made.append(rig)
        return rig
    yield make
    for rig in made:
        rig.close()


def test_hold_switch_on_and_off_through_the_sim(rigs):
    r = rigs(sw(on=hold("shift"))).do("add 2 switch", "switch 2 on")
    assert r.held() == ["shift"]
    r.do("wait 0.5")
    assert r.events == [("down", "shift")]           # stays held, no repeat
    r.do("switch 2 off")
    assert r.held() == [] and r.events == [("down", "shift"), ("up", "shift")]


def test_panic_hold_switch_stays_released_until_off_and_on_again(rigs):
    r = rigs(sw(on=hold("shift"))).do("add 2 switch", "switch 2 on", "panic")
    assert r.held() == []
    r.do("wait 0.2")
    assert r.held() == []                            # still on, still released
    r.do("switch 2 off")
    assert r.held() == []
    r.do("switch 2 on")
    assert r.held() == ["shift"]


def test_removing_a_switch_that_is_on_releases_its_hold(rigs):
    r = rigs(sw(on=hold("cmd"))).do("add 2 switch", "switch 2 on").do("remove 2")
    assert r.held() == [] and r.out.physically_down() == []


def test_reconnect_while_on_keeps_the_hold_without_a_second_press(rigs):
    r = rigs(sw(on=hold("shift"))).do("add 2 switch", "switch 2 on", "hello")
    assert r.held() == ["shift"] and r.events == [("down", "shift")]


def test_switch_plugged_in_already_on_does_not_press_until_toggled(rigs):
    r = rigs(sw(on=hold("shift"))).do("add 2 switch 1")
    assert r.held() == []
    r.do("switch 2 off", "switch 2 on")
    assert r.held() == ["shift"]
