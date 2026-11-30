"""Jitter: a resting knob/stick with noisy readings must not flicker.

Noise is seeded, so every run sends the same readings. Each check also runs
once with noise LARGER than its hysteresis band, to prove the test would
catch flicker (and that the band, not luck, is what prevents it).

Rule of thumb these tests pin down: a mode stays still as long as the noise's
peak-to-peak (2 × amp) is smaller than its band:
    steps     step + reverse_hysteresis
    zones     2 × hysteresis
    joystick  deadzone - deactivate_at
"""

import pytest

from helpers import Rig, hold, tap
from sim.simulator import SimError

SEEDS = range(5)
REST = "rest {slot} 3"          # 3 s at 200 Hz = 600 noisy samples


def downs(rig):
    return [k for kind, k in rig.events if kind == "down"]


def steps_rig(reverse_hysteresis=None):
    m = {"slot": 1, "node": "knob", "control": 0, "mode": "steps",
         "clockwise": tap("volumeup"), "counterclockwise": tap("volumedown")}
    if reverse_hysteresis is not None:
        m["reverse_hysteresis"] = reverse_hysteresis
    return Rig(m)


def rest_knob(rig, position, noise, seed):
    rig.do("add 1 knob 0.5", f"knob 1 {position}")
    before = len(downs(rig))
    rig.do(f"noise {noise} {seed}", REST.format(slot=1))
    return downs(rig)[before:]


# ---- knob steps ---------------------------------------------------------------

@pytest.mark.parametrize("position", [0.55, 0.551, 0.575, 0.599])
@pytest.mark.parametrize("seed", SEEDS)
def test_knob_resting_near_a_step_boundary_does_not_step_back_and_forth(position, seed):
    rig = steps_rig(reverse_hysteresis=0.0)       # even with no reversal cost, ±0.02 holds
    try:
        fired = rest_knob(rig, position, 0.02, seed)
        assert len(set(fired)) <= 1 and len(fired) <= 1, fired   # at most one settling step
    finally:
        rig.close()


def test_noise_wider_than_a_step_does_flicker_without_reverse_hysteresis():
    rig = steps_rig(reverse_hysteresis=0.0)
    try:
        fired = rest_knob(rig, 0.575, 0.03, seed=1)
        assert {"volumeup", "volumedown"} <= set(fired)          # the bug the setting fixes
    finally:
        rig.close()


@pytest.mark.parametrize("position", [0.55, 0.575, 0.599])
@pytest.mark.parametrize("seed", SEEDS)
def test_reverse_hysteresis_stops_flicker_from_wider_noise(position, seed):
    rig = steps_rig(reverse_hysteresis=0.03)
    try:
        fired = rest_knob(rig, position, 0.03, seed)
        assert len(set(fired)) <= 1, fired
    finally:
        rig.close()


def test_reverse_hysteresis_only_costs_extra_once_per_reversal():
    rig = steps_rig(reverse_hysteresis=0.02)
    try:
        rig.do("add 1 knob 0.5", "knob 1 0.6")             # up 2 steps, baseline 0.6
        rig.do("knob 1 0.55")                               # reversing: 0.05 < 0.07, nothing
        assert downs(rig) == ["volumeup"] * 2
        rig.do("knob 1 0.53")                               # 0.07 = step + extra: one down
        assert downs(rig)[-1] == "volumedown"
        rig.do("knob 1 0.48")                               # same direction: plain 0.05
        assert downs(rig)[2:] == ["volumedown"] * 2
    finally:
        rig.close()


# ---- knob zones ---------------------------------------------------------------

def zones_rig(hysteresis=None):
    m = {"slot": 0, "node": "knob", "control": 0, "mode": "zones",
         "zones": [tap("1"), tap("2"), tap("3")]}
    if hysteresis is not None:
        m["hysteresis"] = hysteresis
    return Rig(m)


def rest_zone(rig, position, noise, seed):
    rig.do("add 0 knob 0.1", f"knob 0 {position}")
    before = len(downs(rig))
    rig.do(f"noise {noise} {seed}", REST.format(slot=0))
    return downs(rig)[before:]


