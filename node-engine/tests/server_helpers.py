"""A real server on a free local port, for the API / WebSocket tests.

Everything is real except the keyboard: uvicorn, the engine thread, the
EventBus, the simulator-as-device, and the REST/WebSocket clients (httpx and
websockets, like the GUI's browser). Key output goes to a FakeExecutor, and
macro delays use a fake clock.
"""

import json
import socket
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from websockets.sync.client import connect

from engine.executor import FakeExecutor
from engine.profile import parse_profile
from server.api import create_app
from server.host import EngineHost
from server.sim_device import DeviceSession, SimDevice
from server.store import ProfileStore

SEED = Path(__file__).parent.parent.parent / "profiles" / "default.json"
TOKEN = "test-token"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Env:
    def __init__(self, tmp_path, dry_run=False, allow_dev_origins=False):
        self.store = ProfileStore(tmp_path / "profiles", seed=SEED)
        profile = parse_profile(self.store.read("default.json"), "default.json")
        self.out = FakeExecutor()
        self.host = EngineHost(profile, "default.json", executor=self.out, dry_run=dry_run,
                               runner_sleep=lambda seconds, cancel: None).start()
        self.session = DeviceSession(SimDevice(self.host), realtime=False)
        self.session.pump()
        self.port = free_port()
        app = create_app(self.host, self.store, port=self.port, token=TOKEN,
                         allow_dev_origins=allow_dev_origins)
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port,
                                                    log_level="warning", lifespan="on"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            assert time.monotonic() < deadline, "server didn't start"
            time.sleep(0.01)
        # Like the GUI: every request carries this run's token.
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=10,
                                 headers={"X-Grid-Token": TOKEN})

    # ---- driving the fake grid ------------------------------------------------

    def do(self, *commands):
        for c in commands:
            self.session.run(c)
        self.session.pump()
        self.host.engine.runner.wait_idle(5)
        return self

    def held(self):
        self.host.engine.runner.wait_idle(5)
        return self.host.engine.runner.held_keys()

    # ---- WebSocket ----------------------------------------------------------------

    def ws(self, token=TOKEN, **kw):
        query = f"?token={token}" if token is not None else ""
        return connect(f"ws://127.0.0.1:{self.port}/ws{query}", open_timeout=5, **kw)

    def close(self):
        self.http.close()
        self.server.should_exit = True
        self.thread.join(5)
        self.host.stop()


def recv(ws, timeout=3.0):
    return json.loads(ws.recv(timeout=timeout))


def recv_until(ws, predicate, timeout=3.0):
    """Receive until predicate(message) is true. Returns every message seen."""
    seen = []
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        assert left > 0, f"never got the expected message; saw {seen}"
        msg = recv(ws, left)
        seen.append(msg)
        if predicate(msg):
            return seen


def changes(messages):
    """Every value change in a list of messages, in order."""
    return [c for m in messages if m["type"] == "values" for c in m["changes"]]
