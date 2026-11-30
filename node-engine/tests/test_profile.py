"""Profile loading: the example loads, key names are validated, and every bad
profile is refused with the file and the exact field path."""

import json

import pytest

from engine.actions import Hold, Macro, Tap, TypeText
from engine.keys import KEY_NAMES, ComboError, parse_combo
from engine.profile import (AxisMapping, ButtonMapping, ProfileError, StepsMapping, SwitchMapping,
                            ZonesMapping, load_profile, parse_profile, resolve_profile_path, PROFILES_DIR)
from sim.run_scenario import main


def test_example_profile_loads_and_uses_everything():
    p = load_profile("default.json")
    # Every mapping shape / mode of the four real nodes...
    kinds = {type(m) for m in p.mappings.values()}
    assert kinds == {ButtonMapping, AxisMapping, SwitchMapping, ZonesMapping, StepsMapping}
    switches = [m for m in p.mappings.values() if isinstance(m, SwitchMapping)]
    assert any(isinstance(m.on, Hold) for m in switches)                  # hold while on
    assert any(m.on and m.off and not isinstance(m.on, Hold) for m in switches)   # on/off actions
    # ...and every action type.
    actions = set()
    for m in p.mappings.values():
        for name in ("action", "on", "off", "increase", "decrease", "negative", "positive"):
            if getattr(m, name, None) is not None:
                actions.add(type(getattr(m, name)))
        actions |= {type(a) for a in getattr(m, "zones", ()) if a is not None}
    assert {Tap, Hold, TypeText, Macro} <= actions
    assert {m.node for m in p.mappings.values()} == {"buttons4", "joystick", "switch", "ultrasonic"}
    assert None in p.lookup(3, "ultrasonic", 0).zones                    # a "no action" zone


def test_example_profile_explains_its_alternates():
    data = json.loads(open(f"{PROFILES_DIR}/default.json").read())
    assert "alternates" in data["_comment"]
    alternates = [m for m in data["mappings"] if "_comment" in m]
    assert {(m["slot"], m["node"]) for m in alternates} == {(3, "switch"), (2, "ultrasonic")}


def test_bare_name_resolves_in_profiles_dir_and_paths_are_kept():
    assert resolve_profile_path("default.json") == f"{PROFILES_DIR}/default.json"
    assert resolve_profile_path("./mine.json") == "./mine.json"
    assert resolve_profile_path("/tmp/x.json") == "/tmp/x.json"


@pytest.mark.parametrize("combo, keys", [
    ("cmd+shift+4", ("cmd", "shift", "4")),
    ("ctrl+c", ("ctrl", "c")),
    ("space", ("space",)),
    ("shift+=", ("shift", "=")),
    ("volumeup", ("volumeup",)),
    ("f20", ("f20",)),
])
def test_valid_combos(combo, keys):
    assert parse_combo(combo) == keys


@pytest.mark.parametrize("combo, msg", [
    ("comand", "unknown key 'comand'"),
    ("Cmd+c", "lowercase"),
    ("cmd++c", "empty part"),
    ("", "empty"),
    ("a+a", "twice"),
    (5, "must be a string"),
])
def test_bad_combos(combo, msg):
    with pytest.raises(ComboError, match=msg):
        parse_combo(combo)


def test_cmd_and_ctrl_are_separate_keys():
    assert {"cmd", "ctrl", "alt", "shift"} <= KEY_NAMES


def test_every_key_name_has_a_pynput_key():
    from engine.keyboard import _build_key_map
    assert set(_build_key_map()) == KEY_NAMES


# ---- bad profiles: each error names the exact path -------------------------

GOOD_BTN = {"slot": 0, "node": "buttons4", "control": 0, "action": {"type": "tap", "keys": "a"}}


def bad(*mappings, **top):
    data = {"version": 1, "mappings": list(mappings), **top}
    with pytest.raises(ProfileError) as e:
        parse_profile(data, "profiles/x.json")
    return str(e.value)


def test_unknown_key_names_exact_path():
    msg = bad(GOOD_BTN, {**GOOD_BTN, "control": 1}, {**GOOD_BTN, "control": 2,
                                                     "action": {"type": "tap", "keys": "comand"}})
    assert "profiles/x.json: mappings[2].action.keys: unknown key 'comand'" in msg


