"""EngineHost: runs the Engine on ONE thread so the server can use it safely.

THREADING (read this first)
---------------------------
All engine state (the Engine, its profile, its mapper state, the grid it
tracks, the connection status) is owned by a single ENGINE THREAD. No other
thread reads or writes it. Every other thread talks to it by putting a
message in the engine thread's INBOX (a thread-safe queue), and waits on a
Future if it needs an answer:

    serial reader thread -> ("line", text)        a line from the real grid
    sim cable (--sim)    -> ("line", text)        a line from the simulator
    serial reader thread -> ("link", status, ..)  port opened / lost / retrying
    asyncio thread       -> ("call", fn, ..)      a REST / WebSocket request
    sim prompt (--sim)   -> ("call", fn, ..)      the terminal

The engine thread handles one message at a time, in order. So there are no
locks around engine state, and no ordering surprises: a profile switch can
never land halfway through mapping a line, and a line the simulator sent
before a request is always handled before that request.

Two other threads exist:
  * the runner's worker (engine/runner.py) executes actions; it reports
    "action started" and "keys held changed" straight to the EventBus;
  * the EventBus (server/events.py) carries events from any thread to the
    WebSocket clients on the asyncio loop.

SAFETY PATHS (no key may stay stuck):
  * profile switch / hot reload: Engine.set_profile() releases every key
    (the panic path) before swapping, then rebuilds without firing;
  * USB lost or disconnected: every key is released, the grid is marked
    stale (the GUI dims it), and the next `hello` resyncs;
  * stop(): the serial port closes first, then every key is released.
"""

import concurrent.futures
import queue
import threading
import time

from engine.defaults import Defaults
from engine.engine import Engine, make_executor, make_runner
from engine.log import ENGINE, Log
from engine.serial_source import SerialLost

HISTORY_LIMIT = 5000


class Link:
    """What the Engine sends through (get_state, ping). The transport behind
    it changes as ports come and go; sending with nothing attached is dropped
    (the reader will reconnect and the engine resyncs then)."""

    def __init__(self, log, tap=None):
        self._lock = threading.Lock()
        self._source = None
        self.log = log
        self.tap = tap                    # callable(direction, line) or None: --raw-log

    def attach(self, source):
        with self._lock:
            self._source = source

    def detach(self, source=None):
        with self._lock:
            if source is None or self._source is source:
                self._source = None

    def send_line(self, line):
        with self._lock:
            source = self._source
        if source is None:
            self.log.write(ENGINE, f"not connected; dropped {line}")
            return
        try:
            source.send_line(line)
        except SerialLost:
            return                        # the reader thread notices and reconnects
        if self.tap is not None:
            self.tap(">", line)

    def read_line(self, timeout=0.0):     # unused: lines arrive through the inbox
        return None


