"""The pure mapper, tested directly: no threads, no executor, no sim."""

import copy

import pytest

from engine.actions import Macro, Press, Release, Tap, TypeText
from engine.mapper import IGNORED, MAPPED, UNMAPPED, WRONG_NODE, map_event
from engine.state import EngineState
from helpers import btn, hold, profile, tap

VOL_UP, VOL_DOWN = Tap(("volumeup",)), Tap(("volumedown",))


def feed(p, *events, state=None):
    """Run events through the mapper; return (all actions, final state, last result)."""
    st = state or EngineState()
    actions, result = [], None
    for e in events:
        result = map_event(e, p, st)
        st = result.state
        actions += result.actions
    return actions, st, result


def added(slot, node, values):
    return {"t": "added", "slot": slot, "node": node, "controls": len(values), "values": values}


def inp(slot, control, value, kind="button"):
    return {"t": "input", "slot": slot, "control": control, "kind": kind, "value": value}


def knob(slot, value):
    return inp(slot, 0, value, "knob")


def axis(slot, control, value):
    return inp(slot, control, value, "axis")


def state(*nodes):
    return {"t": "state", "nodes": [{"slot": s, "node": n, "controls": len(v), "values": v}
                                    for s, n, v in nodes]}


# ---- purity ------------------------------------------------------------------

def test_mapper_does_not_mutate_its_input_state():
    p = profile(btn(0, 1, hold("shift")))
    _, st, _ = feed(p, added(0, "buttons4", [0, 0, 0, 0]))
    before = copy.deepcopy(st)
    r = map_event(inp(0, 1, 1), p, st)
    assert r.actions == [Press(("shift",), "slot0/buttons4/c1")]
    assert st == before and r.state != st


# ---- buttons -----------------------------------------------------------------

B4 = added(0, "buttons4", [0, 0, 0, 0])


def test_tap_fires_on_press_only():
    p = profile(btn(0, 0, tap("cmd+shift+4")))
    acts, _, _ = feed(p, B4, inp(0, 0, 1))
    assert acts == [Tap(("cmd", "shift", "4"))]
    acts, _, _ = feed(p, B4, inp(0, 0, 1), inp(0, 0, 0))
    assert acts == [Tap(("cmd", "shift", "4"))]          # release adds nothing


def test_type_and_macro_fire_on_press():
    p = profile(btn(0, 0, {"type": "type", "text": "hi"}),
                btn(0, 1, {"type": "macro", "steps": [{"tap": "a"}, {"text": "b"}]}))
    acts, _, _ = feed(p, B4, inp(0, 0, 1), inp(0, 0, 0), inp(0, 1, 1), inp(0, 1, 0))
    assert acts == [TypeText("hi"), Macro((Tap(("a",)), TypeText("b")))]


def test_hold_press_and_release():
    p = profile(btn(0, 1, hold("shift")))
    acts, st, _ = feed(p, B4, inp(0, 1, 1))
    assert acts == [Press(("shift",), "slot0/buttons4/c1")]
    assert st.holds == {"slot0/buttons4/c1": ("shift",)}
    acts, st, _ = feed(p, inp(0, 1, 0), state=st)
    assert acts == [Release(("shift",), "slot0/buttons4/c1")] and st.holds == {}


def test_hold_and_node_removed_releases():
    p = profile(btn(0, 1, hold("shift")), btn(0, 2, hold("cmd")))
    acts, st, _ = feed(p, B4, inp(0, 1, 1), inp(0, 2, 1), {"t": "removed", "slot": 0})
    assert acts[-2:] == [Release(("shift",), "slot0/buttons4/c1"), Release(("cmd",), "slot0/buttons4/c2")]
    assert st.holds == {} and 0 not in st.slots


def test_replacing_a_node_releases_its_holds():
    p = profile(btn(0, 1, hold("shift")))
    acts, st, _ = feed(p, B4, inp(0, 1, 1), added(0, "buttons4", [0, 0, 0, 0]))
    assert acts[-1] == Release(("shift",), "slot0/buttons4/c1") and st.holds == {}


