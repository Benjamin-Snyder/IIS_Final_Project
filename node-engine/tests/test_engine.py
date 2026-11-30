"""End to end through the simulator: sim command -> protocol line -> Engine ->
mapper -> ActionRunner -> FakeExecutor."""

import signal
import subprocess
import sys
from pathlib import Path

import pytest

from engine.executor import FakeExecutor
from engine.log import DRY_RUN, ENGINE
from engine.profile import load_profile
from helpers import Rig, btn, hold, tap
from sim.commands import run_command
from sim.run_scenario import run_scenario
from sim.session import Session

NODE_ENGINE = Path(__file__).parent.parent
SCENARIOS = sorted((NODE_ENGINE / "sim" / "scenarios").glob("*.txt"))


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


def test_button_press_fires_shortcut_once_and_held_does_not_repeat(rigs):
    r = rigs(btn(0, 0, tap("cmd+shift+4"))).do("add 0 buttons4", "press 0 0", "wait 0.3")
    assert r.events == [("down", "cmd"), ("down", "shift"), ("down", "4"),
                        ("up", "4"), ("up", "shift"), ("up", "cmd")]
    r.do("release 0 0")
    assert len(r.events) == 6


def test_hold_press_release(rigs):
    r = rigs(btn(0, 1, hold("shift"))).do("add 0 buttons4", "press 0 1")
    assert r.held() == ["shift"]
    r.do("release 0 1")
    assert r.held() == [] and r.events == [("down", "shift"), ("up", "shift")]


def test_hold_and_node_removed_releases(rigs):
    r = rigs(btn(0, 1, hold("cmd"))).do("add 0 buttons4", "press 0 1").do("remove 0")
    assert r.held() == [] and r.events == [("down", "cmd"), ("up", "cmd")]


def test_joystick_click_held_and_removed_releases(rigs):
    r = rigs(btn(2, 2, hold("space"), node="joystick")).do("add 2 joystick", "click 2 down").do("remove 2")
    assert r.held() == []


def test_two_buttons_holding_shift(rigs):
    r = rigs(btn(0, 0, hold("shift")), btn(0, 1, hold("shift")))
    r.do("add 0 buttons4", "press 0 0", "press 0 1", "release 0 0")
    assert r.held() == ["shift"]
    r.do("release 0 1")
    assert r.events == [("down", "shift"), ("up", "shift")]


def test_tap_shift_a_while_button_holds_shift(rigs):
    r = rigs(btn(0, 0, hold("shift")), btn(0, 1, tap("shift+a")))
    r.do("add 0 buttons4", "press 0 0", "press 0 1", "release 0 1")
    assert r.held() == ["shift"]
    assert r.out.physically_down() == ["shift"]


def test_knob_turn_sends_its_mapped_keys(rigs):
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "reverse_hysteresis": 0,
              "clockwise": tap("volumeup"), "counterclockwise": tap("volumedown")})
    r.do("add 1 knob 0.5", "knob 1 0.6", "knob 1 0.45")
    downs = [k for kind, k in r.events if kind == "down"]
    assert downs == ["volumeup"] * 2 + ["volumedown"] * 3


def test_knob_sweep_fires_one_step_per_005(rigs):
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 1 knob 0", "knob sweep 1 0 1 0.5")
    assert [k for kind, k in r.events if kind == "down"] == ["volumeup"] * 20


def test_macro_runs_with_fake_clock(rigs):
    r = rigs(btn(0, 3, {"type": "macro", "steps": [{"tap": "cmd+space"}, {"delay_ms": 250},
                                                   {"text": "Terminal"}, {"tap": "enter"}]}))
    r.do("add 0 buttons4", "press 0 3")
    assert r.sleeps == [0.25]
    assert r.events[-3:] == [("type", "Terminal"), ("down", "enter"), ("up", "enter")]


