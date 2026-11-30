"""Stress / performance report. Run from node-engine/:

    .venv/bin/python sim/stress.py [--key-cost-ms 0.5]

Everything runs through the real Engine and ActionRunner with a FakeExecutor,
so no key is pressed. --key-cost-ms makes each fake key event take that long,
standing in for the real cost of posting a key with pynput.
# HARDWARE: real pynput cost and real grid message rates will differ; rerun
# this with numbers measured on the real setup.

Measures:
  1. throughput   grid lines the engine handles per second (fast mode)
  2. realtime     the flood scenarios at real speed: queue depth, the delay
                  from an event to its action starting, and how long keys
                  keep firing after the last input (the backlog)
  3. slow steps   a knob whose step is a macro with a delay: how big the
                  backlog gets, unlimited vs max_pending
  4. long macro   how long a joystick release waits while another control's
                  macro sits in a delay (lanes), vs one shared FIFO lane
"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

import argparse
import statistics
import time
from pathlib import Path

from engine.executor import FakeExecutor
from engine.log import GRID_TO_PC
from engine.profile import load_profile, parse_profile
from sim.commands import run_command
from sim.session import Session

SCENARIOS = Path(__file__).parent / "scenarios"


class SlowFake(FakeExecutor):
    """FakeExecutor whose key events take `cost` seconds each (busy-wait, like real I/O)."""

    def __init__(self, cost):
        super().__init__()
        self.cost = cost

    def _spend(self):
        if self.cost:
            end = time.perf_counter() + self.cost
            while time.perf_counter() < end:
                pass

    def key_down(self, key):
        self._spend()
        super().key_down(key)

    def key_up(self, key):
        self._spend()
        super().key_up(key)


def ms(seconds):
    return f"{seconds * 1000:.2f} ms"


# The flood scenarios use their own layout (knob in slot 1, joystick in 2),
# so they get a profile that maps exactly that; everything else uses the
# example profile.
FLOOD_PROFILE = {"version": 1, "mappings": [
    {"slot": 1, "node": "knob", "control": 0, "mode": "steps",
     "clockwise": {"type": "tap", "keys": "volumeup"},
     "counterclockwise": {"type": "tap", "keys": "volumedown"}},
    {"slot": 2, "node": "joystick", "control": 0,
     "left": {"type": "hold", "keys": "a"}, "right": {"type": "hold", "keys": "d"}},
    {"slot": 2, "node": "joystick", "control": 1,
     "up": {"type": "hold", "keys": "w"}, "down": {"type": "hold", "keys": "s"}},
]}


def profile_for(name, example):
    return parse_profile(FLOOD_PROFILE, "flood") if name == "knob_flood.txt" else example


def pct(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    return values[min(len(values) - 1, int(p / 100 * len(values)))]


def play(session, lines):
    for line in lines:
        run_command(session, line)


def scenario_lines(name):
    # `status` waits up to 1 s for the queue to drain, which would distort the timing.
    return [l for l in (SCENARIOS / name).read_text(encoding="utf-8").splitlines() if l.strip() != "status"]


def run(lines, profile, cost, realtime):
    """Play lines; return (session, wall seconds, seconds until the queue was empty)."""
    s = Session(realtime=realtime, echo=False, profile=profile, executor=SlowFake(cost))
    start = time.perf_counter()
    play(s, lines)
    last_input = time.perf_counter()
    s.runner.wait_idle(60)
    end = time.perf_counter()
    return s, last_input - start, end - last_input


def report_throughput(profile, cost):
    print("1. Throughput (fast mode: no waits, the sim sends as fast as it can)")
    for name in ("knob_flood.txt", "ultrasonic.txt", "long_run.txt", "press_spam.txt"):
        s, wall, drain = run(scenario_lines(name), profile_for(name, profile), cost, realtime=False)
        lines = len(s.log.lines(GRID_TO_PC))
        st = s.runner.stats
        print(f"   {name:<18} {lines:>6} grid lines in {wall:6.3f} s = {lines / wall:>8.0f} lines/s; "
              f"{st.executed} actions; max queue depth {st.max_depth}; drained {ms(drain)} after")
        s.close()


def report_realtime(profile, cost):
    print("\n2. Realtime (sweeps at 200 Hz, like the real ADC loop)")
    for name in ("knob_flood.txt", "demo.txt"):
        s, wall, drain = run(scenario_lines(name), profile_for(name, profile), cost, realtime=True)
        st = s.runner.stats
        lat = list(st.latencies) or [0.0]
        depths = [d for _, d in st.depth_samples] or [0]
        print(f"   {name:<14} {wall:5.2f} s, {st.executed} actions")
        print(f"      event -> action start: median {ms(statistics.median(lat))}, "
              f"p95 {ms(pct(lat, 95))}, p99 {ms(pct(lat, 99))}, max {ms(max(lat))}")
        print(f"      queue depth when submitting: median {statistics.median(depths):.0f}, "
              f"max {max(depths)}")
        print(f"      keys still firing after the last input: {ms(drain)}")
        s.close()


def report_slow_steps(cost):
    print("\n3. Slow knob steps (each step = macro with a 150 ms delay), sweep 0 -> 1 in 0.5 s")
    macro = {"type": "macro", "steps": [{"tap": "volumeup"}, {"delay_ms": 150}]}
    for cap in (None, 2):
        m = {"slot": 1, "node": "knob", "control": 0, "mode": "steps", "clockwise": macro}
        if cap:
            m["max_pending"] = cap
        p = parse_profile({"version": 1, "mappings": [m]})
        s, wall, drain = run(["add 1 knob 0", "knob sweep 1 0 1 0.5"], p, cost, realtime=True)
        st = s.runner.stats
        print(f"   max_pending={str(cap):<5} steps fired {st.executed:>2}, dropped {st.dropped:>2}, "
              f"max depth {st.max_depth:>2}; keys still firing {ms(drain)} after the knob stopped")
        s.close()


def report_long_macro(cost):
    print("\n4. Joystick release while another control's macro waits in a 250 ms delay")
    macro = {"type": "macro", "steps": [{"tap": "cmd+space"}, {"delay_ms": 250}, {"text": "Terminal"},
                                         {"tap": "enter"}]}
    p = parse_profile({"version": 1, "mappings": [
        {"slot": 0, "node": "buttons4", "control": 3, "action": macro},
        {"slot": 2, "node": "joystick", "control": 0, "right": {"type": "hold", "keys": "d"}}]})
    for shared in (False, True):
        s = Session(realtime=False, echo=False, profile=p, executor=SlowFake(cost))
        if shared:   # emulate the old single FIFO: every action on one lane
            real_submit = s.runner.submit
            s.runner.submit = lambda actions, lane=None, max_pending=None: real_submit(actions, "one")
        play(s, ["add 0 buttons4", "add 2 joystick", "joy 2 0.8 0"])
        s.runner.wait_idle(5)
        play(s, ["press 0 3"])
        time.sleep(0.02)                        # the macro is now in its delay
        t0 = time.perf_counter()
        play(s, ["joy 2 0 0"])                  # stick released: "d" must come up
        while "d" in s.runner.held_keys():
            time.sleep(0.0005)
        waited = time.perf_counter() - t0
        label = "one shared FIFO (before)" if shared else "per-control lanes (now)"
        print(f"   {label:<26} 'd' released {ms(waited)} after the stick centered")
        s.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--key-cost-ms", type=float, default=0.0,
                        help="simulated cost of one key event (default 0)")
    args = parser.parse_args(argv)
    cost = args.key_cost_ms / 1000
    print(f"Stress report (FakeExecutor, key cost {args.key_cost_ms} ms per key event)\n")
    profile = load_profile("default.json")
    report_throughput(profile, cost)
    report_realtime(profile, cost)
    report_slow_steps(cost)
    report_long_macro(cost)


if __name__ == "__main__":
    main()