@pytest.mark.parametrize("position", [0.333, 0.334, 0.35])
@pytest.mark.parametrize("seed", SEEDS)
def test_knob_resting_on_a_zone_boundary_does_not_flicker(position, seed):
    rig = zones_rig(hysteresis=0.02)                        # even the old 0.02 holds ±0.015
    try:
        assert len(rest_zone(rig, position, 0.015, seed)) <= 1
    finally:
        rig.close()


def test_zone_noise_wider_than_hysteresis_flickers_and_wider_hysteresis_fixes_it():
    rig = zones_rig(hysteresis=0.02)
    try:
        assert len(rest_zone(rig, 0.334, 0.03, seed=2)) > 1
    finally:
        rig.close()
    rig = zones_rig(hysteresis=0.04)
    try:
        assert len(rest_zone(rig, 0.334, 0.03, seed=2)) <= 1
    finally:
        rig.close()


# ---- joystick -----------------------------------------------------------------

def joy_rig(deactivate_at=None):
    m = {"slot": 2, "node": "joystick", "control": 0, "right": hold("d")}
    if deactivate_at is not None:
        m["deactivate_at"] = deactivate_at
    return Rig(m)


def rest_stick(rig, x, noise, seed):
    rig.do("add 2 joystick", f"joy 2 {x} 0", f"noise {noise} {seed}", REST.format(slot=2))
    return rig.events


@pytest.mark.parametrize("x", [0.25, 0.275, 0.29, 0.3, 0.31])
@pytest.mark.parametrize("seed", SEEDS)
def test_stick_resting_near_the_deadzone_does_not_flicker(x, seed):
    rig = joy_rig(deactivate_at=0.25)                       # even the old 0.25 holds ±0.02
    try:
        events = rest_stick(rig, x, 0.02, seed)
        assert events in ([], [("down", "d")]), events      # pressed at most once, never released
    finally:
        rig.close()


def test_stick_noise_wider_than_the_band_flickers_and_lower_deactivate_fixes_it():
    rig = joy_rig(deactivate_at=0.25)
    try:
        assert len(rest_stick(rig, 0.275, 0.03, seed=3)) > 2
    finally:
        rig.close()
    rig = joy_rig(deactivate_at=0.2)
    try:
        assert len(rest_stick(rig, 0.275, 0.03, seed=3)) <= 1
    finally:
        rig.close()


# ---- the noise itself -----------------------------------------------------------

def test_noise_is_deterministic_with_a_seed_and_respects_the_threshold():
    lines = []
    for _ in range(2):
        rig = steps_rig()
        try:
            rig.do("add 1 knob 0.5", "noise 0.02 7", "rest 1 1")
            lines.append([l for l in rig.session.log.lines("grid → pc") if '"input"' in l])
        finally:
            rig.close()
    assert lines[0] == lines[1] and lines[0]
    assert len(lines[0]) < 200                    # threshold filters most of 200 samples


def test_noise_off_and_bad_values():
    rig = steps_rig()
    try:
        rig.do("add 1 knob 0.5", "noise 0.02 1", "noise off")
        before = len(rig.session.log.lines("grid → pc"))
        rig.do("rest 1 1")
        assert len(rig.session.log.lines("grid → pc")) == before   # still knob, no noise: nothing
        with pytest.raises(SimError):
            rig.do("noise 0.5")
        with pytest.raises(SimError, match="no knob, axis or distance"):
            rig.do("add 0 buttons4", "rest 0 1")
    finally:
        rig.close()


# ---- the tuned defaults (engine/defaults.py) hold ±0.03 ---------------------------

TUNED_NOISE = 0.03
MANY_SEEDS = range(10)


@pytest.mark.parametrize("position", [0.55, 0.56, 0.575, 0.59, 0.599])
@pytest.mark.parametrize("seed", MANY_SEEDS)
def test_default_steps_hold_tuned_noise(position, seed):
    rig = steps_rig()                                       # profile sets nothing: defaults
    try:
        fired = rest_knob(rig, position, TUNED_NOISE, seed)
        assert len(set(fired)) <= 1, fired
    finally:
        rig.close()


