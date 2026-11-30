"""SerialLink: owns the USB serial port for the EngineHost.

One READER THREAD does everything that can block on the port:
  1. open it (or, in auto mode, find the single likely ESP32 first),
  2. forward every line into the engine thread's inbox (host.post_line),
  3. notice when the port goes away (cable unplugged) and keep retrying.

It never touches engine state. Connection changes are posted to the engine
thread as ("link", status, info) messages; the engine thread does the safety
work (release every key, mark the grid stale) and tells the GUI.

Statuses posted:
  connected      the port is open (fw/slots arrive with the next `hello`)
  lost           an open port failed: the engine releases every key
  reconnecting   retrying a port that was lost
  disconnected   no port chosen / no board found / stopped by the user

# HARDWARE: on macOS the port is /dev/cu.usbserial-* or /dev/cu.usbmodem-*,
# on Windows COMn. Windows may give a replugged board a new COM number; in
# auto mode the link rescans, with --port it retries the same name.
"""

import threading

from engine.serial_source import SerialLost, SerialSource, list_serial_ports

RETRY_S = 1.0     # wait between reopen attempts after a loss
SCAN_S = 2.0      # wait between scans for a board (auto mode)


class SerialLink:
    def __init__(self, host, port=None, auto=False, retry_s=RETRY_S, scan_s=SCAN_S,
                 open_source=None, list_ports=None):
        self.host = host
        self.port = port                  # fixed port (--port or the GUI), or None
        self.auto = auto                  # no port given: use the single likely ESP32
        self.retry_s = retry_s
        self.scan_s = scan_s
        self._open = open_source or (lambda p: SerialSource(p, log=host.log))
        self._list = list_ports or list_serial_ports
        self._stop = threading.Event()
        self._thread = None
        self._last = None                 # last status posted, to avoid repeats
        self.source = None
        self.current_port = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="serial-reader", daemon=True)
        self._thread.start()

    def stop(self, timeout=2.0):
        self._stop.set()
        src = self.source
        if src is not None:
            src.close()                   # unblocks a pending read
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout)

    def describe(self):
        return {"port": self.current_port or self.port, "auto": self.auto and self.port is None}

    # ---- reader thread ----------------------------------------------------

    def _status(self, status, **info):
        key = (status, info.get("port"), info.get("reason"))
        if key != self._last:
            self._last = key
            self.host.post_link(status, info)

    def _scan(self):
        """(device of the single likely ESP32, None) or (None, why not)."""
        try:
            ports = self._list()
        except Exception as e:            # noqa: BLE001 - a broken port list is "no board"
            return None, f"no ESP32 found yet: couldn't list serial ports ({e})"
        likely = [p["device"] for p in ports if p["likely_esp32"]]
        if len(likely) == 1:
            return likely[0], None
        if len(likely) > 1:
            return None, (f"found {len(likely)} boards that look like an ESP32 ({', '.join(likely)}). "
                          f"Unplug the extra one, or restart with --port {likely[0]}")
        others = [p["device"] for p in ports if not p.get("not_a_board")]
        if others:
            return None, ("no ESP32 found yet. Plug it in with a USB data cable (some cables only "
                          f"charge). If it IS plugged in, it may be one of: {', '.join(others)}; "
                          "restart with --port NAME")
        return None, ("no ESP32 found yet: no USB serial device is plugged in. Plug it in with a USB "
                      "data cable (some cables only charge); on Windows you may need the CP210x or "
                      "CH340 driver")

    def _run(self):
        lost_before = False
        while not self._stop.is_set():
            port = self.port
            if port is None:
                port, reason = self._scan() if self.auto else (None, "no port chosen")
                if port is None:
                    self._status("reconnecting" if lost_before else "disconnected", port=None, reason=reason)
                    self._stop.wait(self.scan_s)
                    continue
            try:
                src = self._open(port)
            except SerialLost as e:
                reason = str(e)
                if "doesn't exist" in reason:
                    try:
                        names = [p["device"] for p in self._list()]
                    except Exception:     # noqa: BLE001
                        names = []
                    reason += f". Ports seen now: {', '.join(names) or 'none'}"
                self._status("reconnecting" if lost_before else "disconnected", port=port, reason=reason)
                self._stop.wait(self.retry_s)
                continue
            self.source, self.current_port = src, port
            self.host.link.attach(src)
            self._status("connected", port=port)
            try:
                while not self._stop.is_set():
                    line = src.read_line(timeout=0.2)
                    if line is not None:
                        self.host.post_line(line)
            except SerialLost as e:
                lost_before = True
                self._close(src)
                self._status("lost", port=port, reason=str(e))
                self._stop.wait(self.retry_s)
                continue
            self._close(src)              # stopped on purpose

    def _close(self, src):
        self.host.link.detach(src)
        src.close()
        self.source = None