@pytest.mark.parametrize("mapping, expected", [
    ({**GOOD_BTN, "node": "toaster"}, "mappings[0].node: unknown node type 'toaster'"),
    ({**GOOD_BTN, "control": 4}, "mappings[0].control: buttons4 has controls 0-3, not 4"),
    ({**GOOD_BTN, "slot": -1}, "mappings[0].slot: must be a non-negative integer"),
    ({**GOOD_BTN, "action": {"type": "smash", "keys": "a"}}, "mappings[0].action.type: unknown action type 'smash'"),
    ({**GOOD_BTN, "action": {"type": "type", "text": ""}}, "mappings[0].action.text: must be a non-empty string"),
    ({**GOOD_BTN, "acton": {}}, "mappings[0].acton: unknown field"),
    ({**GOOD_BTN, "action": {"type": "macro", "steps": [{"down": "cmd"}]}},
     "mappings[0].action.steps: 'cmd' is pressed at mappings[0].action.steps[0] but never released"),
    ({**GOOD_BTN, "action": {"type": "macro", "steps": [{"up": "cmd"}]}},
     "mappings[0].action.steps[0].up: 'cmd' isn't down"),
    ({**GOOD_BTN, "action": {"type": "macro", "steps": [{"delay_ms": -5}]}},
     "mappings[0].action.steps[0].delay_ms: -5 is out of range"),
    ({**GOOD_BTN, "action": {"type": "macro", "steps": [{"tap": "a", "text": "b"}]}},
     "mappings[0].action.steps[0]: each step must be an object with exactly one of"),
    ({"slot": 1, "node": "knob", "control": 0, "clockwise": {"type": "tap", "keys": "a"}},
     "mappings[0]: knob mappings need \"mode\""),
    ({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": {"type": "hold", "keys": "a"}},
     "mappings[0].clockwise.type: hold isn't allowed on a knob"),
    ({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "step": 0},
     "mappings[0].step: 0 is out of range"),
    ({"slot": 1, "node": "knob", "control": 0, "mode": "zones", "zones": []},
     "mappings[0].zones: must be a non-empty list"),
    ({"slot": 1, "node": "knob", "control": 0, "mode": "zones", "hysteresis": 0.3,
      "zones": [{"type": "tap", "keys": "a"}, {"type": "tap", "keys": "b"}]},
     "mappings[0].hysteresis: 0.3 is out of range"),
    ({"slot": 2, "node": "joystick", "control": 0, "deadzone": 0.3, "deactivate_at": 0.3,
      "left": {"type": "hold", "keys": "a"}},
     "mappings[0].deactivate_at: must be lower than deadzone"),
    ({"slot": 2, "node": "joystick", "control": 0, "up": {"type": "hold", "keys": "w"}},
     "mappings[0].up: unknown field (allowed here: control, deactivate_at, deadzone, label, left, node, right, slot)"),
])
def test_bad_mapping_errors(mapping, expected):
    assert f"profiles/x.json: {expected}" in bad(mapping)


def test_duplicate_slot_node_control_is_refused_but_other_node_types_are_fine():
    msg = bad(GOOD_BTN, GOOD_BTN)
    assert "mappings[1]: duplicate mapping for slot 0 buttons4 control 0 (already in mappings[0])" in msg
    # Same slot+control for a DIFFERENT node type is allowed (uniqueness is slot, node, control).
    parse_profile({"version": 1, "mappings": [
        GOOD_BTN, {"slot": 0, "node": "knob", "control": 0, "mode": "zones",
                   "zones": [{"type": "tap", "keys": "a"}]}]})


def test_top_level_errors():
    assert "version: unsupported version 2" in bad(version=2)
    with pytest.raises(ProfileError, match="missing field 'version'"):
        parse_profile({"mappings": []})
    with pytest.raises(ProfileError, match=r"\(top level\): must be an object"):
        parse_profile([1, 2])


def test_all_errors_are_reported_at_once():
    msg = bad({**GOOD_BTN, "action": {"type": "tap", "keys": "comand"}},
              {**GOOD_BTN, "control": 9})
    assert "mappings[0].action.keys" in msg and "mappings[1].control" in msg


def test_unreadable_and_invalid_json_files(tmp_path):
    with pytest.raises(ProfileError, match="nope.json: can't read profile"):
        load_profile(str(tmp_path / "nope.json"))
    f = tmp_path / "broken.json"
    f.write_text("{not json")
    with pytest.raises(ProfileError, match="broken.json: not valid JSON"):
        load_profile(str(f))


def test_cli_refuses_to_start_on_bad_profile(tmp_path, capsys):
    f = tmp_path / "bad.json"
    f.write_text(json.dumps({"version": 1, "mappings": [
        {**GOOD_BTN, "action": {"type": "tap", "keys": "comand"}}]}))
    assert main(["sim/scenarios/demo.txt", "--fast", "--quiet", "--profile", str(f)]) == 2
    err = capsys.readouterr().err
    assert "refusing to start" in err and "mappings[0].action.keys: unknown key 'comand'" in err


def test_cli_dry_run_needs_profile(capsys):
    assert main(["sim/scenarios/demo.txt", "--fast", "--dry-run"]) == 2


def test_loaded_types():
    p = load_profile("default.json")
    x = p.lookup(1, "joystick", 0)
    assert isinstance(x, AxisMapping) and (x.negative_name, x.positive_name) == ("left", "right")
    assert p.lookup(1, "joystick", 1).negative_name == "up"   # Y -1.0 = up
    zones = p.lookup(3, "ultrasonic", 0)
    assert isinstance(zones, ZonesMapping) and zones.boundaries == (10.0, 30.0)
    assert zones.hysteresis == 1.0                            # the distance default, in cm
    steps = p.lookup(2, "ultrasonic", 0)
    assert isinstance(steps, StepsMapping) and (steps.step, steps.reverse_hysteresis) == (5.0, 1.0)
    assert (steps.increase_name, steps.decrease_name, steps.no_detection) == ("farther", "closer", 400.0)
    assert isinstance(p.lookup(3, "switch", 0).on, Hold)
