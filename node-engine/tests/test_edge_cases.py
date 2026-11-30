"""Phase 4 edge cases: exits mid-action, panic mid-motion, nodes vanishing
mid-macro, shared keys across nodes, garbage mid-sweep, long runs."""

import json
import signal
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

import pytest

from engine.actions import Delay, KeyDown, KeyUp, Macro, Tap
from engine.executor import FakeExecutor
from engine.runner import ActionRunner
from helpers import Rig, btn, hold, tap

NODE_ENGINE = Path(__file__).parent.parent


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


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


# ---- exits: Ctrl+C mid-macro, quit while holding ---------------------------------
# These run the REAL sim/interactive.py in a subprocess. Its key output is
# swapped for a FakeExecutor that prints what was still down at exit, so no
# real key is ever pressed.

WRAPPER = """
import atexit, sys
sys.path.insert(0, {root!r})
import engine.engine as E, sim.session as S
from engine.executor import FakeExecutor
out = FakeExecutor()
real = E.make_runner
S.make_runner = lambda dry_run, log, executor=None, **kw: real(dry_run, log, executor=out, **kw)
# Registered before the engine's own atexit hook, so it runs AFTER it (LIFO).
atexit.register(lambda: print("EVENTS", list(out.events), "DOWN", out.physically_down(), flush=True))
from sim import interactive
sys.exit(interactive.main(["--profile", {profile!r}]))
"""


