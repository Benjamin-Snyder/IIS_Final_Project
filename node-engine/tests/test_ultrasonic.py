"""The `ultrasonic` node (kind "distance", cm): protocol range and Rule 1
threshold / end values in the sim, zones and steps profiles, the "no hand"
rule, hold zones, and resync / removal end to end."""

import json

import pytest

from engine.actions import Press, Release, Tap
from engine.mapper import map_event
from engine.profile import ProfileError, StepsMapping, ZonesMapping, parse_profile
from engine.state import EngineState
from helpers import Rig, hold, tap
from protocol.validator import INVALID, VALID, validate
from sim import config
from sim.commands import run_command
from sim.session import Session
from sim.simulator import SimError

# JSON actions for the profiles, and the Tap objects the mapper returns for them.
NEAR_J, MID_J, FAR_J = tap("n"), tap("m"), tap("f")
NEAR, MID, FAR = Tap(("n",)), Tap(("m",)), Tap(("f",))


def zones(boundaries=(10, 30), zone_actions=(NEAR_J, MID_J, FAR_J), slot=3, **extra):
    return {"slot": slot, "node": "ultrasonic", "control": 0, "mode": "zones",
            "boundaries": list(boundaries), "zones": list(zone_actions), **extra}


def steps(slot=3, **extra):
    m = {"slot": slot, "node": "ultrasonic", "control": 0, "mode": "steps",
         "closer": tap("volumedown"), "farther": tap("volumeup")}
    m.update(extra)
    return m


def profile(*mappings):
    return parse_profile({"version": 1, "mappings": list(mappings)}, "test.json")


def dist(cm, slot=3):
    return {"t": "input", "slot": slot, "control": 0, "kind": "distance", "value": cm}


def added(cm=400.0, slot=3):
    return {"t": "added", "slot": slot, "node": "ultrasonic", "controls": 1, "values": [cm]}


def state(cm, slot=3):
    return {"t": "state", "nodes": [{"slot": slot, "node": "ultrasonic", "controls": 1, "values": [cm]}]}


def feed(p, *events, st=None):
    st, actions = st or EngineState(), []
    for e in events:
        r = map_event(e, p, st)
        st, actions = r.state, actions + r.actions
    return actions, st


UP, DOWN = Tap(("volumeup",)), Tap(("volumedown",))


# ---- protocol -----------------------------------------------------------------

@pytest.mark.parametrize("value, status", [
    (2.0, VALID), (23.5, VALID), (400.0, VALID), (400, VALID),
    (1.9, INVALID), (400.5, INVALID), (0, INVALID), ('"12"', INVALID),
])
def test_distance_range(value, status):
    line = f'{{"t":"input","slot":3,"control":0,"kind":"distance","value":{value}}}'
    assert validate(line).status == status


# ---- sim: Rule 1 for distance ---------------------------------------------------------

@pytest.fixture
def s():
    session = Session(realtime=False, echo=False)
    run_command(session, "add 3 ultrasonic")
    return session


def sent(s):
    return [json.loads(l) for l in s.log.lines("grid → pc") if '"input"' in l]


def test_starts_with_no_hand(s):
    assert s.engine.nodes[3]["values"] == [400.0]


def test_threshold_is_half_a_centimetre(s):
    run_command(s, "dist 3 20")
    n = len(sent(s))
    assert run_command(s, "dist 3 20.4") is not None          # "(not sent ...)"
    run_command(s, "dist 3 20.49")
    assert len(sent(s)) == n                                  # still < 0.5 from 20.0
    run_command(s, "dist 3 20.5")
    assert len(sent(s)) == n + 1 and sent(s)[-1]["value"] == 20.5


def test_end_values_are_always_sent(s):
    run_command(s, "dist 3 2.3")
    run_command(s, "dist 3 2.0")                              # 0.3 move, but the near end
    assert sent(s)[-1]["value"] == 2.0
    run_command(s, "dist 3 399.8")
    run_command(s, "dist 3 400")                              # 0.2 move, but "no hand"
    assert sent(s)[-1]["value"] == 400.0
    assert s.in_sync()