@pytest.mark.parametrize("position", [0.3, 0.333, 0.334, 0.36, 0.666, 0.667])
@pytest.mark.parametrize("seed", MANY_SEEDS)
def test_default_zones_hold_tuned_noise(position, seed):
    rig = zones_rig()
    try:
        assert len(rest_zone(rig, position, TUNED_NOISE, seed)) <= 1
    finally:
        rig.close()


@pytest.mark.parametrize("x", [0.2, 0.22, 0.25, 0.275, 0.29, 0.3, 0.31])
@pytest.mark.parametrize("seed", MANY_SEEDS)
def test_default_stick_holds_tuned_noise(x, seed):
    rig = joy_rig()
    try:
        assert rest_stick(rig, x, TUNED_NOISE, seed) in ([], [("down", "d")])
    finally:
        rig.close()


def test_default_steps_still_reverse_promptly():
    # The cost of reverse_hysteresis: the first step back needs step + 0.015.
    rig = steps_rig()
    try:
        rig.do("add 1 knob 0.5", "knob 1 0.6", "knob 1 0.55")
        assert downs(rig) == ["volumeup"] * 2               # 0.05 back: not yet
        rig.do("knob 1 0.535")
        assert downs(rig)[-1] == "volumedown"               # 0.065 back: steps
    finally:
        rig.close()


def test_zone_default_hysteresis_is_capped_for_many_small_zones():
    from helpers import profile
    p = profile({"slot": 0, "node": "knob", "control": 0, "mode": "zones",
                 "zones": [tap("a")] * 20})                 # zone width 0.05
    assert p.lookup(0, "knob", 0).hysteresis == pytest.approx(0.0125)


# ---- ultrasonic (distance, cm) ----------------------------------------------------
# Defaults: zone hysteresis 1.0 cm (band 2 cm: holds < ±1 cm), steps 5 cm with
# 1.0 cm reverse hysteresis (band 6 cm: holds < ±3 cm).
# HARDWARE: real noise depends on the firmware's smoothing (median of 5).

def dist_zones_rig(hysteresis=None):
    m = {"slot": 3, "node": "ultrasonic", "control": 0, "mode": "zones",
         "boundaries": [10, 30], "zones": [tap("n"), tap("m"), tap("f")]}
    if hysteresis is not None:
        m["hysteresis"] = hysteresis
    return Rig(m)


def rest_hand(rig, cm, noise_cm, seed):
    rig.do("add 3 ultrasonic 50", f"dist 3 {cm}")
    before = len(downs(rig))
    rig.do(f"noise dist {noise_cm} {seed}", "rest 3 3")
    return downs(rig)[before:]


@pytest.mark.parametrize("cm", [9.5, 10.0, 10.5, 29.5, 30.0, 30.5])
@pytest.mark.parametrize("seed", MANY_SEEDS)
def test_hand_resting_on_a_zone_boundary_does_not_flicker(cm, seed):
    rig = dist_zones_rig()
    try:
        assert len(rest_hand(rig, cm, 0.9, seed)) <= 1
    finally:
        rig.close()


def test_distance_noise_wider_than_the_zone_band_flickers_and_wider_hysteresis_fixes_it():
    rig = dist_zones_rig()
    try:
        assert len(rest_hand(rig, 10.0, 2.0, seed=4)) > 1
    finally:
        rig.close()
    rig = dist_zones_rig(hysteresis=2.5)
    try:
        assert len(rest_hand(rig, 10.0, 2.0, seed=4)) <= 1
    finally:
        rig.close()


@pytest.mark.parametrize("cm", [45.0, 47.5, 49.9])
@pytest.mark.parametrize("seed", MANY_SEEDS)
def test_hand_resting_between_steps_does_not_step_back_and_forth(cm, seed):
    rig = Rig({"slot": 3, "node": "ultrasonic", "control": 0, "mode": "steps",
               "closer": tap("volumedown"), "farther": tap("volumeup")})
    try:
        fired = rest_hand(rig, cm, 2.5, seed)
        assert len(set(fired)) <= 1, fired
    finally:
        rig.close()