# ---- knob steps --------------------------------------------------------------

def steps_profile(step=None, cw=None, ccw=None, rev=0.0):
    # rev=0: these tests check step counting itself; reversal cost is tested separately.
    m = {"slot": 1, "node": "knob", "control": 0, "mode": "steps", "reverse_hysteresis": rev,
         "clockwise": cw or tap("volumeup"), "counterclockwise": ccw or tap("volumedown")}
    if step:
        m["step"] = step
    return profile(m)


def test_knob_steps_both_directions():
    p = steps_profile()
    acts, _, _ = feed(p, added(1, "knob", [0.5]), knob(1, 0.55), knob(1, 0.5))
    assert acts == [VOL_UP, VOL_DOWN]


def test_knob_small_moves_accumulate_from_baseline():
    p = steps_profile()
    acts, st, _ = feed(p, added(1, "knob", [0.5]), knob(1, 0.52), knob(1, 0.54))
    assert acts == [] and st.knob_baseline[(1, 0)] == 0.5   # baseline unchanged until a whole step
    acts, _, _ = feed(p, knob(1, 0.55), state=st)
    assert acts == [VOL_UP]


def test_knob_fast_turn_fires_many_steps_and_carries_remainder():
    p = steps_profile()
    acts, st, _ = feed(p, added(1, "knob", [0.42]), knob(1, 0.75))
    assert acts == [VOL_UP] * 6
    assert st.knob_baseline[(1, 0)] == pytest.approx(0.72)    # whole steps only
    acts, _, _ = feed(p, knob(1, 0.77), state=st)             # 0.72 -> 0.77 = one more step
    assert acts == [VOL_UP]
    acts, _, _ = feed(p, added(1, "knob", [1.0]), knob(1, 0.0))
    assert acts == [VOL_DOWN] * 20


def test_knob_baseline_on_add_is_not_movement():
    p = steps_profile()
    acts, st, _ = feed(p, added(1, "knob", [0.9]))
    assert acts == [] and st.knob_baseline[(1, 0)] == 0.9
    acts, _, _ = feed(p, knob(1, 0.95), state=st)             # counts from 0.9, not 0.0
    assert acts == [VOL_UP]


def test_knob_custom_step_size():
    acts, _, _ = feed(steps_profile(step=0.25), added(1, "knob", [0.0]), knob(1, 0.6))
    assert acts == [VOL_UP] * 2


def test_knob_steps_mapped_to_macro_and_type():
    macro = {"type": "macro", "steps": [{"down": "ctrl"}, {"tap": "right"}, {"up": "ctrl"}]}
    p = steps_profile(cw=macro, ccw={"type": "type", "text": "<"})
    acts, _, _ = feed(p, added(1, "knob", [0.5]), knob(1, 0.6), knob(1, 0.45))
    m = acts[0]
    assert isinstance(m, Macro) and acts[:2] == [m, m]
    assert acts[2:] == [TypeText("<")] * 3


# ---- knob zones --------------------------------------------------------------

def zones_profile(hysteresis=None):
    m = {"slot": 0, "node": "knob", "control": 0, "mode": "zones",
         "zones": [tap("1"), tap("2"), tap("3")]}
    if hysteresis is not None:
        m["hysteresis"] = hysteresis
    return profile(m)


def test_knob_zones_fire_on_entering_a_zone():
    p = zones_profile()
    acts, st, _ = feed(p, added(0, "knob", [0.1]), knob(0, 0.2), knob(0, 0.5), knob(0, 0.6), knob(0, 1.0))
    assert acts == [Tap(("2",)), Tap(("3",))]
    assert st.knob_zone[(0, 0)] == 2


def test_knob_zone_on_add_does_not_fire_and_skipped_zones_dont_fire():
    p = zones_profile()
    acts, _, _ = feed(p, added(0, "knob", [0.9]), knob(0, 0.0))
    assert acts == [Tap(("1",))]                       # landed in zone 0; zone 1 was skipped


