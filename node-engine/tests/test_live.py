"""Live mode without a real keyboard: the controller is driven with plain calls
and a fake clock, and the tap filter with raw event fields. No event tap is
installed and no key is pressed."""

import dataclasses
import json
import re
from pathlib import Path

import pytest

from helpers import Rig, btn, hold, tap
from sim import config
from sim.live_control import LiveController
from sim.live_keys import LiveKeysError, load_live_keys
from sim.live_tap import FLAGS_CHANGED, KEY_DOWN, KEY_UP, KEYCODES, MODIFIER_FLAGS, \
    PhysicalModifiers, handle_event
from sim.live_view import render

NODE_ENGINE = Path(__file__).parent.parent
NONE = frozenset()
CTRL_ALT = frozenset({"ctrl", "alt"})


def knob_keys():
    """The default layout with a KNOB in slot 1 (left/right arrows), for the
    knob tests. The default layout itself no longer has a knob."""
    return dataclasses.replace(load_live_keys(), layout=((0, "buttons4", None), (1, "knob", [0.5])),
                               knobs={"left": (1, 0, -1), "right": (1, 0, 1)}, sticks={})


class Live:
    """A LiveController on a Rig with the default key layout and a fake clock."""

    def __init__(self, *mappings, keys=None):
        self.rig = Rig(*mappings)
        self.now = 0.0
        self.ctl = LiveController(self.rig.session, keys or load_live_keys(), clock=lambda: self.now)
        self.ctl.setup()
        self.mods = PhysicalModifiers()

    def key(self, name, down=True, mods=NONE, repeat=False):
        swallowed = self.ctl.on_key(name, down, repeat, mods)
        self.tick(0)
        return swallowed

    def tap(self, name):
        return self.key(name), self.key(name, False)

    def tick(self, seconds, step=1 / config.LIVE_TICK_HZ):
        end = self.now + seconds
        self.ctl.tick(self.now)
        while self.now + step <= end + 1e-9:
            self.now += step
            self.ctl.tick(self.now)
        self.rig.session.drain(5)

    def value(self, slot, control):
        return self.rig.session.engine.nodes[slot]["values"][control]

    def downs(self):
        return [k for kind, k in self.rig.events if kind == "down"]

    def close(self):
        self.rig.close()


@pytest.fixture
def live():
    made = []

    def make(*mappings, **kw):
        lv = Live(*mappings, **kw)
        made.append(lv)
        return lv
    yield make
    for lv in made:
        lv.close()


# ---- buttons ---------------------------------------------------------------

def test_layout_is_attached_on_start(live):
    lv = live()
    assert {s: e["node"] for s, e in lv.rig.session.engine.nodes.items()} == \
        {0: "buttons4", 1: "joystick", 2: "switch", 3: "ultrasonic"}


def test_button_key_down_and_up_drive_press_and_release(live):
    lv = live(btn(0, 1, hold("shift")))
    assert lv.key("2") is True                       # swallowed
    assert lv.rig.held() == ["shift"]
    lv.tick(1.0)                                     # holding: still one press, no repeat
    assert lv.downs() == ["shift"]
    assert lv.key("2", down=False) is True
    assert lv.rig.held() == []


def test_autorepeat_is_swallowed_but_ignored(live):
    lv = live(btn(0, 0, tap("x")))
    lv.key("1")
    for _ in range(5):
        assert lv.key("1", repeat=True) is True
    lv.key("1", down=False)
    assert lv.downs() == ["x"]


def test_space_is_the_joystick_click(live):
    lv = live(btn(1, 2, tap("space"), node="joystick"))
    lv.tap("space")
    assert lv.downs() == ["space"]


# ---- knob ------------------------------------------------------------------

def test_knob_tap_moves_one_increment(live):
    lv = live(keys=knob_keys())
    lv.tap("right")
    assert lv.value(1, 0) == pytest.approx(0.5 + config.LIVE_KNOB_TAP)
    lv.tap("left")
    lv.tap("left")
    assert lv.value(1, 0) == pytest.approx(0.5 - config.LIVE_KNOB_TAP)