def start_interactive(tmp_path, mappings):
    prof = tmp_path / "p.json"
    prof.write_text(json.dumps({"version": 1, "mappings": mappings}))
    script = tmp_path / "run.py"
    script.write_text(WRAPPER.format(root=str(NODE_ENGINE), profile=str(prof)))
    return subprocess.Popen([sys.executable, str(script)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def read_until(proc, needle, timeout=5.0):
    end = time.monotonic() + timeout
    seen = []
    while time.monotonic() < end:
        line = proc.stdout.readline()
        seen.append(line)
        if needle in line:
            return "".join(seen)
    raise AssertionError(f"never saw {needle!r}:\n{''.join(seen)}")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_ctrl_c_in_the_middle_of_a_macro_leaves_no_keys_held(tmp_path):
    macro = {"type": "macro", "steps": [{"down": "cmd+shift"}, {"delay_ms": 5000}, {"up": "cmd+shift"}]}
    p = start_interactive(tmp_path, [btn(0, 0, macro)])
    p.stdin.write("add 0 buttons4\npress 0 0\n")
    p.stdin.flush()
    read_until(p, "[action] macro")
    time.sleep(1.0)                                  # the macro is now inside its 5 s delay (generous:
                                                     # a cold first run starts slowly)
    p.send_signal(signal.SIGINT)
    out, _ = p.communicate(timeout=10)
    assert "('down', 'cmd'), ('down', 'shift')" in out
    assert "DOWN []" in out


@pytest.mark.parametrize("how", ["quit\n", ""], ids=["quit", "eof"])
def test_quit_while_holding_a_hold_button_releases_it(tmp_path, how):
    p = start_interactive(tmp_path, [btn(0, 1, hold("shift"))])
    p.stdin.write("add 0 buttons4\npress 0 1\n")
    p.stdin.flush()
    read_until(p, "[action] hold shift")
    time.sleep(0.5)                                  # shift is really down now (generous for a cold run)
    out, _ = p.communicate(how, timeout=10)          # "" = just close stdin (Ctrl+D)
    assert "('down', 'shift'), ('up', 'shift')" in out and "DOWN []" in out


# ---- panic mid-motion ---------------------------------------------------------

def test_panic_during_a_knob_sweep(rigs):
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 1 knob 0")
    ticks = {"n": 0}
    real_tick = r.session.sim.tick

    def tick(delay):                                 # panic halfway through the sweep
        ticks["n"] += 1
        if ticks["n"] == 100:
            r.session.panic()
        real_tick(delay)
    r.session.sim.tick = tick
    r.do("knob sweep 1 0 1 1")
    assert r.held() == [] and r.out.physically_down() == []
    assert any("PANIC" in l for l in r.engine_lines())
    ups = [k for kind, k in r.events if kind == "down"]
    assert 0 < len(ups) <= 20                        # steps still fire after the panic


def test_panic_during_a_joystick_hold_stays_released_until_pushed_again(rigs):
    r = rigs({"slot": 2, "node": "joystick", "control": 1, "up": hold("w")})
    r.do("add 2 joystick", "joy 2 0 -0.8")
    assert r.held() == ["w"]
    r.do("panic", "joy 2 0 -1.0", "joy 2 0 -0.7")      # still pushed: stays released
    assert r.held() == []
    r.do("joy 2 0 0", "joy 2 0 -0.8")                  # back to center, push again
    assert r.held() == ["w"]


def test_panic_while_a_button_holds_stays_released_until_pressed_again(rigs):
    r = rigs(btn(0, 1, hold("shift"))).do("add 0 buttons4", "press 0 1", "panic")
    assert r.held() == []
    r.do("release 0 1", "press 0 1")
    assert r.held() == ["shift"]


# ---- node removed mid-macro -----------------------------------------------------

def test_node_removed_mid_macro_cancels_it_and_releases_its_down_keys(rigs):
    macro = {"type": "macro", "steps": [{"down": "cmd"}, {"delay_ms": 300}, {"tap": "tab"}, {"up": "cmd"}]}
    r = rigs(btn(0, 0, macro), real_clock=True)
    r.do_now("add 0 buttons4", "press 0 0")
    assert wait_for(lambda: ("down", "cmd") in r.events)
    r.do("remove 0")
    assert r.out.physically_down() == [] and ("down", "tab") not in r.events
    assert any("cancelled actions still running" in l for l in r.engine_lines())


def test_node_removed_mid_macro_leaves_other_nodes_macros_alone(rigs):
    macro = {"type": "macro", "steps": [{"down": "cmd"}, {"delay_ms": 200}, {"tap": "tab"}, {"up": "cmd"}]}
    r = rigs(btn(0, 0, macro), btn(2, 2, {"type": "macro", "steps": [
        {"down": "alt"}, {"delay_ms": 200}, {"tap": "x"}, {"up": "alt"}]}, node="joystick"),
        real_clock=True)
    r.do_now("add 0 buttons4", "add 2 joystick", "press 0 0", "click 2 down")
    assert wait_for(lambda: ("down", "alt") in r.events and ("down", "cmd") in r.events)
    r.do("remove 0")
    assert ("down", "x") in r.events and ("down", "tab") not in r.events
    assert r.out.physically_down() == []


# ---- remove / re-add / swap / reconnect -------------------------------------------

def test_removed_and_quickly_readded_does_not_bring_held_state_back(rigs):
    r = rigs(btn(0, 1, hold("shift"))).do("add 0 buttons4", "press 0 1")
    r.do("remove 0", "add 0 buttons4 0 1 0 0")       # re-plugged with b1 already down
    assert r.held() == []
    assert r.events == [("down", "shift"), ("up", "shift")]
    r.do("release 0 1", "press 0 1")                 # a fresh press works
    assert r.held() == ["shift"]


def test_node_swapped_for_another_type_while_held(rigs):
    r = rigs(btn(0, 1, hold("cmd")),
             {"slot": 0, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 0 buttons4", "press 0 1").do("remove 0", "add 0 knob 0.5", "knob 0 0.6")
    assert r.out.physically_down() == []
    assert [k for kind, k in r.events if kind == "down"] == ["cmd", "volumeup", "volumeup"]


def test_reconnect_while_still_held_keeps_holding_without_a_second_press(rigs):
    r = rigs(btn(0, 1, hold("shift"))).do("add 0 buttons4", "press 0 1", "hello")
    assert r.held() == ["shift"] and r.events == [("down", "shift")]
    r.do("release 0 1")
    assert r.held() == []


# ---- shared keys across nodes ------------------------------------------------------

@pytest.mark.parametrize("first, second", [("release 0 0", "click 2 up"), ("click 2 up", "release 0 0")])
def test_two_nodes_holding_the_same_key_released_in_either_order(rigs, first, second):
    r = rigs(btn(0, 0, hold("shift")), btn(2, 2, hold("shift"), node="joystick"))
    r.do("add 0 buttons4", "add 2 joystick", "press 0 0", "click 2 down", first)
    assert r.held() == ["shift"]
    r.do(second)
    assert r.events == [("down", "shift"), ("up", "shift")]


def test_removing_one_of_two_nodes_holding_a_key_keeps_it_down(rigs):
    r = rigs(btn(0, 0, hold("shift")), btn(2, 2, hold("shift"), node="joystick"))
    r.do("add 0 buttons4", "add 2 joystick", "press 0 0", "click 2 down").do("remove 0")
    assert r.held() == ["shift"]
    r.do("click 2 up")
    assert r.held() == []


# ---- garbage mid-sweep --------------------------------------------------------------

def test_garbage_and_unknown_lines_during_a_sweep(rigs):
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 1 knob 0")
    sim, real_tick, n = r.session.sim, r.session.sim.tick, {"i": 0}
    junk = ['{"t":"inp', "@@@", '{"t":"battery","pct":80}', "[1,2]", '{"t":"input","slot":1}']

    def tick(delay):                                 # a junk line every 10 samples
        n["i"] += 1
        if n["i"] % 10 == 0:
            sim.send_raw(junk[n["i"] // 10 % len(junk)])
        real_tick(delay)
    sim.tick = tick
    r.do("knob sweep 1 0 1 1")
    downs = [k for kind, k in r.events if kind == "down"]
    assert downs == ["volumeup"] * 20                # every step still counted
    assert sum("rejected line" in l for l in r.engine_lines()) >= 10
    assert r.session.in_sync()


# ---- long run -----------------------------------------------------------------------

def test_long_run_has_no_growing_memory_or_held_key_leaks():
    r = Rig(btn(0, 1, hold("shift")), btn(0, 0, tap("x")),
            {"slot": 1, "node": "knob", "control": 0, "mode": "steps",
             "clockwise": tap("volumeup"), "counterclockwise": tap("volumedown")},
            {"slot": 2, "node": "joystick", "control": 0, "left": hold("a"), "right": hold("d")},
            history_limit=500, executor=FakeExecutor(max_events=1000))
    try:
        r.do("add 0 buttons4", "add 1 knob 0", "add 2 joystick", "noise 0.01 4")
        rounds = ["spam 0 1 20 0", "spam 0 0 20 0", "knob sweep 1 0 1 0.2", "knob sweep 1 1 0 0.2",
                  "joy sweep 2 -1 0 1 0 0.2", "joy 2 0 0", "rest 1 0.1"]

        def play(n):
            for _ in range(n):
                r.do(*rounds)
        # Warm up until every bounded buffer is full (the runner's stats keep the
        # last 10,000 samples); after that, memory must stay flat.
        stats = r.session.runner.stats
        while len(stats.latencies) < stats.latencies.maxlen:
            play(5)
        tracemalloc.start()
        before = tracemalloc.get_traced_memory()[0]
        play(30)            # another ~3,500 actions / ~13,000 grid lines
        growth = tracemalloc.get_traced_memory()[0] - before
        tracemalloc.stop()
        sent = len(r.session.log.lines("grid → pc"))
        assert len(r.session.log.records) <= 500 and len(r.out.events) <= 1000
        assert r.held() == [] and r.session.runner.depth() == 0
        st = r.session.engine.map_state
        assert st.holds == {} and len(st.step_baseline) <= 1 and len(st.axis_active) == 0
        assert r.session.runner.stats.executed > 10_000
        # Measured: ~1-2 KB of allocator noise per 30 rounds once warm. An
        # unbounded log or event list would grow by megabytes here.
        assert growth < 256 * 1024, f"memory grew {growth} bytes after warm-up"
        assert sent <= 500
    finally:
        r.close()


# ---- runner lanes (approved change) ----------------------------------------------------

def test_a_macro_delay_only_blocks_its_own_lane():
    out = FakeExecutor()
    r = ActionRunner(out)
    r.submit([Macro((Tap(("a",)), Delay(300), Tap(("b",))))], lane="slot0/buttons4/c3")
    r.submit([Tap(("c",))], lane="slot2/joystick/c0")       # another control
    r.submit([Tap(("d",))], lane="slot0/buttons4/c3")       # same control: waits
    assert wait_for(lambda: ("down", "c") in out.events, 0.2), "other lane must not wait 300 ms"
    assert ("down", "d") not in out.events
    assert r.wait_idle(3)
    assert [k for kind, k in out.events if kind == "down"] == ["a", "c", "b", "d"]
    r.close()


def test_max_pending_drops_the_oldest_queued_steps():
    out = FakeExecutor()
    r = ActionRunner(out)
    r.submit([Macro((Delay(200),))], lane="knob")           # occupies the lane
    assert wait_for(lambda: r.depth() == 0)                 # ...once it has started
    for k in "abcdef":
        r.submit([Tap((k,))], lane="knob", max_pending=2)
    assert r.wait_idle(3)
    assert [k for kind, k in out.events if kind == "down"] == ["e", "f"]
    assert r.stats.dropped == 4
    r.close()


def test_knob_max_pending_from_the_profile(rigs):
    macro = {"type": "macro", "steps": [{"tap": "volumeup"}, {"delay_ms": 100}]}
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": macro,
              "max_pending": 2}, real_clock=True)
    r.do("add 1 knob 0", "knob 1 1.0")                      # 20 steps in one message
    downs = [k for kind, k in r.events if kind == "down"]
    # 20 queued at once; at most 2 waiting are kept (plus one if it had started).
    assert 2 <= len(downs) <= 3
    assert r.session.runner.stats.dropped == 20 - len(downs)


def test_unlimited_max_pending_is_the_default(rigs):
    r = rigs({"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": tap("volumeup")})
    r.do("add 1 knob 0", "knob 1 1.0")
    assert len([1 for kind, _ in r.events if kind == "down"]) == 20


def test_cancel_lanes_releases_keys_a_macro_pressed_with_down():
    out = FakeExecutor()
    r = ActionRunner(out)
    r.submit([Macro((KeyDown(("cmd", "shift")), Delay(5000), KeyUp(("cmd", "shift"))))], lane="slot0/b/c0")
    assert wait_for(lambda: ("down", "shift") in out.events)
    assert r.cancel_lanes("slot0/") == 1
    assert out.physically_down() == [] and r.wait_idle(1)
    r.close()


def test_a_trailing_delay_still_holds_the_lane():
    # A macro ending in a delay is a way to pace a control; the next action
    # on that lane must wait for it.
    out = FakeExecutor()
    r = ActionRunner(out)
    r.submit([Macro((Tap(("a",)), Delay(200))), Tap(("b",))], lane="knob")
    assert wait_for(lambda: ("down", "a") in out.events)
    time.sleep(0.1)
    assert ("down", "b") not in out.events
    assert r.wait_idle(2) and out.events[-1] == ("up", "b")
    r.close()
