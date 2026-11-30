"""Run every scenario file; the engine must end in the same state as the sim."""

import json
from pathlib import Path

import pytest

from engine.log import ENGINE, GRID_TO_PC
from sim.run_scenario import main, run_scenario

SCENARIOS = sorted((Path(__file__).parent.parent / "sim" / "scenarios").glob("*.txt"))


def test_all_edge_case_scenarios_exist():
    names = {p.stem for p in SCENARIOS}
    assert {"demo", "remove_while_held", "press_spam", "knob_flood", "garbage_line",
            "unknown_and_extra", "error_msg", "reconnect", "switch", "ultrasonic"} <= names


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_engine_matches_simulator(path):
    session = run_scenario(path, realtime=False, echo=False)
    assert session.engine.snapshot() == session.sim.snapshot()


def _run(name):
    path = next(p for p in SCENARIOS if p.stem == name)
    return run_scenario(path, realtime=False, echo=False)


def test_remove_while_held_sends_no_release():
    s = _run("remove_while_held")
    msgs = [json.loads(l) for l in s.log.lines(GRID_TO_PC)]
    releases = [m for m in msgs if m["t"] == "input" and m["value"] == 0]
    assert releases == []
    assert any("dropping held buttons" in t for t in s.log.lines(ENGINE))


def test_knob_flood_is_a_flood():
    s = _run("knob_flood")
    inputs = [l for l in s.log.lines(GRID_TO_PC) if '"t":"input"' in l]
    assert len(inputs) > 300


def test_garbage_lines_are_all_rejected():
    s = _run("garbage_line")
    assert sum("rejected line" in t for t in s.log.lines(ENGINE)) == 7


def test_unknown_type_ignored_and_extra_fields_noted():
    engine_says = _run("unknown_and_extra").log.lines(ENGINE)
    assert any("ignored" in t and "battery" in t for t in engine_says)
    assert any("extra fields ignored: debug, seq" in t for t in engine_says)


def test_reconnect_triggers_get_state():
    s = _run("reconnect")
    hellos = [l for l in s.log.lines(GRID_TO_PC) if '"t":"hello"' in l]
    states = [l for l in s.log.lines(GRID_TO_PC) if '"t":"state"' in l]
    assert len(hellos) == 2 and len(states) == 2


def test_runner_exit_code(capsys):
    assert main([str(SCENARIOS[0]), "--fast", "--quiet"]) == 0