def test_resync_does_not_fire_and_releases_stale_holds(rigs):
    r = rigs(btn(0, 0, tap("x")), btn(0, 1, hold("shift")),
             {"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 0 buttons4", "add 1 knob 0.2", "press 0 1")
    assert r.held() == ["shift"]
    before = len(r.events)
    # Engine desync: it thinks b1 was released elsewhere. Sim still has it held,
    # plus b0 held and the knob moved, while "disconnected".
    r.do('raw {"t":"input","slot":0,"control":1,"kind":"button","value":0}')
    assert r.held() == []
    r.session.sim.slots[0].sent[0] = 1                # b0 pressed while disconnected
    r.session.sim.slots[1].sent[0] = 0.9              # knob moved while disconnected
    r.do("hello")
    assert len(r.events) == before + 1                # only the raw release; nothing fired
    assert r.session.engine.map_state.step_baseline[(1, 0)] == 0.9


def test_resync_releases_hold_that_state_says_is_up(rigs):
    r = rigs(btn(0, 1, hold("cmd"))).do("add 0 buttons4", "press 0 1")
    r.session.sim.slots[0].sent[1] = 0                # released while disconnected
    r.do("hello")
    assert r.held() == []


def test_unmapped_input_is_logged(rigs):
    r = rigs(btn(0, 0, tap("x"))).do("add 0 buttons4", "press 0 2")
    assert any(line.endswith("cross pressed (unmapped)") for line in r.engine_lines())
    assert r.events == []


def test_wrong_node_type_warns_and_ignores(rigs):
    r = rigs(btn(0, 0, tap("x"))).do("add 0 knob", "knob 0 0.9")
    lines = r.engine_lines()
    assert any("warning: profile maps slot 0 for buttons4, not knob" in l for l in lines)
    assert any("knob = 0.9 (warning:" in l for l in lines)
    assert r.events == []


def test_panic_command_releases_everything(rigs):
    r = rigs(btn(0, 0, hold("cmd")), btn(0, 1, hold("shift")))
    r.do("add 0 buttons4", "press 0 0", "press 0 1", "panic")
    assert r.held() == [] and r.out.physically_down() == []
    assert any("PANIC" in l for l in r.engine_lines())
    r.do("release 0 0", "release 0 1")                # later releases are harmless
    assert r.out.physically_down() == []


def test_panic_mid_macro_through_the_sim(rigs):
    macro = {"type": "macro", "steps": [{"down": "cmd"}, {"delay_ms": 400},
                                        {"tap": "tab"}, {"up": "cmd"}]}
    r = rigs(btn(0, 0, macro), on_sleep=lambda rig: rig.session.panic())
    r.do("add 0 buttons4", "press 0 0")
    assert r.out.physically_down() == [] and ("down", "tab") not in r.events


def test_panic_without_profile_is_harmless():
    s = Session(realtime=False, echo=False)
    assert "no profile" in run_command(s, "panic")


def test_release_all_on_session_close(rigs):
    r = rigs(btn(0, 0, hold("cmd")), btn(0, 1, hold("shift"))).do("add 0 buttons4", "press 0 0", "press 0 1")
    r.close()
    assert r.out.physically_down() == []


def test_failed_scenario_releases_keys(tmp_path):
    f = tmp_path / "s.txt"
    f.write_text("add 0 buttons4\npress 0 1\npress 9 9\n")
    out = FakeExecutor()
    with pytest.raises(Exception):
        run_scenario(f, realtime=False, echo=False, profile=load_profile("default.json"), executor=out)
    assert out.physically_down() == []


def test_dry_run_logs_actions_and_presses_nothing():
    s = Session(realtime=False, echo=False, profile=load_profile("default.json"), dry_run=True)
    try:
        # The example's alternate ultrasonic in slot 2 is in steps mode (5 cm):
        # 400 (no hand) -> 30 sets the baseline, 30 -> 45 is 3 steps farther.
        for c in ("add 0 buttons4", "press 0 0", "add 2 ultrasonic", "dist 2 30", "dist 2 45"):
            run_command(s, c)
        s.drain(5)
        assert s.log.lines(DRY_RUN) == ["tap cmd+shift+4", "tap volumeup ×3"]
        assert isinstance(s.runner.executor, FakeExecutor)
    finally:
        s.close()


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_every_scenario_with_example_profile_stays_in_sync_and_ends_released(path):
    out = FakeExecutor()
    s = run_scenario(path, realtime=False, echo=False, profile=load_profile("default.json"),
                     executor=out, runner_sleep=lambda seconds, cancel: None)   # fake clock
    try:
        assert s.in_sync()
        # Scenarios end with buttons released / nodes removed / stick centered,
        # except where something is still legitimately held at the end.
        held = set(s.held_keys())
        assert held <= {"shift", "a", "d", "w", "s", "space"}
        assert not any(l.startswith("error:") for l in s.log.lines(ENGINE))
    finally:
        s.close()
    assert out.physically_down() == []


SIGNAL_SCRIPT = """
import sys, time
sys.path.insert(0, {root!r})
sys.path.insert(0, {tests!r})
from helpers import Rig, btn, hold
from engine import safety
rig = Rig(btn(0, 0, hold("cmd")))
safety.install(rig.session.runner)
rig.do("add 0 buttons4", "press 0 0")
print("HELD", rig.held(), flush=True)
import atexit
atexit.register(lambda: print("EVENTS", rig.out.events, flush=True))
time.sleep(30)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_sigterm_releases_all_keys(tmp_path):
    script = tmp_path / "victim.py"
    script.write_text(SIGNAL_SCRIPT.format(root=str(NODE_ENGINE), tests=str(NODE_ENGINE / "tests")))
    p = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "HELD ['cmd']"
    p.send_signal(signal.SIGTERM)
    out, _ = p.communicate(timeout=10)
    assert "('down', 'cmd'), ('up', 'cmd')" in out
    assert p.returncode == 128 + signal.SIGTERM