def test_holding_a_knob_key_turns_continuously_and_fires_steps(live):
    lv = live({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")},
              keys=knob_keys())
    lv.key("right")
    lv.tick(config.LIVE_KNOB_HOLD_DELAY - 0.05)
    assert lv.value(1, 0) == pytest.approx(0.51)     # only the first tap so far
    lv.tick(0.5)                                     # then 0.5/s
    lv.key("right", down=False)
    assert lv.value(1, 0) > 0.7
    assert lv.downs().count("volumeup") >= 4
    v = lv.value(1, 0)
    lv.tick(0.5)
    assert lv.value(1, 0) == v                       # stops when released


# ---- stick -----------------------------------------------------------------

def test_stick_ramps_gradually_through_the_deadzone(live):
    lv = live({"slot": 1, "node": "joystick", "control": 1, "up": hold("w")})
    lv.key("i")                                      # i = up = Y toward -1
    lv.tick(0.1)                                     # 2.0/s × 0.1 s = 0.2: inside the deadzone
    assert -0.25 < lv.value(1, 1) < -0.15 and lv.rig.held() == []
    lv.tick(0.1)                                     # 0.4: past 0.3, w goes down
    assert lv.rig.held() == ["w"]
    lv.tick(0.5)
    assert lv.value(1, 1) == -1.0
    lv.key("i", down=False)
    lv.tick(0.3)                                     # springs back to center
    assert lv.value(1, 1) == 0.0 and lv.rig.held() == []


def test_stick_diagonal_and_opposite_keys_cancel(live):
    lv = live()
    lv.key("i")
    lv.key("j")
    lv.tick(1.0)
    assert (lv.value(1, 0), lv.value(1, 1)) == (-1.0, -1.0)   # up + left
    lv.key("l")                                                # left + right cancel
    lv.tick(1.0)
    assert lv.value(1, 0) == 0.0 and lv.value(1, 1) == -1.0


# ---- panic / exit / modifiers / pause -------------------------------------------

def test_panic_key(live):
    lv = live(btn(0, 1, hold("cmd")))
    lv.key("2")
    assert lv.rig.held() == ["cmd"]
    assert lv.key("p") is True
    assert lv.rig.held() == []


def test_exit_keys(live):
    for k in ("q", "esc"):
        lv = live()
        assert lv.key(k) is True and lv.ctl.exit_requested


def test_keys_with_a_physical_modifier_pass_through(live):
    lv = live(btn(0, 0, tap("x")))
    assert lv.key("q", mods=frozenset({"cmd"})) is False       # cmd+q reaches the app
    assert not lv.ctl.exit_requested
    assert lv.key("1", mods=frozenset({"shift"})) is False
    assert lv.downs() == []


def test_non_drive_keys_pass_through(live):
    lv = live()
    assert lv.key("a") is False and lv.key("a", down=False) is False


def test_pause_releases_inputs_passes_keys_through_and_resume(live):
    lv = live(btn(0, 1, hold("shift")), {"slot": 1, "node": "joystick", "control": 0, "right": hold("d")})
    lv.key("2")
    lv.key("l")
    lv.tick(0.5)
    assert sorted(lv.rig.held()) == ["d", "shift"]
    assert lv.key("l", mods=CTRL_ALT) is True                 # the hotkey itself is swallowed
    assert lv.ctl.paused
    assert lv.rig.held() == [] and lv.value(1, 0) == 0.0      # buttons up, stick centered
    assert "PAUSED" in render(lv.ctl)
    assert lv.key("2", down=False) is True                    # its down was swallowed: so is its up
    assert lv.key("2") is False and lv.key("l") is False      # paused: keys go to the app
    lv.tick(0.5)
    assert lv.rig.held() == []
    lv.key("l", down=False)
    assert lv.key("l", mods=CTRL_ALT) is True and not lv.ctl.paused
    lv.key("l", down=False, mods=CTRL_ALT)
    lv.key("2", down=False)
    assert lv.key("2") is True and lv.rig.held() == ["shift"]


def test_shutdown_releases_everything(live):
    lv = live(btn(0, 1, hold("cmd")))
    lv.key("2")
    lv.key("i")
    lv.tick(0.5)
    lv.ctl.shutdown()
    assert lv.rig.out.physically_down() == []


def test_live_noise_wobbles_resting_controls(live):
    lv = live()
    lv.rig.session.sim.set_noise(0.03, seed=5)
    lv.tick(0.5)
    assert lv.value(1, 0) != 0.5


# ---- the tap filter (feedback-loop prevention) -----------------------------------

class Recorder:
    def __init__(self):
        self.calls = []

    def on_key(self, name, down, repeat, mods):
        self.calls.append((name, down, repeat, mods))
        return True


def test_injected_events_are_never_read_or_swallowed():
    rec, mods = Recorder(), PhysicalModifiers()
    # The engine typing "i" (a drive key) arrives with our PID: passed through, not read.
    assert handle_event(rec, mods, KEY_DOWN, KEYCODES["i"], pid=4242, autorepeat=0, flags=0) is False
    assert rec.calls == []
    assert handle_event(rec, mods, KEY_DOWN, KEYCODES["i"], pid=0, autorepeat=0, flags=0) is True
    assert rec.calls == [("i", True, False, frozenset())]


def test_engine_held_modifier_does_not_count_as_physical():
    rec, mods = Recorder(), PhysicalModifiers()
    cmd_flag = MODIFIER_FLAGS["cmd"]
    # Engine presses cmd (synthetic flags-changed): ignored.
    handle_event(rec, mods, FLAGS_CHANGED, 0x37, pid=4242, autorepeat=0, flags=cmd_flag)
    # You press "2": its flags show cmd (the engine's), but no PHYSICAL modifier is down.
    handle_event(rec, mods, KEY_DOWN, KEYCODES["2"], pid=0, autorepeat=0, flags=cmd_flag)
    assert rec.calls[-1] == ("2", True, False, frozenset())
    # You physically press and release ctrl.
    ctrl = MODIFIER_FLAGS["ctrl"]
    handle_event(rec, mods, FLAGS_CHANGED, 0x3B, pid=0, autorepeat=0, flags=ctrl | cmd_flag)
    assert mods.held() == {"ctrl"}
    handle_event(rec, mods, FLAGS_CHANGED, 0x3B, pid=0, autorepeat=0, flags=cmd_flag)
    assert mods.held() == frozenset()


def test_unknown_keycodes_and_other_events_pass_through():
    rec, mods = Recorder(), PhysicalModifiers()
    assert handle_event(rec, mods, KEY_DOWN, 0x7F, pid=0, autorepeat=0, flags=0) is False
    assert handle_event(rec, mods, 14, KEYCODES["i"], pid=0, autorepeat=0, flags=0) is False
    assert rec.calls == []


def test_every_engine_output_key_that_is_also_a_drive_key_is_filtered(live):
    # Joystick output WASD vs IJKL input don't overlap by default, but even a
    # profile that OUTPUTS a drive key ("i") can't loop: injected events carry a PID.
    rec, mods = Recorder(), PhysicalModifiers()
    for name in load_live_keys().drive_keys():
        assert handle_event(rec, mods, KEY_DOWN, KEYCODES[name], pid=99, autorepeat=0, flags=0) is False
    assert rec.calls == []


# ---- key layout config -------------------------------------------------------

def bad_layout(tmp_path, **changes):
    data = json.loads((NODE_ENGINE / "sim" / "live_keys.json").read_text())
    data.update(changes)
    f = tmp_path / "k.json"
    f.write_text(json.dumps(data))
    with pytest.raises(LiveKeysError) as e:
        load_live_keys(f)
    return str(e.value)


def test_default_layout_matches_the_brief():
    k = load_live_keys()
    assert {n: k.buttons[n] for n in "1234"} == {"1": (0, 0), "2": (0, 1), "3": (0, 2), "4": (0, 3)}
    assert k.layout == ((0, "buttons4", None), (1, "joystick", None), (2, "switch", None),
                        (3, "ultrasonic", None))
    assert k.buttons["space"] == (1, 2)
    assert k.knobs == {}
    assert k.sticks == {"i": (1, 1, -1), "j": (1, 0, -1), "k": (1, 1, 1), "l": (1, 0, 1)}
    assert k.switches == {"t": (2, 0)}
    assert k.distances == {"down": (3, 0, -1), "up": (3, 0, 1)} and k.hands == {"n": (3, 0)}
    assert (k.panic, k.exit, k.pause.describe()) == ("p", ("q", "esc"), "ctrl+alt+l")
    assert not {"w", "a", "s", "d"} & k.drive_keys()          # no overlap with WASD output


def test_bad_layouts(tmp_path):
    assert "panic: key '1' is already used by buttons[0].key" in bad_layout(tmp_path, panic="1")
    assert "pause: must be modifier(s) + one key" in bad_layout(tmp_path, pause="l")
    assert "volumeup" in bad_layout(tmp_path, panic="volumeup")
    assert "exit: must be a non-empty list" in bad_layout(tmp_path, exit=[])


# ---- the real product never captures the keyboard ---------------------------------

def test_only_live_mode_uses_the_key_listener():
    allowed = {"sim/live.py", "sim/live_tap.py", "sim/live_keys.py", "sim/live_control.py",
               "sim/live_view.py"}
    pattern = re.compile(r"live_tap|keyboard\.Listener|CGEventTap|darwin_intercept")
    offenders = []
    for path in NODE_ENGINE.rglob("*.py"):
        rel = path.relative_to(NODE_ENGINE).as_posix()
        if rel.startswith((".venv/", "tests/")) or rel in allowed:
            continue
        if pattern.search(path.read_text()):
            offenders.append(rel)
    assert offenders == []


# ---- switch and ultrasonic keys ------------------------------------------------------

def test_switch_key_toggles_the_switch(live):
    lv = live({"slot": 2, "node": "switch", "control": 0, "on": tap("x"), "off": tap("y")})
    assert lv.tap("t") == (True, True)
    assert lv.value(2, 0) == 1 and lv.downs() == ["x"]
    lv.tick(0.5)
    assert lv.value(2, 0) == 1                        # a switch stays on
    lv.tap("t")
    assert lv.value(2, 0) == 0 and lv.downs() == ["x", "y"]


def test_hand_starts_away_and_a_closer_key_brings_it_in(live):
    lv = live()
    assert lv.value(3, 0) == 400.0
    lv.tap("down")
    assert lv.value(3, 0) == config.LIVE_DIST_HAND_START
    lv.tap("down")
    assert lv.value(3, 0) == config.LIVE_DIST_HAND_START - config.LIVE_DIST_TAP
    lv.tap("up")
    lv.tap("up")
    assert lv.value(3, 0) == config.LIVE_DIST_HAND_START + config.LIVE_DIST_TAP


def test_holding_a_distance_key_moves_the_hand_continuously(live):
    lv = live()
    lv.tap("n")                                        # hand in at 50 cm
    lv.key("down")
    lv.tick(config.LIVE_DIST_HOLD_DELAY + 0.5)         # then 30 cm/s for ~0.5 s
    lv.key("down", down=False)
    assert 30 < lv.value(3, 0) < 40
    v = lv.value(3, 0)
    lv.tick(0.5)
    assert lv.value(3, 0) == v                         # stops when released
    lv.key("down")
    lv.tick(3.0)
    assert lv.value(3, 0) == 2.0                       # clamped at the near end


def test_hand_key_takes_the_hand_away_and_back(live):
    lv = live()
    lv.tap("n")
    lv.tap("down")
    here = lv.value(3, 0)
    lv.tap("n")
    assert lv.value(3, 0) == 400.0                     # no hand
    lv.tap("n")
    assert lv.value(3, 0) == here                      # back where it was


def test_pause_releases_switch_and_hand_holds_without_moving_them(live):
    lv = live({"slot": 2, "node": "switch", "control": 0, "on": hold("shift")},
              {"slot": 3, "node": "ultrasonic", "control": 0, "mode": "zones", "boundaries": [10],
               "zones": [hold("space"), None]})
    lv.tap("t")
    lv.tap("n")
    lv.key("down")
    lv.tick(2.0)                                       # hand in under 10 cm
    lv.key("down", down=False)
    assert sorted(lv.rig.held()) == ["shift", "space"]
    lv.key("l", mods=CTRL_ALT)                         # pause
    assert lv.rig.held() == []                         # nothing stays down while paused
    assert lv.value(2, 0) == 1 and lv.value(3, 0) < 10 # the switch and hand weren't moved
    lv.key("l", down=False, mods=CTRL_ALT)
    lv.key("l", mods=CTRL_ALT)                         # resume
    assert lv.rig.held() == []                         # still released (like after a panic)...
    lv.tap("t")
    lv.tap("t")
    assert lv.rig.held() == ["shift"]                  # ...until the switch goes off and on


def test_readout_legend_lists_every_drive_key(live):
    lv = live()
    text = render(lv.ctl, width=200)
    for words in ("1 2 3 4 = buttons4", "space = joystick click", "ijkl = stick", "t = toggle switch",
                  "down/up = hand closer/farther", "n = hand away/back",
                  "ctrl+alt+l = pause/resume", "p = panic", "q/esc = exit"):
        assert words in text, words
    assert "switch" in text and "no hand" in text
