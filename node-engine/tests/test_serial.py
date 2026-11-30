"""SerialSource and the server's serial link, without hardware.

  * A pseudo-terminal pair (os.openpty) stands in for the USB cable: the test
    plays the ESP32 on one end and the REAL pyserial code opens the other.
    That covers partial lines, CRLF, bad bytes, writing, and unplugging.
    (POSIX only; on Windows these tests are skipped.)
  * A fake serial class covers what a pseudo-terminal can't: a board that
    disappears and comes back under the same port name, and auto-detection.
"""

import os
import queue
import select
import sys
import time

import pytest

from engine.executor import FakeExecutor
from engine.profile import load_profile
from engine.serial_source import SerialLost, SerialSource, list_serial_ports
from server.host import EngineHost
from server.serial_link import SerialLink

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pseudo-terminal")

BUTTONS = '{"t":"state","nodes":[{"slot":0,"node":"buttons4","controls":4,"values":[0,0,0,0]}]}'
CIRCLE_DOWN = '{"t":"input","slot":0,"control":1,"kind":"button","value":1}'


def wait_for(cond, timeout=5.0, what="condition"):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError(f"timed out waiting for {what}")


class PtyBoard:
    """The ESP32 end of a pseudo-terminal 'cable'."""

    def __init__(self):
        self.master, slave = os.openpty()
        self.port = os.ttyname(slave)
        self._slave = slave
        self._buf = b""

    def opened(self):
        os.close(self._slave)            # pyserial has its own handle now

    def send(self, text):
        os.write(self.master, text.encode() if isinstance(text, str) else text)

    def read_line(self, timeout=3.0):
        end = time.monotonic() + timeout
        while b"\n" not in self._buf:
            left = end - time.monotonic()
            assert left > 0, "the PC sent nothing"
            if select.select([self.master], [], [], left)[0]:
                self._buf += os.read(self.master, 1024)
        line, self._buf = self._buf.split(b"\n", 1)
        return line.decode()

    def unplug(self):
        os.close(self.master)


def make_host(dry_run=False):
    out = FakeExecutor()
    host = EngineHost(load_profile("default.json"), "default.json", executor=out, dry_run=dry_run,
                      runner_sleep=lambda s, c: None).start()
    return host, out


def connection(host):
    return host.call_sync(lambda: dict(host.connection))


# ---- SerialSource over a pseudo-terminal ----------------------------------------------

@posix_only
def test_partial_lines_crlf_and_bad_bytes():
    board = PtyBoard()
    src = SerialSource(board.port)
    board.opened()
    try:
        board.send('{"t":"hel')                           # half a line
        assert src.read_line(0.1) is None
        board.send('lo","fw":"0.1","slots":4}\r\n{"t":"pong"}\n')
        assert src.read_line(1) == '{"t":"hello","fw":"0.1","slots":4}'      # \r stripped
        assert src.read_line(1) == '{"t":"pong"}'
        board.send(b"\xff\xfe bad\n")
        assert src.read_line(1) == "\\xff\\xfe bad"         # visible, and invalid JSON
        src.send_line('{"t":"get_state"}')
        assert board.read_line() == '{"t":"get_state"}'
    finally:
        src.close()
        board.unplug()


@posix_only
def test_unplugging_raises_serial_lost():
    board = PtyBoard()
    src = SerialSource(board.port)
    board.opened()
    board.unplug()
    with pytest.raises(SerialLost):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            src.read_line(0.1)
    src.close()


def test_opening_a_missing_port_raises_serial_lost():
    with pytest.raises(SerialLost, match="doesn't exist"):
        SerialSource("/dev/does-not-exist-123" if sys.platform != "win32" else "COM250")


# ---- the whole path: board -> pyserial -> engine thread -> keys ------------------------------

@posix_only
def test_real_serial_path_and_unplug_releases_every_key():
    board = PtyBoard()
    host, out = make_host()
    try:
        host.start_serial(board.port)
        wait_for(lambda: connection(host)["status"] == "connected", what="connected")
        board.opened()
        assert board.read_line() == '{"t":"get_state"}'     # asked for state right after opening
        board.send('{"t":"hello","fw":"0.1","slots":4}\n')
        assert board.read_line() == '{"t":"get_state"}'     # ...and again on hello (Rule 7)
        board.send(BUTTONS + "\n" + CIRCLE_DOWN + "\n")
        wait_for(lambda: host.engine.runner.held_keys() == ["shift"], what="shift held")
        assert connection(host)["fw"] == "0.1"

        board.unplug()                                        # the cable comes out
        wait_for(lambda: connection(host)["status"] == "reconnecting", what="reconnecting")
        assert host.engine.runner.held_keys() == [] and out.physically_down() == []
        snap = host.call_sync(host.snapshot)
        assert snap["grid"]["stale"] is True and snap["grid"]["nodes"]["0"]["node"] == "buttons4"
    finally:
        host.stop()


# ---- reconnect and auto-detect with a fake port ----------------------------------------------