def test_knob_zone_hysteresis_prevents_boundary_flicker():
    p = zones_profile(hysteresis=0.02)
    edge = 1 / 3
    jitter = [knob(0, round(edge + d, 3)) for d in (0.01, -0.01, 0.015, -0.005, 0.01)]
    acts, _, _ = feed(p, added(0, "knob", [0.2]), *jitter)
    assert acts == []                                  # never went 0.02 past the edge
    acts, _, _ = feed(p, added(0, "knob", [0.2]), knob(0, 0.36))
    assert acts == [Tap(("2",))]
    acts, _, _ = feed(zones_profile(hysteresis=0), added(0, "knob", [0.2]), *jitter)
    assert len(acts) > 1                               # without hysteresis: flicker


# ---- joystick ----------------------------------------------------------------

def joy_profile(dz=None, off=None, left=None):
    def ax(control, neg, pos, nn, pn):
        m = {"slot": 2, "node": "joystick", "control": control, nn: neg, pn: pos}
        if dz is not None:
            m["deadzone"] = dz
        if off is not None:
            m["deactivate_at"] = off
        return m
    return profile(ax(0, left or hold("a"), hold("d"), "left", "right"),
                   ax(1, hold("w"), hold("s"), "up", "down"),
                   btn(2, 2, tap("space"), node="joystick"))


JOY = added(2, "joystick", [0.0, 0.0, 0])
LEFT, RIGHT, UP = "slot2/joystick/c0/left", "slot2/joystick/c0/right", "slot2/joystick/c1/up"


def test_joystick_deadzone():
    p = joy_profile()
    acts, _, _ = feed(p, JOY, axis(2, 0, -0.2), axis(2, 0, -0.3))
    assert acts == []                                  # must go PAST 0.3
    acts, _, _ = feed(p, JOY, axis(2, 0, -0.31))
    assert acts == [Press(("a",), LEFT)]


def test_joystick_hysteresis_no_flicker_at_edge():
    p = joy_profile(off=0.25)
    edge = [axis(2, 0, v) for v in (-0.31, -0.29, -0.31, -0.28, -0.3, -0.26, -0.32)]
    acts, _, _ = feed(p, JOY, *edge)
    assert acts == [Press(("a",), LEFT)]               # one press, no release
    acts, _, _ = feed(p, JOY, *edge, axis(2, 0, -0.24))
    assert acts == [Press(("a",), LEFT), Release(("a",), LEFT)]


def test_joystick_hysteresis_is_configurable():
    p = joy_profile(dz=0.5, off=0.1)
    acts, _, _ = feed(p, JOY, axis(2, 0, -0.45), axis(2, 0, -0.55), axis(2, 0, -0.15))
    assert acts == [Press(("a",), LEFT)]
    acts, _, _ = feed(p, JOY, axis(2, 0, -0.55), axis(2, 0, -0.05))
    assert acts[-1] == Release(("a",), LEFT)


def test_joystick_diagonals():
    p = joy_profile()
    acts, st, _ = feed(p, JOY, axis(2, 0, -0.7), axis(2, 1, -0.7))
    assert acts == [Press(("a",), LEFT), Press(("w",), UP)]
    assert set(st.holds) == {LEFT, UP}


def test_joystick_y_negative_is_up():
    acts, _, _ = feed(joy_profile(), JOY, axis(2, 1, -0.9), axis(2, 1, 0.0), axis(2, 1, 0.9))
    assert [a.holder for a in acts] == [UP, UP, "slot2/joystick/c1/down"]


def test_joystick_flip_side_in_one_message():
    acts, _, _ = feed(joy_profile(), JOY, axis(2, 0, -0.8), axis(2, 0, 0.8))
    assert acts == [Press(("a",), LEFT), Release(("a",), LEFT), Press(("d",), RIGHT)]


def test_joystick_direction_mapped_to_tap_fires_once_per_activation():
    p = joy_profile(left=tap("left"))
    acts, _, _ = feed(p, JOY, axis(2, 0, -0.5), axis(2, 0, -0.9), axis(2, 0, -0.6),
                      axis(2, 0, 0.0), axis(2, 0, -0.5))
    assert acts == [Tap(("left",)), Tap(("left",))]