def test_values_rounded_to_three_decimals(s):
    run_command(s, "dist 3 12.34567")
    assert sent(s)[-1]["value"] == 12.346


def test_sweep_respects_the_threshold(s):
    run_command(s, "dist 3 60")
    before = len(sent(s))
    run_command(s, "dist sweep 3 60 5 1")                     # 55 cm at 200 Hz
    count = len(sent(s)) - before
    assert 55 / 0.5 * 0.9 <= count <= 55 / 0.5 + 2
    assert sent(s)[-1]["value"] == 5.0


@pytest.mark.parametrize("command, reason", [
    ("dist 3 1", "out of range"),
    ("dist 3 401", "out of range"),
    ("dist 0 20", "empty"),
    ("knob 3 0.5", "not a knob"),
    ("press 3 0", "is a distance, not a button"),
    ("noise dist 50", "0 to 20.0 cm"),
])
def test_refusals(s, command, reason):
    with pytest.raises(SimError, match=reason):
        run_command(s, command)


def test_distance_noise_never_fakes_a_hand(s):
    run_command(s, "noise dist 5 1")
    run_command(s, "rest 3 1")                                # resting at 400 = no hand
    assert all(m["value"] == 400.0 for m in sent(s))


def test_distance_noise_is_seeded(s):
    lines = []
    for _ in range(2):
        t = Session(realtime=False, echo=False)
        for c in ("add 3 ultrasonic 30", "noise dist 1.5 7", "rest 3 1"):
            run_command(t, c)
        lines.append([l for l in t.log.lines("grid → pc") if '"input"' in l])
    assert lines[0] == lines[1] and lines[0]


def test_status_and_log_show_cm_and_no_hand(s):
    run_command(s, "dist 3 23.5")
    assert "slot 3 ultrasonic = 23.5 cm" in s.log.lines("engine")
    run_command(s, "dist 3 400")
    assert "slot 3 ultrasonic = 400.0 cm (no hand)" in s.log.lines("engine")
    assert "distance=no hand" in run_command(s, "status")


# ---- profile --------------------------------------------------------------------

def test_zone_and_step_shapes_and_defaults():
    p = profile(zones(), steps(slot=2))
    z = p.lookup(3, "ultrasonic", 0)
    assert isinstance(z, ZonesMapping) and z.boundaries == (10.0, 30.0) and z.hysteresis == 1.0
    st = p.lookup(2, "ultrasonic", 0)
    assert isinstance(st, StepsMapping)
    assert (st.step, st.reverse_hysteresis, st.max_pending) == (5.0, 1.0, None)


def test_null_zone_and_hold_zone_are_allowed():
    z = profile(zones(zone_actions=(hold("space"), MID_J, None))).lookup(3, "ultrasonic", 0)
    assert z.zones[2] is None


def test_default_zone_hysteresis_is_capped_for_narrow_zones():
    z = profile(zones(boundaries=(3, 30))).lookup(3, "ultrasonic", 0)   # zone 0 is 1 cm wide
    assert z.hysteresis == pytest.approx(0.25)