class EngineHost:
    def __init__(self, profile, profile_file, *, defaults=None, dry_run=False, executor=None,
                 runner_sleep=None, log=None, raw_log=None, history_limit=HISTORY_LIMIT, bus=None):
        from server.events import EventBus
        self.bus = bus or EventBus()
        self.log = log or Log(echo=False, max_records=history_limit)
        # --raw-log: callable(direction, text) or None. direction is "<" for a
        # line from the grid (exactly as received), ">" for a line to it, "#"
        # for a connection change, "!" for an action fired / keys held.
        self.raw_log = raw_log
        self.defaults = defaults or Defaults()
        self.profile_file = profile_file
        self.dry_run = dry_run
        self.history_limit = history_limit
        self.link = Link(self.log, tap=raw_log)
        self.mode = None                  # "sim" | "serial" (set by attach_sim / start_serial)
        self.serial = None                # SerialLink when mode == "serial"
        self.device = None                # SimDevice when mode == "sim"
        self.connection = {"status": "disconnected", "transport": None, "port": None,
                           "fw": None, "slots": None, "reason": None}
        self.grid_stale = False
        self.announce = None              # optional callable(text): connection news for the terminal
        self._inbox = queue.Queue()
        self._thread = None
        runner = make_runner(dry_run, self.log, executor=executor, sleep=runner_sleep,
                             history_limit=history_limit,
                             on_start=self._on_action_started, on_keys=self._on_keys_changed)
        self.engine = Engine(self.link, self.log, profile, runner, dry_run=dry_run)
        self.engine.events = self._on_engine_event

    # ---- lifecycle ----------------------------------------------------------

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="engine", daemon=True)
        self._thread.start()
        return self

    def attach_sim(self, device):
        """--sim: the simulator is the grid (server/sim_device.py)."""
        self.mode, self.device = "sim", device
        self.call_sync(lambda: self._set_connection(status="disconnected", transport="sim", port=None))

    def start_serial(self, port=None, auto=False):
        """Real hardware: a fixed port, or auto-detect the single likely ESP32."""
        from server.serial_link import SerialLink
        self.stop_serial()
        self.mode = "serial"
        self.serial = SerialLink(self, port=port, auto=auto)
        self.call_sync(lambda: self._set_connection(status="disconnected", transport="serial", port=port))
        self.serial.start()

    def stop_serial(self, reason=None):
        """Close the port (GUI "disconnect"). Keys are released by the
        "disconnected" link message that follows."""
        link, self.serial = self.serial, None
        if link is not None:
            link.stop()
            self.post_link("disconnected", {"port": None, "reason": reason or "disconnected"})

    def stop(self):
        """SAFETY PATH: close the port, release every key, stop the thread."""
        if self.serial is not None:
            self.serial.stop()
        if self.device is not None:
            self.device.stop()
        self.engine.runner.close()        # releases every key; idempotent
        if self._thread is not None:
            self._inbox.put(("stop",))
            if threading.current_thread() is not self._thread:
                self._thread.join(2.0)

    # ---- talking to the engine thread -----------------------------------------

    def post_line(self, line):
        self._inbox.put(("line", line))

    def post_link(self, status, info):
        self._inbox.put(("link", status, dict(info)))

    def call(self, fn, *args):
        """Run fn(*args) on the engine thread; returns a concurrent Future.
        Called ON the engine thread, it just runs (no deadlock)."""
        fut = concurrent.futures.Future()
        if threading.current_thread() is self._thread:
            try:
                fut.set_result(fn(*args))
            except BaseException as e:   # noqa: BLE001 - handed to the caller
                fut.set_exception(e)
            return fut
        self._inbox.put(("call", fn, args, fut))
        return fut

    def call_sync(self, fn, *args, timeout=10.0):
        return self.call(fn, *args).result(timeout)

    async def acall(self, fn, *args):
        import asyncio
        return await asyncio.wrap_future(self.call(fn, *args))

    def _loop(self):
        while True:
            msg = self._inbox.get()
            kind = msg[0]
            if kind == "stop":
                return
            try:
                if kind == "line":
                    if self.raw_log is not None:
                        self.raw_log("<", msg[1])     # --raw-log: exactly as received
                    self.engine.handle_line(msg[1])
                elif kind == "link":
                    self._on_link(msg[1], msg[2])
                elif kind == "call":
                    _, fn, args, fut = msg
                    if fut.set_running_or_notify_cancel():
                        try:
                            fut.set_result(fn(*args))
                        except BaseException as e:   # noqa: BLE001 - handed to the caller
                            fut.set_exception(e)
            except Exception as e:                # noqa: BLE001 - the engine thread must not die
                self.log.write(ENGINE, f"error: {e!r}")
                self.bus.publish({"type": "warning", "msg": f"engine error: {e}"})

    # ---- everything below runs ON the engine thread -----------------------------

    def snapshot(self):
        """The full state a (re)connecting GUI rebuilds from. `seq` is read
        FIRST, so every event after it is newer than this snapshot."""
        seq = self.bus.current_seq()
        e = self.engine
        return {
            "type": "snapshot",
            "seq": seq,
            "connection": dict(self.connection),
            "grid": {"slots": e.slot_count, "stale": self.grid_stale,
                     "nodes": {str(s): v for s, v in e.nodes_payload().items()}},
            "keys_held": e.runner.held_keys(),
            "profile": {"file": self.profile_file, "name": e.profile.name},
            "dry_run": self.dry_run,
            "recent_actions": list(self.bus.recent_actions),
        }

    def activate(self, profile, file, reason="activated"):
        """Switch to (or hot-reload) a profile. See Engine.set_profile for the
        safety rules: every key is released first, nothing fires."""
        self.engine.set_profile(profile)
        self.profile_file = file
        self.bus.publish({"type": "profile", "file": file, "name": profile.name, "reason": reason})

    def rename_active(self, file, name):
        self.profile_file = file
        self.bus.publish({"type": "profile", "file": file, "name": name, "reason": "renamed"})

    def set_defaults(self, defaults, profile):
        """New engine defaults: the active profile was re-parsed with them."""
        self.defaults = defaults
        self.activate(profile, self.profile_file, reason="reloaded")

    def set_dry_run(self, enabled):
        """Switch real keys <-> dry run. Every key is released on the old
        output first (ActionRunner.set_executor)."""
        if enabled == self.dry_run:
            return
        executor = make_executor(enabled, self.history_limit)   # may raise (e.g. no pynput)
        self.engine.runner.set_executor(executor)
        self.engine.dry_run = self.dry_run = enabled
        self.bus.publish({"type": "dry_run", "enabled": enabled})

    def panic(self):
        self.engine.panic()
        self.bus.publish({"type": "panic"})

    def engine_view(self):
        """A copy of what the sim's `status` command shows (for --sim)."""
        return EngineView(self)

    def _set_connection(self, **fields):
        watched = ("status", "fw", "reason")      # what the terminal and raw log are told about
        before = tuple(self.connection[k] for k in watched)
        self.connection.update(fields)
        self.bus.publish(dict(self.connection, type="connection"))
        if tuple(self.connection[k] for k in watched) != before:
            if self.announce is not None:
                self.announce(self.describe_connection())
            if self.raw_log is not None:
                self.raw_log("#", self.describe_connection())

    def describe_connection(self):
        c = self.connection
        port = f" {c['port']}" if c["port"] else ""
        if c["status"] in ("connected", "simulated"):
            board = f" (fw {c['fw']}, {c['slots']} slots)" if c["fw"] else " (waiting for hello)"
            return f"grid {c['status']}:{port}{board}"
        reason = f": {c['reason']}" if c["reason"] else ""
        return f"grid {c['status']}{port}{reason}"

    def _on_link(self, status, info):
        port = info.get("port")
        if status == "connected":
            self._set_connection(status="connected", transport="serial", port=port,
                                 fw=None, slots=None, reason=None)
            # Opening the port may or may not have reset the ESP32; ask anyway.
            self.engine.request_state()
        elif status == "lost":
            self._release_and_mark_stale(f"USB connection lost ({info.get('reason')}): "
                                         "released every key; retrying")
            self._set_connection(status="reconnecting", port=port, fw=None, reason=info.get("reason"))
        elif status == "reconnecting":
            self._set_connection(status="reconnecting", port=port, reason=info.get("reason"))
        elif status == "disconnected":
            if self.connection["status"] in ("connected", "reconnecting"):
                self._release_and_mark_stale("disconnected: released every key")
            self._set_connection(status="disconnected", port=port, fw=None, reason=info.get("reason"))

    def _release_and_mark_stale(self, why):
        """SAFETY: the grid is gone, so nothing it was holding may stay held."""
        self.engine.runner.panic()
        self.engine.rebuild()                 # forget holds; baselines from the last known grid
        self.log.write(ENGINE, why)
        self.bus.publish({"type": "warning", "msg": why})
        if self.engine.nodes and not self.grid_stale:
            self.grid_stale = True
            self.bus.publish({"type": "grid", "stale": True,
                              "nodes": {str(s): v for s, v in self.engine.nodes_payload().items()}})

    def _on_engine_event(self, event):
        kind = event["type"]
        if kind == "hello":
            status = "simulated" if self.mode == "sim" else "connected"
            self._set_connection(status=status, fw=event["fw"], slots=event["slots"], reason=None)
        elif kind == "grid":
            self.grid_stale = False
            self.bus.publish({"type": "grid", "stale": False,
                              "nodes": {str(s): v for s, v in event["nodes"].items()}})
        else:
            self.bus.publish(event)

    # ---- runner observers (runner worker thread) ---------------------------------

    def _on_action_started(self, lane, action, latency):
        slot = control = None
        parts = lane.split("/")
        if len(parts) >= 3 and parts[0].startswith("slot") and parts[2].startswith("c"):
            slot, control = int(parts[0][4:]), int(parts[2][1:])
        self.bus.publish({"type": "action", "text": action.describe(), "slot": slot,
                          "control": control, "latency_ms": round(latency * 1000, 2),
                          "time": time.time()})
        if self.raw_log is not None:
            self.raw_log("!", action.describe())

    def _on_keys_changed(self, keys):
        self.bus.publish({"type": "keys_held", "keys": list(keys)})
        if self.raw_log is not None:
            self.raw_log("!", f"keys held: {', '.join(keys) or 'none'}")


class EngineView:
    """A read-only copy of the engine for the sim's `status` command, plus
    ping / get_state that go through the engine thread."""

    def __init__(self, host):
        e = host.engine
        self._host = host
        self.fw = e.fw
        self.slot_count = e.slot_count
        self.nodes = {s: {"node": v["node"], "values": list(v["values"])} for s, v in e.nodes.items()}

    def snapshot(self):
        return {s: (v["node"], tuple(v["values"])) for s, v in self.nodes.items()}

    def ping(self):
        self._host.call_sync(self._host.engine.ping)

    def request_state(self):
        self._host.call_sync(self._host.engine.request_state)
