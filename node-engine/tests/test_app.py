"""The one-command launcher (app/ at the repo root), as a real process:
`python -m app --sim` starts the engine, the server and the sim prompt; a
node added at the prompt shows up in the API; `quit` stops it cleanly."""

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from server_helpers import free_port

ROOT = Path(__file__).parent.parent.parent


def start(tmp_path, *args):
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "app", "--no-browser", "--dry-run", "--http-port", str(port),
         "--profiles-dir", str(tmp_path / "profiles"), *args],
        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc, port


def read_until(proc, needle, timeout=20):
    seen = []
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        line = proc.stdout.readline()
        if not line:
            break
        seen.append(line)
        if needle in line:
            return "".join(seen)
    raise AssertionError(f"never saw {needle!r}:\n{''.join(seen)}")


def test_sim_launch_shows_the_folder_serves_the_api_and_quits_cleanly(tmp_path):
    proc, port = start(tmp_path, "--sim")
    try:
        banner = read_until(proc, "profiles and settings:")
        assert f"http://127.0.0.1:{port}" in banner and "DRY-RUN" in banner
        assert str(tmp_path / "profiles") in banner
        proc.stdin.write("add 0 buttons4\npress 0 1\n")
        proc.stdin.flush()
        url = f"http://127.0.0.1:{port}/api/state"
        end = time.monotonic() + 10
        state = {}
        while time.monotonic() < end:
            state = httpx.get(url, timeout=2).json()
            if state["keys_held"] == ["shift"]:
                break
            time.sleep(0.05)
        assert state["grid"]["nodes"]["0"]["node"] == "buttons4" and state["keys_held"] == ["shift"]
        assert state["connection"]["status"] == "simulated"
        proc.stdin.write("quit\n")
        proc.stdin.flush()
        assert proc.wait(15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
    settings = json.loads((tmp_path / "profiles" / "settings.json").read_text())
    assert settings["active_profile"] == "default.json"


def test_refuses_to_start_with_an_unknown_profile(tmp_path):
    proc, _ = start(tmp_path, "--sim", "--profile", "nope.json")
    out, _ = proc.communicate(timeout=20)
    assert proc.returncode == 2 and "no profile 'nope.json'" in out


def test_refuses_to_start_with_a_broken_profile(tmp_path):
    folder = tmp_path / "profiles"
    folder.mkdir()
    (folder / "broken.json").write_text(json.dumps({"version": 1, "mappings": [
        {"slot": 0, "node": "buttons4", "control": 0, "action": {"type": "tap", "keys": "comand"}}]}))
    proc, _ = start(tmp_path, "--sim", "--profile", "broken.json")
    out, _ = proc.communicate(timeout=20)
    assert proc.returncode == 2
    assert "mappings[0].action.keys: unknown key 'comand'" in out


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal")
def test_ctrl_c_stops_the_app(tmp_path):
    import signal
    proc, port = start(tmp_path)                 # serial auto mode: no board, still serves
    try:
        read_until(proc, "profiles and settings:")
        assert httpx.get(f"http://127.0.0.1:{port}/api/state", timeout=2).json()["connection"]["status"] \
            == "disconnected"
        proc.send_signal(signal.SIGINT)
        assert proc.wait(15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