@pytest.mark.parametrize("mapping, error", [
    ({**zones(), "boundaries": None}, "mappings[0].boundaries: must be a list of numbers"),
    (zones(boundaries=(30, 10)), "mappings[0].boundaries[1]: 10 must be larger than the boundary before it"),
    (zones(boundaries=(10, 10)), "mappings[0].boundaries[1]: 10 must be larger"),
    (zones(boundaries=(2, 30)), "mappings[0].boundaries[0]: 2 must be between 2 and 400 (exclusive)"),
    (zones(boundaries=(10, 400)), "boundaries[1]: 400 must be between 2 and 400"),
    (zones(boundaries=(10, "x")), "mappings[0].boundaries[1]: must be a number"),
    (zones(zone_actions=(NEAR_J, MID_J)), "mappings[0].zones: has 2 zones, but 2 boundaries make 3"),
    (zones(hysteresis=5), "mappings[0].hysteresis: 5 is out of range"),
    (zones(boundaries=None) if False else {k: v for k, v in zones().items() if k != "boundaries"},
     "mappings[0]: missing field 'boundaries'"),
    (steps(closer=hold("space")), "mappings[0].closer.type: hold isn't allowed in steps mode"),
    (steps(clockwise=tap("x")), "mappings[0].clockwise: unknown field"),
    ({**steps(), "closer": None, "farther": None}, "steps mode needs 'farther' and/or 'closer'"),
    (steps(step=0), "mappings[0].step: 0 is out of range"),
    ({"slot": 3, "node": "ultrasonic", "control": 0}, 'mappings[0]: ultrasonic mappings need "mode"'),
])
def test_bad_ultrasonic_mappings(mapping, error):
    with pytest.raises(ProfileError) as e:
        profile(mapping)
    assert error in str(e.value)


# ---- mapper: zones -----------------------------------------------------------------

def test_zones_at_custom_boundaries():
    acts, st = feed(profile(zones()), added(), dist(40), dist(25), dist(9), dist(5), dist(12))
    # 400 -> 40 stays in the far zone (>30); then mid, near, near, mid
    assert acts == [MID, NEAR, MID]
    assert st.zone[(3, 0)] == 1


def test_no_hand_is_the_farthest_zone():
    acts, _ = feed(profile(zones()), added(), dist(20), dist(400))
    assert acts == [MID, FAR]


def test_a_value_on_a_boundary_belongs_to_the_zone_above():
    acts, st = feed(profile(zones()), added(), dist(10))
    assert acts == [MID] and st.zone[(3, 0)] == 1


def test_null_zone_fires_nothing():
    acts, _ = feed(profile(zones(zone_actions=(NEAR_J, MID_J, None))), added(20), dist(50), dist(20))
    assert acts == [MID]


def test_hold_zone_holds_while_the_hand_is_inside():
    p = profile(zones(zone_actions=(hold("space"), MID_J, None)))
    holder = "slot3/ultrasonic/c0/zone0"
    acts, st = feed(p, added(), dist(20), dist(8), dist(5), dist(3))
    assert acts == [MID, Press(("space",), holder)]               # one press, kept while inside
    acts, st = feed(p, dist(15), st=st)
    assert acts == [Release(("space",), holder), MID]             # leaving releases first
    acts, st = feed(p, dist(5), dist(400), st=st)
    assert acts == [Press(("space",), holder), Release(("space",), holder)]   # hand pulled away


def test_zone_hysteresis_in_cm():
    acts, st = feed(profile(zones()), added(20), dist(9.5), dist(10.5), dist(9.1), dist(8.9))
    assert acts == [NEAR]                                          # must go 1 cm past 10 to enter
    acts, _ = feed(profile(zones()), dist(10.9), dist(11.1), st=st)
    assert acts == [MID]                                           # and 1 cm past it to leave


def test_resync_keeps_a_hold_zone_only_if_the_hand_is_still_inside():
    p = profile(zones(zone_actions=(hold("space"), MID_J, None)))
    _, st = feed(p, added(), dist(20), dist(5))
    acts, st2 = feed(p, state(10.5), st=st)                       # within hysteresis: still zone 0
    assert acts == [] and st2.zone[(3, 0)] == 0 and st2.holds
    acts, st3 = feed(p, state(15), st=st)
    assert acts == [Release(("space",), "slot3/ultrasonic/c0/zone0")] and st3.zone[(3, 0)] == 1


def test_a_hand_already_in_a_hold_zone_at_resync_is_not_pressed():
    p = profile(zones(zone_actions=(hold("space"), MID_J, None)))
    acts, st = feed(p, state(5))
    assert acts == [] and st.zone[(3, 0)] == 0
    acts, st = feed(p, dist(4), dist(6), st=st)
    assert acts == []                                              # same zone: still nothing
    acts, _ = feed(p, dist(20), dist(5), st=st)
    assert acts == [MID, Press(("space",), "slot3/ultrasonic/c0/zone0")]


