"""SerialSource: the real grid over USB serial (pyserial, 115200 baud).

Same interface as SimulatedSource (engine/source.py): read_line(timeout)
and send_line(line). pyserial is imported lazily so nothing else needs it.

# HARDWARE notes:
#   * OPENING THE PORT MAY RESET THE ESP32. Most dev boards wire the USB
#     chip's DTR/RTS lines to EN/BOOT, and opening the port toggles them. The
#     board then reboots and sends `hello`, which makes the engine resync. The
#     engine also sends `get_state` right after opening, in case it didn't.
#   * A read can return half a line (or several lines); bytes are buffered
#     until "\n".
#   * Unplugging the cable makes read() raise (SerialException / OSError).
#     That is passed up to the caller (server/serial_link.py), which releases
#     every key, reports "disconnected", and keeps retrying.
"""

import os

from engine.log import PC_TO_GRID
from engine.source import EventSource

BAUD = 115200
# A line longer than this with no newline is garbage (or the wrong baud
# rate): drop it rather than buffering forever.
MAX_LINE = 64 * 1024

# USB vendor/product IDs of the USB-serial chips used on ESP32 boards.
# (vid, pid or None for "any product from this vendor") -> chip name
ESP32_USB_IDS = {
    (0x10C4, 0xEA60): "Silicon Labs CP210x",
    (0x1A86, 0x7523): "WCH CH340",
    (0x1A86, 0x55D4): "WCH CH9102",
    (0x0403, 0x6001): "FTDI FT232R",
    (0x0403, 0x6015): "FTDI FT231X",
    (0x303A, None): "Espressif native USB",
}


class SerialLost(Exception):
    """The port went away (cable unplugged, board reset hard, ...)."""


def explain_open_error(port, error):
    """Why a port wouldn't open, in words that say what to do next."""
    text = str(error)
    low = text.lower()
    if "busy" in low or "access is denied" in low or "exclusively lock" in low:
        # macOS/Linux: "Resource busy"; Windows: "Access is denied" (almost
        # always another program holding the port).
        return (f"{port} is in use by another program. Close the Arduino Serial Monitor "
                "(or PlatformIO's monitor, or another copy of this app); it reconnects by itself")
    if isinstance(error, FileNotFoundError) or "no such file" in low or "cannot find the file" in low:
        return f"{port} doesn't exist (unplugged, or the wrong name?)"
    if "permission denied" in low:
        return (f"no permission to open {port}. On Linux, run `sudo usermod -aG dialout $USER`, "
                "then log out and back in")
    return f"can't open {port}: {text}"


class SerialSource(EventSource):
    def __init__(self, port, log=None, baud=BAUD, timeout=0.05, serial_cls=None):
        self.port = port
        self.log = log
        self._buf = bytearray()
        real = serial_cls is None
        if real:
            import serial
            serial_cls = serial.Serial
        # On macOS/Linux, lock the port so a second copy of this app gets a
        # clear "in use" error instead of silently sharing (and splitting) the lines.
        extra = {"exclusive": True} if real and os.name != "nt" else {}
        try:
            # HARDWARE: may reset the ESP32 (see the module docstring).
            self._ser = serial_cls(port, baud, timeout=timeout, **extra)
        except Exception as e:                     # noqa: BLE001 - report any open failure the same way
            raise SerialLost(explain_open_error(port, e)) from None

    def read_line(self, timeout=0.0):
        """Next full line (without "\\n" / "\\r"), or None if none arrived in
        about `timeout` seconds. Raises SerialLost if the port is gone."""
        waited = 0.0
        step = max(self._ser.timeout or 0.05, 0.01)
        while True:
            line = self._take_line()
            if line is not None:
                return line
            try:
                chunk = self._ser.read(max(1, self._ser.in_waiting))
            except Exception as e:                 # noqa: BLE001 - SerialException, OSError, ...
                raise SerialLost(str(e) or e.__class__.__name__) from None
            if chunk:
                self._buf += chunk
                if len(self._buf) > MAX_LINE and b"\n" not in self._buf:
                    self._buf.clear()              # no newline in 64 KB: garbage / wrong baud
                continue
            waited += step
            if waited >= timeout:
                return None

    def _take_line(self):
        nl = self._buf.find(b"\n")
        if nl < 0:
            return None
        raw = bytes(self._buf[:nl])
        del self._buf[:nl + 1]
        # backslashreplace keeps bad bytes visible (and invalid as JSON) instead of hiding them.
        return raw.decode("utf-8", errors="backslashreplace").rstrip("\r")

    def send_line(self, line):
        if self.log is not None:
            self.log.write(PC_TO_GRID, line)
        try:
            self._ser.write((line + "\n").encode("utf-8"))
        except Exception as e:                     # noqa: BLE001
            raise SerialLost(str(e) or e.__class__.__name__) from None

    def close(self):
        try:
            self._ser.close()
        except Exception:                          # noqa: BLE001 - already gone
            pass


def _not_a_board(device, description):
    """Ports every computer has that are never the grid (Bluetooth, macOS's debug console)."""
    text = f"{device} {description}".lower()
    return "bluetooth" in text or "debug-console" in text


def list_serial_ports():
    """Every serial port, with `likely_esp32` set for known ESP32 USB chips and
    `not_a_board` for ports that are never the grid."""
    from serial.tools import list_ports
    ports = []
    for p in list_ports.comports():
        chip = ESP32_USB_IDS.get((p.vid, p.pid)) or ESP32_USB_IDS.get((p.vid, None))
        ports.append({
            "device": p.device,
            "description": p.description if p.description and p.description != "n/a" else "",
            "vid": p.vid, "pid": p.pid,
            "chip": chip or "",
            "likely_esp32": chip is not None,
            "not_a_board": chip is None and _not_a_board(p.device, p.description or ""),
        })
    return sorted(ports, key=lambda p: (not p["likely_esp32"], p["device"]))

