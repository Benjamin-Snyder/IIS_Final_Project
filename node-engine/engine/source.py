"""Line-based event source: the engine's only link to the grid.

Abstracted so a SerialSource can replace SimulatedSource with no engine changes.
Lines are passed without the trailing newline.
"""

import queue
from abc import ABC, abstractmethod

from engine.log import GRID_TO_PC, PC_TO_GRID


class EventSource(ABC):
    @abstractmethod
    def read_line(self, timeout=0.0):
        """Next line, or None if nothing arrives within `timeout` seconds."""

    @abstractmethod
    def send_line(self, line):
        """Send one line (the source adds the newline)."""

    def close(self):
        pass


class SimulatedSource(EventSource):
    """One end of an in-memory cable; lines travel with "\\n" like serial."""

    def __init__(self, inbox, outbox, log, send_label):
        self._inbox = inbox
        self._outbox = outbox
        self._log = log
        self._send_label = send_label

    def read_line(self, timeout=0.0):
        try:
            raw = self._inbox.get(timeout=timeout) if timeout else self._inbox.get_nowait()
        except queue.Empty:
            return None
        return raw[:-1] if raw.endswith("\n") else raw

    def send_line(self, line):
        # Log at the wire so every line is logged exactly once.
        self._log.write(self._send_label, line)
        self._outbox.put(line + "\n")

    def pending(self):
        return self._inbox.qsize()


def make_simulated_link(log):
    """Return (engine_end, grid_end): two connected SimulatedSources."""
    to_pc, to_grid = queue.Queue(), queue.Queue()
    engine_end = SimulatedSource(inbox=to_pc, outbox=to_grid, log=log, send_label=PC_TO_GRID)
    grid_end = SimulatedSource(inbox=to_grid, outbox=to_pc, log=log, send_label=GRID_TO_PC)
    return engine_end, grid_end


# HARDWARE: the real grid uses SerialSource (engine/serial_source.py): pyserial
# at 115200 baud, same read_line / send_line interface. It buffers reads until
# "\n" since a read can return half a line. Opening the port may reset the ESP32.