# ---- mapper: steps and "no hand" --------------------------------------------------------

def test_steps_closer_and_farther():
    acts, _ = feed(profile(steps()), added(30), dist(40.0), dist(29))
    # +10 cm = 2 farther; then 11 cm back = (11 - 1 cm reverse hysteresis) / 5 = 2 closer
    assert acts == [UP, UP, DOWN, DOWN]


def test_steps_count_with_reverse_hysteresis():
    acts, _ = feed(profile(steps(reverse_hysteresis=0)), added(30), dist(40), dist(30))
    assert acts == [UP, UP, DOWN, DOWN]
    acts, _ = feed(profile(steps()), added(30), dist(40), dist(35))
    assert acts == [UP, UP]                 # 5 back is not enough: the first reversal needs 6
    acts, _ = feed(profile(steps()), added(30), dist(40), dist(34))
    assert acts == [UP, UP, DOWN]


def test_no_hand_fires_no_steps_and_the_next_reading_is_the_new_baseline():
    p = profile(steps())
    acts, st = feed(p, added(), dist(10), dist(400))
    assert acts == []                       # 400 is "no hand", not 78 steps farther
    assert (3, 0) not in st.step_baseline
    acts, st = feed(p, dist(60), st=st)
    assert acts == []                       # the hand came back at 60: a new baseline
    acts, _ = feed(p, dist(50), st=st)
    assert acts == [DOWN, DOWN]


def test_no_hand_resets_reverse_hysteresis_memory():
    p = profile(steps())
    acts, _ = feed(p, added(20), dist(30), dist(400), dist(30), dist(25))
    assert acts == [UP, UP, DOWN]           # after re-entry, the first step down is a plain 5 cm


def test_baseline_on_add_and_resync_ignores_no_hand():
    p = profile(steps())
    _, st = feed(p, added(400.0))
    assert (3, 0) not in st.step_baseline
    _, st = feed(p, added(25.0))
    assert st.step_baseline[(3, 0)] == 25.0
    _, st = feed(p, state(400.0), st=st)
    assert (3, 0) not in st.step_baseline


# ---- end to end through the sim ---------------------------------------------------------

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


def downs(r):
    return [k for kind, k in r.events if kind == "down"]


def test_pulling_the_hand_away_fires_no_farther_steps(rigs):
    r = rigs(steps()).do("add 3 ultrasonic", "dist 3 10", "dist 3 400")
    assert downs(r) == []
    # 20 -> 42: the last few tenths may stay unsent (under the 0.5 cm threshold,
    # and 42 isn't an end value), but at least 21.5 cm arrive: 4 steps of 5 cm.
    r.do("dist 3 20", "dist sweep 3 20 42 0.5")
    assert downs(r) == ["volumeup"] * 4


def test_removing_the_node_releases_a_hold_zone(rigs):
    r = rigs(zones(zone_actions=(hold("space"), None, None))).do("add 3 ultrasonic", "dist 3 5")
    assert r.held() == ["space"]
    r.do("remove 3")
    assert r.held() == [] and r.out.physically_down() == []


def test_panic_in_a_hold_zone_stays_released_until_the_hand_comes_back(rigs):
    r = rigs(zones(zone_actions=(hold("space"), None, None))).do("add 3 ultrasonic", "dist 3 5", "panic")
    assert r.held() == []
    r.do("dist 3 6")
    assert r.held() == []
    r.do("dist 3 20", "dist 3 5")
    assert r.held() == ["space"]


def test_reconnect_with_the_hand_still_inside_keeps_holding(rigs):
    r = rigs(zones(zone_actions=(hold("space"), None, None))).do("add 3 ultrasonic", "dist 3 5", "hello")
    assert r.held() == ["space"] and downs(r) == ["space"]