def test_joystick_click_is_a_button():
    acts, _, _ = feed(joy_profile(), JOY, inp(2, 2, 1), inp(2, 2, 0))
    assert acts == [Tap(("space",))]


# ---- resync ------------------------------------------------------------------

def test_resync_never_fires():
    p = profile(btn(0, 0, tap("x")), btn(0, 1, hold("shift")),
                {"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    acts, st, _ = feed(p, state((0, "buttons4", [1, 1, 0, 0]), (1, "knob", [0.9])))
    assert acts == [] and st.holds == {}
    assert st.knob_baseline[(1, 0)] == 0.9
    # The release after the snapshot doesn't release something we never pressed.
    acts, _, _ = feed(p, inp(0, 1, 0), state=st)
    assert acts == []


def test_resync_releases_what_is_no_longer_held_and_keeps_the_rest():
    p = profile(btn(0, 1, hold("shift")), btn(0, 2, hold("cmd")))
    _, st, _ = feed(p, B4, inp(0, 1, 1), inp(0, 2, 1))
    acts, st, _ = feed(p, state((0, "buttons4", [0, 0, 1, 0])), state=st)
    assert acts == [Release(("shift",), "slot0/buttons4/c1")]
    assert st.holds == {"slot0/buttons4/c2": ("cmd",)}


def test_resync_releases_holds_of_vanished_or_changed_nodes():
    p = profile(btn(0, 1, hold("shift")))
    _, st, _ = feed(p, B4, inp(0, 1, 1))
    acts, st, _ = feed(p, state((0, "knob", [0.5])), state=st)
    assert acts == [Release(("shift",), "slot0/buttons4/c1")] and st.holds == {}


def test_resync_joystick_keeps_active_side_releases_centered_side():
    p = joy_profile()
    _, st, _ = feed(p, JOY, axis(2, 0, -0.8), axis(2, 1, -0.8))
    acts, st, _ = feed(p, state((2, "joystick", [-0.27, 0.0, 0])), state=st)  # x in hysteresis band
    assert acts == [Release(("w",), UP)]
    assert set(st.holds) == {LEFT}
    # A side that is newly past the deadzone in the snapshot isn't pressed...
    acts, st, _ = feed(p, state((2, "joystick", [-0.27, 0.9, 0])), state=st)
    assert acts == []
    # ...but the next real input activates it.
    acts, _, _ = feed(p, axis(2, 1, 0.91), state=st)
    assert acts == [Press(("s",), "slot2/joystick/c1/down")]


def test_knob_zone_resync_sets_zone_without_firing():
    acts, st, _ = feed(zones_profile(), added(0, "knob", [0.1]), state((0, "knob", [0.9])))
    assert acts == [] and st.knob_zone[(0, 0)] == 2


# ---- unmapped / wrong node ---------------------------------------------------

def test_unmapped_input_is_ignored():
    p = profile(btn(0, 0, tap("x")))
    _, _, r = feed(p, B4, inp(0, 3, 1))
    assert r.status == UNMAPPED and r.actions == []
    _, _, r = feed(p, added(1, "knob", [0.0]), knob(1, 0.5))
    assert r.status == UNMAPPED


def test_wrong_node_type_is_ignored_with_warning():
    p = profile(btn(0, 0, tap("x")))
    _, _, r = feed(p, added(0, "knob", [0.0]))
    assert r.notes and "maps slot 0 for buttons4, not knob" in r.notes[0]
    _, _, r = feed(p, added(0, "knob", [0.0]), knob(0, 0.9))
    assert r.status == WRONG_NODE and r.actions == []


def test_matching_node_type_wins_for_a_slot():
    p = profile(btn(0, 0, tap("x")),
                {"slot": 0, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("y")})
    acts, _, r = feed(p, added(0, "knob", [0.0]), knob(0, 0.05))
    assert acts == [Tap(("y",))] and r.status == MAPPED


def test_unknown_event_types_are_ignored():
    _, _, r = feed(profile(), {"t": "pong"})
    assert r.status == IGNORED
