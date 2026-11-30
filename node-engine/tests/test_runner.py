"""ActionRunner + KeyTracker + FakeExecutor: ordering, shared keys, delays, panic."""

import threading

from engine.actions import Delay, KeyDown, KeyUp, Macro, Press, Release, Tap, TypeText
from engine.executor import FakeExecutor
from engine.runner import ActionRunner


def make(sleep=None):
    out = FakeExecutor()
    slept = []

    def fake_sleep(seconds, cancel):
        slept.append(seconds)
        if sleep:
            sleep(runner)

    runner = ActionRunner(out, sleep=fake_sleep)
    return runner, out, slept


def run(runner, *actions):
    runner.submit(list(actions))
    assert runner.wait_idle(5)


def test_tap_combo_pressed_in_order_released_in_reverse():
    r, out, _ = make()
    run(r, Tap(("cmd", "shift", "4")))
    assert out.events == [("down", "cmd"), ("down", "shift"), ("down", "4"),
                          ("up", "4"), ("up", "shift"), ("up", "cmd")]
    r.close()


def test_type_text():
    r, out, _ = make()
    run(r, TypeText("Hello"))
    assert out.events == [("type", "Hello")]
    r.close()


def test_macro_order_and_delays_with_fake_clock():
    r, out, slept = make()
    run(r, Macro((KeyDown(("cmd",)), Tap(("tab",)), Delay(150), Tap(("tab",)),
                  KeyUp(("cmd",)), TypeText("x"), Delay(20))))
    assert out.events == [("down", "cmd"), ("down", "tab"), ("up", "tab"),
                          ("down", "tab"), ("up", "tab"), ("up", "cmd"), ("type", "x")]
    assert slept == [0.15, 0.02]
    r.close()


def test_actions_keep_submission_order_across_a_macro_with_real_delay():
    out = FakeExecutor()
    r = ActionRunner(out)                       # real (short) delay
    r.submit([Macro((Tap(("a",)), Delay(30), Tap(("b",)))), Tap(("c",))])
    assert r.wait_idle(5)
    assert [k for kind, k in out.events if kind == "down"] == ["a", "b", "c"]
    r.close()


def test_submit_does_not_block_on_a_long_macro():
    gate = threading.Event()
    r, out, _ = make(sleep=lambda runner: gate.wait(5))
    r.submit([Macro((Tap(("a",)), Delay(10_000), Tap(("b",))))])
    r.submit([Tap(("c",))])                     # returns at once while the macro sleeps
    assert not r.wait_idle(0.05)
    gate.set()
    assert r.wait_idle(5)
    r.close()


def test_shared_key_counting_two_holders():
    r, out, _ = make()
    run(r, Press(("shift",), "A"), Press(("shift",), "B"))
    assert out.events == [("down", "shift")]    # physically pressed once
    run(r, Release(("shift",), "A"))
    assert r.held_keys() == ["shift"]           # B still holds it
    run(r, Release(("shift",), "B"))
    assert out.events == [("down", "shift"), ("up", "shift")]
    r.close()


def test_tap_shift_a_while_button_holds_shift_leaves_shift_held():
    r, out, _ = make()
    run(r, Press(("shift",), "slot0/buttons4/c1"), Tap(("shift", "a")))
    assert out.events == [("down", "shift"), ("down", "a"), ("up", "a")]
    assert r.held_keys() == ["shift"]
    assert out.physically_down() == ["shift"]
    r.close()


def test_release_by_non_holder_is_ignored():
    r, out, _ = make()
    run(r, Press(("cmd",), "A"), Release(("cmd",), "nobody"))
    assert r.held_keys() == ["cmd"]
    r.close()


def test_panic_releases_everything_and_drops_queue():
    r, out, _ = make()
    run(r, Press(("cmd",), "A"), Press(("shift",), "B"))
    r.panic()
    assert r.held_keys() == [] and out.physically_down() == []
    assert out.events[-2:] == [("up", "shift"), ("up", "cmd")]   # newest first
    run(r, Tap(("x",)))                          # still works after a panic
    assert out.events[-1] == ("up", "x")
    r.close()


def test_panic_mid_macro_leaves_no_keys_held():
    # The fake sleep triggers a panic while the macro holds cmd+shift.
    r, out, slept = make(sleep=lambda runner: runner.panic())
    run(r, Macro((KeyDown(("cmd", "shift")), Delay(500), Tap(("tab",)), KeyUp(("cmd", "shift")))),
        Tap(("z",)))
    assert slept == [0.5]
    assert ("down", "tab") not in out.events     # macro stopped at the delay
    assert r.held_keys() == [] and out.physically_down() == []
    r.close()


def test_panic_wakes_a_real_delay_immediately():
    out = FakeExecutor()
    r = ActionRunner(out)
    r.submit([Macro((KeyDown(("cmd",)), Delay(30_000), KeyUp(("cmd",))))])
    while not out.events:
        pass
    r.panic()
    assert r.wait_idle(2), "macro should stop at once, not after 30 s"
    assert out.physically_down() == []
    r.close()


def test_close_releases_all_and_is_idempotent():
    r, out, _ = make()
    run(r, Press(("cmd",), "A"))
    r.close()
    r.close()
    assert out.physically_down() == []
    r.submit([Press(("x",), "B")])               # ignored after close
    assert out.physically_down() == []


class _FailingUp(FakeExecutor):
    def key_up(self, key):
        if key == "shift":
            raise OSError("boom")
        super().key_up(key)


def test_release_all_keeps_going_when_one_key_fails():
    errors = []
    out = _FailingUp()
    r = ActionRunner(out, on_error=errors.append)
    r.submit([Press(("cmd",), "A"), Press(("shift",), "B")])
    r.wait_idle(5)
    r.panic()
    assert ("up", "cmd") in out.events and r.held_keys() == []
    assert any("shift" in e for e in errors)
    r.close()


def test_worker_survives_a_failing_action():
    errors = []
    out = FakeExecutor()
    r = ActionRunner(out, on_error=errors.append)
    r.submit([object(), Tap(("a",))])
    assert r.wait_idle(5)
    assert errors and out.events[-1] == ("up", "a")
    r.close()