class FakeSerial:
    """Stands in for serial.Serial. FakeSerial.ports controls which names open."""
    ports = {}                # name -> FakeSerial currently "plugged in" there
    refuse = set()            # names that fail to open right now

    def __init__(self, port, baud, timeout):
        if port in FakeSerial.refuse:
            raise OSError(f"could not open port {port}: No such file or directory")
        self.port, self.timeout = port, timeout
        self.rx = queue.Queue()
        self.tx = queue.Queue()
        self.dead = False
        FakeSerial.ports[port] = self

    @property
    def in_waiting(self):
        return 0

    def read(self, n):
        if self.dead:
            raise OSError("device reports readiness to read but returned no data (device disconnected?)")
        try:
            return self.rx.get(timeout=self.timeout)
        except queue.Empty:
            return b""

    def write(self, data):
        self.tx.put(data)

    def close(self):
        self.dead = True

    # test side
    def board_send(self, text):
        self.rx.put(text.encode())

    def pc_said(self, timeout=3.0):
        return self.tx.get(timeout=timeout).decode().strip()


@pytest.fixture
def fake_ports():
    FakeSerial.ports, FakeSerial.refuse = {}, set()
    yield FakeSerial
    FakeSerial.ports, FakeSerial.refuse = {}, set()


def start_link(host, **kw):
    link = SerialLink(host, retry_s=0.05, scan_s=0.05,
                      open_source=lambda p: SerialSource(p, serial_cls=FakeSerial), **kw)
    host.mode, host.serial = "serial", link
    link.start()
    return link


def test_unplug_and_replug_resyncs_on_hello(fake_ports):
    host, out = make_host()
    try:
        start_link(host, port="FAKE0")
        wait_for(lambda: connection(host)["status"] == "connected", what="connected")
        board = fake_ports.ports["FAKE0"]
        assert board.pc_said() == '{"t":"get_state"}'
        board.board_send(BUTTONS + "\n" + CIRCLE_DOWN + "\n")
        wait_for(lambda: host.engine.runner.held_keys() == ["shift"], what="shift held")

        fake_ports.refuse.add("FAKE0")                    # unplugged: reads fail, reopening fails
        board.dead = True
        wait_for(lambda: connection(host)["status"] == "reconnecting", what="reconnecting")
        assert out.physically_down() == []
        time.sleep(0.2)                                   # a few failed retries
        assert connection(host)["status"] == "reconnecting"

        fake_ports.refuse.clear()                         # plugged back in
        wait_for(lambda: fake_ports.ports["FAKE0"] is not board, what="reopened")
        board = fake_ports.ports["FAKE0"]
        wait_for(lambda: connection(host)["status"] == "connected", what="connected again")
        assert board.pc_said() == '{"t":"get_state"}'
        board.board_send('{"t":"hello","fw":"0.2","slots":4}\n')
        assert board.pc_said() == '{"t":"get_state"}'
        board.board_send(BUTTONS + "\n")                  # circle no longer held
        wait_for(lambda: host.call_sync(host.snapshot)["grid"]["stale"] is False, what="resynced")
        assert connection(host)["fw"] == "0.2" and host.engine.runner.held_keys() == []
    finally:
        host.stop()


def test_auto_connects_only_to_a_single_likely_esp32(fake_ports):
    host, _ = make_host()
    found = [{"device": "FAKE1", "likely_esp32": True}, {"device": "FAKE2", "likely_esp32": True},
             {"device": "/dev/cu.Bluetooth", "likely_esp32": False}]
    try:
        start_link(host, auto=True, list_ports=lambda: list(found))
        # Two candidates: don't guess. (Wait for the message, not a fixed time:
        # a cold first run can be slow.)
        wait_for(lambda: "found 2 boards" in (connection(host)["reason"] or ""), what="the two-boards message")
        c = connection(host)
        assert c["status"] == "disconnected" and "--port FAKE1" in c["reason"]
        found.pop(1)                                      # now only one
        wait_for(lambda: connection(host)["status"] == "connected", what="connected")
        assert connection(host)["port"] == "FAKE1"
    finally:
        host.stop()


def test_disconnecting_on_purpose_releases_keys(fake_ports):
    host, out = make_host()
    try:
        start_link(host, port="FAKE0")
        wait_for(lambda: connection(host)["status"] == "connected", what="connected")
        board = fake_ports.ports["FAKE0"]
        board.board_send(BUTTONS + "\n" + CIRCLE_DOWN + "\n")
        wait_for(lambda: host.engine.runner.held_keys() == ["shift"], what="shift held")
        host.stop_serial("disconnected from the GUI")
        wait_for(lambda: connection(host)["status"] == "disconnected", what="disconnected")
        assert out.physically_down() == [] and connection(host)["reason"] == "disconnected from the GUI"
    finally:
        host.stop()


def test_port_list_marks_likely_esp32_boards(monkeypatch):
    class P:
        def __init__(self, device, vid, pid, description):
            self.device, self.vid, self.pid, self.description = device, vid, pid, description

    from serial.tools import list_ports
    monkeypatch.setattr(list_ports, "comports", lambda: [
        P("/dev/cu.Bluetooth-Incoming-Port", None, None, "n/a"),
        P("/dev/cu.usbserial-0001", 0x10C4, 0xEA60, "CP2102 USB to UART Bridge Controller"),
        P("/dev/cu.usbmodem101", 0x303A, 0x1001, "USB JTAG/serial debug unit"),
    ])
    ports = list_serial_ports()
    assert [p["device"] for p in ports] == ["/dev/cu.usbmodem101", "/dev/cu.usbserial-0001",
                                            "/dev/cu.Bluetooth-Incoming-Port"]
    assert [p["likely_esp32"] for p in ports] == [True, True, False]
    assert ports[1]["chip"] == "Silicon Labs CP210x" and ports[2]["description"] == ""
